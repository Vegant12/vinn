"""engine/tests/test_prediction_schema.py -- LEDGER-02.

Negative schema tests against PredictionRow, plus validator-level tests
against engine.checks.validate_ledger.main.

Every negative test here was observed failing against its corresponding
bad fixture / bad input before being counted green -- see the plan
01-05-SUMMARY.md "TDD observation" note.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from engine.checks import validate_ledger
from engine.schema.prediction import PredictionRow

FIXTURES_DIR = Path(__file__).parent / "fixtures"

BASE_ROW: dict[str, object] = {
    "schema_version": 1,
    "id": "00000000-0000-0000-0000-000000000001",
    "ticker": "BBCA",
    "security_id": "00000000-0000-0000-0000-0000000000a1",
    "made_at": "2025-12-19",
    "rating": "BUY",
    "conviction": 4,
    "horizon_days": 365,
    "ref_price": 8050.0,
    "fair_value": 9500.0,
    "stop": 7200.0,
    "targets": [8500.0, 9200.0],
    "thesis_hash": "a" * 40,
    "matures_at": "2026-12-19",
    "recorded_at": "2026-08-07",
    "backdated": True,
    "thesis_hash_commit": "b" * 40,
    "ref_price_source": "yfinance==1.5.2 raw Close, .JK, unadjusted",
    "note": "Backdated at first ledger construction.",
    "graded_at": None,
    "outcome_px": None,
    "raw_return": None,
    "bench_return": None,
    "alpha": None,
    "hit": None,
}


def _row(**overrides: object) -> dict[str, object]:
    row = dict(BASE_ROW)
    row.update(overrides)
    return row


def _read_fixture_lines(name: str) -> list[dict[str, object]]:
    path = FIXTURES_DIR / name
    lines = path.read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line.strip()]


# --- schema-level (fixture-backed) ---


def test_valid_fixture_validates() -> None:
    for obj in _read_fixture_lines("ledger_valid.jsonl"):
        PredictionRow.model_validate(obj)


# --- schema-level negative tests ---


def test_requires_thesis_hash() -> None:
    bad = _row()
    del bad["thesis_hash"]
    with pytest.raises(ValidationError) as exc_info:
        PredictionRow.model_validate(bad)
    assert "thesis_hash" in str(exc_info.value)


def test_rejects_inconsistent_maturity() -> None:
    bad = _row(matures_at="2026-12-20")
    with pytest.raises(ValidationError) as exc_info:
        PredictionRow.model_validate(bad)
    assert "matures_at" in str(exc_info.value)


def test_rejects_dishonest_backdating() -> None:
    bad = _row(backdated=False)
    with pytest.raises(ValidationError) as exc_info:
        PredictionRow.model_validate(bad)
    assert "backdated" in str(exc_info.value)


def test_rejects_short_thesis_hash() -> None:
    bad = _row(thesis_hash="a" * 39)
    with pytest.raises(ValidationError):
        PredictionRow.model_validate(bad)


def test_rejects_uppercase_thesis_hash() -> None:
    bad = _row(thesis_hash="A" * 40)
    with pytest.raises(ValidationError):
        PredictionRow.model_validate(bad)


def test_rejects_unsorted_targets() -> None:
    bad = _row(targets=[12000.0, 10800.0])
    with pytest.raises(ValidationError):
        PredictionRow.model_validate(bad)


def test_rejects_unknown_key() -> None:
    bad = _row()
    bad["unexpected_field"] = "nope"
    with pytest.raises(ValidationError):
        PredictionRow.model_validate(bad)


# --- validator-level tests ---


def test_validator_rejects_duplicate_ids(tmp_path: Path) -> None:
    row1 = _row()
    row2 = _row(ticker="BBRI", security_id="00000000-0000-0000-0000-0000000000b2")
    ledger_file = tmp_path / "predictions.jsonl"
    ledger_file.write_text(
        json.dumps(row1) + "\n" + json.dumps(row2) + "\n", encoding="utf-8"
    )
    assert validate_ledger.main(["validate_ledger", str(ledger_file)]) == 1


def test_validator_rejects_unsorted_file(tmp_path: Path) -> None:
    row_later = _row(
        id="00000000-0000-0000-0000-000000000002",
        ticker="BBRI",
        security_id="00000000-0000-0000-0000-0000000000b2",
        made_at="2026-06-10",
        matures_at="2027-06-10",
    )
    row_earlier = _row()
    ledger_file = tmp_path / "predictions.jsonl"
    ledger_file.write_text(
        json.dumps(row_later) + "\n" + json.dumps(row_earlier) + "\n", encoding="utf-8"
    )
    assert validate_ledger.main(["validate_ledger", str(ledger_file)]) == 1


def test_validator_rejects_ticker_with_two_security_ids(tmp_path: Path) -> None:
    row1 = _row()
    row2 = _row(
        id="00000000-0000-0000-0000-000000000002",
        security_id="00000000-0000-0000-0000-0000000000c3",
        made_at="2026-06-10",
        matures_at="2027-06-10",
    )
    ledger_file = tmp_path / "predictions.jsonl"
    ledger_file.write_text(
        json.dumps(row1) + "\n" + json.dumps(row2) + "\n", encoding="utf-8"
    )
    assert validate_ledger.main(["validate_ledger", str(ledger_file)]) == 1


def test_validator_accepts_missing_file(tmp_path: Path) -> None:
    missing = tmp_path / "does-not-exist.jsonl"
    assert validate_ledger.main(["validate_ledger", str(missing)]) == 0
