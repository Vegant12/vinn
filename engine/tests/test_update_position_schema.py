"""engine/tests/test_update_position_schema.py -- JRNL-05.

Pure Pydantic proof that UpdatePositionPatch structurally cannot touch rating or conviction, or
any of the other eleven immutable/transactional fields. No fixtures, no git, no MCP client --
see engine/tests/test_idx_journal_writes.py for the integration-level tests exercising the
actual write tools built on top of this model.
"""
from __future__ import annotations

import datetime as dt

import pytest
from pydantic import ValidationError

from mcp_servers.idx_journal.tools.writes import UpdatePositionPatch

# Every field JRNL-05/STATE-08/STATE-11 deliberately excludes from the editable surface, each
# paired with a value that would otherwise be schema-valid on its own.
EXCLUDED_FIELDS: dict[str, object] = {
    "rating": "SELL",
    "conviction": 4,
    "ticker": "BBRI",
    "security_id": "6cde6ed1-9ad2-40b9-9bce-ff9a19fbace6",
    "first_covered": "2020-01-01",
    "status": "SOLD",
    "adtv20_idr": 1_000_000,
    "exit_date": "2026-01-01",
    "exit_reason": "stop hit",
    "final_return_pct": -5.0,
    "thesis_outcome": "FAILED",
    "lessons_learned": "a lesson",
}


def test_rating_and_conviction_are_not_fields() -> None:
    assert "rating" not in UpdatePositionPatch.model_fields
    assert "conviction" not in UpdatePositionPatch.model_fields


def test_exactly_twelve_excluded_fields_are_covered() -> None:
    # Guards the table itself against silent shrinkage -- twelve is the number the plan's
    # acceptance criteria and the class docstring both commit to.
    assert len(EXCLUDED_FIELDS) == 12


@pytest.mark.parametrize("field_name", sorted(EXCLUDED_FIELDS))
def test_excluded_field_raises_validation_error(field_name: str) -> None:
    # model_validate(dict) rather than **kwargs: EXCLUDED_FIELDS is deliberately
    # heterogeneous (each value's type matches ITS OWN excluded field, not
    # UpdatePositionPatch's), so a real keyword call cannot type-check here -- this IS the
    # bad call the test proves gets rejected. model_validate accepts Any, sidestepping the
    # constructor's static keyword signature entirely.
    with pytest.raises(ValidationError):
        UpdatePositionPatch.model_validate({field_name: EXCLUDED_FIELDS[field_name]})


def test_rating_raises_extra_forbidden_mentioning_rating() -> None:
    with pytest.raises(ValidationError) as excinfo:
        UpdatePositionPatch.model_validate({"rating": "SELL"})
    text = str(excinfo.value)
    assert "extra_forbidden" in text
    assert "rating" in text


def test_conviction_raises_mentioning_conviction() -> None:
    with pytest.raises(ValidationError) as excinfo:
        UpdatePositionPatch.model_validate({"conviction": 4})
    assert "conviction" in str(excinfo.value)


def test_ticker_raises_mentioning_ticker() -> None:
    with pytest.raises(ValidationError) as excinfo:
        UpdatePositionPatch.model_validate({"ticker": "BBRI"})
    assert "ticker" in str(excinfo.value)


def test_security_id_raises() -> None:
    with pytest.raises(ValidationError):
        UpdatePositionPatch.model_validate(
            {"security_id": "6cde6ed1-9ad2-40b9-9bce-ff9a19fbace6"}
        )


def test_first_covered_raises() -> None:
    with pytest.raises(ValidationError):
        UpdatePositionPatch.model_validate({"first_covered": "2020-01-01"})


def test_empty_patch_raises() -> None:
    with pytest.raises(ValidationError):
        UpdatePositionPatch()


def test_valid_partial_patch_validates() -> None:
    patch = UpdatePositionPatch(stop=7000.0, last_reviewed=dt.date(2026, 8, 25))
    assert patch.set_fields() == {"stop": 7000.0, "last_reviewed": dt.date(2026, 8, 25)}


def test_targets_must_be_ascending() -> None:
    with pytest.raises(ValidationError):
        UpdatePositionPatch(targets=[9000.0, 8000.0])


def test_buy_zone_must_be_low_high() -> None:
    with pytest.raises(ValidationError):
        UpdatePositionPatch(buy_zone=[9000.0, 8000.0])


def test_fv_updated_without_fair_value_raises() -> None:
    with pytest.raises(ValidationError):
        UpdatePositionPatch(fv_updated=dt.date(2026, 8, 25))


def test_fv_updated_with_fair_value_validates() -> None:
    patch = UpdatePositionPatch(fair_value=11500.0, fv_updated=dt.date(2026, 8, 25))
    assert patch.set_fields() == {"fair_value": 11500.0, "fv_updated": dt.date(2026, 8, 25)}


def test_set_fields_returns_only_supplied_keys() -> None:
    patch = UpdatePositionPatch(stop=7000.0)
    assert patch.set_fields() == {"stop": 7000.0}
    assert "last_reviewed" not in patch.set_fields()
    assert "fair_value" not in patch.set_fields()


def test_set_fields_never_leaks_a_default() -> None:
    patch = UpdatePositionPatch(flags=["UMA"])
    assert patch.set_fields() == {"flags": ["UMA"]}
