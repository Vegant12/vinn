"""engine/ta/patterns_converging.py -- TA-09 triangles and TA-10 wedges (TRI-01..05, WEDGE-01..02).

Two declared lines (TL-01..07) over settled converging-scale swings, classified by an exhaustive
geometry table; families are mutually exclusive by construction.
"""
from __future__ import annotations

from decimal import Decimal

from engine.ta import pattern_params as pp
from engine.ta.trendlines import slope_class
from engine.ta.types import PatternFamily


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
