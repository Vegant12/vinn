"""engine/ta/components.py -- TA-22 decomposed Tier 4 components (CMP-01..CMP-07).

A composite technical evidence score is deliberately not shipped (D-24-15): eight ordinal
readings with their evidence references, never summed, weighted or ranked. Conflicts are
counted, never resolved (CFL-01).
"""
from __future__ import annotations

import datetime as dt
from collections.abc import Collection, Sequence

from engine.ta import confirm_params as cp
from engine.ta import params
from engine.ta.synth_evidence import (
    breakout_volume_for,
    contested_zones,
    live_breakout,
    live_patterns,
    nearest_above,
    nearest_below,
    ref_alignment,
    ref_break,
    ref_breakout,
    ref_breakout_volume,
    ref_conflict,
    ref_divergence,
    ref_momentum,
    ref_pattern,
    ref_trend,
    ref_trend_volume,
    ref_zone,
)
from engine.ta.types import (
    COMPONENT_NAMES,
    Alignment,
    ComponentName,
    ComponentReading,
    EvidenceComponent,
    EvidenceRef,
    TimeframeEvidence,
    Zone,
)


def _sides_reading(sides: Collection[str]) -> ComponentReading:
    """Callers map up to bullish and down to bearish; both present is mixed, none neutral."""
    s = set(sides)
    if s == {"bullish"}:
        return "bullish"
    if s == {"bearish"}:
        return "bearish"
    if s:
        return "mixed"
    return "neutral"


def _unavailable(name: ComponentName) -> EvidenceComponent:
    return EvidenceComponent(name, "unavailable", ())


def _trend_structure(daily: TimeframeEvidence) -> EvidenceComponent:  # CMP-02
    trend = daily.trend
    if trend == "insufficient_data":
        return _unavailable("trend_structure")
    reading: ComponentReading = "neutral" if trend == "sideways" else trend
    refs: list[EvidenceRef] = [ref_trend(daily)]
    if daily.last_break is not None:
        refs.append(ref_break(daily.last_break))
    return EvidenceComponent("trend_structure", reading, tuple(refs))


def _pattern(
    daily: TimeframeEvidence, bar_dates: Sequence[dt.date]
) -> EvidenceComponent:  # CMP-02
    if daily.patterns is None:
        return _unavailable("pattern")
    up = live_patterns(daily, bar_dates, "up")
    down = live_patterns(daily, bar_dates, "down")
    sides = [s for s, found in (("bullish", up), ("bearish", down)) if found]
    refs = tuple(ref_pattern(p) for p in (*up, *down))
    return EvidenceComponent("pattern", _sides_reading(sides), refs)


def _divergence(daily: TimeframeEvidence) -> EvidenceComponent:  # CMP-02
    if daily.confirmation is None:
        return _unavailable("divergence")
    live = [d for d in daily.confirmation.divergences if d.live]
    sides = {d.fact.kind for d in live}
    refs = tuple(ref_divergence(d) for d in live)
    return EvidenceComponent("divergence", _sides_reading(sides), refs)


def _volume(daily: TimeframeEvidence) -> EvidenceComponent:  # CMP-03
    conf = daily.confirmation
    if conf is None:
        return _unavailable("volume_confirmation")
    up = live_breakout(daily, "breakout")
    down = live_breakout(daily, "breakdown")
    event = None
    if up is not None and down is not None:
        event = up if up.trigger.trigger_date >= down.trigger.trigger_date else down
    else:
        event = up or down
    if event is not None:
        v = breakout_volume_for(daily, event.trigger)
        if v is None or v.quality == "unavailable":
            return _unavailable("volume_confirmation")
        refs = (ref_breakout(event), ref_breakout_volume(v))
        if v.quality == "weak":
            return EvidenceComponent("volume_confirmation", "neutral", refs)
        side: ComponentReading = "bullish" if event.trigger.direction == "breakout" else "bearish"
        return EvidenceComponent("volume_confirmation", side, refs)
    tv = conf.volume.trend
    if tv is None or tv.label == "unavailable":
        return _unavailable("volume_confirmation")
    reading: ComponentReading
    if tv.label == "volume_supports_trend":
        if daily.trend == "bullish":
            reading = "bullish"
        elif daily.trend == "bearish":
            reading = "bearish"
        else:
            reading = "neutral"
    elif tv.label == "volume_diverges_from_trend":
        reading = "mixed"
    else:
        reading = "neutral"
    return EvidenceComponent("volume_confirmation", reading, (ref_trend_volume(daily, tv),))


def _momentum(daily: TimeframeEvidence) -> EvidenceComponent:  # CMP-04
    if daily.confirmation is None:
        return _unavailable("momentum")
    m = daily.confirmation.momentum
    if m.rsi14 is None or m.macd_hist is None or m.rsi14_change is None:
        return _unavailable("momentum")
    n = cp.per_timeframe("MOMENTUM_SLOPE_BARS", "daily")
    reading: ComponentReading = "neutral"
    if m.hist_rising_bars >= n and m.rsi14_change > 0:
        reading = "bullish"
    elif m.hist_falling_bars >= n and m.rsi14_change < 0:
        reading = "bearish"
    return EvidenceComponent("momentum", reading, (ref_momentum(daily),))


def _support_resistance(daily: TimeframeEvidence) -> EvidenceComponent:  # CMP-05
    inside = contested_zones(daily)
    if inside:
        return EvidenceComponent(
            "support_resistance", "mixed", tuple(ref_zone(z) for z in inside)
        )
    if daily.atr14 is None or daily.atr14 == 0:
        return _unavailable("support_resistance")
    near = params.MTF_NEAR_ATR
    sup: Zone | None = nearest_below(daily)
    res: Zone | None = nearest_above(daily)
    sup_near = sup is not None and sup.distance_atr is not None and sup.distance_atr >= -near
    res_near = res is not None and res.distance_atr is not None and res.distance_atr <= near
    considered = tuple(ref_zone(z) for z in (sup, res) if z is not None)
    if sup_near and res_near:
        reading: ComponentReading = "mixed"
    elif sup_near:
        reading = "bullish"
    elif res_near:
        reading = "bearish"
    else:
        reading = "neutral"
    return EvidenceComponent("support_resistance", reading, considered)


def _alignment(alignment: Alignment) -> EvidenceComponent:  # CMP-06
    label = alignment.label
    reading: ComponentReading
    if label == "aligned_bullish":
        reading = "bullish"
    elif label == "aligned_bearish":
        reading = "bearish"
    elif label in ("insufficient_higher_timeframe", "insufficient_data"):
        reading = "unavailable"
    else:
        reading = "mixed"
    return EvidenceComponent("multi_timeframe_alignment", reading, (ref_alignment(alignment),))


def _conflicts_component(daily: TimeframeEvidence) -> EvidenceComponent:  # CMP-07
    if daily.confirmation is None:
        return _unavailable("conflicts")
    listed = daily.confirmation.conflicts
    refs = tuple(ref_conflict(c) for c in listed)
    return EvidenceComponent("conflicts", "listed" if len(listed) >= 1 else "none_listed", refs)


def components(
    daily: TimeframeEvidence, alignment: Alignment, bar_dates: Sequence[dt.date]
) -> tuple[EvidenceComponent, ...]:  # CMP-01
    """Eight readings in COMPONENT_NAMES order; nothing combines them."""
    return (
        _trend_structure(daily),
        _pattern(daily, bar_dates),
        _volume(daily),
        _momentum(daily),
        _support_resistance(daily),
        _divergence(daily),
        _alignment(alignment),
        _conflicts_component(daily),
    )


def unavailable_components() -> tuple[EvidenceComponent, ...]:  # CMP-01
    return tuple(_unavailable(n) for n in COMPONENT_NAMES)
