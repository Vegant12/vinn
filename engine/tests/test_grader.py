"""Tests for engine/compute/grader.py -- LEDGER-03.

All offline: no database, no monkeypatching, no I/O. Every test builds a PredictionRow
in-memory (mirroring engine/tests/test_prediction_schema.py's BASE_ROW/_row convention) and
passes plain floats to grade(). A source-inspection guard proves the module never touches a
database, satisfying LEDGER-03's "a test can call it with no database" requirement.
"""
from __future__ import annotations

import datetime as dt
import inspect

import pytest

from engine.compute import grader
from engine.compute.grader import GradedResult, grade
from engine.schema.prediction import PredictionRow, Rating


def _prediction(rating: Rating, ref_price: float = 1000.0) -> PredictionRow:
    made_at = dt.date(2025, 12, 19)
    horizon_days = 365
    matures_at = made_at + dt.timedelta(days=horizon_days)
    recorded_at = dt.date(2026, 8, 7)
    return PredictionRow(
        schema_version=1,
        id="00000000-0000-0000-0000-000000000001",  # type: ignore[arg-type]
        ticker="BBCA",
        security_id="00000000-0000-0000-0000-0000000000a1",  # type: ignore[arg-type]
        made_at=made_at,
        rating=rating,
        conviction=4,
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
        ref_price_source="yfinance==1.5.2 raw Close, .JK, unadjusted",
        note=None,
        graded_at=None,
        outcome_px=None,
        raw_return=None,
        bench_return=None,
        alpha=None,
        hit=None,
    )


# ---------------------------------------------------------------------------
# hit rule, parameterized over all 10 rating x alpha-sign combinations (D-04/D-05)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "rating,alpha_sign,expected_hit",
    [
        ("BUY", 1, True),
        ("BUY", -1, False),
        ("STRONG_BUY", 1, True),
        ("STRONG_BUY", -1, False),
        ("SELL", -1, True),
        ("SELL", 1, False),
        ("STRONG_SELL", -1, True),
        ("STRONG_SELL", 1, False),
        ("HOLD", 1, None),
        ("HOLD", -1, None),
    ],
)
def test_grade_hit_rule(rating: Rating, alpha_sign: int, expected_hit: bool | None) -> None:
    prediction = _prediction(rating)
    # ref_price=1000; a positive alpha_sign means outcome above ref and flat benchmark.
    outcome_px = 1000.0 + (100.0 * alpha_sign)
    result = grade(prediction, outcome_px=outcome_px, bench_start=100.0, bench_end=100.0)
    assert result.hit is expected_hit


def test_hold_still_populates_the_other_three_fields() -> None:
    prediction = _prediction("HOLD")
    result = grade(prediction, outcome_px=1100.0, bench_start=100.0, bench_end=105.0)
    assert result.hit is None
    assert isinstance(result.raw_return, float)
    assert isinstance(result.bench_return, float)
    assert isinstance(result.alpha, float)


def test_zero_alpha_is_not_a_hit_for_buy() -> None:
    prediction = _prediction("BUY")
    # raw_return == bench_return == 0.10 -> alpha == 0.0 exactly.
    result = grade(prediction, outcome_px=1100.0, bench_start=100.0, bench_end=110.0)
    assert result.alpha == 0.0
    assert result.hit is False


def test_zero_alpha_is_not_a_hit_for_sell() -> None:
    prediction = _prediction("SELL")
    result = grade(prediction, outcome_px=1100.0, bench_start=100.0, bench_end=110.0)
    assert result.alpha == 0.0
    assert result.hit is False


def test_arithmetic_matches_definition() -> None:
    prediction = _prediction("BUY", ref_price=8050.0)
    result = grade(prediction, outcome_px=8500.0, bench_start=7000.0, bench_end=7200.0)
    expected_raw = 8500.0 / 8050.0 - 1.0
    expected_bench = 7200.0 / 7000.0 - 1.0
    expected_alpha = expected_raw - expected_bench
    assert result.raw_return == pytest.approx(expected_raw, abs=1e-12)
    assert result.bench_return == pytest.approx(expected_bench, abs=1e-12)
    assert result.alpha == pytest.approx(expected_alpha, abs=1e-12)


def test_rejects_non_positive_outcome_px() -> None:
    prediction = _prediction("BUY")
    with pytest.raises(ValueError):
        grade(prediction, outcome_px=0.0, bench_start=100.0, bench_end=110.0)


def test_rejects_non_positive_bench_start() -> None:
    prediction = _prediction("BUY")
    with pytest.raises(ValueError):
        grade(prediction, outcome_px=1100.0, bench_start=0.0, bench_end=110.0)


def test_rejects_non_positive_bench_end() -> None:
    prediction = _prediction("BUY")
    with pytest.raises(ValueError):
        grade(prediction, outcome_px=1100.0, bench_start=100.0, bench_end=-5.0)


def test_grader_result_is_frozen_dataclass() -> None:
    result = GradedResult(raw_return=0.1, bench_return=0.05, alpha=0.05, hit=True)
    with pytest.raises(Exception):  # noqa: B017 -- FrozenInstanceError, dataclasses-internal
        result.hit = False  # type: ignore[misc]


def test_grader_is_pure() -> None:
    """Source-inspection guard: no database handle, no I/O, no import from engine.etl."""
    source = inspect.getsource(grader)
    assert "psycopg" not in source
    assert "engine.etl" not in source
    assert "connect(" not in source
