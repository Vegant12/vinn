"""IND-08 / D-06 / D-07: quarterly de-cumulation golden and unit tests.

The fixture is real data captured by scripts/capture_decumulation_fixture.py.
"""

from __future__ import annotations

import copy
import importlib.util
import json
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from engine.compute.ratios import (
    MISSING_PERIOD_PREFIX,
    QUARTER_ADJACENCY,
    DiscreteQuarter,
    decumulate_payloads,
)
from engine.etl.financial_items import (
    BANK_ITEMS,
    COMMON_ITEMS,
    FLOW_STATEMENTS,
    GENERAL_ITEMS,
    flow_item_keys,
)
from engine.etl.financials import period_label

REPO_ROOT = Path(__file__).resolve().parents[2]
FIXTURE = REPO_ROOT / "engine" / "tests" / "fixtures" / "decumulation_bbca_bbri.json"

Payloads = dict[str, dict[str, dict[str, object]]]


def _payloads(ticker: str) -> Payloads:
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    out: Payloads = {}
    for year, periods in data["filings"][ticker].items():
        for periode, filing in periods.items():
            out[period_label(int(year), periode)] = filing["payload"]
    return out


def _d(q: DiscreteQuarter, key: str) -> Decimal:
    assert q.payload is not None
    return Decimal(str(q.payload[key]["value"]))


def test_quarter_adjacency_constant() -> None:
    assert QUARTER_ADJACENCY == {1: ("Q1", None), 2: ("Q2", "Q1"), 3: ("Q3", "Q2"), 4: ("FY", "Q3")}
    assert MISSING_PERIOD_PREFIX == "missing_period:"


@pytest.mark.parametrize("ticker", ["BBCA", "BBRI"])
def test_golden_identity_2025(ticker: str) -> None:
    payloads = _payloads(ticker)
    result = decumulate_payloads(payloads)
    checked: list[str] = []
    for key in sorted(flow_item_keys()):
        vals = [
            payloads[p].get(key, {}).get("value") for p in ("2025Q1", "2025Q2", "2025Q3", "2025FY")
        ]
        if any(v is None for v in vals):
            continue
        tw1, tw2, tw3, fy = (Decimal(str(v)) for v in vals)
        assert tw1 + (tw2 - tw1) + (tw3 - tw2) + (fy - tw3) == fy
        total = sum((_d(result[f"2025Q{n}"], key) for n in (1, 2, 3, 4)), Decimal(0))
        assert total == fy
        checked.append(key)
    assert "interest_income" in checked
    assert "interest_expense" in checked


def test_bbca_interest_income_discrete() -> None:
    res = decumulate_payloads(_payloads("BBCA"))
    got = [_d(res[f"2025Q{n}"], "interest_income") for n in (1, 2, 3, 4)]
    assert got == [
        Decimal("24366718000000"),
        Decimal("24947246000000"),
        Decimal("24671504000000"),
        Decimal("24927184000000"),
    ]


@pytest.mark.parametrize("ticker", ["BBCA", "BBRI"])
def test_2024_gap_is_named_not_guessed(ticker: str) -> None:
    res = decumulate_payloads(_payloads(ticker))
    assert res["2024Q1"].payload is None
    assert res["2024Q1"].missing_periods == ("missing_period:2024Q1",)
    assert res["2024Q2"].payload is None
    assert res["2024Q2"].missing_periods == ("missing_period:2024Q1",)
    assert res["2024Q3"].payload is not None
    assert res["2024Q4"].payload is not None


@pytest.mark.parametrize("ticker", ["BBCA", "BBRI"])
def test_instant_opening_balances(ticker: str) -> None:
    p = _payloads(ticker)
    res = decumulate_payloads(p)
    key = "loans_third_parties"

    def pv(period: str) -> object:
        q = res[period].payload
        assert q is not None
        return q[key]["prior_value"]

    def v(period: str) -> object:
        q = res[period].payload
        assert q is not None
        return q[key]["value"]

    assert pv("2025Q1") == p["2024FY"][key]["value"]
    assert pv("2025Q2") == p["2025Q1"][key]["value"]
    assert pv("2025Q3") == p["2025Q2"][key]["value"]
    assert v("2025Q4") == p["2025FY"][key]["value"]
    assert pv("2025Q4") == p["2025Q3"][key]["value"]


def test_q1_instant_without_prior_fy_has_none_prior() -> None:
    payloads: Payloads = {
        "2025Q1": {"loans_third_parties": {"value": "10", "prior_value": "99"}},
    }
    res = decumulate_payloads(payloads, flow_keys=frozenset({"interest_income"}))
    q = res["2025Q1"].payload
    assert q is not None
    assert q["loans_third_parties"] == {"value": "10", "prior_value": None}


def test_synthetic_flow_semantics() -> None:
    flow = frozenset({"a", "b", "c", "d"})
    payloads: Payloads = {
        "2025Q1": {
            "a": {"value": "3", "prior_value": "777"},
            "c": {"value": None, "prior_value": "777"},
            "d": {"value": "5", "prior_value": None},
        },
        "2025Q2": {
            "a": {"value": "10", "prior_value": "888"},
            "b": {"value": "4", "prior_value": None},
            "c": {"value": None, "prior_value": None},
            "d": {"value": None, "prior_value": None},
        },
    }
    res = decumulate_payloads(payloads, flow_keys=flow)
    q2 = res["2025Q2"].payload
    assert q2 is not None
    assert "b" not in q2  # absent in tw1 -> omitted (a gap evaluate_ratio names)
    assert q2["a"] == {"value": "7", "prior_value": None}
    assert q2["c"] == {"value": None, "prior_value": None}
    assert q2["d"] == {"value": "-5", "prior_value": None}  # nil counts as 0, no clamp
    q1 = res["2025Q1"].payload
    assert q1 is not None
    assert q1["a"]["prior_value"] is None


def test_fy_only_year_all_gaps() -> None:
    res = decumulate_payloads({"2023FY": {"interest_income": {"value": "1"}}})
    assert [res[f"2023Q{n}"].payload for n in (1, 2, 3)] == [None, None, None]
    assert res["2023Q1"].missing_periods == ("missing_period:2023Q1",)
    assert res["2023Q2"].missing_periods == ("missing_period:2023Q1", "missing_period:2023Q2")
    assert res["2023Q3"].missing_periods == ("missing_period:2023Q2", "missing_period:2023Q3")
    assert res["2023Q4"].payload is None
    assert res["2023Q4"].missing_periods == ("missing_period:2023Q3",)


def test_flow_item_keys_classification() -> None:
    keys = flow_item_keys()
    assert {"interest_income", "interest_expense", "loan_impairment_charge"} <= keys
    assert "loans_third_parties" not in keys
    statements: dict[str, set[str]] = {}
    for item in (*COMMON_ITEMS, *BANK_ITEMS, *GENERAL_ITEMS):
        statements.setdefault(item.item_key, set()).add(
            "flow" if item.statement in FLOW_STATEMENTS else "instant"
        )
    assert all(len(kinds) == 1 for kinds in statements.values())


def test_input_not_mutated() -> None:
    payloads: Any = _payloads("BBCA")
    before = copy.deepcopy(payloads)
    decumulate_payloads(payloads)
    assert payloads == before


def _load_script() -> Any:
    spec = importlib.util.spec_from_file_location(
        "capture_decumulation_fixture", REPO_ROOT / "scripts" / "capture_decumulation_fixture.py"
    )
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.mark.skipif(
    not (REPO_ROOT / "var" / "raw" / "BBCA_2025_audit.zip").exists(),
    reason="var/raw not present (gitignored)",
)
def test_fixture_matches_var_raw_extraction() -> None:
    mod = _load_script()
    assert mod.render(mod.build_fixture(REPO_ROOT / "var" / "raw")) == mod.FIXTURE_PATH.read_text(
        encoding="utf-8"
    )
