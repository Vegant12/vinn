"""Tests for engine/ledger/store.py -- LEDGER-04 Task 1.

Mutation tests always operate on a tmp_path copy of ledger/predictions.jsonl -- the real ledger
is never mutated by this test file.
"""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
from uuid import UUID, uuid4

import pytest

from engine.ledger.store import (
    GRADED_FIELDS,
    PREDICTION_COLUMNS,
    ConvictionScale,
    LedgerFormatError,
    append_prediction,
    graded_count,
    load_conviction_scale,
    open_predictions,
    parse_conviction_scale,
    parse_predictions,
    read_predictions,
    render_appended_prediction,
    render_graded_fields,
    write_graded_fields,
)
from engine.schema.prediction import PredictionRow

REAL_LEDGER = Path("ledger/predictions.jsonl")
REAL_CONVICTION_SCALE = Path("policy/conviction-scale.yml")

BBCA_ID = UUID("89b1262c-b606-4aa4-8776-fd4e053447b7")


def _make_row(
    *,
    ticker: str = "BBRI",
    made_at: dt.date = dt.date(2026, 1, 1),
    horizon_days: int = 30,
    recorded_at: dt.date = dt.date(2026, 1, 15),
    graded_at: dt.date | None = None,
) -> PredictionRow:
    return PredictionRow(
        schema_version=1,
        id=uuid4(),
        ticker=ticker,
        security_id=uuid4(),
        made_at=made_at,
        rating="BUY",
        conviction=3,
        horizon_days=horizon_days,
        ref_price=1000.0,
        fair_value=None,
        stop=None,
        targets=[],
        thesis_hash="a" * 40,
        matures_at=made_at + dt.timedelta(days=horizon_days),
        recorded_at=recorded_at,
        backdated=made_at < recorded_at,
        thesis_hash_commit="b" * 40,
        ref_price_source="test",
        note=None,
        graded_at=graded_at,
        outcome_px=None,
        raw_return=None,
        bench_return=None,
        alpha=None,
        hit=None,
    )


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
# append_prediction
# ---------------------------------------------------------------------------


def test_append_prediction_creates_new_file_with_one_line(tmp_path: Path) -> None:
    path = tmp_path / "new.jsonl"
    row = _make_row()

    append_prediction(path, row)

    content = path.read_text(encoding="utf-8")
    assert content.endswith("\n") and not content.endswith("\n\n")
    lines = content.split("\n")[:-1]
    assert len(lines) == 1
    assert json.loads(lines[0])["id"] == str(row.id)


def test_append_prediction_leaves_existing_rows_byte_identical(tmp_path: Path) -> None:
    path = _copy_ledger(tmp_path)
    before = path.read_bytes()

    append_prediction(path, _make_row())

    after = path.read_bytes()
    assert after.startswith(before)
    assert len(read_predictions(path)) == 4


def test_append_prediction_duplicate_id_raises(tmp_path: Path) -> None:
    path = _copy_ledger(tmp_path)
    before = path.read_bytes()

    dup = _make_row()
    dup.id = BBCA_ID  # force a colliding id on an otherwise-valid row

    with pytest.raises(ValueError, match=str(BBCA_ID)):
        append_prediction(path, dup)
    assert path.read_bytes() == before


def test_append_prediction_invalid_row_raises_before_write(tmp_path: Path) -> None:
    path = tmp_path / "new.jsonl"
    made_at = dt.date(2026, 1, 1)
    bad_row = PredictionRow.model_construct(
        schema_version=1,
        id=uuid4(),
        ticker="BBRI",
        security_id=uuid4(),
        made_at=made_at,
        rating="BUY",
        conviction=3,
        horizon_days=30,
        ref_price=1000.0,
        fair_value=None,
        stop=None,
        targets=[3.0, 1.0, 2.0],  # not ascending -- fails _coherent
        thesis_hash="a" * 40,
        matures_at=made_at,  # deliberately wrong -- fails _coherent
        recorded_at=dt.date(2026, 1, 15),
        backdated=True,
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

    with pytest.raises(ValueError):
        append_prediction(path, bad_row)
    assert not path.exists()


def test_append_prediction_malformed_ledger_raises_ledger_format_error(tmp_path: Path) -> None:
    path = tmp_path / "bad.jsonl"
    path.write_text("{not json}\n", encoding="utf-8")

    with pytest.raises(LedgerFormatError):
        append_prediction(path, _make_row())
    assert path.read_text(encoding="utf-8") == "{not json}\n"


def test_append_prediction_roundtrips_through_read_predictions(tmp_path: Path) -> None:
    path = _copy_ledger(tmp_path)
    row = _make_row()

    append_prediction(path, row)

    rows = read_predictions(path)
    assert any(r.id == row.id for r in rows)


# ---------------------------------------------------------------------------
# open_predictions
# ---------------------------------------------------------------------------


def test_open_predictions_excludes_graded_rows() -> None:
    rows = (
        _make_row(ticker="BBRI", graded_at=dt.date(2026, 6, 1)),
        _make_row(ticker="BBCA", graded_at=None),
    )
    result = open_predictions(rows)
    assert len(result) == 1
    assert result[0].ticker == "BBCA"


def test_open_predictions_newest_made_at_first() -> None:
    older = _make_row(ticker="BBRI", made_at=dt.date(2026, 1, 1))
    newer = _make_row(ticker="BBRI", made_at=dt.date(2026, 6, 1))
    result = open_predictions((older, newer))
    assert result == (newer, older)


def test_open_predictions_filters_by_ticker() -> None:
    bbri = _make_row(ticker="BBRI")
    bbca = _make_row(ticker="BBCA")
    result = open_predictions((bbri, bbca), ticker="BBCA")
    assert result == (bbca,)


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
    assert tuple(PredictionRow.model_fields) == PREDICTION_COLUMNS


# ---------------------------------------------------------------------------
# parse_predictions / render_graded_fields -- pure text cores (Phase 15 / JRNL-09)
# ---------------------------------------------------------------------------

_PATCH = {
    "graded_at": dt.date(2026, 12, 19),
    "outcome_px": 9000.0,
    "raw_return": 0.118,
    "bench_return": 0.05,
    "alpha": 0.068,
    "hit": True,
}


def test_parse_predictions_empty_text_is_empty_ledger() -> None:
    assert parse_predictions("", source="x") == ()


def test_parse_predictions_matches_read_predictions_on_real_ledger() -> None:
    text = REAL_LEDGER.read_text(encoding="utf-8")
    assert parse_predictions(text, source=str(REAL_LEDGER)) == read_predictions(REAL_LEDGER)


def test_parse_predictions_error_names_source() -> None:
    with pytest.raises(LedgerFormatError) as excinfo:
        parse_predictions("a\n\n", source="HEAD:ledger/predictions.jsonl")
    assert str(excinfo.value).startswith("HEAD:ledger/predictions.jsonl: ")


def test_parse_predictions_no_trailing_newline_raises() -> None:
    with pytest.raises(LedgerFormatError, match="exactly one trailing newline"):
        parse_predictions('{"a": 1}', source="x")


def test_render_graded_fields_matches_write_graded_fields_bytes(tmp_path: Path) -> None:
    path = _copy_ledger(tmp_path)
    text = path.read_text(encoding="utf-8")
    new_text, changed = render_graded_fields(text, {BBCA_ID: _PATCH}, source=str(path))
    assert changed == 1
    assert write_graded_fields(path, {BBCA_ID: _PATCH}) == 1
    assert path.read_text(encoding="utf-8") == new_text


def test_render_graded_fields_rejects_non_graded_key() -> None:
    text = REAL_LEDGER.read_text(encoding="utf-8")
    with pytest.raises(ValueError, match="ref_price"):
        render_graded_fields(text, {BBCA_ID: {"ref_price": 1.0}}, source="s")


def test_render_graded_fields_unknown_id_raises_keyerror_naming_source() -> None:
    text = REAL_LEDGER.read_text(encoding="utf-8")
    unknown_id = UUID("00000000-0000-0000-0000-000000000000")
    with pytest.raises(KeyError) as excinfo:
        render_graded_fields(text, {unknown_id: _PATCH}, source="HEAD:ledger/predictions.jsonl")
    assert f"no prediction with id {unknown_id} in HEAD:ledger/predictions.jsonl" in str(
        excinfo.value
    )


def test_render_graded_fields_already_graded_raises() -> None:
    text = REAL_LEDGER.read_text(encoding="utf-8")
    graded_text, _ = render_graded_fields(text, {BBCA_ID: _PATCH}, source="s")
    with pytest.raises(ValueError, match="already graded"):
        render_graded_fields(graded_text, {BBCA_ID: {"outcome_px": 9500.0}}, source="s")


def test_render_graded_fields_never_touches_filesystem(tmp_path: Path) -> None:
    text = REAL_LEDGER.read_text(encoding="utf-8")
    render_graded_fields(text, {BBCA_ID: _PATCH}, source=str(tmp_path / "predictions.jsonl"))
    assert list(tmp_path.iterdir()) == []


# ---------------------------------------------------------------------------
# render_appended_prediction / parse_conviction_scale -- pure cores (Phase 16 / JRNL-12)
# ---------------------------------------------------------------------------


def test_render_appended_prediction_empty_text() -> None:
    row = _make_row()
    assert render_appended_prediction("", row, source="x") == row.model_dump_json() + "\n"


def test_render_appended_prediction_keeps_prefix_byte_identical() -> None:
    text = REAL_LEDGER.read_text(encoding="utf-8")
    row = _make_row()
    out = render_appended_prediction(text, row, source="x")
    assert out == text + row.model_dump_json() + "\n"


def test_render_appended_prediction_duplicate_id_raises() -> None:
    text = REAL_LEDGER.read_text(encoding="utf-8")
    dup = _make_row()
    dup.id = BBCA_ID
    with pytest.raises(ValueError, match=f"prediction id {BBCA_ID} already exists in x"):
        render_appended_prediction(text, dup, source="x")


def test_render_appended_prediction_malformed_text_raises() -> None:
    with pytest.raises(LedgerFormatError):
        render_appended_prediction('{"a": 1}', _make_row(), source="x")


def test_parse_conviction_scale_matches_load_on_real_file() -> None:
    text = REAL_CONVICTION_SCALE.read_text(encoding="utf-8")
    parsed = parse_conviction_scale(text, source="policy/conviction-scale.yml")
    assert parsed == load_conviction_scale(REAL_CONVICTION_SCALE)


def test_parse_conviction_scale_errors_name_source() -> None:
    with pytest.raises(ValueError, match="s: empty or unparseable YAML"):
        parse_conviction_scale("", source="s")
    with pytest.raises(ValueError, match="s: missing required key 'uncalibrated_until_graded'"):
        parse_conviction_scale("schema_version: 1\n", source="s")
