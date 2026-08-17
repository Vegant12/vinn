"""engine/triggers/floors.py -- TRIG-04 / D-01 / D-02. Per-ticker absolute move and volume
floors.

D-01/D-02: the floor is per-ticker, derived from that ticker's OWN historical distribution, so
CBDK's floor is sized to CBDK and does not constrain BBCA. It records the measured asymmetry
that motivated the decision (05-RESEARCH.md Pattern 1, live-verified 2026-08-17): CBDK's median
absolute move is 100 IDR against BBCA's 75 IDR, yet CBDK moves ~3.04%/day against BBCA's ~1.15%
-- a ratio-only threshold makes CBDK hair-trigger on ordinary noise. The percentile is computed
on the CORPORATE-ACTION-ADJUSTED series, never the raw close column, because a split or rights
issue puts historical raw moves on a different price scale and would silently corrupt the floor
exactly as `test_ca_replay.py`'s PANI fixture demonstrates for indicators.

`Floors` (this module's public row shape) was defined in Task 1 of plan 05-04 because
`engine.triggers.context.TickerFacts` needs the type; the compute functions below
(`floors_from_bars`/`compute_floors`/`floors_series`) are Task 2 of the same plan.
"""
from __future__ import annotations

import datetime as dt
import statistics
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Decimal
from typing import Any

import psycopg

from engine.compute.adjust import PRICE_QUANT, AdjustedBar, adjusted_bars
from engine.triggers.thresholds import FLOOR_PERCENTILE, MIN_FLOOR_SAMPLE_ROWS


@dataclass(frozen=True)
class Floors:
    ticker: str
    as_of: dt.date
    move_floor_idr: Decimal  # quantized to PRICE_QUANT = Decimal("0.0001")
    volume_floor_shares: int
    sample_rows: int
    percentile: Decimal


def _percentile(values: Sequence[Decimal], pct: Decimal) -> Decimal:
    """The `pct`-th percentile of `values` via `statistics.quantiles(..., n=100,
    method="inclusive")` -- matching `engine/compute/indicators.py::adtv20_idr`'s use of
    `statistics` for the same class of problem (a "typical value from a distribution"), rather
    than a hand-rolled sort-and-index. Postgres `percentile_cont()` was the alternative
    (05-RESEARCH Don't-Hand-Roll) and is deliberately NOT used here: it would have to run
    against the raw close column, and 05-PATTERNS.md corrects exactly that shortcut for the
    correlation query on the same grounds. Requires `len(values) >= 2`; callers gate on
    `MIN_FLOOR_SAMPLE_ROWS` before calling this."""
    ordered = sorted(values)
    cuts = statistics.quantiles(ordered, n=100, method="inclusive")
    index = int(pct * 100) - 1
    index = max(0, min(index, len(cuts) - 1))
    return cuts[index]


def floors_from_bars(
    bars: Sequence[AdjustedBar], *, ticker: str, as_of: dt.date
) -> Floors | None:
    """PURE. The FLOOR_PERCENTILE-th percentile of |close - prev_close| and of volume over the
    bars at or before `as_of`. `bars` must be ascending by ts; only bars with a preceding bar
    contribute a move sample (and its paired volume sample), so `sample_rows` equals the number
    of contributing move samples, not the number of bars. Returns None -- 'cannot determine',
    never a floor of zero -- when fewer than MIN_FLOOR_SAMPLE_ROWS usable samples exist.

    Samples come from the ticker's OWN rows, never a market-wide trading-day count -- a
    suspended ticker simply has no bar that day (05-RESEARCH Pitfall 6). A `ts` gap between
    consecutive bars (a suspension) still only counts the actual row-to-row move once trading
    resumes; it does not manufacture extra samples or skip the pair.
    """
    relevant = [bar for bar in bars if bar.ts <= as_of]

    moves: list[Decimal] = []
    volumes: list[Decimal] = []
    prev: AdjustedBar | None = None
    for bar in relevant:
        if prev is not None:
            moves.append(abs(bar.close - prev.close))
            volumes.append(Decimal(bar.volume))
        prev = bar

    if len(moves) < MIN_FLOOR_SAMPLE_ROWS:
        return None

    move_floor = _percentile(moves, FLOOR_PERCENTILE).quantize(
        PRICE_QUANT, rounding=ROUND_HALF_EVEN
    )
    volume_floor = int(
        _percentile(volumes, FLOOR_PERCENTILE).quantize(Decimal("1"), rounding=ROUND_HALF_EVEN)
    )
    return Floors(
        ticker=ticker,
        as_of=as_of,
        move_floor_idr=move_floor,
        volume_floor_shares=volume_floor,
        sample_rows=len(moves),
        percentile=FLOOR_PERCENTILE,
    )


def _earliest_ohlcv_date(conn: psycopg.Connection[Any], *, ticker: str) -> dt.date | None:
    row = conn.execute(
        "SELECT min(ts) FROM ohlcv WHERE ticker = %(ticker)s", {"ticker": ticker}
    ).fetchone()
    if row is None or row[0] is None:
        return None
    earliest: dt.date = row[0]
    return earliest


def compute_floors(
    conn: psycopg.Connection[Any], *, ticker: str, as_of: dt.date
) -> Floors | None:
    """Thin DB shell: adjusted_bars(conn, ticker=ticker, start=<first row>, end=as_of) ->
    floors_from_bars. Contains no arithmetic of its own."""
    earliest = _earliest_ohlcv_date(conn, ticker=ticker)
    if earliest is None:
        return None
    bars = adjusted_bars(conn, ticker=ticker, start=earliest, end=as_of)
    return floors_from_bars(bars, ticker=ticker, as_of=as_of)


def floors_series(
    conn: psycopg.Connection[Any], *, ticker: str, start: dt.date, end: dt.date
) -> dict[dt.date, Floors]:
    """One Floors per trading day in [start, end] that has enough history to be computable,
    each from an EXPANDING window of bars up to and including that day -- no lookahead, which
    the TRIG-06 replay's date-by-date evaluation requires. Loads the ticker's bars ONCE and
    walks forward, rather than issuing one query per date: the replay evaluates ~250 dates per
    ticker and a per-date reload would dominate its runtime. A date earlier than
    MIN_FLOOR_SAMPLE_ROWS usable samples simply has no entry in the returned dict, mirroring
    floors_from_bars's own None-for-insufficient-history behavior."""
    earliest = _earliest_ohlcv_date(conn, ticker=ticker)
    if earliest is None:
        return {}
    bars = adjusted_bars(conn, ticker=ticker, start=earliest, end=end)
    result: dict[dt.date, Floors] = {}
    for bar in bars:
        if start <= bar.ts <= end:
            floor = floors_from_bars(bars, ticker=ticker, as_of=bar.ts)
            if floor is not None:
                result[bar.ts] = floor
    return result
