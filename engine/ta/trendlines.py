"""engine/ta/trendlines.py -- TA-14 trendline convention (TL-01..TL-07, D-22-01).

The ONLY constructor of TrendLine. Two anchors (first and last same-kind swing), bar-index space,
slope in reference-ATR per bar, linear adjusted price. No regression, no float, no re-fitting.
"""
from __future__ import annotations

from collections.abc import Sequence
from decimal import ROUND_CEILING, Decimal
from typing import Literal

from engine.ta import pattern_params as pp
from engine.ta.types import Swing, TrendLine

SlopeClass = Literal["flat", "rising", "falling", "indeterminate"]
LineSide = Literal["upper", "lower"]


def line_through(first: Swing, last: Swing) -> TrendLine:
    """TL-01 / TL-07: the single place a TrendLine is built, from exactly two same-kind anchors."""
    # TL-01
    # TL-07
    if first.kind != last.kind:
        raise ValueError("TL-01: both anchors of a line must be the same swing kind")
    if not first.index < last.index:
        raise ValueError("TL-01: anchors must be in increasing bar order")
    return TrendLine(first.index, first.price, last.index, last.price)


def level_at(line: TrendLine, index: int) -> Decimal:
    """TL-03 / TL-05: linear projection in bar-index space (never calendar dates)."""
    # TL-03
    # TL-05
    return line.a_price + (line.b_price - line.a_price) * (index - line.a_index) / (
        line.b_index - line.a_index
    )


def slope_atr(line: TrendLine, atr_ref: Decimal) -> Decimal:
    """TL-04: price change per bar divided by the reference ATR."""
    # TL-04
    if atr_ref <= 0:
        raise ValueError("TL-04: reference ATR must be positive")
    per_bar = (line.b_price - line.a_price) / (line.b_index - line.a_index)
    return per_bar / atr_ref


def slope_class(slope: Decimal) -> SlopeClass:
    """TL-04: flat / rising / falling / indeterminate, thresholds read at call time."""
    if abs(slope) <= pp.FLAT_SLOPE_ATR_PER_BAR:
        return "flat"
    if slope >= pp.MIN_SLOPE_ATR_PER_BAR:
        return "rising"
    if slope <= -pp.MIN_SLOPE_ATR_PER_BAR:
        return "falling"
    return "indeterminate"


def contained(
    line: TrendLine, swings: Sequence[Swing], *, side: LineSide, atr_ref: Decimal
) -> bool:
    """TL-02: no swing pierces the line by more than the tolerance (upper: above; lower: below)."""
    # TL-02
    tol = pp.TRENDLINE_TOL_ATR * atr_ref
    for s in swings:
        level = level_at(line, s.index)
        if side == "upper" and s.price > level + tol:
            return False
        if side == "lower" and s.price < level - tol:
            return False
    return True


def touches(line: TrendLine, swings: Sequence[Swing], *, atr_ref: Decimal) -> int:
    """CONF-10 helper: swings within the tolerance of the line, anchors included."""
    tol = pp.TRENDLINE_TOL_ATR * atr_ref
    return sum(1 for s in swings if abs(s.price - level_at(line, s.index)) <= tol)


def width_at(upper: TrendLine, lower: TrendLine, index: int) -> Decimal:
    return level_at(upper, index) - level_at(lower, index)


def converges(upper: TrendLine, lower: TrendLine, *, start_index: int, end_index: int) -> bool:
    """TL-06: both widths positive and the end width at most (1 - CONVERGENCE_MIN) of the start."""
    # TL-06
    start = width_at(upper, lower, start_index)
    end = width_at(upper, lower, end_index)
    if start <= 0 or end <= 0:
        return False
    return end <= (Decimal(1) - pp.CONVERGENCE_MIN) * start


def lines_meet_index(upper: TrendLine, lower: TrendLine) -> int | None:
    """First integer index >= the later anchor where the width is <= 0; None if it never closes."""
    m = max(upper.b_index, lower.b_index)
    w_m = width_at(upper, lower, m)
    if w_m <= 0:
        return m
    closing = width_at(upper, lower, m) - width_at(upper, lower, m + 1)
    if closing <= 0:
        return None
    return m + int((w_m / closing).to_integral_value(rounding=ROUND_CEILING))
