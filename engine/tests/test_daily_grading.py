"""Tests for engine/ledger/grading.py -- LEDGER-04 Task 2.

Unit tests use a small stub connection object exposing .execute(query, params).fetchone(),
driven by canned dicts of ohlcv/index_daily rows -- no live Postgres needed, mirroring how
engine/tests/test_grader.py avoids I/O for the pure grade() function. One integration test uses
the pg_conn fixture and seeds real rows.
"""
from __future__ import annotations

import datetime as dt
from typing import Any
from uuid import UUID

import pytest

from engine.ledger.grading import (
    MAX_PRICE_LOOKBACK_DAYS,
    GradingOutcome,
    find_matured,
    grade_matured,
)
from engine.ledger.store import read_predictions
from engine.schema.prediction import PredictionRow, Rating

REAL_LEDGER_PATH = __import__("pathlib").Path("ledger/predictions.jsonl")

BBCA_ID = UUID("89b1262c-b606-4aa4-8776-fd4e053447b7")


def _prediction(
    rating: Rating,
    *,
    ticker: str = "BBCA",
    ref_price: float = 8050.0,
    made_at: dt.date = dt.date(2025, 12, 19),
    horizon_days: int = 365,
) -> PredictionRow:
    matures_at = made_at + dt.timedelta(days=horizon_days)
    recorded_at = dt.date(2026, 8, 10)
    return PredictionRow(
        schema_version=1,
        id="00000000-0000-0000-0000-000000000001",  # type: ignore[arg-type]
        ticker=ticker,
        security_id="00000000-0000-0000-0000-0000000000a1",  # type: ignore[arg-type]
        made_at=made_at,
        rating=rating,
        conviction=3,
        horizon_days=horizon_days,
        ref_price=ref_price,
        fair_value=None,
        stop=None,
        targets=[],
        thesis_hash="a" * 40,
        matures_at=matures_at,
        recorded_at=recorded_at,
        backdated=made_at < recorded_at,
        thesis_hash_commit="b" * 40,
        ref_price_source="test",
        note=None,
        graded_at=None,
        outcome_px=None,
        raw_return=None,
        bench_return=None,
        alpha=None,
        hit=None,
    )


class _FakeCursor:
    def __init__(self, row: tuple[Any, ...] | None) -> None:
        self._row = row

    def fetchone(self) -> tuple[Any, ...] | None:
        return self._row


class StubConn:
    """Canned (ticker -> [(ts, close)]) and (index_code -> [(ts, close)]) lookup, mimicking
    the "greatest ts <= day within lookback" query shape grading.py issues."""

    def __init__(
        self,
        ohlcv: dict[str, list[tuple[dt.date, float]]] | None = None,
        index_daily: dict[str, list[tuple[dt.date, float]]] | None = None,
    ) -> None:
        self.ohlcv = ohlcv or {}
        self.index_daily = index_daily or {}
        self.queries: list[str] = []

    def execute(self, query: str, params: dict[str, Any]) -> _FakeCursor:
        self.queries.append(query)
        floor = params["floor"]
        day = params["day"]
        if "FROM ohlcv" in query:
            candidates = self.ohlcv.get(params["ticker"], [])
        else:
            candidates = self.index_daily.get(params["code"], [])
        eligible = [(ts, close) for ts, close in candidates if floor <= ts <= day]
        if not eligible:
            return _FakeCursor(None)
        ts, close = max(eligible, key=lambda pair: pair[0])
        return _FakeCursor((close, ts))


# ---------------------------------------------------------------------------
# find_matured
# ---------------------------------------------------------------------------


def test_find_matured_real_ledger_today_after_bbca_maturity_returns_only_bbca() -> None:
    rows = read_predictions(REAL_LEDGER_PATH)
    matured = find_matured(rows, today=dt.date(2026, 12, 20))
    assert len(matured) == 1
    assert matured[0].ticker == "BBCA"


def test_find_matured_real_ledger_today_before_any_maturity_returns_empty() -> None:
    rows = read_predictions(REAL_LEDGER_PATH)
    matured = find_matured(rows, today=dt.date(2026, 8, 22))
    assert matured == ()


def test_find_matured_never_returns_already_graded_row() -> None:
    p = _prediction("HOLD")
    graded = p.model_copy(
        update={
            "graded_at": dt.date(2026, 1, 1),
            "outcome_px": 100.0,
            "raw_return": 0.0,
            "bench_return": 0.0,
            "alpha": 0.0,
            "hit": None,
        }
    )
    matured = find_matured([graded], today=dt.date(2099, 1, 1))
    assert matured == ()


def test_find_matured_sorted_by_matures_at_then_ticker() -> None:
    p1 = _prediction("HOLD", ticker="BBRI", made_at=dt.date(2025, 1, 1), horizon_days=10)
    p2 = _prediction("HOLD", ticker="BBCA", made_at=dt.date(2025, 1, 1), horizon_days=10)
    matured = find_matured([p1, p2], today=dt.date(2099, 1, 1))
    assert [r.ticker for r in matured] == ["BBCA", "BBRI"]


# ---------------------------------------------------------------------------
# grade_matured -- HOLD (hit is None), delegation to grade()
# ---------------------------------------------------------------------------


def test_grade_matured_hold_produces_expected_arithmetic() -> None:
    p = _prediction("HOLD", ref_price=8050.0)
    conn = StubConn(
        ohlcv={"BBCA": [(dt.date(2026, 12, 19), 9000.0)]},
        index_daily={
            "COMPOSITE": [
                (dt.date(2025, 12, 19), 7000.0),
                (dt.date(2026, 12, 19), 7350.0),
            ]
        },
    )
    outcome = grade_matured(conn, [p], today=dt.date(2026, 12, 20))
    assert len(outcome.graded) == 1
    assert outcome.skipped == ()
    g = outcome.graded[0]
    assert g.result.raw_return == pytest.approx(9000.0 / 8050.0 - 1.0)
    assert g.result.bench_return == pytest.approx(0.05)
    assert g.result.alpha == pytest.approx(g.result.raw_return - g.result.bench_return)
    assert g.result.hit is None


@pytest.mark.parametrize(
    "outcome_px,bench_end,expected_hit",
    [
        (9000.0, 7350.0, True),   # alpha > 0
        (8100.0, 7700.0, False),  # alpha < 0
    ],
)
def test_grade_matured_buy_hit_delegates_to_grade(
    outcome_px: float, bench_end: float, expected_hit: bool
) -> None:
    p = _prediction("BUY", ref_price=8050.0)
    conn = StubConn(
        ohlcv={"BBCA": [(dt.date(2026, 12, 19), outcome_px)]},
        index_daily={
            "COMPOSITE": [
                (dt.date(2025, 12, 19), 7000.0),
                (dt.date(2026, 12, 19), bench_end),
            ]
        },
    )
    outcome = grade_matured(conn, [p], today=dt.date(2026, 12, 20))
    assert len(outcome.graded) == 1
    assert outcome.graded[0].result.hit is expected_hit


def test_grade_matured_uses_greatest_ts_on_or_before_matures_at_when_not_a_trading_day() -> None:
    p = _prediction("HOLD", ref_price=8050.0)
    # matures_at is 2026-12-19; nearest actual trading day is 2026-12-18.
    conn = StubConn(
        ohlcv={"BBCA": [(dt.date(2026, 12, 18), 8900.0)]},
        index_daily={
            "COMPOSITE": [
                (dt.date(2025, 12, 19), 7000.0),
                (dt.date(2026, 12, 18), 7300.0),
            ]
        },
    )
    outcome = grade_matured(conn, [p], today=dt.date(2026, 12, 20))
    assert len(outcome.graded) == 1
    g = outcome.graded[0]
    assert g.outcome_px_ts == dt.date(2026, 12, 18)
    assert g.outcome_px_ts != p.matures_at


# ---------------------------------------------------------------------------
# grade_matured -- skip paths
# ---------------------------------------------------------------------------


def test_grade_matured_skips_when_no_ohlcv_close_within_lookback() -> None:
    p = _prediction("HOLD")
    conn = StubConn(ohlcv={}, index_daily={"COMPOSITE": []})
    outcome = grade_matured(conn, [p], today=dt.date(2026, 12, 20))
    assert outcome.graded == ()
    assert len(outcome.skipped) == 1
    assert "ohlcv.close" in outcome.skipped[0].reason
    assert "BBCA" in outcome.skipped[0].reason
    assert str(MAX_PRICE_LOOKBACK_DAYS) in outcome.skipped[0].reason


def test_grade_matured_skips_when_no_index_daily_close_within_lookback() -> None:
    p = _prediction("HOLD")
    conn = StubConn(
        ohlcv={"BBCA": [(dt.date(2026, 12, 19), 9000.0)]},
        index_daily={},
    )
    outcome = grade_matured(conn, [p], today=dt.date(2026, 12, 20))
    assert outcome.graded == ()
    assert len(outcome.skipped) == 1
    assert "index_daily.close" in outcome.skipped[0].reason


def test_grade_matured_one_bad_row_does_not_abort_others() -> None:
    good = _prediction("HOLD", ticker="BBCA", ref_price=8050.0)
    bad = _prediction("HOLD", ticker="BBRI", ref_price=2880.0, made_at=dt.date(2026, 6, 10))
    conn = StubConn(
        ohlcv={"BBCA": [(dt.date(2026, 12, 19), 9000.0)]},  # no BBRI rows -> skip
        index_daily={
            "COMPOSITE": [
                (dt.date(2025, 12, 19), 7000.0),
                (dt.date(2026, 12, 19), 7350.0),
                (dt.date(2026, 6, 10), 7100.0),
                (dt.date(2027, 6, 10), 7500.0),
            ]
        },
    )
    outcome = grade_matured(conn, [good, bad], today=dt.date(2027, 6, 11))
    assert len(outcome.graded) == 1
    assert outcome.graded[0].prediction.ticker == "BBCA"
    assert len(outcome.skipped) == 1
    assert outcome.skipped[0].prediction.ticker == "BBRI"


# ---------------------------------------------------------------------------
# dry_run and zero-work path
# ---------------------------------------------------------------------------


def test_grade_matured_dry_run_returns_same_outcome_and_writes_nothing() -> None:
    p = _prediction("HOLD", ref_price=8050.0)
    conn = StubConn(
        ohlcv={"BBCA": [(dt.date(2026, 12, 19), 9000.0)]},
        index_daily={
            "COMPOSITE": [
                (dt.date(2025, 12, 19), 7000.0),
                (dt.date(2026, 12, 19), 7350.0),
            ]
        },
    )
    outcome = grade_matured(conn, [p], today=dt.date(2026, 12, 20), dry_run=True)
    assert len(outcome.graded) == 1


def test_grade_matured_no_matured_rows_is_zero_work_and_issues_no_query() -> None:
    p = _prediction("HOLD", made_at=dt.date(2026, 8, 1), horizon_days=365)
    conn = StubConn()
    outcome = grade_matured(conn, [p], today=dt.date(2026, 8, 22))
    assert outcome == GradingOutcome((), ())
    assert conn.queries == []


# ---------------------------------------------------------------------------
# integration -- real Postgres
# ---------------------------------------------------------------------------


@pytest.mark.integration
def test_grade_matured_end_to_end_against_real_postgres(pg_conn: Any) -> None:
    pg_conn.execute(
        "INSERT INTO ohlcv (ticker, ts, open, high, low, close, volume, value, source, as_of) "
        "VALUES (%(t)s, %(ts)s, 1, 1, 1, %(close)s, 1, 1, 'test', %(ts)s)",
        {"t": "BBCA", "ts": dt.date(2026, 12, 19), "close": 9000.0},
    )
    pg_conn.execute(
        "INSERT INTO index_daily (index_code, ts, close, source, as_of) "
        "VALUES ('COMPOSITE', %(ts)s, %(close)s, 'test', %(ts)s)",
        {"ts": dt.date(2025, 12, 19), "close": 7000.0},
    )
    pg_conn.execute(
        "INSERT INTO index_daily (index_code, ts, close, source, as_of) "
        "VALUES ('COMPOSITE', %(ts)s, %(close)s, 'test', %(ts)s)",
        {"ts": dt.date(2026, 12, 19), "close": 7350.0},
    )

    p = _prediction("HOLD", ref_price=8050.0)
    outcome = grade_matured(pg_conn, [p], today=dt.date(2026, 12, 20))

    assert len(outcome.graded) == 1
    g = outcome.graded[0]
    assert g.outcome_px == 9000.0
    assert g.result.bench_return == pytest.approx(0.05)
