"""engine/ta/pattern_confidence.py -- TA-11 / TA-12 decomposable confidence (CONF-01..CONF-10,
D-22-06, D-22-07).

Integer points from six fixed components map to an ordinal band; a classification of how textbook
a shape is, never a probability. The family ceiling (cup_and_handle <= medium) is applied HERE
ONLY, and build_event is the only constructor of PatternEvent in the codebase, so no call site can
skip it.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Sequence
from decimal import Decimal
from typing import Final

from engine.ta import pattern_params as pp
from engine.ta.types import (
    CONFIDENCE_BANDS,
    CONFIDENCE_COMPONENTS,
    PATTERN_FAMILIES,
    Confidence,
    ConfidenceComponent,
    LevelSide,
    PatternCandidate,
    PatternEvent,
    PatternFamily,
    PatternLevel,
    PatternStatus,
    TextbookBias,
    Trend,
)

# CONF-01: the band is ordinal; there is no percentage anywhere in this module.

COMPONENT_MAX: Final[dict[ConfidenceComponent, int]] = {
    "swing_prominence": 2, "similarity": 2, "duration": 1,
    "reaction_depth": 2, "trend_context": 1, "breakout_volume": 2,
}  # CONF-02
FAMILY_CEILING: Final[dict[PatternFamily, Confidence]] = {
    f: ("medium" if f == "cup_and_handle" else "high") for f in PATTERN_FAMILIES
}  # CONF-04 (TA-11)

_BULLISH_PRECONDITION: Final[frozenset[PatternFamily]] = frozenset({
    "double_top", "head_and_shoulders", "rising_wedge",
    "ascending_triangle", "bull_flag", "cup_and_handle",
})
_BEARISH_PRECONDITION: Final[frozenset[PatternFamily]] = frozenset({
    "double_bottom", "inverse_head_and_shoulders", "falling_wedge",
    "descending_triangle", "bear_flag",
})


def move_points(move: Decimal, atr_ref: Decimal) -> int:
    """CONF-05: 2 at >= CONF_MOVE_HIGH_ATR x ATR, 1 at >= CONF_MOVE_LOW_ATR x ATR, else 0."""
    size = abs(move)
    if size >= pp.CONF_MOVE_HIGH_ATR * atr_ref:  # CONF-05
        return 2
    if size >= pp.CONF_MOVE_LOW_ATR * atr_ref:  # CONF-05
        return 1
    return 0


def similarity_points(gap: Decimal, tolerance: Decimal) -> int:
    """CONF-09: 2 within the tight fraction of the gate tolerance, 1 within the loose fraction."""
    if tolerance <= 0:
        return 0
    if gap <= pp.CONF_SIMILARITY_TIGHT_FRAC * tolerance:  # CONF-09
        return 2
    if gap <= pp.CONF_SIMILARITY_LOOSE_FRAC * tolerance:  # CONF-09
        return 1
    return 0


def touch_points(upper_touches: int, lower_touches: int) -> int:
    """CONF-10: 2 when both lines have >= CONF_TOUCH_MIN_COUNT touches, 1 when one does."""
    qualifying = (
        int(upper_touches >= pp.CONF_TOUCH_MIN_COUNT)
        + int(lower_touches >= pp.CONF_TOUCH_MIN_COUNT)
    )  # CONF-10
    return qualifying


def duration_points(span: int, lo: int, hi: int) -> int:
    """CONF-06: 1 when lo + quarter <= span <= hi - quarter of the family's range."""
    quarter = Decimal(hi - lo) / 4  # CONF-06
    return int(lo + quarter <= span <= hi - quarter)


def trend_context_points(family: PatternFamily, bias: TextbookBias, trend: Trend) -> int:
    """CONF-07: 1 when the creation-bar trend is the family's textbook precondition."""
    if family in _BULLISH_PRECONDITION:  # CONF-07
        return int(trend == "bullish")
    if family in _BEARISH_PRECONDITION:
        return int(trend == "bearish")
    if family == "symmetrical_triangle":
        return int(trend in ("bullish", "bearish"))
    if family == "pennant":  # a pennant takes its pole's direction (FLAG-06)
        return int(bias in ("bullish", "bearish") and trend == bias)
    return 0


def breakout_volume_points(vol_ratio: Decimal | None) -> int:
    """CONF-08: 2 at >= CONF_VOL_RATIO_HIGH, 1 at >= CONF_VOL_RATIO_LOW, 0 otherwise or None."""
    if vol_ratio is None:
        return 0
    if vol_ratio >= pp.CONF_VOL_RATIO_HIGH:  # CONF-08
        return 2
    if vol_ratio >= pp.CONF_VOL_RATIO_LOW:  # CONF-08
        return 1
    return 0


def compose(
    family: PatternFamily, points: Sequence[tuple[ConfidenceComponent, int]]
) -> tuple[Confidence, Confidence, bool]:
    """CONF-02/03/04: validate components, map the total to a band, apply the family ceiling.
    Returns (band, ceiling, ceiling_applied)."""
    names = tuple(name for name, _ in points)
    if names != CONFIDENCE_COMPONENTS:
        raise ValueError(f"CONF-02: components must be {CONFIDENCE_COMPONENTS}, got {names}")
    for name, value in points:
        if not 0 <= value <= COMPONENT_MAX[name]:
            raise ValueError(
                f"CONF-02: {name} points {value} outside 0..{COMPONENT_MAX[name]}"
            )
    total = sum(value for _, value in points)
    raw: Confidence = (
        "high" if total >= pp.CONF_HIGH_MIN_POINTS  # CONF-03
        else "medium" if total >= pp.CONF_MEDIUM_MIN_POINTS
        else "low"
    )
    ceiling = FAMILY_CEILING[family]  # CONF-04
    band = min(raw, ceiling, key=CONFIDENCE_BANDS.index)
    return band, ceiling, band != raw


def build_event(
    candidate: PatternCandidate,
    *,
    status: PatternStatus,
    confirmed_on: dt.date | None,
    confirmed_side: LevelSide | None,
    invalidated_on: dt.date | None,
    levels: tuple[PatternLevel, ...],
    breakout_points: int,
) -> PatternEvent:
    """The only PatternEvent constructor (CONF-04). Appends breakout_volume to the candidate's five
    static components (CONF-02), composes the band and applies the family ceiling."""
    if breakout_points != 0 and confirmed_on is None:
        raise ValueError("CONF-08: breakout_volume must be 0 until confirmation")
    static_names = tuple(name for name, _ in candidate.static_points)
    if static_names != CONFIDENCE_COMPONENTS[:5]:
        raise ValueError(
            f"CONF-02: static components must be {CONFIDENCE_COMPONENTS[:5]}, got {static_names}"
        )
    roles = {level.role for level in levels}
    if not roles & {"breakout", "neckline"} or "invalidation" not in roles:
        raise ValueError("PSTAT-06: levels need a breakout or neckline and an invalidation level")
    points = (*candidate.static_points, ("breakout_volume", breakout_points))
    band, ceiling, applied = compose(candidate.family, points)
    return PatternEvent(
        candidate, status, confirmed_on, confirmed_side, invalidated_on, levels,
        points, band, ceiling, applied,
    )
