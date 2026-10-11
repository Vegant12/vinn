"""Phase 24: keyword builders of Tier 1-3 evidence for Tier 4 unit tests.
Test-only; never imported by production code."""
from __future__ import annotations

import datetime as dt
from collections.abc import Sequence
from decimal import Decimal
from typing import Final

from engine.ta import params
from engine.ta.pattern_confidence import build_event
from engine.ta.types import (
    CONFIDENCE_COMPONENTS,
    TEXTBOOK_BIAS,
    Alignment,
    AlignmentLabel,
    BandBasis,
    BreakoutDirection,
    BreakoutEvent,
    BreakoutStatus,
    BreakoutTrigger,
    BreakoutVolume,
    ConfirmationSet,
    Conflict,
    ConflictName,
    Direction,
    DivergenceEvent,
    DivergenceFact,
    DivergenceIndicator,
    DivergenceKind,
    DivergenceStatus,
    FailedBreakout,
    FailedMove,
    FailureKind,
    LabeledSwing,
    LevelSide,
    MomentumState,
    PatternCandidate,
    PatternEvent,
    PatternFamily,
    PatternLevel,
    PatternSet,
    PatternStatus,
    PivotKind,
    RetestStatus,
    StructureEvent,
    StructureEventType,
    StructureRef,
    SwingLabel,
    Timeframe,
    TimeframeEvidence,
    TimeframeState,
    Trend,
    TrendVolume,
    TrendVolumeLabel,
    VolumeQuality,
    VolumeSet,
    Zone,
    ZoneSource,
    ZoneStrength,
    ZoneType,
)

D0: Final = dt.date(2026, 1, 5)  # a Monday
NECKLINE_FAMILIES: Final = (
    "double_top", "double_bottom", "head_and_shoulders", "inverse_head_and_shoulders",
)


def _d(x: Decimal | str | int) -> Decimal:
    return x if isinstance(x, Decimal) else Decimal(x)


def bar_dates(n: int = 60, *, end: dt.date | None = None) -> tuple[dt.date, ...]:
    """n consecutive Mon-Fri dates, starting at D0, or ending on `end` (walking backwards)."""
    out: list[dt.date] = []
    if end is None:
        d = D0
        while len(out) < n:
            if d.weekday() < 5:
                out.append(d)
            d += dt.timedelta(days=1)
        return tuple(out)
    d = end
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d)
        d -= dt.timedelta(days=1)
    return tuple(reversed(out))


def mk_zone(
    low: Decimal | str | int,
    high: Decimal | str | int,
    *,
    close: Decimal | str | int,
    atr: Decimal | None = Decimal(20),
    sources: tuple[ZoneSource, ...] = ("pivot_low",),
    strength: ZoneStrength = "moderate",
    timeframe: Timeframe = "daily",
    band_basis: BandBasis = "members",
) -> Zone:
    """Zone with ZONE-04 type and ZONE-07 distances."""
    lo, hi, c = _d(low), _d(high), _d(close)
    q = Decimal(1).scaleb(-params.RATIO_QUANT_DP)
    ztype: ZoneType
    if hi < c:
        ztype, num = "support", hi - c
    elif lo > c:
        ztype, num = "resistance", lo - c
    else:
        ztype, num = "contested", Decimal(0)
    return Zone(
        timeframe, ztype, lo, hi, band_basis, sources, 2, 2, None, (), strength,
        (num / c * 100).quantize(q),
        (num / atr).quantize(q) if atr else None,
    )


def mk_trigger(
    direction: BreakoutDirection,
    *,
    on: dt.date,
    zone_low: Decimal | str | int,
    zone_high: Decimal | str | int,
    close: Decimal | str | int,
    vol_ratio: Decimal | None = Decimal("2.0"),
    distance_atr: Decimal | None = Decimal("1.0"),
    trend: Trend = "bullish",
    sources: tuple[ZoneSource, ...] = ("pivot_high",),
) -> BreakoutTrigger:
    lo, hi = _d(zone_low), _d(zone_high)
    return BreakoutTrigger(
        "daily", direction, on, lo, hi, sources, hi if direction == "breakout" else lo,
        _d(close), vol_ratio, distance_atr, trend,
    )


def mk_breakout(
    trigger: BreakoutTrigger,
    *,
    status: BreakoutStatus = "developing",
    bars_observed: int = 1,
    resolved_on: dt.date | None = None,
    retest: RetestStatus | None = None,
) -> BreakoutEvent:
    return BreakoutEvent(trigger, status, bars_observed, resolved_on, retest)


def mk_swing(
    kind: PivotKind,
    label: SwingLabel | None,
    *,
    on: dt.date,
    price: Decimal | str | int,
    prev_price: Decimal | str | int | None = None,
) -> LabeledSwing:
    return LabeledSwing(
        "daily", kind, label, on - dt.timedelta(days=3), on, _d(price),
        None if prev_price is None else _d(prev_price),
    )


def mk_break(
    type_: StructureEventType,
    direction: Direction,
    *,
    on: dt.date,
    level_price: Decimal | str | int,
    close: Decimal | str | int,
    trend_at_break: Trend = "bullish",
) -> StructureEvent:
    return StructureEvent(
        "daily", type_, direction, trend_at_break,
        "high" if direction == "bullish" else "low", _d(level_price),
        on - dt.timedelta(days=14), on - dt.timedelta(days=10), on, _d(close),
    )


def mk_momentum(
    *,
    rsi14: Decimal | None = None,
    macd_hist: Decimal | None = None,
    hist_rising_bars: int = 0,
    hist_falling_bars: int = 0,
    rsi14_change: Decimal | None = None,
) -> MomentumState:
    return MomentumState(
        rsi14, None, None, macd_hist, hist_rising_bars, hist_falling_bars, rsi14_change, None
    )


def mk_breakout_volume(
    trigger: BreakoutTrigger,
    *,
    tier1_status: BreakoutStatus = "developing",
    quality: VolumeQuality = "strong",
    vol_ratio: Decimal | None = None,
) -> BreakoutVolume:
    return BreakoutVolume(
        trigger, tier1_status, None, None,
        trigger.vol_ratio if vol_ratio is None else vol_ratio, quality, None,
    )


def mk_trend_volume(label: TrendVolumeLabel, *, trend: Trend = "bullish") -> TrendVolume:
    return TrendVolume(trend, 20, None, None, None, None, label)


def mk_divergence(
    kind: DivergenceKind,
    *,
    detected_on: dt.date,
    indicator: DivergenceIndicator = "rsi",
    status: DivergenceStatus = "detected",
    resolved_on: dt.date | None = None,
    live: bool = True,
    first_price: Decimal | str | int = "1000",
    second_price: Decimal | str | int = "1010",
) -> DivergenceEvent:
    fact = DivergenceFact(
        "daily", indicator, kind, detected_on - dt.timedelta(days=20),
        detected_on - dt.timedelta(days=5), 0, 15, _d(first_price), _d(second_price),
        Decimal(70), Decimal(60), 15, detected_on,
    )
    ref = None
    if status == "confirmed":
        bearish = kind == "bearish"
        ref = StructureRef(
            "BOS", "bearish" if bearish else "bullish", "low" if bearish else "high",
            detected_on - dt.timedelta(days=30), resolved_on or detected_on,
        )
    return DivergenceEvent(fact, status, resolved_on, ref, None, live)


def mk_failure(
    move: FailedMove,
    *,
    trigger: BreakoutTrigger,
    failed_on: dt.date,
    failure_close: Decimal | str | int,
    kind: FailureKind = "within_follow_through",
    trend: Trend = "bullish",
) -> FailedBreakout:
    return FailedBreakout(
        move, kind, trigger, failed_on, 2, _d(failure_close), trend, None, None
    )


def mk_conflict(name: ConflictName, *, on: dt.date) -> Conflict:
    return Conflict(name, "daily", (on,))


def mk_confirmation(
    *,
    momentum: MomentumState | None = None,
    breakout_volumes: Sequence[BreakoutVolume] = (),
    trend_volume: TrendVolume | None = None,
    divergences: Sequence[DivergenceEvent] = (),
    failures: Sequence[FailedBreakout] = (),
    conflicts: Sequence[Conflict] = (),
) -> ConfirmationSet:
    return ConfirmationSet(
        momentum or mk_momentum(),
        VolumeSet(None, None, tuple(breakout_volumes), (), trend_volume, (), ()),
        tuple(divergences), tuple(failures), tuple(conflicts),
    )


def mk_pattern(
    family: PatternFamily,
    *,
    confirmed_on: dt.date,
    side: LevelSide = "up",
    trigger_price: Decimal | str | int,
    invalidation_price: Decimal | str | int,
    height: Decimal | str | int,
    status: PatternStatus = "confirmed",
    created_on: dt.date | None = None,
) -> PatternEvent:
    """Built via build_event, the only PatternEvent constructor (CONF-04)."""
    candidate = PatternCandidate(
        "daily", family, TEXTBOOK_BIAS[family], (), (), (),
        created_on or confirmed_on - dt.timedelta(days=30), 0, Decimal(20), _d(height),
        tuple((c, 1) for c in CONFIDENCE_COMPONENTS[:5]),
    )
    levels = (
        PatternLevel(
            "neckline" if family in NECKLINE_FAMILIES else "breakout", side, _d(trigger_price)
        ),
        PatternLevel("invalidation", side, _d(invalidation_price)),
    )
    confirmed = status == "confirmed"
    return build_event(
        candidate, status=status,
        confirmed_on=confirmed_on if confirmed else None,
        confirmed_side=side if confirmed else None,
        invalidated_on=None, levels=levels, breakout_points=0,
    )


def mk_daily(
    *,
    close: Decimal | str | int,
    atr: Decimal | None = Decimal(20),
    trend: Trend = "bullish",
    dates: Sequence[dt.date] | None = None,
    swings: Sequence[LabeledSwing] = (),
    events: Sequence[StructureEvent] = (),
    zones: Sequence[Zone] = (),
    breakouts: Sequence[BreakoutEvent] = (),
    patterns: Sequence[PatternEvent] = (),
    confirmation: ConfirmationSet | None = None,
) -> TimeframeEvidence:
    ds = tuple(dates) if dates is not None else bar_dates(60)
    evs = tuple(events)
    return TimeframeEvidence(
        "daily",
        TimeframeState("daily", "ok", ds[-1], 0, False),
        len(ds),
        _d(close),
        atr,
        trend,
        tuple(swings),
        evs,
        evs[-1] if evs else None,
        tuple(zones),
        tuple(breakouts),
        PatternSet(tuple(patterns), (), 0, 0),
        confirmation if confirmation is not None else mk_confirmation(),
    )


def mk_empty(timeframe: Timeframe) -> TimeframeEvidence:
    return TimeframeEvidence(
        timeframe,
        TimeframeState(timeframe, "no_closed_bars", None, None, False),
        0, None, None, "insufficient_data", (), (), None, (), (),
        PatternSet((), (), 0, 0), mk_confirmation(),
    )


def mk_timeframes(
    daily: TimeframeEvidence,
    weekly: TimeframeEvidence | None = None,
    monthly: TimeframeEvidence | None = None,
) -> tuple[TimeframeEvidence, TimeframeEvidence, TimeframeEvidence]:
    return (daily, weekly or mk_empty("weekly"), monthly or mk_empty("monthly"))


def mk_alignment(
    label: AlignmentLabel = "aligned_bullish",
    *,
    trends: tuple[tuple[Timeframe, Trend], ...] = (
        ("daily", "bullish"), ("weekly", "bullish"), ("monthly", "bullish"),
    ),
    near_res: bool = False,
    near_sup: bool = False,
) -> Alignment:
    return Alignment(label, trends, (), near_res, near_sup)
