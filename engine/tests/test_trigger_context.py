"""Tests for engine/triggers/context.py and engine/triggers/evidence.py -- TRIG-01/03.

All offline: no network, no database.
"""
from __future__ import annotations

import datetime as dt
import json
from decimal import Decimal

import pytest

from engine.schema.trigger import TRIGGER_IDS
from engine.triggers.context import RuleStatus, fired, not_applicable, quiet, unevaluable
from engine.triggers.evidence import EVIDENCE_KEYS, evidence_payload

# ---------------------------------------------------------------------------
# RuleResult constructors
# ---------------------------------------------------------------------------


def test_fired_with_empty_evidence_raises() -> None:
    with pytest.raises(ValueError, match="FIRED"):
        fired("T_RSI", {})


def test_unevaluable_with_no_reason_raises() -> None:
    with pytest.raises(ValueError, match="UNEVALUABLE"):
        unevaluable("T_RSI", reason=None)


def test_not_applicable_with_no_reason_raises() -> None:
    with pytest.raises(ValueError, match="NOT_APPLICABLE"):
        not_applicable("T_STOP", reason=None)


def test_quiet_produces_quiet_status_and_no_evidence() -> None:
    result = quiet("T_RSI")
    assert result.status == "QUIET"
    assert result.evidence == {}
    assert result.fired is False


def test_fired_produces_fired_status_and_true_fired_property() -> None:
    result = fired("T_STOP", {"close": 100.0, "stop": 150.0})
    assert result.status == "FIRED"
    assert result.fired is True


def test_unevaluable_carries_its_reason() -> None:
    result = unevaluable("T_RSI", reason="indicators row missing")
    assert result.status == "UNEVALUABLE"
    assert result.reason == "indicators row missing"
    assert result.fired is False


def test_not_applicable_carries_its_reason() -> None:
    result = not_applicable("T_STOP", reason="no stop set on this position")
    assert result.status == "NOT_APPLICABLE"
    assert result.reason == "no stop set on this position"
    assert result.fired is False


def test_rule_status_has_exactly_four_members() -> None:
    import typing

    assert set(typing.get_args(RuleStatus)) == {"FIRED", "QUIET", "UNEVALUABLE", "NOT_APPLICABLE"}


# ---------------------------------------------------------------------------
# evidence_payload
# ---------------------------------------------------------------------------


def test_evidence_payload_missing_key_raises_naming_it() -> None:
    with pytest.raises(ValueError, match="overbought"):
        evidence_payload(
            "T_RSI",
            rsi14=Decimal("75"),
            oversold=Decimal("30"),
            side="OVERBOUGHT",
            # overbought deliberately omitted
        )


def test_evidence_payload_extra_key_raises_naming_it() -> None:
    with pytest.raises(ValueError, match="bogus_field"):
        evidence_payload(
            "T_RSI",
            rsi14=Decimal("75"),
            overbought=Decimal("70"),
            oversold=Decimal("30"),
            side="OVERBOUGHT",
            bogus_field=1,
        )


def test_evidence_payload_coerces_decimal_to_float() -> None:
    payload = evidence_payload(
        "T_RSI",
        rsi14=Decimal("70.5"),
        overbought=Decimal("70"),
        oversold=Decimal("30"),
        side="OVERBOUGHT",
    )
    assert payload["rsi14"] == 70.5
    assert isinstance(payload["rsi14"], float)


def test_evidence_payload_coerces_date_to_isoformat() -> None:
    payload = evidence_payload(
        "T_STOP",
        close=Decimal("100"),
        stop=dt.date(2026, 8, 17),
    )
    assert payload["stop"] == "2026-08-17"


def test_evidence_payload_raises_typeerror_on_unsupported_type() -> None:
    with pytest.raises(TypeError):
        evidence_payload(
            "T_STOP",
            close=Decimal("100"),
            stop={1, 2, 3},
        )


def test_evidence_payload_json_dumps_succeeds_for_full_t_move_payload() -> None:
    payload = evidence_payload(
        "T_MOVE",
        ret_1d=Decimal("0.035"),
        daily_stdev_60d=Decimal("0.02"),
        sigma_multiple=Decimal("1.5"),
        move_idr=Decimal("280"),
        move_floor_idr=Decimal("150"),
        close=Decimal("8280"),
        prev_close=Decimal("8000"),
    )
    dumped = json.dumps(payload)
    assert json.loads(dumped) == payload


def test_evidence_keys_is_subset_of_trigger_ids() -> None:
    assert set(EVIDENCE_KEYS).issubset(set(TRIGGER_IDS))
