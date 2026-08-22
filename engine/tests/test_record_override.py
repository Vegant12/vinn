"""engine/tests/test_record_override.py -- OVR-01/02/03.

Schema tests for engine/schema/override.py (Task 1) plus CLI tests for
scripts/record_override.py (Task 2).
"""
from __future__ import annotations

import datetime as dt
import typing
import uuid
from typing import Literal

import pytest
from pydantic import ValidationError

from engine.schema.override import OVERRIDE_COLUMNS, OverrideEntry, OverrideEntryAdapter

FIXED_DATE = dt.date(2026, 8, 20)
FIXED_RECORDED = dt.date(2026, 8, 21)


def _base(**overrides: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "schema_version": 1,
        "id": str(uuid.uuid4()),
        "ts": FIXED_DATE,
        "category": "RISK_BLOCK",
        "subject": "BBRI",
        "check_id": "single_position",
        "trigger_id": None,
        "blocked_field": None,
        "engine_verdict": "BLOCK",
        "operator_decision": "PROCEED",
        "reason": "Sizing agreed with broker, exiting over 3 sessions",
        "recorded_at": FIXED_RECORDED,
        "source": "MANUAL",
    }
    payload.update(overrides)
    return payload


# --- 1. RISK_BLOCK entry validates ---


def test_risk_block_entry_validates() -> None:
    entry = OverrideEntryAdapter.validate_python(_base())
    assert entry.subject == "BBRI"
    assert entry.check_id == "single_position"


# --- 2. MATERIALITY entry validates ---


def test_materiality_entry_validates() -> None:
    entry = OverrideEntryAdapter.validate_python(
        _base(
            category="MATERIALITY",
            subject="CBDK",
            check_id=None,
            trigger_id="T_RSI",
            engine_verdict="always_escalates=False",
        )
    )
    assert entry.trigger_id == "T_RSI"


# --- 3. GAP_REFUSAL entry validates ---


def test_gap_refusal_entry_validates() -> None:
    entry = OverrideEntryAdapter.validate_python(
        _base(
            category="GAP_REFUSAL",
            subject="BBRI",
            check_id=None,
            trigger_id="T_STOP",
            blocked_field="indicators.rsi14",
            engine_verdict="REFUSED",
            operator_decision="FORCE_RATING_CHANGE",
        )
    )
    assert entry.blocked_field == "indicators.rsi14"


# --- 4. blank reason raises ---


def test_blank_reason_raises() -> None:
    with pytest.raises(ValidationError):
        OverrideEntryAdapter.validate_python(_base(reason=""))


# --- 5. whitespace-only reason raises ---


def test_whitespace_only_reason_raises() -> None:
    with pytest.raises(ValidationError):
        OverrideEntryAdapter.validate_python(_base(reason="   "))


# --- 6. RISK_BLOCK with check_id=None raises naming check_id ---


def test_risk_block_missing_check_id_raises() -> None:
    with pytest.raises(ValidationError, match="check_id"):
        OverrideEntryAdapter.validate_python(_base(check_id=None))


# --- 7. RISK_BLOCK also setting trigger_id raises ---


def test_risk_block_with_trigger_id_raises() -> None:
    with pytest.raises(ValidationError, match="trigger_id"):
        OverrideEntryAdapter.validate_python(_base(trigger_id="T_RSI"))


# --- 8. MATERIALITY with trigger_id=None raises naming trigger_id ---


def test_materiality_missing_trigger_id_raises() -> None:
    with pytest.raises(ValidationError, match="trigger_id"):
        OverrideEntryAdapter.validate_python(
            _base(category="MATERIALITY", subject="CBDK", check_id=None, trigger_id=None)
        )


# --- 9. MATERIALITY also setting check_id raises ---


def test_materiality_with_check_id_raises() -> None:
    with pytest.raises(ValidationError, match="check_id"):
        OverrideEntryAdapter.validate_python(
            _base(
                category="MATERIALITY",
                subject="CBDK",
                check_id="single_position",
                trigger_id="T_RSI",
            )
        )


# --- 10. subject=BOOK with check_id=single_position raises ---


def test_book_subject_with_single_position_check_raises() -> None:
    with pytest.raises(ValidationError):
        OverrideEntryAdapter.validate_python(
            _base(subject="BOOK", check_id="single_position")
        )


# --- 11. subject=BOOK with check_id=top5_concentration validates ---


def test_book_subject_with_top5_concentration_validates() -> None:
    entry = OverrideEntryAdapter.validate_python(
        _base(subject="BOOK", check_id="top5_concentration")
    )
    assert entry.subject == "BOOK"


# --- 12. lowercase subject raises ---


def test_lowercase_subject_raises() -> None:
    with pytest.raises(ValidationError):
        OverrideEntryAdapter.validate_python(_base(subject="bbri"))


# --- 13. unknown extra key raises ---


def test_extra_key_raises() -> None:
    with pytest.raises(ValidationError):
        OverrideEntryAdapter.validate_python(_base(unexpected_field="nope"))


# --- 14. OVERRIDE_COLUMNS matches declaration order, schema_version first ---


def test_override_columns_matches_declaration_order() -> None:
    assert OVERRIDE_COLUMNS == tuple(OverrideEntry.model_fields)
    assert OVERRIDE_COLUMNS[0] == "schema_version"


# --- 15. reason field has no Literal/enum constraint ---


def test_reason_field_has_no_literal_constraint() -> None:
    annotation = OverrideEntry.model_fields["reason"].annotation
    assert typing.get_origin(annotation) is not Literal
