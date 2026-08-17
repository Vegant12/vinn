"""engine/tests/test_trigger_schema.py -- TRIG-01/02/03 contract tests for TriggerRow and
TriggerRunRow. No database; pure Pydantic model tests (05-01-PLAN Task 1)."""
from __future__ import annotations

import datetime as dt

import pytest
from pydantic import ValidationError

from engine.schema.trigger import (
    ALWAYS_ESCALATING,
    TRIGGER_CLASS,
    TRIGGER_COLUMNS,
    TRIGGER_IDS,
    TriggerRow,
    TriggerRunRow,
)

BLUEPRINT_16_IDS = {
    "T_MOVE", "T_GAP", "T_VOLUME", "T_VALUE_DRY", "T_ZONE_IN", "T_STOP", "T_TARGET",
    "T_MA_CROSS", "T_RSI", "T_ANNOUNCE", "T_FILING", "T_CA", "T_FLAG", "T_MACRO",
    "T_COMMODITY", "T_STALE",
}


def _row(**overrides: object) -> TriggerRow:
    defaults: dict[str, object] = dict(
        ticker="BBCA",
        ts=dt.date(2026, 1, 2),
        trigger_id="T_STOP",
        trigger_class="Level",
        always_escalates=True,
        muted=False,
        evidence={"stop_price": "8000"},
        ruleset_ver="1.0.0",
        as_of=dt.date(2026, 1, 2),
    )
    defaults.update(overrides)
    return TriggerRow.model_validate(defaults)


def test_trigger_ids_has_seventeen_members_including_auto_reject() -> None:
    assert len(TRIGGER_IDS) == 17
    assert set(TRIGGER_IDS) == BLUEPRINT_16_IDS | {"T_AUTO_REJECT"}


def test_always_escalating_membership() -> None:
    assert {"T_VALUE_DRY", "T_STOP", "T_FLAG", "T_AUTO_REJECT"} == ALWAYS_ESCALATING
    assert ALWAYS_ESCALATING.issubset(set(TRIGGER_IDS))


def test_every_trigger_id_has_a_class() -> None:
    assert set(TRIGGER_CLASS) == set(TRIGGER_IDS)


def test_valid_trigger_row_round_trips() -> None:
    row = _row()
    assert row.trigger_id == "T_STOP"
    assert row.always_escalates is True
    assert row.source == "COMPUTED"

    dumped = row.model_dump()
    reloaded = TriggerRow.model_validate(dumped)
    assert reloaded == row


def test_always_escalates_false_on_t_stop_rejected() -> None:
    with pytest.raises(ValidationError):
        _row(trigger_id="T_STOP", always_escalates=False, trigger_class="Level")


def test_always_escalates_true_on_t_rsi_rejected() -> None:
    with pytest.raises(ValidationError):
        _row(trigger_id="T_RSI", always_escalates=True, trigger_class="Technical")


def test_wrong_trigger_class_rejected() -> None:
    with pytest.raises(ValidationError):
        _row(trigger_id="T_RSI", always_escalates=False, trigger_class="Price")


def test_muted_always_escalating_rejected() -> None:
    with pytest.raises(ValidationError):
        _row(trigger_id="T_FLAG", trigger_class="Risk", always_escalates=True, muted=True)


def test_unknown_trigger_id_rejected() -> None:
    with pytest.raises(ValidationError):
        _row(trigger_id="T_BOGUS", trigger_class="Level")


def test_extra_key_rejected() -> None:
    with pytest.raises(ValidationError):
        _row(unexpected_field="nope")


def test_trigger_columns_order_and_membership() -> None:
    assert TRIGGER_COLUMNS[0:2] == ("ticker", "ts")
    assert "evidence" in TRIGGER_COLUMNS


def test_trigger_run_row_all_zero_counts_is_legal_quiet_day() -> None:
    row = TriggerRunRow(
        ts=dt.date(2026, 1, 2),
        tickers_evaluated=7,
        trigger_count=0,
        muted_count=0,
        unevaluable_count=0,
        ruleset_ver="1.0.0",
        as_of=dt.date(2026, 1, 2),
    )
    assert row.trigger_count == 0
    assert row.source == "COMPUTED"


def test_trigger_run_row_negative_trigger_count_rejected() -> None:
    with pytest.raises(ValidationError):
        TriggerRunRow(
            ts=dt.date(2026, 1, 2),
            tickers_evaluated=7,
            trigger_count=-1,
            muted_count=0,
            unevaluable_count=0,
            ruleset_ver="1.0.0",
            as_of=dt.date(2026, 1, 2),
        )
