"""engine/ta/patterns_converging.py -- TA-09 triangles and TA-10 wedges (TRI-01..05, WEDGE-01..02).

Two declared lines (TL-01..07) over settled converging-scale swings, classified by an exhaustive
geometry table; families are mutually exclusive by construction.
"""
from __future__ import annotations

from collections.abc import Sequence
from decimal import Decimal

from engine.ta import params
from engine.ta import pattern_params as pp
from engine.ta.pattern_confidence import (
    duration_points,
    move_points,
    touch_points,
    trend_context_points,
)
from engine.ta.swings import settled_by
from engine.ta.trendlines import (
    contained,
    converges,
    line_through,
    slope_atr,
    slope_class,
    touches,
    width_at,
)
from engine.ta.types import (
    TEXTBOOK_BIAS,
    ConfidenceComponent,
    LevelSpec,
    PatternCandidate,
    PatternContext,
    PatternFamily,
    PatternPoint,
    Swing,
    TrendLine,
)


def classify_geometry(upper_slope: Decimal, lower_slope: Decimal) -> PatternFamily | None:
    """Map a pair of ATR-per-bar slopes to exactly one family or None."""
    u, lo = slope_class(upper_slope), slope_class(lower_slope)  # TRI-03
    if u == "flat" and lo == "rising":
        return "ascending_triangle"
    if u == "falling" and lo == "flat":
        return "descending_triangle"
    if u == "falling" and lo == "rising":
        ratio = abs(upper_slope) / abs(lower_slope)
        if pp.SYMMETRY_SLOPE_RATIO_MIN <= ratio <= pp.SYMMETRY_SLOPE_RATIO_MAX:
            return "symmetrical_triangle"
        return None
    if u == "rising" and lo == "rising" and lower_slope > upper_slope:
        return "rising_wedge"
    if u == "falling" and lo == "falling" and upper_slope < lower_slope:
        return "falling_wedge"
    return None


def _candidate(
    ctx: PatternContext,
    c: int,
    family: PatternFamily,
    run: Sequence[Swing],
    highs: Sequence[Swing],
    lows: Sequence[Swing],
    upper: TrendLine,
    lower: TrendLine,
    atr_ref: Decimal,
    settled: Sequence[Swing],
) -> PatternCandidate:
    on = ctx.tf_bars[c].closed_on
    bias = TEXTBOOK_BIAS[family]  # WEDGE-02: fixed family classification, never a forecast
    specs: tuple[LevelSpec, ...]
    if family == "ascending_triangle":  # TRI-04
        specs = (
            LevelSpec("breakout", "up", None, upper),
            LevelSpec("invalidation", "up", None, lower),
        )
    elif family == "descending_triangle":  # TRI-04
        specs = (
            LevelSpec("breakout", "down", None, lower),
            LevelSpec("invalidation", "down", None, upper),
        )
    elif family == "symmetrical_triangle":  # TRI-04: both sides carried (PSTAT-07)
        specs = (
            LevelSpec("breakout", "up", None, upper),
            LevelSpec("invalidation", "up", None, lower),
            LevelSpec("breakout", "down", None, lower),
            LevelSpec("invalidation", "down", None, upper),
        )
    elif family == "rising_wedge":  # WEDGE-01
        specs = (
            LevelSpec("breakout", "down", None, lower),
            LevelSpec("invalidation", "down", highs[-1].price, None),
        )
    else:  # falling_wedge, WEDGE-01
        specs = (
            LevelSpec("breakout", "up", None, upper),
            LevelSpec("invalidation", "up", lows[-1].price, None),
        )

    # TRI-05: height is the line separation at the first anchor bar (unquantized for gates)
    raw_height = width_at(upper, lower, run[0].index)
    height = raw_height.quantize(Decimal(1).scaleb(-params.PRICE_QUANT_DP))
    span = run[-1].index - run[0].index
    prior = len(settled) - len(run) - 1
    prominence = (
        move_points(abs(run[0].price - settled[prior].price), atr_ref) if prior >= 0 else 0
    )
    tf = ctx.timeframe
    static_points: tuple[tuple[ConfidenceComponent, int], ...] = (
        ("swing_prominence", prominence),
        (
            "similarity",  # TRI-05 / CONF-10
            touch_points(
                touches(upper, highs, atr_ref=atr_ref), touches(lower, lows, atr_ref=atr_ref)
            ),
        ),
        (
            "duration",
            duration_points(
                span,
                pp.per_timeframe("TRIANGLE_MIN_BARS", tf),
                pp.per_timeframe("PATTERN_MAX_SPAN_BARS", tf),
            ),
        ),
        ("reaction_depth", move_points(raw_height, atr_ref)),  # TRI-05 / CONF-05
        ("trend_context", trend_context_points(family, bias, ctx.trend_by_bar[c])),
    )
    anchors = tuple(
        PatternPoint("upper" if s.kind == "high" else "lower", s.formed_on, s.index, s.price)
        for s in run
    )
    return PatternCandidate(
        timeframe=tf,
        family=family,
        textbook_bias=bias,
        anchors=anchors,
        lines=(upper, lower),
        level_specs=specs,
        created_on=on,
        created_index=c,
        reference_atr=atr_ref,
        height=height,
        static_points=static_points,
    )


def detect_converging(ctx: PatternContext, c: int) -> tuple[PatternCandidate, ...]:
    """Triangle / wedge candidate whose last swing settled on bar c (at most one per call)."""
    atr_ref = ctx.atr14[c]
    if atr_ref is None or atr_ref == 0:  # PAT-01
        return ()
    on = ctx.tf_bars[c].closed_on
    settled = settled_by(ctx.converging, on)
    if not settled or settled[-1].settled_on != on:  # PAT-02: last anchor known exactly now
        return ()
    for k in (6, 5, 4):  # TRI-01: longest run first
        if len(settled) < k:
            continue
        run = settled[-k:]
        highs = [s for s in run if s.kind == "high"]
        lows = [s for s in run if s.kind == "low"]
        if len(highs) < 2 or len(lows) < 2:
            continue
        upper, lower = line_through(highs[0], highs[-1]), line_through(lows[0], lows[-1])
        span = run[-1].index - run[0].index  # TRI-02
        lo_bars = pp.per_timeframe("TRIANGLE_MIN_BARS", ctx.timeframe)
        hi_bars = pp.per_timeframe("PATTERN_MAX_SPAN_BARS", ctx.timeframe)
        if not lo_bars <= span <= hi_bars:
            continue
        if not contained(upper, highs[1:-1], side="upper", atr_ref=atr_ref):
            continue
        if not contained(lower, lows[1:-1], side="lower", atr_ref=atr_ref):
            continue
        if not converges(upper, lower, start_index=run[0].index, end_index=run[-1].index):
            continue
        family = classify_geometry(slope_atr(upper, atr_ref), slope_atr(lower, atr_ref))
        if family is None:
            continue
        return (_candidate(ctx, c, family, run, highs, lows, upper, lower, atr_ref, settled),)
    return ()
