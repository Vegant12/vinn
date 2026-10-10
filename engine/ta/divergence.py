"""engine/ta/divergence.py -- TA-16 regular RSI / MACD divergence (DIV-01..DIV-08).

Anchors are consecutive same-kind SETTLED reversal-scale swings (D-23-01): the provisional tail is
replaceable (SWING-04) and adjacent bars are never anchors. Indicator values are read at the pivot
bar. Facts are immutable once detected (walk-forward compared); status and liveness evolve with
as_of (future-invariance compared). Evidence only, never a signal.
"""
from __future__ import annotations

import datetime as dt
from collections.abc import Sequence
from decimal import Decimal

from engine.ta import confirm_params as cp
from engine.ta.momentum import TimeframeMomentum
from engine.ta.structure import StructureResult
from engine.ta.types import (
    DIVERGENCE_INDICATORS,
    DIVERGENCE_KINDS,
    BreakoutEvent,
    BreakoutTrigger,
    DivergenceEvent,
    DivergenceFact,
    DivergenceIndicator,
    DivergenceKind,
    DivergenceStatus,
    PatternContext,
    StructureEvent,
    StructureRef,
    Swing,
    Timeframe,
    TimeframeBar,
)


def _anchors(ctx: PatternContext) -> tuple[Swing, ...]:
    """DIV-01: settled reversal-scale swings only (mutant hook for the provisional-tail test)."""
    return tuple(s for s in ctx.reversal if s.settled_on is not None)  # DIV-01


def _series(
    mom: TimeframeMomentum, indicator: DivergenceIndicator
) -> tuple[Decimal | None, ...]:
    return mom.rsi14 if indicator == "rsi" else mom.macd  # DIV-04: MACD line, not histogram


def pair_divergence(
    first: Swing,
    second: Swing,
    values: Sequence[Decimal | None],
    atr14: Sequence[Decimal | None],
    *,
    indicator: DivergenceIndicator,
    timeframe: Timeframe,
) -> DivergenceKind | None:
    """Regular divergence between two same-kind swings, or None."""
    if first.kind != second.kind:
        return None
    span = second.index - first.index
    lo = cp.per_timeframe("DIV_MIN_SPAN_BARS", timeframe)
    hi = cp.per_timeframe("DIV_MAX_SPAN_BARS", timeframe)
    if not lo <= span <= hi:  # DIV-01
        return None
    atr = atr14[second.index]
    v1 = values[first.index]  # DIV-02: pivot bar, never the confirmation bar
    v2 = values[second.index]  # DIV-02
    if atr is None or atr == 0 or v1 is None or v2 is None:
        return None
    delta = cp.DIV_RSI_MIN_DELTA if indicator == "rsi" else cp.DIV_MACD_MIN_DELTA_ATR * atr
    price_min = cp.DIV_PRICE_MIN_ATR * atr  # DIV-03
    if first.kind == "high":
        if second.price - first.price > price_min and v1 - v2 >= delta:  # DIV-03
            return "bearish"
        return None
    if first.price - second.price > price_min and v2 - v1 >= delta:  # DIV-03
        return "bullish"
    return None


def divergence_facts(ctx: PatternContext, mom: TimeframeMomentum) -> tuple[DivergenceFact, ...]:
    if len(mom.rsi14) != len(ctx.tf_bars) or len(mom.macd) != len(ctx.tf_bars):
        raise ValueError("divergence: momentum not aligned to bars")
    anchors = _anchors(ctx)
    facts: list[DivergenceFact] = []
    for kind in ("high", "low"):
        same = [s for s in anchors if s.kind == kind]
        for a, b in zip(same, same[1:], strict=False):  # DIV-01: consecutive same-kind pairs
            for ind in DIVERGENCE_INDICATORS:
                values = _series(mom, ind)
                k = pair_divergence(
                    a, b, values, ctx.atr14, indicator=ind, timeframe=ctx.timeframe
                )
                if k is None or b.settled_on is None:
                    continue
                v1, v2 = values[a.index], values[b.index]
                if v1 is None or v2 is None:
                    continue
                facts.append(
                    DivergenceFact(
                        ctx.timeframe,
                        ind,
                        k,
                        a.formed_on,  # identity copy, never compared
                        b.formed_on,  # identity copy, never compared
                        a.index,
                        b.index,
                        a.price,
                        b.price,
                        v1,  # DIV-02
                        v2,  # DIV-02
                        b.index - a.index,
                        b.settled_on,  # DIV-05
                    )
                )
    facts.sort(
        key=lambda f: (
            f.detected_on,
            DIVERGENCE_INDICATORS.index(f.indicator),
            DIVERGENCE_KINDS.index(f.kind),
            f.first_index,
        )
    )
    return tuple(facts)


def _resolve(
    fact: DivergenceFact,
    tf_bars: Sequence[TimeframeBar],
    structure_events: Sequence[StructureEvent],
    triggers: Sequence[BreakoutTrigger],
) -> tuple[DivergenceStatus, dt.date | None, StructureRef | None, BreakoutTrigger | None]:
    """DIV-06: bar-by-bar replay from the detection bar. Invalidation first, then a named Tier 1
    structure event, then a Tier 1 breakout trigger; the first resolution is terminal."""
    index_of = {b.closed_on: i for i, b in enumerate(tf_bars)}
    d = index_of.get(fact.detected_on)
    if d is None:
        raise ValueError(f"divergence: detected_on {fact.detected_on} not in tf_bars")
    max_age = cp.per_timeframe("DIV_MAX_AGE_BARS", fact.timeframe)
    end = d + max_age
    last = min(end, len(tf_bars) - 1)
    trig_dir = "breakdown" if fact.kind == "bearish" else "breakout"
    events = list(structure_events)
    for j in range(d + 1, last + 1):
        bar = tf_bars[j]
        if (fact.kind == "bearish" and bar.close > fact.second_price) or (
            fact.kind == "bullish" and bar.close < fact.second_price
        ):
            return "invalidated", bar.closed_on, None, None  # DIV-06
        for ev in events:
            if ev.broken_on == bar.closed_on and ev.direction == fact.kind:
                return "confirmed", bar.closed_on, StructureRef.from_event(ev), None  # DIV-06
        for t in triggers:
            if t.trigger_date == bar.closed_on and t.direction == trig_dir:
                return "confirmed", bar.closed_on, None, t  # DIV-06
    if end <= len(tf_bars) - 1:
        return "expired", tf_bars[end].closed_on, None, None  # DIV-06
    return "detected", None, None, None


def _live(
    status: DivergenceStatus,
    resolved_on: dt.date | None,
    tf_bars: Sequence[TimeframeBar],
    timeframe: Timeframe,
) -> bool:
    """DIV-08: detected is live; confirmed is live while its resolution bar is one of the last
    DIV_CONFIRMED_LIVE_BARS bars, the as-of bar included; invalidated and expired never are."""
    if status == "detected":
        return True
    if status != "confirmed" or resolved_on is None:
        return False
    n = cp.per_timeframe("DIV_CONFIRMED_LIVE_BARS", timeframe)
    for i, b in enumerate(tf_bars):
        if b.closed_on == resolved_on:
            return i >= len(tf_bars) - n  # DIV-08
    return False


def detect_divergences(
    ctx: PatternContext,
    mom: TimeframeMomentum,
    structure: StructureResult,
    events: Sequence[BreakoutEvent],
) -> tuple[DivergenceEvent, ...]:
    """Divergence facts with their replayed status. Divergence is supporting evidence, never a
    signal: confirmation must cite a Tier 1 structure event or breakout trigger."""
    if len(structure.trend_by_bar) != len(ctx.tf_bars):
        raise ValueError("divergence: structure not aligned to bars")
    triggers = [e.trigger for e in events]
    out: list[DivergenceEvent] = []
    for f in divergence_facts(ctx, mom):
        status, resolved_on, sref, trig = _resolve(f, ctx.tf_bars, structure.events, triggers)
        live = _live(status, resolved_on, ctx.tf_bars, ctx.timeframe)
        out.append(DivergenceEvent(f, status, resolved_on, sref, trig, live))
    return tuple(out)


def divergence_set(divergences: Sequence[DivergenceEvent]) -> tuple[DivergenceEvent, ...]:
    """DIV-07: the most recent MAX_DIVERGENCES_REPORTED events."""
    return tuple(divergences[-cp.MAX_DIVERGENCES_REPORTED :])  # DIV-07
