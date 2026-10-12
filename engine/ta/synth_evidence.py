"""engine/ta/synth_evidence.py -- TA-19 Tier 4 evidence layer (SYN-01..SYN-05).

Pure functions over Tier 1-3 outputs: the daily view, liveness, references and the Activation
contract between setups.py and synth_zones.py. Reads, never recomputes; never imports the
conflicts module (CFL-01).
"""
from __future__ import annotations

import datetime as dt
from collections.abc import Sequence
from dataclasses import dataclass

from engine.ta import confirm_params as cp
from engine.ta import params
from engine.ta import synth_params as sp
from engine.ta.types import (
    PATTERN_FAMILIES,
    SETUP_FIXED_SIDES,
    TIMEFRAMES,
    Alignment,
    BreakoutDirection,
    BreakoutEvent,
    BreakoutTrigger,
    BreakoutVolume,
    Conflict,
    Direction,
    DivergenceEvent,
    EvidenceRef,
    FailedBreakout,
    FailedMove,
    LabeledSwing,
    LevelSide,
    PatternEvent,
    PatternFamily,
    PivotKind,
    SetupType,
    StructureEvent,
    StructureEventType,
    SwingLabel,
    SynthSide,
    TimeframeEvidence,
    TrendVolume,
    Zone,
    ZoneRef,
)


# ---------------------------------------------------------------------------------------------
# SYN-01 daily view
# ---------------------------------------------------------------------------------------------
def daily_evidence(timeframes: Sequence[TimeframeEvidence]) -> TimeframeEvidence | None:
    if tuple(t.timeframe for t in timeframes) != TIMEFRAMES:
        raise ValueError("SYN-01: timeframes must be in TIMEFRAMES order")
    daily = timeframes[0]
    if daily.state.status == "no_closed_bars" or daily.close is None:  # SYN-01
        return None
    return daily


def bar_dates_match(daily: TimeframeEvidence, bar_dates: Sequence[dt.date]) -> bool:
    return bool(bar_dates) and bar_dates[-1] == daily.state.as_of_bar


# ---------------------------------------------------------------------------------------------
# SYN-02..04 liveness
# ---------------------------------------------------------------------------------------------
def is_recent(bar_dates: Sequence[dt.date], on: dt.date, window: int) -> bool:
    """True when `on` is one of the last `window` bar dates, the as-of bar included."""
    return window > 0 and on in bar_dates[-window:]


def live_breakout(
    daily: TimeframeEvidence, direction: BreakoutDirection
) -> BreakoutEvent | None:
    close = daily.close
    if close is None:
        return None
    horizon = params.FOLLOW_THROUGH_BARS + params.RETEST_WINDOW_BARS
    live: list[BreakoutEvent] = []
    for e in daily.breakouts:  # SYN-02
        t = e.trigger
        if t.direction != direction or e.status not in ("developing", "confirmed", "weak"):
            continue
        if e.bars_observed > horizon:
            continue
        if (close > t.edge) if direction == "breakout" else (close < t.edge):
            live.append(e)
    if not live:
        return None
    return max(live, key=lambda e: e.trigger.trigger_date)


def live_patterns(
    daily: TimeframeEvidence,
    bar_dates: Sequence[dt.date],
    side: LevelSide,
    families: Sequence[PatternFamily] | None = None,
) -> tuple[PatternEvent, ...]:
    if daily.patterns is None:
        return ()
    out = [
        p
        for p in daily.patterns.events
        if p.status == "confirmed"  # SYN-03
        and p.confirmed_on is not None
        and is_recent(bar_dates, p.confirmed_on, sp.SETUP_LIVE_BARS)
        and p.confirmed_side == side
        and (families is None or p.candidate.family in families)
    ]

    def key(p: PatternEvent) -> tuple[int, int]:
        on = p.confirmed_on or dt.date.min  # SYN-03: filtered above; explicit, survives python -O
        return (-on.toordinal(), PATTERN_FAMILIES.index(p.candidate.family))

    return tuple(sorted(out, key=key))


def live_break(
    daily: TimeframeEvidence,
    bar_dates: Sequence[dt.date],
    type_: StructureEventType,
    direction: Direction,
) -> StructureEvent | None:
    e = daily.last_break
    if e is None:
        return None
    if (  # SYN-03
        e.type == type_
        and e.direction == direction
        and is_recent(bar_dates, e.broken_on, sp.SETUP_LIVE_BARS)
    ):
        return e
    return None


def live_failure(
    daily: TimeframeEvidence, bar_dates: Sequence[dt.date], move: FailedMove
) -> FailedBreakout | None:
    close = daily.close
    if daily.confirmation is None or close is None:
        return None
    window = cp.per_timeframe("FAILED_MOVE_LIVE_BARS", "daily")
    live: list[FailedBreakout] = []
    for f in daily.confirmation.failures:  # SYN-04
        if f.move != move or not is_recent(bar_dates, f.failed_on, window):
            continue
        edge = f.trigger.edge
        if (close <= edge) if move == "failed_breakout" else (close >= edge):
            live.append(f)
    if not live:
        return None
    return max(live, key=lambda f: f.failed_on)


# ---------------------------------------------------------------------------------------------
# Zone and swing helpers
# ---------------------------------------------------------------------------------------------
def nearest_above(daily: TimeframeEvidence) -> Zone | None:
    close = daily.close
    if close is None:
        return None
    above = [z for z in daily.zones if z.price_low > close]
    return min(above, key=lambda z: z.price_low) if above else None


def nearest_below(daily: TimeframeEvidence) -> Zone | None:
    close = daily.close
    if close is None:
        return None
    below = [z for z in daily.zones if z.price_high < close]
    return max(below, key=lambda z: z.price_high) if below else None


def contested_zones(daily: TimeframeEvidence) -> tuple[Zone, ...]:
    close = daily.close
    if close is None:
        return ()
    inside = [z for z in daily.zones if z.price_low <= close <= z.price_high]
    return tuple(sorted(inside, key=lambda z: (z.price_low, z.price_high)))


def latest_swing(
    daily: TimeframeEvidence,
    *,
    kind: PivotKind,
    labels: Sequence[SwingLabel] | None = None,
) -> LabeledSwing | None:
    cands = [
        s
        for s in daily.swings
        if s.kind == kind and (labels is None or s.label in labels)
    ]
    if not cands:
        return None
    return max(cands, key=lambda s: (s.confirmed_date, s.formed_on))


def breakout_volume_for(
    daily: TimeframeEvidence, trigger: BreakoutTrigger
) -> BreakoutVolume | None:
    if daily.confirmation is None:
        return None
    for v in daily.confirmation.volume.breakouts:
        if v.trigger == trigger:
            return v
    return None


# ---------------------------------------------------------------------------------------------
# SYN-05 references
# ---------------------------------------------------------------------------------------------
def ref_trend(daily: TimeframeEvidence) -> EvidenceRef:
    dates = (daily.state.as_of_bar,) if daily.state.as_of_bar else ()
    return EvidenceRef("trend", "daily", daily.trend, dates, ())


def ref_break(e: StructureEvent) -> EvidenceRef:
    return EvidenceRef("structure_event", e.timeframe, e.type, (e.broken_on,), (e.level_price,))


def ref_swing(s: LabeledSwing) -> EvidenceRef:
    name = s.label if s.label is not None else s.kind
    return EvidenceRef("swing", s.timeframe, name, (s.confirmed_date,), (s.price,))


def ref_zone(z: Zone) -> EvidenceRef:
    return EvidenceRef("zone", z.timeframe, z.type, (), (z.price_low, z.price_high))


def ref_breakout(e: BreakoutEvent) -> EvidenceRef:
    t = e.trigger
    return EvidenceRef(
        "breakout", t.timeframe, t.direction, (t.trigger_date,), (t.zone_low, t.zone_high)
    )


def ref_breakout_volume(v: BreakoutVolume) -> EvidenceRef:
    t = v.trigger
    return EvidenceRef(
        "breakout_volume", t.timeframe, v.quality, (t.trigger_date,), (t.zone_low, t.zone_high)
    )


def ref_trend_volume(daily: TimeframeEvidence, tv: TrendVolume) -> EvidenceRef:
    dates = (daily.state.as_of_bar,) if daily.state.as_of_bar else ()
    return EvidenceRef("trend_volume", daily.timeframe, tv.label, dates, ())


def ref_pattern(p: PatternEvent) -> EvidenceRef:
    if p.status != "confirmed" or p.confirmed_on is None:
        raise ValueError("SYN-05: only confirmed patterns are cited")
    prices = tuple(lv.price for lv in p.levels if lv.side == p.confirmed_side)
    return EvidenceRef(
        "pattern", p.candidate.timeframe, p.candidate.family, (p.confirmed_on,), prices
    )


def ref_momentum(daily: TimeframeEvidence) -> EvidenceRef:
    dates = (daily.state.as_of_bar,) if daily.state.as_of_bar else ()
    return EvidenceRef("momentum", daily.timeframe, "momentum_state", dates, ())


def ref_divergence(d: DivergenceEvent) -> EvidenceRef:
    f = d.fact
    return EvidenceRef(
        "divergence", f.timeframe, f"{f.indicator}_{f.kind}", (f.detected_on,),
        (f.first_price, f.second_price),
    )


def ref_failure(f: FailedBreakout) -> EvidenceRef:
    t = f.trigger
    return EvidenceRef(
        "failed_move", t.timeframe, f.move, (f.failed_on,), (t.zone_low, t.zone_high)
    )


def ref_conflict(c: Conflict) -> EvidenceRef:
    return EvidenceRef("conflict", c.timeframe, c.name, c.evidence_on, ())


def ref_alignment(a: Alignment) -> EvidenceRef:
    return EvidenceRef("alignment", "daily", a.label, (), ())


def zone_ref(z: Zone) -> ZoneRef:
    return ZoneRef("tier1_zone", z.timeframe, z.type, z.price_low, z.price_high, z.sources, None)


def trigger_ref(t: BreakoutTrigger) -> ZoneRef:
    return ZoneRef(
        "breakout_trigger", t.timeframe, None, t.zone_low, t.zone_high, t.zone_sources,
        t.trigger_date,
    )


def resolve_evidence(
    ref: EvidenceRef, daily: TimeframeEvidence, alignment: Alignment
) -> tuple[object, ...]:
    """SYN-05: every object in the input whose rebuilt reference equals `ref`."""
    out: list[object] = []
    kind = ref.kind
    conf = daily.confirmation
    if kind == "trend":
        if ref_trend(daily) == ref:
            out.append(daily)
    elif kind == "structure_event":
        out.extend(e for e in daily.structure_events if ref_break(e) == ref)
    elif kind == "swing":
        out.extend(s for s in daily.swings if ref_swing(s) == ref)
    elif kind == "zone":
        out.extend(z for z in daily.zones if ref_zone(z) == ref)
    elif kind == "breakout":
        out.extend(b for b in daily.breakouts if ref_breakout(b) == ref)
    elif kind == "breakout_volume":
        if conf is not None:
            out.extend(v for v in conf.volume.breakouts if ref_breakout_volume(v) == ref)
    elif kind == "trend_volume":
        tv = conf.volume.trend if conf is not None else None
        if tv is not None and ref_trend_volume(daily, tv) == ref:
            out.append(tv)
    elif kind == "pattern":
        if daily.patterns is not None:
            out.extend(
                p
                for p in daily.patterns.events
                if p.status == "confirmed" and p.confirmed_on is not None
                and ref_pattern(p) == ref
            )
    elif kind == "momentum":
        if conf is not None and ref_momentum(daily) == ref:
            out.append(conf.momentum)
    elif kind == "divergence":
        if conf is not None:
            out.extend(d for d in conf.divergences if ref_divergence(d) == ref)
    elif kind == "failed_move":
        if conf is not None:
            out.extend(f for f in conf.failures if ref_failure(f) == ref)
    elif kind == "conflict":
        if conf is not None:
            out.extend(c for c in conf.conflicts if ref_conflict(c) == ref)
    elif kind == "alignment" and ref_alignment(alignment) == ref:
        out.append(alignment)
    return tuple(out)


# ---------------------------------------------------------------------------------------------
# Activation contract (internal, never emitted)
# ---------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class Activation:
    """Internal contract produced by setups.py and consumed by synth_zones.py. Never emitted."""

    type: SetupType
    side: SynthSide
    activated_on: dt.date
    evidence: tuple[EvidenceRef, ...]
    trigger: BreakoutTrigger | None = None
    pattern: PatternEvent | None = None
    pattern_activated: bool = False
    zone: Zone | None = None
    range_zones: tuple[Zone, ...] = ()

    def __post_init__(self) -> None:
        if not self.evidence:
            raise ValueError("SYN-05: an activation cites at least one evidence reference")
        fixed = SETUP_FIXED_SIDES[self.type]
        if fixed is not None and self.side != fixed:
            raise ValueError(f"SET-08: {self.type} has fixed side {fixed!r}")
        if fixed is None and self.side not in ("bullish", "bearish"):
            raise ValueError("SET-08: trend_continuation side is bullish or bearish")


__all__ = [
    "Activation", "bar_dates_match", "breakout_volume_for", "contested_zones",
    "daily_evidence", "is_recent", "latest_swing", "live_break", "live_breakout",
    "live_failure", "live_patterns", "nearest_above", "nearest_below", "ref_alignment",
    "ref_break", "ref_breakout", "ref_breakout_volume", "ref_conflict", "ref_divergence",
    "ref_failure", "ref_momentum", "ref_pattern", "ref_swing", "ref_trend",
    "ref_trend_volume", "ref_zone", "resolve_evidence", "trigger_ref", "zone_ref",
]
