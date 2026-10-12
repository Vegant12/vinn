"""engine/ta/synthesis.py -- TA-19..TA-22 Tier 4 assembler. Pure: composes setups (setups.py),
zones (synth_zones.py), risk factors, scenarios (scenarios.py) and components (components.py) from
the daily Tier 1-3 evidence and the Tier 1 alignment. Evidence only, never a rating, an order or a
size; nothing is persisted (D-21-01).
"""
from __future__ import annotations

import datetime as dt
from collections.abc import Sequence

from engine.ta.components import components, unavailable_components
from engine.ta.scenarios import scenarios, unavailable_scenarios
from engine.ta.setups import activations, risk_factors
from engine.ta.synth_evidence import Activation, bar_dates_match, daily_evidence
from engine.ta.synth_zones import setup_zones
from engine.ta.types import Alignment, Setup, SynthesisSet, TimeframeEvidence


def synthesize(
    timeframes: Sequence[TimeframeEvidence],
    alignment: Alignment,
    *,
    bar_dates: Sequence[dt.date],
) -> SynthesisSet:
    daily = daily_evidence(timeframes)
    if daily is None:
        return SynthesisSet(
            "daily", "unavailable", "no_daily_evidence", (),
            unavailable_scenarios("no_daily_evidence"), unavailable_components(),
        )
    if not bar_dates_match(daily, bar_dates):
        return SynthesisSet(  # SYN-01: degrade, never discard the Tier 1-3 evidence
            "daily", "unavailable", "bar_dates_mismatch", (),
            unavailable_scenarios("bar_dates_mismatch"), unavailable_components(),
        )
    acts = activations(daily, bar_dates)
    built = tuple(_setup(i == 0, a, daily, alignment) for i, a in enumerate(acts))
    return SynthesisSet(
        "daily", "available", None, built, scenarios(daily),
        components(daily, alignment, bar_dates),
    )


def _setup(
    primary: bool, act: Activation, daily: TimeframeEvidence, alignment: Alignment
) -> Setup:
    zones = setup_zones(act, daily)
    return Setup(
        type=act.type,
        side=act.side,
        primary=primary,
        activated_on=act.activated_on,
        evidence=act.evidence,
        risk_factors=risk_factors(daily, alignment, act.side),
        entry_zone=zones.entry,
        target_zones=zones.targets,
        invalidation_zone=zones.invalidation,
        zone_distance_ratio=zones.ratio,
        zone_distance_ratio_reason=zones.ratio_reason,
    )
