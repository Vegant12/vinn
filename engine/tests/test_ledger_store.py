"""Tests for engine/ledger/store.py -- LEDGER-04 Task 1.

Mutation tests always operate on a tmp_path copy of ledger/predictions.jsonl -- the real ledger
is never mutated by this test file.
"""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
from uuid import UUID

import pytest

from engine.ledger.store import (
    GRADED_FIELDS,
    PREDICTION_COLUMNS,
    ConvictionScale,
    LedgerFormatError,
    graded_count,
    load_conviction_scale,
    read_predictions,
    write_graded_fields,
)
from engine.schema.prediction import PredictionRow

REAL_LEDGER = Path("ledger/predictions.jsonl")
REAL_CONVICTION_SCALE = Path("policy/conviction-scale.yml")

BBCA_ID = UUID("89b1262c-b606-4aa4-8776-fd4e053447b7")


def _copy_ledger(tmp_path: Path) -> Path:
    dest = tmp_path / "predictions.jsonl"
    dest.write_text(REAL_LEDGER.read_text(encoding="utf-8"), encoding="utf-8")
    return dest


# ---------------------------------------------------------------------------
# read_predictions
# ---------------------------------------------------------------------------


def test_read_predictions_real_ledger_returns_three_ungraded_rows() -> None:
    rows = read_predictions(REAL_LEDGER)
    assert len(rows) == 3
    assert all(row.graded_at is None for row in rows)


def test_read_predictions_missing_file_returns_empty_tuple(tmp_path: Path) -> None:
    assert read_predictions(tmp_path / "missing.jsonl") == ()


def test_read_predictions_no_trailing_newline_raises(tmp_path: Path) -> None:
    path = tmp_path / "bad.jsonl"
    content = REAL_LEDGER.read_text(encoding="utf-8")
    path.write_text(content.rstrip("\n"), encoding="utf-8")
    with pytest.raises(LedgerFormatError, match=str(path)):
        read_predictions(path)


def test_read_predictions_blank_interior_line_raises(tmp_path: Path) -> None:
    path = tmp_path / "bad.jsonl"
    lines = REAL_LEDGER.read_text(encoding="utf-8").splitlines()
    lines.insert(1, "")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    with pytest.raises(LedgerFormatError, match="blank line not allowed"):
        read_predictions(path)


def test_read_predictions_invalid_json_raises(tmp_path: Path) -> None:
    path = tmp_path / "bad.jsonl"
    path.write_text("{not json}\n", encoding="utf-8")
    with pytest.raises(LedgerFormatError, match="invalid JSON"):
        read_predictions(path)


def test_read_predictions_schema_violation_raises(tmp_path: Path) -> None:
    path = tmp_path / "bad.jsonl"
    path.write_text(json.dumps({"schema_version": 1}) + "\n", encoding="utf-8")
    with pytest.raises(LedgerFormatError, match="schema validation failed"):
        read_predictions(path)


# ---------------------------------------------------------------------------
# write_graded_fields
# ---------------------------------------------------------------------------


def test_write_graded_fields_rewrites_one_row_leaves_others_untouched(tmp_path: Path) -> None:
    path = _copy_ledger(tmp_path)
    before = read_predictions(path)

    patch = {
        BBCA_ID: {
            "graded_at": dt.date(2026, 12, 19),
            "outcome_px": 9000.0,
            "raw_return": 0.118,
            "bench_return": 0.05,
            "alpha": 0.068,
            "hit": True,
        }
    }
    changed = write_graded_fields(path, patch)
    assert changed == 1

    after = read_predictions(path)
    assert len(after) == len(before)

    graded_row = next(r for r in after if r.id == BBCA_ID)
    assert graded_row.graded_at == dt.date(2026, 12, 19)
    assert graded_row.outcome_px == 9000.0
    assert graded_row.raw_return == 0.118
    assert graded_row.bench_return == 0.05
    assert graded_row.alpha == 0.068
    assert graded_row.hit is True

    untouched_before = [r for r in before if r.id != BBCA_ID]
    untouched_after = [r for r in after if r.id != BBCA_ID]
    assert untouched_before == untouched_after


def test_write_graded_fields_preserves_newline_line_count_and_order(tmp_path: Path) -> None:
    path = _copy_ledger(tmp_path)
    original = path.read_text(encoding="utf-8")
    original_lines = original.split("\n")[:-1]

    write_graded_fields(
        path,
        {BBCA_ID: {"graded_at": dt.date(2026, 12, 19), "outcome_px": 9000.0}},
    )

    new_content = path.read_text(encoding="utf-8")
    assert new_content.endswith("\n") and not new_content.endswith("\n\n")
    new_lines = new_content.split("\n")[:-1]
    assert len(new_lines) == len(original_lines)

    original_ids = [json.loads(line)["id"] for line in original_lines]
    new_ids = [json.loads(line)["id"] for line in new_lines]
    assert original_ids == new_ids


def test_write_graded_fields_key_order_matches_prediction_columns(tmp_path: Path) -> None:
    path = _copy_ledger(tmp_path)
    write_graded_fields(
        path,
        {BBCA_ID: {"graded_at": dt.date(2026, 12, 19), "outcome_px": 9000.0}},
    )
    for line in path.read_text(encoding="utf-8").splitlines():
        obj = json.loads(line)
        assert tuple(obj.keys()) == PREDICTION_COLUMNS


def test_write_graded_fields_rejects_non_graded_key(tmp_path: Path) -> None:
    path = _copy_ledger(tmp_path)
    before = path.read_bytes()
    with pytest.raises(ValueError, match="ref_price"):
        write_graded_fields(path, {BBCA_ID: {"ref_price": 1.0}})
    assert path.read_bytes() == before


def test_write_graded_fields_unknown_id_raises_keyerror(tmp_path: Path) -> None:
    path = _copy_ledger(tmp_path)
    before = path.read_bytes()
    unknown_id = UUID("00000000-0000-0000-0000-000000000000")
    with pytest.raises(KeyError, match=str(unknown_id)):
        write_graded_fields(path, {unknown_id: {"graded_at": dt.date(2026, 1, 1)}})
    assert path.read_bytes() == before


def test_write_graded_fields_already_graded_raises(tmp_path: Path) -> None:
    path = _copy_ledger(tmp_path)
    write_graded_fields(
        path,
        {
            BBCA_ID: {
                "graded_at": dt.date(2026, 12, 19),
                "outcome_px": 9000.0,
                "raw_return": 0.1,
                "bench_return": 0.05,
                "alpha": 0.05,
                "hit": True,
            }
        },
    )
    before = path.read_bytes()
    with pytest.raises(ValueError, match="already graded"):
        write_graded_fields(path, {BBCA_ID: {"outcome_px": 9500.0}})
    assert path.read_bytes() == before


# ---------------------------------------------------------------------------
# load_conviction_scale
# ---------------------------------------------------------------------------


def test_load_conviction_scale_reads_real_file() -> None:
    scale = load_conviction_scale(REAL_CONVICTION_SCALE)
    assert isinstance(scale, ConvictionScale)
    assert scale.uncalibrated_until_graded == 20
    assert scale.first_calibration_review_at == 50
    assert set(scale.conviction_probability.keys()) == {1, 2, 3, 4, 5}


def test_load_conviction_scale_missing_file_raises(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        load_conviction_scale(tmp_path / "absent.yml")


# ---------------------------------------------------------------------------
# graded_count
# ---------------------------------------------------------------------------


def test_graded_count_on_real_ledger_is_zero() -> None:
    rows = read_predictions(REAL_LEDGER)
    assert graded_count(rows) == 0


def test_graded_count_counts_only_graded_rows(tmp_path: Path) -> None:
    path = _copy_ledger(tmp_path)
    write_graded_fields(
        path,
        {
            BBCA_ID: {
                "graded_at": dt.date(2026, 12, 19),
                "outcome_px": 9000.0,
                "raw_return": 0.1,
                "bench_return": 0.05,
                "alpha": 0.05,
                "hit": True,
            }
        },
    )
    rows = read_predictions(path)
    assert graded_count(rows) == 1


def test_graded_fields_constant_is_exactly_six_fields() -> None:
    assert GRADED_FIELDS == (
        "graded_at", "outcome_px", "raw_return", "bench_return", "alpha", "hit",
    )


def test_prediction_columns_matches_model_fields() -> None:
    assert PREDICTION_COLUMNS == tuple(PredictionRow.model_fields)
