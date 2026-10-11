"""Phase 24 Tier 4 scenarios (SCN-01..SCN-04)."""
from __future__ import annotations

import itertools
from decimal import Decimal

import pytest

from engine.ta import params
from engine.ta import synth_rules as sr
from engine.ta.scenarios import render, scenarios, unavailable_scenarios
from engine.ta.synth_evidence import zone_ref
from engine.ta.types import SYNTH_SIDES, Trend
from engine.tests.synth_fixtures import mk_daily, mk_zone

CLOSE = 1000
SUP = mk_zone(940, 960, close=CLOSE)
RES = mk_zone(1100, 1120, close=CLOSE)
ZONE_SETS = {"none": (), "support": (SUP,), "resistance": (RES,), "both": (SUP, RES)}
TRENDS: tuple[Trend, ...] = ("bullish", "bearish", "sideways", "insufficient_data")


def _daily(zones_key: str, trend: Trend):  # type: ignore[no-untyped-def]
    return mk_daily(close=CLOSE, trend=trend, zones=ZONE_SETS[zones_key])


@pytest.mark.parametrize(("zk", "trend"), list(itertools.product(ZONE_SETS, TRENDS)))
def test_three_scenarios_always_in_order(zk: str, trend: Trend) -> None:
    """SCN-01: three scenarios, bullish/neutral/bearish, for every zone and trend combination."""
    out = scenarios(_daily(zk, trend))
    assert tuple(s.side for s in out) == SYNTH_SIDES


def test_bullish_uses_nearest_resistance_with_volume_floor() -> None:
    """SCN-02: bullish bounds are the nearest resistance and the volume floor is the param."""
    b = scenarios(_daily("both", "bullish"))[0]
    assert b.status == "available"
    assert b.condition == "close_above_resistance_with_volume"
    assert (b.price_low, b.price_high) == (RES.price_low, RES.price_high)
    assert b.vol_ratio_min == params.BREAKOUT_VOL_RATIO_MIN
    assert b.zone_refs == (zone_ref(RES),)


def test_bearish_uses_nearest_support_without_volume_floor() -> None:
    """SCN-02: bearish bounds are the nearest support, no volume floor."""
    b = scenarios(_daily("both", "bullish"))[2]
    assert b.condition == "close_below_support"
    assert (b.price_low, b.price_high) == (SUP.price_low, SUP.price_high)
    assert b.vol_ratio_min is None
    assert b.zone_refs == (zone_ref(SUP),)


def test_neutral_spans_support_to_resistance() -> None:
    """SCN-02: neutral bounds are (support.price_low, resistance.price_high) citing both."""
    n = scenarios(_daily("both", "sideways"))[1]
    assert n.status == "available"
    assert (n.price_low, n.price_high) == (SUP.price_low, RES.price_high)
    assert n.zone_refs == (zone_ref(SUP), zone_ref(RES))
    assert n.vol_ratio_min is None


def test_missing_zone_reason_codes() -> None:
    """SCN-02: unformable scenarios carry their reason code."""
    none = scenarios(_daily("none", "bullish"))
    assert [s.reason for s in none] == ["no_resistance_zone", "no_range_zones", "no_support_zone"]
    only_sup = scenarios(_daily("support", "bullish"))
    assert [s.status for s in only_sup] == ["unavailable", "unavailable", "available"]
    assert only_sup[1].reason == "no_range_zones"
    only_res = scenarios(_daily("resistance", "bullish"))
    assert [s.status for s in only_res] == ["available", "unavailable", "unavailable"]


@pytest.mark.parametrize(
    ("side_idx", "trend", "expected"),
    [
        (0, "bullish", "bullish_continuation_evidence_strengthens"),
        (0, "sideways", "range_upside_break_evidence_strengthens"),
        (0, "bearish", "bearish_structure_weakens"),
        (2, "bullish", "bullish_structure_weakens"),
        (2, "sideways", "range_downside_break_evidence_strengthens"),
        (2, "bearish", "bearish_continuation_evidence_strengthens"),
    ],
)
def test_implication_table(side_idx: int, trend: Trend, expected: str) -> None:
    """SCN-03: implication follows the trend exactly as the rule table."""
    assert scenarios(_daily("both", trend))[side_idx].implication == expected


def test_insufficient_trend_keeps_only_neutral() -> None:
    """SCN-03: insufficient_data blocks bullish and bearish even with zones; neutral stays."""
    b, n, r = scenarios(_daily("both", "insufficient_data"))
    assert b.reason == r.reason == "insufficient_trend_data"
    assert b.status == r.status == "unavailable"
    assert n.status == "available"


def test_worked_example_bullish_trend_with_resistance() -> None:
    """SCN-04: the brief's bullish-trend resistance example renders from the template."""
    b = scenarios(_daily("both", "bullish"))[0]
    expected = sr.SCENARIO_TEMPLATES[
        ("close_above_resistance_with_volume", "bullish_continuation_evidence_strengthens")
    ].format(
        price_low=str(RES.price_low), price_high=str(RES.price_high),
        vol_ratio_min=str(params.BREAKOUT_VOL_RATIO_MIN),
    )
    assert b.text == expected
    assert b.text is not None and b.text.startswith("If a daily close settles above")


def test_worked_example_sideways_range() -> None:
    """SCN-04: a sideways range with both zones gives consolidation_continues."""
    n = scenarios(_daily("both", "sideways"))[1]
    assert n.implication == "consolidation_continues"
    assert n.text is not None and n.text.startswith("While daily closes stay between")


def test_worked_example_bullish_trend_with_support() -> None:
    """SCN-04: bullish trend with support gives bearish scenario bullish_structure_weakens."""
    b = scenarios(_daily("support", "bullish"))[2]
    assert b.implication == "bullish_structure_weakens"


@pytest.mark.parametrize("zk", list(ZONE_SETS))
def test_text_equals_template(zk: str) -> None:
    """SCN-04: every available scenario's text equals its rendered template."""
    for s in scenarios(_daily(zk, "bullish")):
        if s.status != "available":
            assert s.text is None
            continue
        assert s.condition is not None and s.implication is not None
        assert s.price_low is not None and s.price_high is not None
        assert s.text == sr.SCENARIO_TEMPLATES[(s.condition, s.implication)].format(
            price_low=str(s.price_low), price_high=str(s.price_high),
            vol_ratio_min="" if s.vol_ratio_min is None else str(s.vol_ratio_min),
        )


def test_templates_read_at_call_time(monkeypatch: pytest.MonkeyPatch) -> None:
    """SCN-04: monkeypatching SCENARIO_TEMPLATES changes the rendered text."""
    key = ("close_below_support", "bullish_structure_weakens")
    patched = {**sr.SCENARIO_TEMPLATES, key: "X {price_low} Y {price_high}"}
    monkeypatch.setattr(sr, "SCENARIO_TEMPLATES", patched)
    assert render(
        *key, price_low=Decimal(1), price_high=Decimal(2), vol_ratio_min=None
    ) == "X 1 Y 2"
    assert scenarios(_daily("support", "bullish"))[2].text == (
        f"X {SUP.price_low} Y {SUP.price_high}"
    )


def test_unavailable_scenarios_reason() -> None:
    """SCN-01: unavailable_scenarios returns three unavailable scenarios with that reason."""
    out = unavailable_scenarios("no_daily_evidence")
    assert tuple(s.side for s in out) == SYNTH_SIDES
    assert all(s.status == "unavailable" and s.reason == "no_daily_evidence" for s in out)
