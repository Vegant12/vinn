"""engine/tests/test_position_schema.py -- STATE-03/04/06/08/11, GOV-05.

Every negative test here was observed failing against its corresponding bad fixture (or
mutated metadata dict) before being counted green -- see 01-06-SUMMARY.md "TDD observation"
section for the full transcript, including the deliberate _coherent_sold -> _coherent_base
rename that proves test_base_validator_runs_on_both_variants actually guards the L.1.2
footgun.

Deliberately does NOT test STATE-03's refutability requirement -- min_length=1 on invalidators
proves the list is non-empty, never that an invalidator can actually be shown wrong. That is a
human review gate in plan 01-10 (RESEARCH Common Pitfalls, Pitfall 5).
"""
from __future__ import annotations

from pathlib import Path
from uuid import UUID

import pytest
from pydantic import ValidationError

from engine.checks import validate_positions
from engine.journal.frontmatter_io import read_thesis_file
from engine.schema.position import (
    PositionAdapter,
    PositionHolding,
    PositionListAdapter,
    PositionSold,
)

FIXTURES_DIR = Path(__file__).parent / "fixtures"


def _metadata(name: str) -> dict[str, object]:
    return dict(read_thesis_file(FIXTURES_DIR / name).metadata)


VALID_HOLDING = "position_valid.md"
VALID_SOLD = "position_valid_sold.md"


# --- positive ---


def test_valid_fixture_validates() -> None:
    position = PositionAdapter.validate_python(_metadata(VALID_HOLDING))
    assert isinstance(position, PositionHolding)


def test_accepts_valid_sold() -> None:
    position = PositionAdapter.validate_python(_metadata(VALID_SOLD))
    assert isinstance(position, PositionSold)
    assert position.exit_date is not None
    assert position.exit_reason
    assert position.final_return_pct is not None
    assert position.thesis_outcome is not None
    assert position.lessons_learned


# --- STATE-04 / STATE-06 / GOV-05 negatives, fixture-backed ---


def test_rejects_conviction_out_of_range() -> None:
    with pytest.raises(ValidationError) as exc_info:
        PositionAdapter.validate_python(_metadata("position_invalid_bad_conviction.md"))
    assert "conviction" in str(exc_info.value)


def test_rejects_bad_rating() -> None:
    with pytest.raises(ValidationError) as exc_info:
        PositionAdapter.validate_python(_metadata("position_invalid_bad_rating.md"))
    assert "rating" in str(exc_info.value)


def test_rejects_unknown_key() -> None:
    with pytest.raises(ValidationError) as exc_info:
        PositionAdapter.validate_python(_metadata("position_invalid_unknown_key.md"))
    msg = str(exc_info.value)
    assert "momentum_score" in msg or "extra" in msg


def test_rejects_empty_invalidators() -> None:
    with pytest.raises(ValidationError) as exc_info:
        PositionAdapter.validate_python(_metadata("position_invalid_empty_invalidators.md"))
    assert "invalidators" in str(exc_info.value)


def test_rejects_bad_coverage() -> None:
    with pytest.raises(ValidationError) as exc_info:
        PositionAdapter.validate_python(_metadata("position_invalid_bad_coverage.md"))
    assert "analyst_coverage" in str(exc_info.value)


def test_requires_model_version() -> None:
    with pytest.raises(ValidationError) as exc_info:
        PositionAdapter.validate_python(_metadata("position_invalid_missing_model_version.md"))
    assert "model_version" in str(exc_info.value)


def test_rejects_incoherent_levels() -> None:
    with pytest.raises(ValidationError) as exc_info:
        PositionAdapter.validate_python(_metadata("position_invalid_incoherent_levels.md"))
    assert "stop" in str(exc_info.value)


@pytest.mark.parametrize("bad_status", ["WATCHING", "HELD", "EXITED"])
def test_rejects_legacy_status(bad_status: str) -> None:
    """The §E.3 three-value enum is dead in positions/ (RESEARCH L.1.4)."""
    metadata = _metadata(VALID_HOLDING)
    metadata["status"] = bad_status
    with pytest.raises(ValidationError) as exc_info:
        PositionAdapter.validate_python(metadata)
    msg = str(exc_info.value)
    assert "union_tag_invalid" in msg or ("HOLDING" in msg and "SOLD" in msg)


@pytest.mark.parametrize(
    ("ticker", "should_pass"),
    [
        ("BBC", False),
        ("BBCAX", False),
        ("bbca", False),
        ("BB1A", False),
        ("BBCA", True),
    ],
)
def test_ticker_pattern(ticker: str, should_pass: bool) -> None:
    metadata = _metadata(VALID_HOLDING)
    metadata["ticker"] = ticker
    if should_pass:
        position = PositionAdapter.validate_python(metadata)
        assert position.ticker == ticker
    else:
        with pytest.raises(ValidationError) as exc_info:
            PositionAdapter.validate_python(metadata)
        assert "ticker" in str(exc_info.value)


def test_rejects_frontmatter_comment(tmp_path: Path) -> None:
    raw = (FIXTURES_DIR / VALID_HOLDING).read_text(encoding="utf-8")
    commented = raw.replace(
        "invalidators:\n", "invalidators:\n  # a human note that must not silently vanish\n", 1
    )
    bad_file = tmp_path / "position_with_comment.md"
    bad_file.write_text(commented, encoding="utf-8")
    assert validate_positions.main(["validate_positions", str(bad_file)]) == 1


# --- STATE-08 ---


def test_security_id_is_uuid() -> None:
    position = PositionAdapter.validate_python(_metadata(VALID_HOLDING))
    assert isinstance(position.security_id, UUID)
    assert position.security_id.version == 4


def test_security_id_unique(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    positions_dir = tmp_path / "positions"
    positions_dir.mkdir()

    holding_raw = (FIXTURES_DIR / VALID_HOLDING).read_text(encoding="utf-8")
    (positions_dir / "BBCA.md").write_text(holding_raw, encoding="utf-8")

    sold_metadata = _metadata(VALID_SOLD)
    shared_id = str(sold_metadata["security_id"])
    sold_raw = (FIXTURES_DIR / VALID_SOLD).read_text(encoding="utf-8")
    holding_id = str(_metadata(VALID_HOLDING)["security_id"])
    duplicated = sold_raw.replace(shared_id, holding_id)
    (positions_dir / "TLKM.md").write_text(duplicated, encoding="utf-8")

    monkeypatch.chdir(tmp_path)
    assert validate_positions.main(["validate_positions"]) == 1


# --- STATE-11 negatives ---


def test_rejects_sold_without_exit_reason() -> None:
    with pytest.raises(ValidationError) as exc_info:
        PositionAdapter.validate_python(_metadata("position_invalid_sold_no_reason.md"))
    assert "exit_reason" in str(exc_info.value)


@pytest.mark.parametrize(
    "field", ["exit_date", "final_return_pct", "thesis_outcome", "lessons_learned"]
)
def test_rejects_sold_missing_exit_field(field: str) -> None:
    metadata = _metadata(VALID_SOLD)
    del metadata[field]
    with pytest.raises(ValidationError) as exc_info:
        PositionAdapter.validate_python(metadata)
    errors = exc_info.value.errors()
    assert any(field in str(e["loc"]) and e["type"] == "missing" for e in errors)


def test_rejects_holding_with_exit_date() -> None:
    with pytest.raises(ValidationError) as exc_info:
        PositionAdapter.validate_python(_metadata("position_invalid_holding_has_exit_date.md"))
    msg = str(exc_info.value)
    assert "exit_date" in msg
    assert "extra_forbidden" in msg


def test_rejects_holding_with_null_exit_date() -> None:
    # A model_validator design passes this (exit_date: null is indistinguishable from
    # absent); the discriminated union rejects it via extra="forbid" regardless of the
    # value. This is why the union was chosen over model_validator (RESEARCH L.1.1 row 3).
    with pytest.raises(ValidationError) as exc_info:
        PositionAdapter.validate_python(_metadata("position_invalid_holding_exit_date_null.md"))
    assert "extra_forbidden" in str(exc_info.value)


def test_rejects_sold_with_nonzero_weight() -> None:
    with pytest.raises(ValidationError) as exc_info:
        PositionAdapter.validate_python(_metadata("position_invalid_sold_nonzero_weight.md"))
    assert "current_weight_pct" in str(exc_info.value)


def test_rejects_bad_thesis_outcome() -> None:
    with pytest.raises(ValidationError) as exc_info:
        PositionAdapter.validate_python(_metadata("position_invalid_bad_outcome.md"))
    assert "thesis_outcome" in str(exc_info.value)


@pytest.mark.parametrize("field", ["rating", "conviction"])
def test_sold_requires_rating_and_conviction(field: str) -> None:
    """D-29: a SOLD position keeps rating/conviction so the ledger's grading join is not
    orphaned from the rating it scored."""
    metadata = _metadata(VALID_SOLD)
    del metadata[field]
    with pytest.raises(ValidationError) as exc_info:
        PositionAdapter.validate_python(metadata)
    errors = exc_info.value.errors()
    assert any(field in str(e["loc"]) and e["type"] == "missing" for e in errors)


@pytest.mark.parametrize("fixture_name", [VALID_HOLDING, VALID_SOLD])
def test_base_validator_runs_on_both_variants(fixture_name: str) -> None:
    """§L.1.2: a subclass validator that reuses the base method name silently replaces it.
    This test is parametrised over both variants so an accidental override on either one
    would be caught."""
    metadata = _metadata(fixture_name)
    metadata["buy_zone"] = [9350, 8900]
    with pytest.raises(ValidationError) as exc_info:
        PositionAdapter.validate_python(metadata)
    assert "buy_zone must be [low, high]" in str(exc_info.value)


# --- forward-compat: RISK-01 / TRIG-05 ---


def test_holding_filter_is_type_based() -> None:
    items = PositionListAdapter.validate_python(
        [_metadata(VALID_HOLDING), _metadata(VALID_SOLD)]
    )
    holdings = [p for p in items if isinstance(p, PositionHolding)]
    assert len(holdings) == 1
    assert holdings[0].ticker == _metadata(VALID_HOLDING)["ticker"]
