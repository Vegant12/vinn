"""Tests for engine/schema/routing.py and engine/analysis/routing.py -- PIPE-02/PIPE-03.

All offline: no network, no database. Uses tmp_path + inline YAML strings for edge cases,
plus the real committed `policy/routing.yml` for the file-level validation tests.
"""
from __future__ import annotations

import datetime as dt
from pathlib import Path

import pytest
from pydantic import ValidationError

from engine.analysis import routing as routing_module
from engine.analysis.routing import MAX_ANALYSTS_PER_TICKER, load_routing, plan_dispatch
from engine.schema.routing import RoutingFileAdapter
from engine.schema.trigger import ALWAYS_ESCALATING, TRIGGER_CLASS, TriggerId, TriggerRow

REAL_ROUTING_PATH = Path("policy/routing.yml")

ROUTING = RoutingFileAdapter.validate_python(
    {
        "schema_version": 1,
        "routes": {
            "Price": "A2", "Volume": "A2", "Level": "A2", "Technical": "A2",
            "Corporate": "A4", "Macro": "A5", "Liquidity": "no_analyst",
            "Risk": "no_analyst", "Hygiene": "no_analyst",
        },
    }
)

DAY = dt.date(2026, 8, 25)


def _row(
    *,
    ticker: str = "BBCA",
    trigger_id: TriggerId = "T_MOVE",
    ts: dt.date = DAY,
    muted: bool = False,
) -> TriggerRow:
    return TriggerRow(
        ticker=ticker,
        ts=ts,
        trigger_id=trigger_id,
        trigger_class=TRIGGER_CLASS[trigger_id],
        always_escalates=trigger_id in ALWAYS_ESCALATING,
        muted=muted,
        evidence={},
        ruleset_ver="test",
        source="COMPUTED",
        as_of=ts,
    )


# ---------------------------------------------------------------------------
# RoutingFile schema (PIPE-02, Task 1)
# ---------------------------------------------------------------------------


def test_routing_real_file_validates_against_schema() -> None:
    from ruamel.yaml import YAML

    yaml = YAML(typ="safe")
    with REAL_ROUTING_PATH.open("r", encoding="utf-8") as fh:
        raw = yaml.load(fh)
    routing = RoutingFileAdapter.validate_python(raw)
    assert len(routing.routes) == 9
    assert routing.routes["Corporate"] == "A4"
    assert routing.routes["Hygiene"] == "no_analyst"


def test_schema_complete_validator_raises_on_missing_class() -> None:
    with pytest.raises(ValidationError, match="missing a row for"):
        RoutingFileAdapter.validate_python({"schema_version": 1, "routes": {"Price": "A2"}})


def test_schema_rejects_unknown_trigger_class_key() -> None:
    routes = {
        "Price": "A2", "Volume": "A2", "Level": "A2", "Technical": "A2",
        "Corporate": "A4", "Macro": "A5", "Liquidity": "no_analyst", "Risk": "no_analyst",
        "Hygiene": "no_analyst", "Sentiment": "A2",
    }
    with pytest.raises(ValidationError):
        RoutingFileAdapter.validate_python({"schema_version": 1, "routes": routes})


@pytest.mark.parametrize("bad_analyst", ["A1", "A3", "R3"])
def test_schema_rejects_unknown_analyst_id(bad_analyst: str) -> None:
    routes = {
        "Price": bad_analyst, "Volume": "A2", "Level": "A2", "Technical": "A2",
        "Corporate": "A4", "Macro": "A5", "Liquidity": "no_analyst", "Risk": "no_analyst",
        "Hygiene": "no_analyst",
    }
    with pytest.raises(ValidationError):
        RoutingFileAdapter.validate_python({"schema_version": 1, "routes": routes})


def test_schema_rejects_schema_version_2() -> None:
    routes = {
        "Price": "A2", "Volume": "A2", "Level": "A2", "Technical": "A2",
        "Corporate": "A4", "Macro": "A5", "Liquidity": "no_analyst", "Risk": "no_analyst",
        "Hygiene": "no_analyst",
    }
    with pytest.raises(ValidationError):
        RoutingFileAdapter.validate_python({"schema_version": 2, "routes": routes})


def test_schema_rejects_extra_top_level_key() -> None:
    routes = {
        "Price": "A2", "Volume": "A2", "Level": "A2", "Technical": "A2",
        "Corporate": "A4", "Macro": "A5", "Liquidity": "no_analyst", "Risk": "no_analyst",
        "Hygiene": "no_analyst",
    }
    with pytest.raises(ValidationError):
        RoutingFileAdapter.validate_python(
            {"schema_version": 1, "routes": routes, "extra_field": "nope"}
        )


# ---------------------------------------------------------------------------
# load_routing / analyst_for (PIPE-02, Task 2)
# ---------------------------------------------------------------------------


def test_load_routing_default_path_loads_real_file() -> None:
    routing = load_routing()
    assert len(routing.routes) == 9


def test_analyst_for_corporate_and_hygiene() -> None:
    assert routing_module.analyst_for(ROUTING, "Corporate") == "A4"
    assert routing_module.analyst_for(ROUTING, "Hygiene") == "no_analyst"


# ---------------------------------------------------------------------------
# plan_dispatch (PIPE-03)
# ---------------------------------------------------------------------------


def test_plan_dispatch_only_stale_trigger_routes_no_analyst() -> None:
    rows = [_row(ticker="BBCA", trigger_id="T_STALE")]
    plan = plan_dispatch(rows, routing=ROUTING, day=DAY)
    assert len(plan.tickers) == 1
    dispatch = plan.tickers[0]
    assert dispatch.analysts == ()
    assert dispatch.escalated is False
    assert "no_analyst" in dispatch.reason


def test_plan_dispatch_dedupes_same_analyst_from_two_triggers() -> None:
    rows = [
        _row(ticker="BBCA", trigger_id="T_MOVE"),
        _row(ticker="BBCA", trigger_id="T_RSI"),
    ]
    plan = plan_dispatch(rows, routing=ROUTING, day=DAY)
    assert plan.tickers[0].analysts == ("A2",)


def test_plan_dispatch_two_distinct_analysts_sorted() -> None:
    rows = [
        _row(ticker="BBCA", trigger_id="T_MOVE"),
        _row(ticker="BBCA", trigger_id="T_ANNOUNCE"),
    ]
    plan = plan_dispatch(rows, routing=ROUTING, day=DAY)
    dispatch = plan.tickers[0]
    assert dispatch.analysts == ("A2", "A4")
    assert dispatch.escalated is False


def test_escalation_cap() -> None:
    rows = [
        _row(ticker="BBCA", trigger_id="T_MOVE"),
        _row(ticker="BBCA", trigger_id="T_ANNOUNCE"),
        _row(ticker="BBCA", trigger_id="T_MACRO"),
    ]
    plan = plan_dispatch(rows, routing=ROUTING, day=DAY)
    dispatch = plan.tickers[0]
    assert dispatch.analysts == ()
    assert dispatch.escalated is True
    assert "A2" in dispatch.reason and "A4" in dispatch.reason and "A5" in dispatch.reason
    assert str(MAX_ANALYSTS_PER_TICKER) in dispatch.reason


def test_plan_dispatch_no_analyst_trigger_does_not_count_toward_cap() -> None:
    rows = [
        _row(ticker="BBCA", trigger_id="T_VALUE_DRY"),
        _row(ticker="BBCA", trigger_id="T_MOVE"),
    ]
    plan = plan_dispatch(rows, routing=ROUTING, day=DAY)
    dispatch = plan.tickers[0]
    assert dispatch.analysts == ("A2",)
    assert dispatch.escalated is False


def test_plan_dispatch_excludes_muted_triggers() -> None:
    rows = [_row(ticker="BBCA", trigger_id="T_RSI", muted=True)]
    plan = plan_dispatch(rows, routing=ROUTING, day=DAY)
    assert plan.tickers == ()


def test_plan_dispatch_empty_sequence_returns_empty_plan() -> None:
    plan = plan_dispatch([], routing=ROUTING, day=DAY)
    assert plan.tickers == ()
    assert plan.total_analyst_calls == 0


def test_plan_dispatch_no_io_with_in_memory_routing_file() -> None:
    # No fixture, no tmp_path, no filesystem or database access -- ROUTING is built entirely
    # in-memory above.
    rows = [_row(ticker="CBDK", trigger_id="T_FILING")]
    plan = plan_dispatch(rows, routing=ROUTING, day=DAY)
    assert plan.tickers[0].analysts == ("A4",)
