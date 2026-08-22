"""Tests for engine/brief/scorecard.py -- LEDGER-05/06.

Fixtures build PredictionRow objects in-code, respecting `_coherent`
(matures_at == made_at + horizon_days, backdated == (made_at < recorded_at), targets ascending).
"""
from __future__ import annotations

import datetime as dt
from pathlib import Path
from uuid import uuid4

import pytest

from engine.brief.scorecard import (
    UNCALIBRATED_BANNER,
    Bucket,
    ScorecardStats,
    compute_scorecard,
    render_scorecard,
)
from engine.ledger.store import ConvictionScale, load_conviction_scale, read_predictions
from engine.schema.prediction import PredictionRow

REAL_LEDGER = Path("ledger/predictions.jsonl")
REAL_SCORECARD = Path("reports/scorecard.md")

REAL_SCALE = load_conviction_scale()


def _row(
    *,
    rating: str,
    conviction: int,
    graded_at: dt.date | None = None,
    hit: bool | None = None,
    made_at: dt.date = dt.date(2026, 1, 1),
    horizon_days: int = 30,
) -> PredictionRow:
    matures_at = made_at + dt.timedelta(days=horizon_days)
    recorded_at = made_at
    return PredictionRow(
        schema_version=1,
        id=uuid4(),
        ticker="TEST",
        security_id=uuid4(),
        made_at=made_at,
        rating=rating,  # type: ignore[arg-type]
        conviction=conviction,
        horizon_days=horizon_days,
        ref_price=1000.0,
        fair_value=None,
        stop=None,
        targets=[],
        thesis_hash="a" * 40,
        matures_at=matures_at,
        recorded_at=recorded_at,
        backdated=False,
        thesis_hash_commit="b" * 40,
        ref_price_source="test",
        note=None,
        graded_at=graded_at,
        outcome_px=1100.0 if graded_at else None,
        raw_return=0.1 if graded_at else None,
        bench_return=0.0 if graded_at else None,
        alpha=0.1 if graded_at else None,
        hit=hit,
    )


FOUR_GRADED_ROWS = (
    _row(rating="BUY", conviction=3, graded_at=dt.date(2026, 2, 1), hit=True),
    _row(rating="BUY", conviction=4, graded_at=dt.date(2026, 2, 1), hit=False),
    _row(rating="STRONG_SELL", conviction=5, graded_at=dt.date(2026, 2, 1), hit=True),
    _row(rating="HOLD", conviction=3, graded_at=dt.date(2026, 2, 1), hit=None),
)


# ---------------------------------------------------------------------------
# compute_scorecard
# ---------------------------------------------------------------------------


def test_empty_rows() -> None:
    stats = compute_scorecard(rows=(), scale=REAL_SCALE)
    assert stats.total == 0
    assert stats.graded == 0
    assert stats.scored == 0
    assert stats.hit_rate is None
    assert stats.uncalibrated is True


def test_real_ledger_three_ungraded() -> None:
    rows = read_predictions(REAL_LEDGER)
    stats = compute_scorecard(rows=rows, scale=REAL_SCALE)
    assert stats.total == 3
    assert stats.graded == 0
    assert stats.scored == 0
    assert stats.hit_rate is None
    assert stats.uncalibrated is True
    assert stats.remaining_to_calibration == 20


def test_four_graded_rows_scored_excludes_hold() -> None:
    stats = compute_scorecard(rows=FOUR_GRADED_ROWS, scale=REAL_SCALE)
    assert stats.graded == 4
    assert stats.scored == 3
    assert stats.hits == 2
    assert stats.hit_rate == pytest.approx(2 / 3)


def test_by_rating_side_buy_and_sell() -> None:
    stats = compute_scorecard(rows=FOUR_GRADED_ROWS, scale=REAL_SCALE)
    by_side = {b.label: b for b in stats.by_rating_side}
    assert len(stats.by_rating_side) == 2
    buy = by_side["BUY / STRONG_BUY"]
    sell = by_side["SELL / STRONG_SELL"]
    assert buy.scored == 2
    assert buy.hits == 1
    assert sell.scored == 1
    assert sell.hits == 1


def test_by_rating_side_always_two_buckets_even_at_zero() -> None:
    stats = compute_scorecard(rows=(), scale=REAL_SCALE)
    assert len(stats.by_rating_side) == 2
    for bucket in stats.by_rating_side:
        assert bucket.scored == 0
        assert bucket.hits == 0
        assert bucket.hit_rate is None


def test_by_conviction_only_present_levels() -> None:
    stats = compute_scorecard(rows=FOUR_GRADED_ROWS, scale=REAL_SCALE)
    levels = [b.label for b in stats.by_conviction]
    # conviction 3 (BUY hit), 4 (BUY miss), 5 (STRONG_SELL hit) are present; HOLD's
    # conviction (3) is excluded from scored, but level 3 is still present via the BUY row.
    assert len(stats.by_conviction) == 3
    assert sorted(int(l) for l in levels) == [3, 4, 5]


def test_by_conviction_declared_probability_from_scale() -> None:
    stats = compute_scorecard(rows=FOUR_GRADED_ROWS, scale=REAL_SCALE)
    by_level = {int(b.label): b for b in stats.by_conviction}
    assert by_level[3].declared_probability == REAL_SCALE.conviction_probability[3]
    assert by_level[4].declared_probability == REAL_SCALE.conviction_probability[4]
    assert by_level[5].declared_probability == REAL_SCALE.conviction_probability[5]


def test_by_conviction_absent_level_not_rendered_as_zero() -> None:
    stats = compute_scorecard(rows=FOUR_GRADED_ROWS, scale=REAL_SCALE)
    levels_present = {int(b.label) for b in stats.by_conviction}
    assert 1 not in levels_present
    assert 2 not in levels_present


def test_uncalibrated_true_below_threshold() -> None:
    scale = ConvictionScale(
        schema_version=1,
        conviction_probability={1: 0.55},
        uncalibrated_until_graded=20,
        first_calibration_review_at=50,
    )
    rows = tuple(
        _row(rating="BUY", conviction=1, graded_at=dt.date(2026, 2, 1), hit=True)
        for _ in range(19)
    )
    stats = compute_scorecard(rows=rows, scale=scale)
    assert stats.graded == 19
    assert stats.uncalibrated is True


def test_uncalibrated_false_at_exact_threshold() -> None:
    scale = ConvictionScale(
        schema_version=1,
        conviction_probability={1: 0.55},
        uncalibrated_until_graded=20,
        first_calibration_review_at=50,
    )
    rows = tuple(
        _row(rating="BUY", conviction=1, graded_at=dt.date(2026, 2, 1), hit=True)
        for _ in range(20)
    )
    stats = compute_scorecard(rows=rows, scale=scale)
    assert stats.graded == 20
    assert stats.uncalibrated is False


def test_bucket_hit_rate_none_never_zero_when_scored_zero() -> None:
    bucket = Bucket(label="x", scored=0, hits=0)
    assert bucket.hit_rate is None


def test_no_io_no_forbidden_imports() -> None:
    source = Path("engine/brief/scorecard.py").read_text(encoding="utf-8")
    for line in source.splitlines():
        stripped = line.strip()
        assert not stripped.startswith("import psycopg")
        assert not stripped.startswith("from psycopg")
        assert not stripped.startswith("import subprocess")
        assert not stripped.startswith("from subprocess")


# ---------------------------------------------------------------------------
# render_scorecard
# ---------------------------------------------------------------------------

FIXED_GENERATED_AT = dt.datetime(
    2026, 8, 22, 17, 15, 0, tzinfo=dt.timezone(dt.timedelta(hours=7))
)


def test_render_header_exact_five_lines() -> None:
    stats = compute_scorecard(rows=(), scale=REAL_SCALE)
    out = render_scorecard(stats, generated_at=FIXED_GENERATED_AT)
    lines = out.splitlines()
    assert lines[0] == "---"
    assert lines[1] == "model_version: deterministic"
    assert lines[2] == "generated_at: 2026-08-22T17:15:00+07:00"
    assert lines[3] == "pipeline: scorecard"
    assert lines[4] == "---"


def test_render_uncalibrated_banner_present_when_true() -> None:
    stats = compute_scorecard(rows=(), scale=REAL_SCALE)
    out = render_scorecard(stats, generated_at=FIXED_GENERATED_AT)
    assert "> **UNCALIBRATED**" in out
    assert str(stats.graded) in out
    assert str(stats.threshold) in out


def test_render_uncalibrated_absent_when_false() -> None:
    scale = ConvictionScale(
        schema_version=1,
        conviction_probability={1: 0.55},
        uncalibrated_until_graded=1,
        first_calibration_review_at=50,
    )
    rows = (_row(rating="BUY", conviction=1, graded_at=dt.date(2026, 2, 1), hit=True),)
    stats = compute_scorecard(rows=rows, scale=scale)
    assert stats.uncalibrated is False
    out = render_scorecard(stats, generated_at=FIXED_GENERATED_AT)
    assert "UNCALIBRATED" not in out.upper() or "UNCALIBRATED" not in out


def test_render_overall_table_present() -> None:
    stats = compute_scorecard(rows=(), scale=REAL_SCALE)
    out = render_scorecard(stats, generated_at=FIXED_GENERATED_AT)
    assert "## Overall" in out
    assert "| Metric | Value |" in out


def test_render_none_hit_rate_is_na() -> None:
    stats = compute_scorecard(rows=(), scale=REAL_SCALE)
    out = render_scorecard(stats, generated_at=FIXED_GENERATED_AT)
    assert "n/a" in out
    assert "0%" not in out


def test_render_by_rating_side_two_rows() -> None:
    stats = compute_scorecard(rows=(), scale=REAL_SCALE)
    out = render_scorecard(stats, generated_at=FIXED_GENERATED_AT)
    assert "## By rating side" in out
    assert "BUY / STRONG_BUY" in out
    assert "SELL / STRONG_SELL" in out


def test_render_by_conviction_empty_state() -> None:
    stats = compute_scorecard(rows=(), scale=REAL_SCALE)
    out = render_scorecard(stats, generated_at=FIXED_GENERATED_AT)
    assert "## By conviction" in out
    assert "_no scored predictions yet_" in out


def test_render_by_conviction_present_rows() -> None:
    stats = compute_scorecard(rows=FOUR_GRADED_ROWS, scale=REAL_SCALE)
    out = render_scorecard(stats, generated_at=FIXED_GENERATED_AT)
    assert "Declared probability" in out
    for level in (3, 4, 5):
        assert f"| {level} |" in out


FORBIDDEN_WORDS = (
    "good", "poor", "strong performance", "improving", "deteriorating",
    "outperform", "underperform", "should", "recommend", "suggests",
    "encouraging", "worrying",
)


@pytest.mark.parametrize("word", FORBIDDEN_WORDS)
def test_forbidden_words_absent(word: str) -> None:
    stats = compute_scorecard(rows=FOUR_GRADED_ROWS, scale=REAL_SCALE)
    out = render_scorecard(stats, generated_at=FIXED_GENERATED_AT)
    assert word not in out.lower(), f"forbidden interpretive word found: {word!r}"


def test_render_deterministic_repeat() -> None:
    stats = compute_scorecard(rows=FOUR_GRADED_ROWS, scale=REAL_SCALE)
    out1 = render_scorecard(stats, generated_at=FIXED_GENERATED_AT)
    out2 = render_scorecard(stats, generated_at=FIXED_GENERATED_AT)
    assert out1 == out2


def test_render_trailing_newline_and_no_cr() -> None:
    stats = compute_scorecard(rows=(), scale=REAL_SCALE)
    out = render_scorecard(stats, generated_at=FIXED_GENERATED_AT)
    assert out.endswith("\n")
    assert not out.endswith("\n\n")
    assert "\r" not in out


def test_committed_scorecard_starts_with_gov05_header() -> None:
    text = REAL_SCORECARD.read_text(encoding="utf-8")
    lines = text.splitlines()
    assert lines[0] == "---"
    assert lines[1] == "model_version: deterministic"
    assert lines[3] == "pipeline: scorecard"
    assert "UNCALIBRATED" in text
