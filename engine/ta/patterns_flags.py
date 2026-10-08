"""engine/ta/patterns_flags.py -- TA-09 bull flag, bear flag and pennant (FLAG-01..07).

Pole measured on closes; consolidation lines over raw confirmed pivots (SWING-05), which never
change once confirmed. Research Pitfall 3: highest false-positive family, strict gates.
"""
from __future__ import annotations

import datetime as dt
from decimal import Decimal

from engine.compute.indicators import FRACTAL_K
from engine.ta import params
from engine.ta import pattern_params as pp
from engine.ta.pattern_confidence import (
    duration_points,
    move_points,
    touch_points,
    trend_context_points,
)
from engine.ta.swings import known_raw
from engine.ta.trendlines import contained, converges, level_at, line_through, slope_atr, touches
from engine.ta.types import (
    TEXTBOOK_BIAS,
    AnchorRole,
    ConfidenceComponent,
    LevelSpec,
    PatternCandidate,
    PatternContext,
    PatternFamily,
    PatternPoint,
    Swing,
    TextbookBias,
)


def pole_for(
    ctx: PatternContext, pole_end: Swing, atr_ref: Decimal
) -> tuple[int, Decimal, int] | None:
    """FLAG-01: (start_index, height, pole_bars) of the close-measured pole ending at pole_end."""
    # FLAG-01
    closes = [b.close for b in ctx.tf_bars]
    window = range(
        max(0, pole_end.index - pp.per_timeframe("POLE_MAX_BARS", ctx.timeframe)), pole_end.index
    )
    if len(window) == 0:
        return None
    if pole_end.kind == "high":
        start = min(window, key=lambda i: (closes[i], i))
        height = closes[pole_end.index] - closes[start]
    else:
        start = min(window, key=lambda i: (-closes[i], i))
        height = closes[start] - closes[pole_end.index]
    if height < pp.POLE_MIN_ATR * atr_ref:
        return None
    return start, height, pole_end.index - start


def consolidation(
    ctx: PatternContext, pole_end: Swing, on: dt.date
) -> tuple[tuple[Swing, ...], tuple[Swing, ...]]:
    """FLAG-02: (highs, lows) with the pole-end pivot first on its side, then the raw pivots
    formed after it and known by `on`."""
    # FLAG-02
    after = [s for s in known_raw(ctx.raw, on) if s.index > pole_end.index]
    highs = [s for s in after if s.kind == "high"]
    lows = [s for s in after if s.kind == "low"]
    if pole_end.kind == "high":
        highs.insert(0, pole_end)
    else:
        lows.insert(0, pole_end)
    return tuple(highs), tuple(lows)


def retrace_points(retrace: Decimal) -> int:
    """FLAG-07: reaction_depth 2 at <= CONF_RETRACE_SHALLOW_FRAC, 1 at <= MODERATE, else 0."""
    # FLAG-07
    if retrace <= pp.CONF_RETRACE_SHALLOW_FRAC:
        return 2
    if retrace <= pp.CONF_RETRACE_MODERATE_FRAC:
        return 1
    return 0


def detect_flags(ctx: PatternContext, c: int) -> tuple[PatternCandidate, ...]:
    """FLAG-02..07 at bar c: bull_flag, bear_flag and pennant candidates (PAT-01, PAT-02)."""
    atr_ref = ctx.atr14[c]
    if atr_ref is None or atr_ref == 0:
        return ()  # PAT-01
    on = ctx.tf_bars[c].closed_on
    known = known_raw(ctx.raw, on)
    if not any(s.confirmed_date == on for s in known):
        return ()  # PAT-02: the last anchor must become known on this bar
    tf = ctx.timeframe
    flag_min = pp.per_timeframe("FLAG_MIN_BARS", tf)
    flag_max = pp.per_timeframe("FLAG_MAX_BARS", tf)
    quant = Decimal(1).scaleb(-params.PRICE_QUANT_DP)
    out: list[PatternCandidate] = []
    for p in known:
        if p.index < (c - FRACTAL_K) - flag_max:
            continue
        pole = pole_for(ctx, p, atr_ref)  # FLAG-01
        if pole is None:
            continue
        start, height, pole_bars = pole
        highs, lows = consolidation(ctx, p, on)  # FLAG-02
        if len(highs) < 2 or len(lows) < 2:
            continue
        post = [s for s in known if s.index > p.index]
        if not any(s.confirmed_date == on for s in post):
            continue
        last = max(highs[-1].index, lows[-1].index)
        span = last - p.index
        if span < flag_min or span > flag_max:  # FLAG-03
            continue
        if span > pp.FLAG_POLE_BARS_MULTIPLE * pole_bars:  # FLAG-03
            continue
        up_pole = p.kind == "high"
        pole_end_close = ctx.tf_bars[p.index].close
        if up_pole:
            retrace = (pole_end_close - min(s.price for s in lows)) / height
        else:
            retrace = (max(s.price for s in highs) - pole_end_close) / height
        if retrace > pp.FLAG_MAX_RETRACE:  # FLAG-03
            continue
        upper = line_through(highs[0], highs[-1])
        lower = line_through(lows[0], lows[-1])
        if not contained(upper, highs, side="upper", atr_ref=atr_ref):
            continue  # TL-02
        if not contained(lower, lows, side="lower", atr_ref=atr_ref):
            continue  # TL-02
        first = p.index
        su = slope_atr(upper, atr_ref)
        sl = slope_atr(lower, atr_ref)
        family: PatternFamily
        bias: TextbookBias
        if converges(upper, lower, start_index=first, end_index=last) and su < 0 < sl:
            family = "pennant"  # FLAG-05
            bias = "bullish" if up_pole else "bearish"  # FLAG-06
        elif (
            level_at(upper, first) > level_at(lower, first)
            and level_at(upper, last) > level_at(lower, last)
            and not converges(upper, lower, start_index=first, end_index=last)
            and abs(su - sl) <= pp.FLAG_PARALLEL_TOL_ATR_PER_BAR
            and (
                (su <= pp.FLAT_SLOPE_ATR_PER_BAR and sl <= pp.FLAT_SLOPE_ATR_PER_BAR)
                if up_pole
                else (su >= -pp.FLAT_SLOPE_ATR_PER_BAR and sl >= -pp.FLAT_SLOPE_ATR_PER_BAR)
            )
        ):
            family = "bull_flag" if up_pole else "bear_flag"  # FLAG-04
            bias = TEXTBOOK_BIAS[family]
        else:
            continue
        # FLAG-06
        if family == "pennant":
            specs = (
                (
                    LevelSpec("breakout", "up", None, upper),
                    LevelSpec("invalidation", "up", None, lower),
                )
                if up_pole
                else (
                    LevelSpec("breakout", "down", None, lower),
                    LevelSpec("invalidation", "down", None, upper),
                )
            )
        elif family == "bull_flag":
            specs = (
                LevelSpec("breakout", "up", None, upper),
                LevelSpec("invalidation", "up", min(s.price for s in lows), None),
            )
        else:
            specs = (
                LevelSpec("breakout", "down", None, lower),
                LevelSpec("invalidation", "down", max(s.price for s in highs), None),
            )
        # FLAG-07
        points: tuple[tuple[ConfidenceComponent, int], ...] = (
            ("swing_prominence", move_points(height, atr_ref)),
            ("similarity", touch_points(
                touches(upper, highs, atr_ref=atr_ref), touches(lower, lows, atr_ref=atr_ref)
            )),
            ("duration", duration_points(span, flag_min, flag_max)),
            ("reaction_depth", retrace_points(retrace)),
            ("trend_context", trend_context_points(family, bias, ctx.trend_by_bar[c])),
        )
        anchors = [
            PatternPoint("pole_start", ctx.tf_bars[start].ts, start, ctx.tf_bars[start].close),
            PatternPoint("pole_end", p.formed_on, p.index, p.price),
        ]
        for s in post:
            role: AnchorRole = "upper" if s.kind == "high" else "lower"
            anchors.append(PatternPoint(role, s.formed_on, s.index, s.price))
        out.append(PatternCandidate(
            timeframe=tf,
            family=family,
            textbook_bias=bias,
            anchors=tuple(anchors),
            lines=(upper, lower),
            level_specs=specs,
            created_on=on,
            created_index=c,
            reference_atr=atr_ref,
            height=height.quantize(quant),
            static_points=points,
        ))
    return tuple(sorted(out, key=lambda k: k.anchors[1].index))
