"""engine/ta/synth_zones.py -- TA-21 Tier 4 zones (ZON-01..ZON-09). Entry, target and
invalidation zones reuse Tier 1 bounds verbatim (D-24-07): no ATR padding, no new tunable,
never a single price. zone_distance_ratio is descriptive only (D-24-08)."""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

from engine.ta import params
from engine.ta.synth_evidence import (
    Activation,
    latest_swing,
    nearest_above,
    nearest_below,
    trigger_ref,
    zone_ref,
)
from engine.ta.types import (
    PULLBACK_SETUPS,
    BreakoutTrigger,
    ReasonCode,
    SetupZone,
    TimeframeEvidence,
    Zone,
    ZoneLabel,
    ZoneRef,
    ZoneRole,
)


def _close(daily: TimeframeEvidence) -> Decimal:
    if daily.close is None:
        raise ValueError("ZON-08: zones need a daily close")
    return daily.close


def distances(
    price_low: Decimal, price_high: Decimal, *, close: Decimal, atr: Decimal | None
) -> tuple[Decimal, Decimal | None]:
    """ZON-08: signed percent and ATR-multiple distance from the close (ZONE-07)."""
    q = Decimal(1).scaleb(-params.RATIO_QUANT_DP)  # ZON-08
    if price_high < close:
        num = price_high - close
    elif price_low > close:
        num = price_low - close
    else:
        num = Decimal(0)
    pct = (num / close * 100).quantize(q)
    atr_d = (num / atr).quantize(q) if atr else None
    return pct, atr_d


def zone_at_price(daily: TimeframeEvidence, price: Decimal) -> Zone | None:
    """ZON-02: the Tier 1 zone containing a single price (bounds inclusive), lowest first."""
    hits = [z for z in daily.zones if z.price_low <= price <= z.price_high]  # ZON-02
    return min(hits, key=lambda z: z.price_low) if hits else None


def _available(
    role: ZoneRole,
    label: ZoneLabel,
    refs: tuple[ZoneRef, ...],
    low: Decimal,
    high: Decimal,
    daily: TimeframeEvidence,
) -> SetupZone:
    pct, atr = distances(low, high, close=_close(daily), atr=daily.atr14)  # ZON-01
    return SetupZone(role, label, "available", None, refs, low, high, pct, atr)


def _unavailable(role: ZoneRole, label: ZoneLabel | None, reason: ReasonCode) -> SetupZone:
    return SetupZone(role, label, "unavailable", reason, (), None, None, None, None)  # ZON-01


def _from_zone(role: ZoneRole, label: ZoneLabel, z: Zone, daily: TimeframeEvidence) -> SetupZone:
    return _available(role, label, (zone_ref(z),), z.price_low, z.price_high, daily)


def _from_trigger(
    role: ZoneRole, label: ZoneLabel, t: BreakoutTrigger, daily: TimeframeEvidence
) -> SetupZone:
    return _available(role, label, (trigger_ref(t),), t.zone_low, t.zone_high, daily)


def _at_price(
    label: ZoneLabel, price: Decimal, daily: TimeframeEvidence
) -> SetupZone:
    z = zone_at_price(daily, price)  # ZON-02
    if z is None:
        return _unavailable("invalidation_zone", label, "no_zone_at_level")
    return _from_zone("invalidation_zone", label, z, daily)


def _swing_invalidation(
    daily: TimeframeEvidence, *, bullish: bool, labels: Sequence[str] | None
) -> SetupZone:
    kind = "low" if bullish else "high"
    swing = latest_swing(
        daily, kind=kind, labels=tuple(labels) if labels is not None else None  # type: ignore[arg-type]
    )
    if swing is None:
        return _unavailable("invalidation_zone", "last_pivot", "no_qualifying_swing")
    return _at_price("last_pivot", swing.price, daily)


def invalidation_zone(act: Activation, daily: TimeframeEvidence) -> SetupZone:
    """ZON-03: every setup type has a defined invalidation source, or it is unavailable."""
    role: ZoneRole = "invalidation_zone"
    t = act.type
    if t in ("failed_breakout", "failed_breakdown", "bullish_breakout", "bearish_breakdown"):
        if act.trigger is None:  # ZON-03
            return _unavailable(role, "broken_level", "no_invalidation")
        return _from_trigger(role, "broken_level", act.trigger, daily)
    if t in ("bullish_reversal", "bearish_reversal"):
        if act.pattern_activated and act.pattern is not None:
            side = act.pattern.confirmed_side
            lv = next(
                (
                    lv
                    for lv in act.pattern.levels
                    if lv.role == "invalidation" and lv.side == side
                ),
                None,
            )
            if lv is None:  # ZON-03
                return _unavailable(role, "pattern_boundary", "no_zone_at_level")
            z = zone_at_price(daily, lv.price)  # ZON-02
            if z is None:
                return _unavailable(role, "pattern_boundary", "no_zone_at_level")
            return _from_zone(role, "pattern_boundary", z, daily)
        return _swing_invalidation(daily, bullish=t == "bullish_reversal", labels=None)
    if t == "trend_continuation":
        bullish = act.side == "bullish"
        return _swing_invalidation(daily, bullish=bullish, labels=("HL",) if bullish else ("LH",))
    if t in PULLBACK_SETUPS:
        if act.zone is not None:  # ZON-03
            return _from_zone(role, "level", act.zone, daily)
        if act.trigger is not None:
            return _from_trigger(role, "level", act.trigger, daily)
        return _unavailable(role, "level", "no_invalidation")
    # range_bound
    if len(act.range_zones) != 2:  # ZON-03
        return _unavailable(role, "range_bounds", "no_invalidation")
    support, resistance = act.range_zones
    return _available(
        role, "range_bounds", (zone_ref(support), zone_ref(resistance)),
        support.price_low, resistance.price_high, daily,
    )


def entry_zone(act: Activation, daily: TimeframeEvidence, invalidation: SetupZone) -> SetupZone:
    """ZON-05: only pullbacks have an entry zone; ZON-04: none without an invalidation."""
    role: ZoneRole = "entry_zone"
    if act.type not in PULLBACK_SETUPS:  # ZON-05
        return _unavailable(role, None, "not_defined_for_setup")
    if invalidation.status != "available":  # ZON-04
        return _unavailable(role, "level", "no_invalidation")
    if act.zone is not None:
        return _from_zone(role, "level", act.zone, daily)
    if act.trigger is not None:
        return _from_trigger(role, "level", act.trigger, daily)
    return _unavailable(role, "level", "no_invalidation")


def target_zones(
    act: Activation, daily: TimeframeEvidence, invalidation: SetupZone
) -> tuple[SetupZone, ...]:
    """ZON-06 next level, ZON-07 measured move, ZON-04 nothing without an invalidation."""
    role: ZoneRole = "target_zone"
    out: list[SetupZone] = []
    if invalidation.status != "available":  # ZON-04
        out.append(_unavailable(role, "next_level", "no_invalidation"))
    elif act.side == "neutral":  # ZON-06
        out.append(_unavailable(role, "next_level", "not_defined_for_setup"))
    else:
        z = nearest_above(daily) if act.side == "bullish" else nearest_below(daily)  # ZON-06
        if z is None:
            out.append(_unavailable(role, "next_level", "no_zone_beyond_price"))
        else:
            out.append(_from_zone(role, "next_level", z, daily))
    pat = act.pattern
    if pat is not None:
        if invalidation.status != "available":  # ZON-04
            out.append(_unavailable(role, "measured_move", "no_invalidation"))
        else:
            side = pat.confirmed_side
            level = next(
                (
                    lv
                    for lv in pat.levels
                    if lv.role in ("breakout", "neckline") and lv.side == side
                ),
                None,
            )
            if level is None:  # ZON-07
                out.append(_unavailable(role, "measured_move", "no_zone_at_projection"))
            else:
                h = pat.candidate.height
                projection = level.price + h if side == "up" else level.price - h  # ZON-07
                z = zone_at_price(daily, projection)
                if z is None:
                    out.append(_unavailable(role, "measured_move", "no_zone_at_projection"))
                else:
                    close = _close(daily)
                    beyond = z.price_low > close if side == "up" else z.price_high < close  # ZON-07
                    if not beyond:
                        why: ReasonCode = "projection_not_beyond_price"
                        out.append(_unavailable(role, "measured_move", why))
                    elif out[0].status == "available" and out[0].refs == (zone_ref(z),):  # ZON-07
                        why = "projection_zone_is_next_level"
                        out.append(_unavailable(role, "measured_move", why))
                    else:
                        out.append(_from_zone(role, "measured_move", z, daily))
    return tuple(out)


def distance_ratio(
    targets: Sequence[SetupZone], invalidation: SetupZone
) -> Decimal | None:
    """ZON-09: descriptive |target distance| / |invalidation distance|, never a sizing input."""
    if invalidation.status != "available" or invalidation.distance_pct is None:
        return None
    first = next((t for t in targets if t.status == "available"), None)
    if first is None or first.distance_pct is None or invalidation.distance_pct == 0:
        return None
    q = Decimal(1).scaleb(-params.RATIO_QUANT_DP)  # ZON-09
    return (abs(first.distance_pct) / abs(invalidation.distance_pct)).quantize(q)


def distance_ratio_reason(
    targets: Sequence[SetupZone], invalidation: SetupZone
) -> ReasonCode | None:
    """ZON-09: why zone_distance_ratio is unavailable; None when it is available."""
    if invalidation.status != "available" or invalidation.distance_pct is None:
        return "no_invalidation"  # ZON-09
    if invalidation.distance_pct == 0:
        return "close_inside_invalidation_zone"  # ZON-09
    if not any(t.status == "available" for t in targets):
        first = targets[0].reason if targets else None
        return first if first is not None else "no_zone_beyond_price"
    return None


@dataclass(frozen=True)
class SetupZones:
    entry: SetupZone
    targets: tuple[SetupZone, ...]
    invalidation: SetupZone
    ratio: Decimal | None
    ratio_reason: ReasonCode | None


def setup_zones(act: Activation, daily: TimeframeEvidence) -> SetupZones:
    inv = invalidation_zone(act, daily)
    targets = target_zones(act, daily, inv)
    return SetupZones(
        entry_zone(act, daily, inv), targets, inv,
        distance_ratio(targets, inv), distance_ratio_reason(targets, inv),
    )


__all__ = [
    "SetupZones", "distance_ratio", "distance_ratio_reason", "distances", "entry_zone",
    "invalidation_zone",
    "setup_zones", "target_zones", "zone_at_price",
]
