"""engine/ta/patterns_reversal.py -- TA-08 reversal families (DBL-01..05, HS-01..05).

Stateless gates evaluated at one bar over settled reversal-scale swings (SWING-05); explicit
numeric criteria only, never shape similarity. Lifecycle, identity and suppression live in
engine/ta/patterns.py.
"""
from __future__ import annotations

from collections.abc import Sequence
from decimal import Decimal

from engine.ta import params
from engine.ta import pattern_params as pp
from engine.ta.pattern_confidence import (
    duration_points,
    move_points,
    similarity_points,
    trend_context_points,
)
from engine.ta.swings import settled_by
from engine.ta.trendlines import level_at, line_through, slope_atr
from engine.ta.types import (
    TEXTBOOK_BIAS,
    AnchorRole,
    ConfidenceComponent,
    LevelSide,
    LevelSpec,
    PatternCandidate,
    PatternContext,
    PatternFamily,
    PatternPoint,
    Swing,
)


def _quantize(value: Decimal) -> Decimal:
    return value.quantize(Decimal(1).scaleb(-params.PRICE_QUANT_DP))


def _point(role: AnchorRole, s: Swing) -> PatternPoint:
    return PatternPoint(role, s.formed_on, s.index, s.price)


def _prominence_points(
    settled: Sequence[Swing], first_pos: int, atr_ref: Decimal
) -> int:
    """CONF-05: the move into the pattern, from the same-scale swing before the first anchor."""
    if first_pos <= 0:
        return 0
    first, prev = settled[first_pos], settled[first_pos - 1]
    return move_points(abs(first.price - prev.price), atr_ref)


def detect_reversal(ctx: PatternContext, c: int) -> tuple[PatternCandidate, ...]:
    """Reversal candidates whose last anchor settles on bar c (PAT-01, PAT-02)."""
    atr_ref = ctx.atr14[c]
    if atr_ref is None or atr_ref == 0:  # PAT-01
        return ()
    on = ctx.tf_bars[c].closed_on
    settled = settled_by(ctx.reversal, on)
    if not settled or settled[-1].settled_on != on:  # PAT-02: last anchor settles on this bar
        return ()
    out: list[PatternCandidate] = []
    if len(settled) >= 3:
        double = _double(ctx, c, settled, atr_ref)
        if double is not None:
            out.append(double)
    if len(settled) >= 5:
        hs = _head_and_shoulders(ctx, c, settled, atr_ref)
        if hs is not None:
            out.append(hs)
    return tuple(out)


def _double(
    ctx: PatternContext, c: int, settled: Sequence[Swing], atr_ref: Decimal
) -> PatternCandidate | None:
    p1, n, p2 = settled[-3:]
    family: PatternFamily = (
        "double_top" if p1.kind == "high" else "double_bottom"
    )  # DBL-01
    gap = abs(p2.price - p1.price)
    tol = pp.DOUBLE_SIMILARITY_ATR * atr_ref
    if gap > tol:  # DBL-02
        return None
    sep = p2.index - p1.index
    min_span = pp.per_timeframe("REVERSAL_MIN_SPAN_BARS", ctx.timeframe)
    max_span = pp.per_timeframe("PATTERN_MAX_SPAN_BARS", ctx.timeframe)
    if not min_span <= sep <= max_span:  # DBL-03
        return None
    top = family == "double_top"
    inv = max(p1.price, p2.price) if top else min(p1.price, p2.price)
    side: LevelSide = "down" if top else "up"
    levels = (
        LevelSpec("neckline", side, n.price, None),
        LevelSpec("invalidation", side, inv, None),
    )  # DBL-04
    height = abs(inv - n.price)
    bias = TEXTBOOK_BIAS[family]
    points: tuple[tuple[ConfidenceComponent, int], ...] = (
        ("swing_prominence", _prominence_points(settled, len(settled) - 3, atr_ref)),
        ("similarity", similarity_points(gap, tol)),
        ("duration", duration_points(sep, min_span, max_span)),
        (
            "reaction_depth",
            move_points(min(abs(p1.price - n.price), abs(p2.price - n.price)), atr_ref),
        ),
        ("trend_context", trend_context_points(family, bias, ctx.trend_by_bar[c])),
    )  # DBL-05
    return PatternCandidate(
        timeframe=ctx.timeframe,
        family=family,
        textbook_bias=bias,
        anchors=(_point("p1", p1), _point("n", n), _point("p2", p2)),
        lines=(),
        level_specs=levels,
        created_on=ctx.tf_bars[c].closed_on,
        created_index=c,
        reference_atr=atr_ref,
        height=_quantize(height),
        static_points=points,
    )


def _head_and_shoulders(
    ctx: PatternContext, c: int, settled: Sequence[Swing], atr_ref: Decimal
) -> PatternCandidate | None:
    ls, t1, head, t2, rs = settled[-5:]
    family: PatternFamily = (
        "head_and_shoulders" if ls.kind == "high" else "inverse_head_and_shoulders"
    )  # HS-01
    top = family == "head_and_shoulders"
    prominence = (
        head.price - max(ls.price, rs.price) if top else min(ls.price, rs.price) - head.price
    )
    if prominence < pp.HS_HEAD_PROMINENCE_ATR * atr_ref:  # HS-02
        return None
    gap = abs(ls.price - rs.price)
    tol = pp.HS_SHOULDER_TOL_ATR * atr_ref
    if gap > tol:  # HS-02
        return None
    neckline = line_through(t1, t2)
    if abs(slope_atr(neckline, atr_ref)) > pp.NECKLINE_MAX_SLOPE_ATR_PER_BAR:  # HS-03
        return None
    span = rs.index - ls.index
    min_span = pp.per_timeframe("REVERSAL_MIN_SPAN_BARS", ctx.timeframe)
    max_span = pp.per_timeframe("PATTERN_MAX_SPAN_BARS", ctx.timeframe)
    if not min_span <= span <= max_span:  # HS-03
        return None
    side: LevelSide = "down" if top else "up"
    levels = (
        LevelSpec("neckline", side, None, neckline),
        LevelSpec("invalidation", side, head.price, None),
    )  # HS-04
    height = abs(head.price - level_at(neckline, head.index))
    bias = TEXTBOOK_BIAS[family]
    points: tuple[tuple[ConfidenceComponent, int], ...] = (
        ("swing_prominence", _prominence_points(settled, len(settled) - 5, atr_ref)),
        ("similarity", similarity_points(gap, tol)),
        ("duration", duration_points(span, min_span, max_span)),
        ("reaction_depth", move_points(height, atr_ref)),
        ("trend_context", trend_context_points(family, bias, ctx.trend_by_bar[c])),
    )  # HS-05
    return PatternCandidate(
        timeframe=ctx.timeframe,
        family=family,
        textbook_bias=bias,
        anchors=(
            _point("left_shoulder", ls),
            _point("t1", t1),
            _point("head", head),
            _point("t2", t2),
            _point("right_shoulder", rs),
        ),
        lines=(neckline,),
        level_specs=levels,
        created_on=ctx.tf_bars[c].closed_on,
        created_index=c,
        reference_atr=atr_ref,
        height=_quantize(height),
        static_points=points,
    )
