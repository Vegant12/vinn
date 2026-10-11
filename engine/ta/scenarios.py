"""engine/ta/scenarios.py -- TA-20 Tier 4 scenarios (SCN-01..SCN-04).

Condition and implication are closed enums; the only text is rendered from the fixed
SCENARIO_TEMPLATES table (D-24-02). Scenarios are technical conditions, never BUY/SELL
recommendations.
"""
from __future__ import annotations

from decimal import Decimal
from typing import Final

from engine.ta import params
from engine.ta import synth_rules as sr
from engine.ta.synth_evidence import nearest_above, nearest_below, zone_ref
from engine.ta.types import (
    SYNTH_SIDES,
    ReasonCode,
    Scenario,
    ScenarioCondition,
    ScenarioImplication,
    SynthSide,
    TimeframeEvidence,
    Trend,
)

_IMPLICATIONS: Final[dict[tuple[SynthSide, Trend], ScenarioImplication]] = {  # SCN-03
    ("bullish", "bullish"): "bullish_continuation_evidence_strengthens",
    ("bullish", "sideways"): "range_upside_break_evidence_strengthens",
    ("bullish", "bearish"): "bearish_structure_weakens",
    ("bearish", "bullish"): "bullish_structure_weakens",
    ("bearish", "sideways"): "range_downside_break_evidence_strengthens",
    ("bearish", "bearish"): "bearish_continuation_evidence_strengthens",
}


def render(
    condition: ScenarioCondition,
    implication: ScenarioImplication,
    *,
    price_low: Decimal,
    price_high: Decimal,
    vol_ratio_min: Decimal | None,
) -> str:
    """SCN-04: the only text source is the fixed template table, read at call time."""
    return sr.SCENARIO_TEMPLATES[(condition, implication)].format(  # SCN-04
        price_low=str(price_low),
        price_high=str(price_high),
        vol_ratio_min="" if vol_ratio_min is None else str(vol_ratio_min),
    )


def _unavailable(side: SynthSide, reason: ReasonCode) -> Scenario:
    return Scenario(side, "unavailable", reason, None, None, (), None, None, None, None)


def unavailable_scenarios(reason: ReasonCode) -> tuple[Scenario, ...]:
    """SCN-01: three unavailable scenarios, one per side, in SYNTH_SIDES order."""
    return tuple(_unavailable(side, reason) for side in SYNTH_SIDES)


def scenarios(daily: TimeframeEvidence) -> tuple[Scenario, ...]:
    """SCN-01..SCN-03: bullish, neutral, bearish; each available or carrying a reason code."""
    s = nearest_below(daily)
    r = nearest_above(daily)
    trend = daily.trend

    bullish: Scenario  # SCN-02
    if trend == "insufficient_data":
        bullish = _unavailable("bullish", "insufficient_trend_data")
    elif r is None:
        bullish = _unavailable("bullish", "no_resistance_zone")
    else:
        impl = _IMPLICATIONS[("bullish", trend)]
        cond: ScenarioCondition = "close_above_resistance_with_volume"
        vmin = params.BREAKOUT_VOL_RATIO_MIN
        bullish = Scenario(
            "bullish", "available", None, cond, impl, (zone_ref(r),),
            r.price_low, r.price_high, vmin,
            render(cond, impl, price_low=r.price_low, price_high=r.price_high, vol_ratio_min=vmin),
        )

    neutral: Scenario  # SCN-02
    if s is None or r is None:
        neutral = _unavailable("neutral", "no_range_zones")
    else:
        ncond: ScenarioCondition = "price_stays_between_support_and_resistance"
        nimpl: ScenarioImplication = "consolidation_continues"
        neutral = Scenario(
            "neutral", "available", None, ncond, nimpl, (zone_ref(s), zone_ref(r)),
            s.price_low, r.price_high, None,
            render(
                ncond, nimpl, price_low=s.price_low, price_high=r.price_high, vol_ratio_min=None
            ),
        )

    bearish: Scenario  # SCN-02
    if trend == "insufficient_data":
        bearish = _unavailable("bearish", "insufficient_trend_data")
    elif s is None:
        bearish = _unavailable("bearish", "no_support_zone")
    else:
        bimpl = _IMPLICATIONS[("bearish", trend)]
        bcond: ScenarioCondition = "close_below_support"
        bearish = Scenario(
            "bearish", "available", None, bcond, bimpl, (zone_ref(s),),
            s.price_low, s.price_high, None,
            render(
                bcond, bimpl, price_low=s.price_low, price_high=s.price_high, vol_ratio_min=None
            ),
        )

    return (bullish, neutral, bearish)  # SCN-01
