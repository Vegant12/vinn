"""engine/risk/correlation.py -- RISK-05. Pair correlations over the corporate-action-
adjusted price series, and mutual-correlation cluster detection.

Three things this module's callers must be able to rely on:

1. Correlation is computed by Postgres's native `corr()` aggregate, not a Python/numpy
   reimplementation (05-RESEARCH's Don't-Hand-Roll table): the data already lives in
   Postgres, and the result is directly verifiable with `psql` during calibration --
   reimplementing Pearson correlation in Python would be a second, drift-prone
   implementation of arithmetic Postgres already provides.
2. This module reads `close * adj_factor`, the CORPORATE-ACTION-ADJUSTED close, NEVER raw
   `ohlcv.close`. 05-RESEARCH's own live demonstration used raw close only because none of
   the three current holdings had a corporate action inside the 120-day window measured --
   a future position with a rights issue in its window would silently corrupt an all-raw
   correlation exactly as `test_ca_replay.py`'s PANI fixture demonstrates for indicators
   generally (PANI's unadjusted series shows a -92% one-day "crash" that isn't real).
3. The measured BBCA/BBRI figure of 0.7233 (05-RESEARCH.md, live Postgres, 2026-08-17) is
   the pair to watch as the book grows -- both are Financials-sector banks, and a third
   correlated position would trip RISK-05's >=3-mutually-correlated-positions threshold.
"""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from decimal import Decimal
from itertools import combinations
from typing import Any

import psycopg

from engine.compute.adjust import AdjustmentError
from engine.risk.limits import (
    CORRELATION_MIN_CLUSTER,
    CORRELATION_THRESHOLD,
    CORRELATION_WINDOW_DAYS,
)


@dataclass(frozen=True)
class PairCorrelation:
    t1: str
    t2: str
    correlation: float
    observations: int


def _assert_no_null_adj_factor(
    conn: psycopg.Connection[Any], *, tickers: list[str], day: dt.date
) -> None:
    """Raise AdjustmentError naming the ticker(s) and date if any ohlcv row for any of
    `tickers` with ts <= day has a NULL adj_factor. Run BEFORE the correlation query --
    silently excluding those rows from the correlation's LAG()/corr() arithmetic would
    compute a clean-looking correlation over a truncated series, the same
    "computes without error while being wrong" failure `adjusted_bars` refuses (T-05-40)."""
    rows = conn.execute(
        "SELECT ticker, min(ts) FROM ohlcv WHERE ticker = ANY(%(tickers)s) "
        "AND ts <= %(day)s AND adj_factor IS NULL GROUP BY ticker",
        {"tickers": tickers, "day": day},
    ).fetchall()
    if rows:
        detail = ", ".join(f"{ticker} (earliest {min_ts.isoformat()})" for ticker, min_ts in rows)
        raise AdjustmentError(
            f"pair_correlations: NULL adj_factor for {detail} on or before "
            f"{day.isoformat()} -- the backfill has not run for this ticker; refusing to "
            "default a NULL factor to 1.0 and silently truncate the correlation series"
        )


# Source: 05-PATTERNS.md "engine/risk/correlation.py" section / 05-RESEARCH.md Pattern 5,
# verified live against this repo's Postgres, 2026-08-17. The row-filtering keyword some
# analytical dialects offer is not standard Postgres syntax; a ROW_NUMBER() subquery + WHERE
# replaces it. Reads close * adj_factor (the corporate-action-adjusted series), never raw
# ohlcv.close -- see module docstring point 2.
_PAIR_CORRELATION_SQL = """
WITH adj AS (
  SELECT ticker, ts, close * adj_factor AS aclose
  FROM ohlcv
  WHERE ticker = ANY(%(tickers)s) AND ts <= %(day)s
), rets AS (
  SELECT ticker, ts,
         aclose / LAG(aclose) OVER (PARTITION BY ticker ORDER BY ts) - 1 AS ret
  FROM adj
), ranked AS (
  SELECT ticker, ts, ret,
         ROW_NUMBER() OVER (PARTITION BY ticker ORDER BY ts DESC) AS rn
  FROM rets WHERE ret IS NOT NULL
), last_n AS (
  SELECT ticker, ts, ret FROM ranked WHERE rn <= %(window)s
)
SELECT a.ticker AS t1, b.ticker AS t2, corr(a.ret, b.ret) AS correlation, count(*) AS n
FROM last_n a JOIN last_n b ON a.ts = b.ts AND a.ticker < b.ticker
GROUP BY a.ticker, b.ticker
ORDER BY a.ticker, b.ticker;
"""


def pair_correlations(
    conn: psycopg.Connection[Any],
    *,
    tickers: list[str],
    day: dt.date,
    window: int = CORRELATION_WINDOW_DAYS,
) -> tuple[PairCorrelation, ...]:
    """All unordered pairs among `tickers` with their `window`-observation return correlation
    at `day`, on the adjusted series. Pairs are emitted with t1 < t2, sorted.

    PRECONDITION, enforced not assumed: if any ohlcv row for any of these tickers with
    ts <= day has a NULL adj_factor, raise engine.compute.adjust.AdjustmentError naming the
    ticker and date -- silently excluding those rows would compute a clean-looking
    correlation over a truncated series, which is the same "computes without error while
    being wrong" failure mode adjusted_bars refuses.

    A pair with fewer than `window` aligned observations is still returned, with its real
    `observations` count, so the caller can decide -- the check function treats a short
    window as unmeasured rather than as a low correlation.
    """
    if len(tickers) < 2:
        return ()

    _assert_no_null_adj_factor(conn, tickers=tickers, day=day)

    rows = conn.execute(
        _PAIR_CORRELATION_SQL, {"tickers": tickers, "day": day, "window": window}
    ).fetchall()

    return tuple(
        PairCorrelation(
            t1=t1,
            t2=t2,
            correlation=float(correlation) if correlation is not None else 0.0,
            observations=int(n),
        )
        for t1, t2, correlation, n in rows
    )


def clusters_from_pairs(
    pairs: list[PairCorrelation] | tuple[PairCorrelation, ...],
    *,
    threshold: Decimal = CORRELATION_THRESHOLD,
    min_size: int = CORRELATION_MIN_CLUSTER,
    min_observations: int = CORRELATION_WINDOW_DAYS,
) -> tuple[tuple[str, ...], ...]:
    """PURE. Groups of >= min_size tickers that are MUTUALLY correlated above `threshold`.

    Mutually, not transitively: A-B and B-C both above threshold does NOT make {A, B, C} a
    cluster unless A-C is also above it. blueprint 7.3 says ">= 3 positions with 120d
    return corr > 0.75", which is a statement about the positions in the group, not about a
    chain. Implemented as an all-pairs check over every combination of size >= min_size --
    O(n^3) at n <= ~10 positions, which PROJECT.md's scope makes the operating range for the
    foreseeable future; a connected-components approach is the swap if the book ever
    outgrows it.

    Pairs with `observations < min_observations` are treated as ABSENT edges, not as
    below-threshold edges -- a short history is unmeasured, not uncorrelated.

    Returns maximal groups only (a 4-cluster is not also reported as its four 3-subsets),
    each sorted, the whole tuple sorted.
    """
    threshold_f = float(threshold)

    edges: dict[tuple[str, str], float] = {}
    tickers: set[str] = set()
    for pair in pairs:
        if pair.observations < min_observations:
            continue
        tickers.add(pair.t1)
        tickers.add(pair.t2)
        key = (pair.t1, pair.t2) if pair.t1 < pair.t2 else (pair.t2, pair.t1)
        edges[key] = pair.correlation

    def _edge_above(a: str, b: str) -> bool:
        key = (a, b) if a < b else (b, a)
        value = edges.get(key)
        return value is not None and value > threshold_f

    def _mutually_correlated(group: tuple[str, ...]) -> bool:
        return all(_edge_above(a, b) for a, b in combinations(group, 2))

    ordered_tickers = sorted(tickers)
    candidate_groups: list[tuple[str, ...]] = []
    for size in range(len(ordered_tickers), min_size - 1, -1):
        for combo in combinations(ordered_tickers, size):
            if _mutually_correlated(combo):
                candidate_groups.append(combo)

    # Keep only MAXIMAL groups: drop any candidate that is a strict subset of another
    # candidate already found (larger sizes were enumerated first, so a later, smaller
    # candidate is checked against everything already kept).
    maximal: list[tuple[str, ...]] = []
    for combo in candidate_groups:
        combo_set = set(combo)
        if any(combo_set < set(kept) for kept in maximal):
            continue
        maximal.append(combo)

    return tuple(sorted(maximal))


def correlated_clusters(
    conn: psycopg.Connection[Any], *, tickers: list[str], day: dt.date
) -> tuple[tuple[str, ...], ...]:
    """Thin DB shell: pair_correlations -> clusters_from_pairs. No logic of its own."""
    pairs = pair_correlations(conn, tickers=tickers, day=day)
    return clusters_from_pairs(pairs)
