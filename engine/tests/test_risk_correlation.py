"""engine/tests/test_risk_correlation.py -- RISK-05.

Offline section: `clusters_from_pairs` is pure -- no database, hand-built PairCorrelation
tuples, mirroring engine/tests/test_auto_rejection.py's offline unit-test shape.

Integration section: `@pytest.mark.integration` + `pg_conn`, seeding real BBCA/BBRI/CBDK
ohlcv rows (engine/tests/fixtures/risk_correlation/*.json, exported from this project's own
Postgres) through db.upsert_many only, then calling the REAL `pair_correlations`/
`correlated_clusters` -- mirroring engine/tests/test_ca_replay.py's seed-then-call-the-real-
pipeline discipline.
"""
from __future__ import annotations

import datetime as dt
import json
from decimal import Decimal
from pathlib import Path
from typing import Any

import psycopg
import pytest

from engine.compute.adjust import AdjustmentError
from engine.risk.correlation import (
    PairCorrelation,
    clusters_from_pairs,
    correlated_clusters,
    pair_correlations,
)
from engine.risk.limits import CORRELATION_MIN_CLUSTER, CORRELATION_THRESHOLD

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures" / "risk_correlation"

# The researched figures, 05-RESEARCH.md Pattern 5 / 05-08-PLAN.md <interfaces>, verified
# live against this repo's Postgres 2026-08-17 and re-verified against this fixture's own
# export date (2026-08-14, the last ingested trading day at export time): BBCA/BBRI 0.7233,
# BBRI/CBDK 0.4907, BBCA/CBDK 0.4867. This test tolerates a small delta because the fixture
# is a snapshot re-exported one trading day later than the original research figures -- the
# assertion proves the query computes the same quantity as research measured, not that the
# market stood still between the two exports.
RESEARCHED = {
    ("BBCA", "BBRI"): 0.7233,
    ("BBRI", "CBDK"): 0.4907,
    ("BBCA", "CBDK"): 0.4867,
}
CORRELATION_TOLERANCE = 0.02

# The fixture's export date -- the last ohlcv row ingested for these three tickers at
# export time. `pair_correlations`/`correlated_clusters` are asked for this date so every
# seeded row is eligible.
FIXTURE_DAY = dt.date(2026, 8, 14)


# --- offline: clusters_from_pairs, pure ------------------------------------------------


def _pair(t1: str, t2: str, correlation: float, observations: int = 120) -> PairCorrelation:
    return PairCorrelation(t1=t1, t2=t2, correlation=correlation, observations=observations)


def test_three_mutually_correlated_tickers_form_one_cluster() -> None:
    pairs = [
        _pair("AAAA", "BBBB", 0.80),
        _pair("AAAA", "CCCC", 0.80),
        _pair("BBBB", "CCCC", 0.80),
    ]
    clusters = clusters_from_pairs(pairs)
    assert clusters == (("AAAA", "BBBB", "CCCC"),)


def test_transitivity_trap_does_not_form_a_cluster() -> None:
    """A-B 0.80, B-C 0.80, A-C 0.60 -- transitively "linked" through B, but NOT mutually
    correlated (A-C is below threshold). blueprint 7.3's ">= 3 positions with 120d return
    corr > 0.75" is a statement about every pair in the group, not a chain."""
    pairs = [
        _pair("AAAA", "BBBB", 0.80),
        _pair("BBBB", "CCCC", 0.80),
        _pair("AAAA", "CCCC", 0.60),
    ]
    assert clusters_from_pairs(pairs) == ()


def test_four_mutually_correlated_tickers_yield_one_cluster_not_four_subsets() -> None:
    tickers = ["AAAA", "BBBB", "CCCC", "DDDD"]
    pairs = [
        _pair(a, b, 0.90) for i, a in enumerate(tickers) for b in tickers[i + 1 :]
    ]
    clusters = clusters_from_pairs(pairs)
    assert clusters == (("AAAA", "BBBB", "CCCC", "DDDD"),)


def test_short_window_pair_is_treated_as_unmeasured_not_uncorrelated() -> None:
    pairs = [
        _pair("AAAA", "BBBB", 0.90, observations=40),
        _pair("AAAA", "CCCC", 0.90, observations=120),
        _pair("BBBB", "CCCC", 0.90, observations=120),
    ]
    # AAAA-BBBB's edge is absent (short window), so no 3-cluster can form even though every
    # correlation value clears the threshold.
    assert clusters_from_pairs(pairs) == ()


def test_exactly_two_correlated_tickers_yields_no_cluster() -> None:
    pairs = [_pair("AAAA", "BBBB", 0.90)]
    assert clusters_from_pairs(pairs) == ()


def test_correlation_exactly_at_threshold_is_not_an_edge() -> None:
    """Spec says '> 0.75', strictly greater -- 0.75 exactly does not qualify."""
    pairs = [
        _pair("AAAA", "BBBB", float(CORRELATION_THRESHOLD)),
        _pair("AAAA", "CCCC", float(CORRELATION_THRESHOLD)),
        _pair("BBBB", "CCCC", float(CORRELATION_THRESHOLD)),
    ]
    assert clusters_from_pairs(pairs) == ()


def test_min_cluster_size_is_configurable() -> None:
    pairs = [_pair("AAAA", "BBBB", 0.90)]
    clusters = clusters_from_pairs(pairs, min_size=2)
    assert clusters == (("AAAA", "BBBB"),)


def test_empty_pairs_yields_no_clusters() -> None:
    assert clusters_from_pairs([]) == ()


# --- integration: pair_correlations / correlated_clusters against real seeded data -----


def _load_fixture(ticker: str) -> dict[str, Any]:
    path = FIXTURES_DIR / f"{ticker.lower()}.json"
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return data


def _seed(conn: psycopg.Connection[Any], ticker: str) -> None:
    """Insert one ticker's fixture ohlcv rows (including their already-computed
    adj_factor) through db.upsert_many only -- this fixture tests pair_correlations'
    reading of close * adj_factor directly, not adjust.py's computation of the factor, so
    the fixture carries adj_factor rather than recomputing it via write_adj_factors."""
    from engine.etl import db

    fixture = _load_fixture(ticker)
    rows = [
        {
            "ticker": ticker,
            "ts": dt.date.fromisoformat(row["ts"]),
            "open": Decimal(row["open"]),
            "high": Decimal(row["high"]),
            "low": Decimal(row["low"]),
            "close": Decimal(row["close"]),
            "volume": row["volume"],
            "value": row["value"],
            "adj_factor": Decimal(row["adj_factor"]) if row["adj_factor"] is not None else None,
            "source": row["source"],
            "as_of": dt.date.fromisoformat(row["as_of"]),
        }
        for row in fixture["ohlcv"]
    ]
    db.upsert_many(
        conn,
        table="ohlcv",
        columns=(
            "ticker",
            "ts",
            "open",
            "high",
            "low",
            "close",
            "volume",
            "value",
            "adj_factor",
            "source",
            "as_of",
        ),
        conflict_key=("ticker", "ts"),
        rows=rows,
    )


def _seed_all(conn: psycopg.Connection[Any]) -> None:
    for ticker in ("BBCA", "BBRI", "CBDK"):
        _seed(conn, ticker)


@pytest.mark.integration
def test_pair_correlations_matches_the_researched_values(
    pg_conn: psycopg.Connection[Any],
) -> None:
    _seed_all(pg_conn)
    pairs = pair_correlations(pg_conn, tickers=["BBCA", "BBRI", "CBDK"], day=FIXTURE_DAY)
    by_pair = {(p.t1, p.t2): p for p in pairs}

    assert set(by_pair) == set(RESEARCHED)
    for key, expected in RESEARCHED.items():
        observed = by_pair[key]
        assert observed.observations == 120
        assert abs(observed.correlation - expected) <= CORRELATION_TOLERANCE, (
            f"{key}: observed {observed.correlation}, expected ~{expected} "
            f"(tolerance {CORRELATION_TOLERANCE})"
        )


@pytest.mark.integration
def test_current_book_has_no_correlated_cluster(pg_conn: psycopg.Connection[Any]) -> None:
    """05-RESEARCH's stated expectation: with the current 3-position book, no pair exceeds
    0.75, so no >= 3-mutually-correlated cluster exists -- asserted here, not assumed."""
    _seed_all(pg_conn)
    clusters = correlated_clusters(pg_conn, tickers=["BBCA", "BBRI", "CBDK"], day=FIXTURE_DAY)
    assert clusters == ()


@pytest.mark.integration
def test_null_adj_factor_raises_rather_than_truncating(pg_conn: psycopg.Connection[Any]) -> None:
    from engine.etl import db

    _seed_all(pg_conn)
    # Corrupt one row's adj_factor to NULL -- the precondition query must catch this before
    # the correlation query ever runs.
    db.upsert_many(
        pg_conn,
        table="ohlcv",
        columns=(
            "ticker", "ts", "open", "high", "low", "close", "volume", "value",
            "adj_factor", "source", "as_of",
        ),
        conflict_key=("ticker", "ts"),
        update_columns=("adj_factor",),
        rows=[
            {
                "ticker": "BBCA",
                "ts": FIXTURE_DAY,
                "open": Decimal("1"),
                "high": Decimal("1"),
                "low": Decimal("1"),
                "close": Decimal("1"),
                "volume": 1,
                "value": 1,
                "adj_factor": None,
                "source": "TEST",
                "as_of": FIXTURE_DAY,
            }
        ],
    )
    with pytest.raises(AdjustmentError, match="BBCA"):
        pair_correlations(pg_conn, tickers=["BBCA", "BBRI", "CBDK"], day=FIXTURE_DAY)


@pytest.mark.integration
def test_min_cluster_constant_matches_spec(pg_conn: psycopg.Connection[Any]) -> None:
    assert CORRELATION_MIN_CLUSTER == 3
