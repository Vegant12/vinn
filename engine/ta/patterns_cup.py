"""engine/ta/patterns_cup.py -- TA-11 cup and handle (CUP-01..06, D-22-16).

Left rim and cup low are settled reversal-scale swings; right rim and handle low are raw
confirmed pivots (a shallow handle rarely settles a 3-ATR swing). The dwell count (CUP-03) is this
project's U-versus-V proxy, not a literature test; that is why the family's band is capped at
medium in engine/ta/pattern_confidence.py (CONF-04) and nowhere else.
"""
from __future__ import annotations

from decimal import Decimal

from engine.ta import params
from engine.ta import pattern_params as pp
from engine.ta.pattern_confidence import (
    duration_points,
    move_points,
    similarity_points,
    trend_context_points,
)
from engine.ta.swings import known_raw, settled_by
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
)

_FAMILY: PatternFamily = "cup_and_handle"
_PRICE_Q = Decimal(1).scaleb(-params.PRICE_QUANT_DP)


def _point(role: AnchorRole, s: Swing) -> PatternPoint:
    return PatternPoint(role, s.formed_on, s.index, s.price)


def detect_cup(ctx: PatternContext, c: int) -> tuple[PatternCandidate, ...]:
    """CUP-01..06 at bar c; candidates only on the bar a handle low is confirmed (PAT-02)."""
    atr_ref = ctx.atr14[c]
    if atr_ref is None or atr_ref == 0:  # PAT-01
        return ()
    on = ctx.tf_bars[c].closed_on
    raw = known_raw(ctx.raw, on)
    handles = [s for s in raw if s.kind == "low" and s.confirmed_date == on]  # CUP-01
    if not handles:
        return ()
    settled = settled_by(ctx.reversal, on)
    min_bars = pp.per_timeframe("CUP_MIN_BARS", ctx.timeframe)
    max_bars = pp.per_timeframe("CUP_MAX_BARS", ctx.timeframe)
    dwell_min = pp.per_timeframe("CUP_DWELL_MIN_BARS", ctx.timeframe)
    dwell_limit = Decimal(1) + pp.CUP_DWELL_BAND_PCT / Decimal(100)
    out: list[PatternCandidate] = []
    for h in handles:
        for i in range(len(settled) - 1):
            rim, low = settled[i], settled[i + 1]
            if rim.kind != "high" or low.index >= h.index:  # CUP-01
                continue
            highs = [s for s in raw if s.kind == "high" and low.index < s.index < h.index]
            if not highs:
                continue
            right = highs[-1]  # CUP-01 last raw high before the handle
            span = right.index - rim.index
            if not min_bars <= span <= max_bars:  # CUP-02 span
                continue
            rim_gap = abs(rim.price - right.price)
            if rim_gap > pp.CUP_RIM_TOL_ATR * atr_ref:  # CUP-02 rim tolerance
                continue
            height = rim.price - low.price
            if rim.price <= 0 or height <= 0:
                continue
            depth_pct = height / rim.price * Decimal(100)
            if not pp.CUP_DEPTH_PCT_MIN <= depth_pct <= pp.CUP_DEPTH_PCT_MAX:  # CUP-02 depth
                continue
            ceiling = low.price * dwell_limit
            dwell = sum(
                1 for b in ctx.tf_bars[rim.index + 1 : right.index] if b.low <= ceiling
            )  # CUP-03
            if dwell < dwell_min:
                continue
            handle_depth = right.price - h.price
            if handle_depth > pp.CUP_HANDLE_MAX_DEPTH_FRAC * height:  # CUP-04 depth
                continue
            if (h.index - right.index) > pp.CUP_HANDLE_MAX_DURATION_FRAC * span:  # CUP-04 time
                continue
            level_specs = (
                LevelSpec("breakout", "up", right.price, None),
                LevelSpec("invalidation", "up", h.price, None),
            )  # CUP-05
            prominence = (
                move_points(rim.price - settled[i - 1].price, atr_ref) if i > 0 else 0
            )  # CONF-05
            static: tuple[tuple[ConfidenceComponent, int], ...] = (
                ("swing_prominence", prominence),
                ("similarity", similarity_points(rim_gap, pp.CUP_RIM_TOL_ATR * atr_ref)),
                ("duration", duration_points(span, min_bars, max_bars)),
                ("reaction_depth", move_points(height, atr_ref)),
                (
                    "trend_context",
                    trend_context_points(_FAMILY, TEXTBOOK_BIAS[_FAMILY], ctx.trend_by_bar[c]),
                ),
            )  # CUP-06
            out.append(
                PatternCandidate(
                    timeframe=ctx.timeframe,
                    family=_FAMILY,
                    textbook_bias=TEXTBOOK_BIAS[_FAMILY],
                    anchors=(
                        _point("left_rim", rim),
                        _point("cup_low", low),
                        _point("right_rim", right),
                        _point("handle_low", h),
                    ),
                    lines=(),
                    level_specs=level_specs,
                    created_on=on,
                    created_index=c,
                    reference_atr=atr_ref,
                    height=height.quantize(_PRICE_Q),
                    static_points=static,
                )
            )
    return tuple(sorted(out, key=lambda k: (k.anchors[0].index, k.anchors[3].index)))
