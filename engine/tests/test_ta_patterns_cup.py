"""TA-11 cup and handle tests (CUP-01..06), synthetic geometry built with path_bars."""
from __future__ import annotations

import dataclasses
import datetime as dt
from collections.abc import Sequence
from decimal import Decimal

from engine.compute.adjust import AdjustedBar
from engine.ta import pattern_params as pp
from engine.ta.indicators import compute_tf_indicators
from engine.ta.pattern_confidence import (
    build_event,
    duration_points,
    move_points,
    similarity_points,
)
from engine.ta.patterns_cup import detect_cup
from engine.ta.pivots import pivots_from_bars
from engine.ta.structure import analyze_structure
from engine.ta.swings import pattern_context
from engine.ta.timeframes import to_timeframe
from engine.ta.types import LevelSpec, PatternCandidate, PatternContext, PatternLevel
from engine.tests.ta_fixtures import WARMUP_BARS, path_bars


def _ctx(bars: Sequence[AdjustedBar], days: Sequence[dt.date]) -> PatternContext:
    d = bars[-1].ts
    tf_bars = to_timeframe(bars, timeframe="daily", as_of=d, trading_days=days)
    pv = pivots_from_bars(bars, timeframe="daily", as_of=d, trading_days=days)
    ind = compute_tf_indicators(tf_bars, trading_days=list(days))
    trend = analyze_structure(tf_bars, pv, ind.atr14).trend_by_bar
    return pattern_context(tf_bars, pv, ind, trend, timeframe="daily")


def _cup_path(
    *,
    low: int = 150,
    dwell: tuple[int, ...] = (8, 8),
    rally: int = 20,
    right: int = 199,
    handle: int = 190,
    handle_leg: int = 4,
) -> tuple[list[AdjustedBar], list[dt.date]]:
    """Gentle warm-up to a 200 left rim, fast drop to `low`, shallow rising dwell legs, rally to
    `right`, handle dip to `handle`, small rise."""
    shallow = [low + 2 * (k + 1) for k in range(len(dwell))]
    points = [190, 200, low, *shallow, right, handle, handle + 5]
    legs = [WARMUP_BARS, 4, *dwell, rally, handle_leg, 4]
    return path_bars(points, legs)


def _v_path() -> tuple[list[AdjustedBar], list[dt.date]]:
    return path_bars([190, 200, 150, 199, 190, 195], [WARMUP_BARS, 4, 36, 4, 4])


def _detect_all(ctx: PatternContext) -> dict[int, tuple[PatternCandidate, ...]]:
    found = {c: detect_cup(ctx, c) for c in range(len(ctx.tf_bars))}
    return {c: v for c, v in found.items() if v}


def _only(ctx: PatternContext) -> PatternCandidate:
    found = _detect_all(ctx)
    assert len(found) == 1
    (cands,) = found.values()
    assert len(cands) == 1
    return cands[0]


def _dwell(ctx: PatternContext, cand: PatternCandidate) -> int:
    rim, low, right, _ = cand.anchors
    ceiling = low.price * (Decimal(1) + pp.CUP_DWELL_BAND_PCT / Decimal(100))
    return sum(1 for b in ctx.tf_bars[rim.index + 1 : right.index] if b.low <= ceiling)


def test_cup_01_rounded_cup_with_shallow_handle_detected() -> None:
    """CUP-01: one candidate, on the handle low's confirmation bar, with the four anchors."""
    bars, days = _cup_path()
    ctx = _ctx(bars, days)
    found = _detect_all(ctx)
    assert len(found) == 1
    ((c, cands),) = found.items()
    assert len(cands) == 1
    cand = cands[0]
    assert tuple(a.role for a in cand.anchors) == (
        "left_rim", "cup_low", "right_rim", "handle_low",
    )
    handle = next(s for s in ctx.raw if s.index == cand.anchors[3].index)
    assert handle.kind == "low"
    assert ctx.tf_bars[c].closed_on == handle.confirmed_date == cand.created_on
    assert cand.created_index == c
    assert cand.family == "cup_and_handle"
    assert cand.textbook_bias == "bullish"
    assert cand.lines == ()


def test_cup_02_depth_rims_and_span_gates() -> None:
    """CUP-02: shallow depth, excess depth, rim mismatch and a short span each yield nothing."""
    base = _only(_ctx(*_cup_path()))
    depth_pct = base.height / base.anchors[0].price * Decimal(100)
    assert pp.CUP_DEPTH_PCT_MIN <= depth_pct <= pp.CUP_DEPTH_PCT_MAX

    shallow_ctx = _ctx(*_cup_path(low=184, handle=196, right=199))
    swing_low = [s for s in shallow_ctx.reversal if s.kind == "low"]
    assert swing_low, "the 8% drop must still settle a reversal swing (else the test is vacuous)"
    assert swing_low[0].price / Decimal(200) > Decimal(1) - pp.CUP_DEPTH_PCT_MIN / Decimal(100)
    assert _detect_all(shallow_ctx) == {}

    deep_ctx = _ctx(*_cup_path(low=80, handle=190))
    assert min(s.price for s in deep_ctx.reversal if s.kind == "low") / Decimal(200) < Decimal(
        1
    ) - pp.CUP_DEPTH_PCT_MAX / Decimal(100)
    assert _detect_all(deep_ctx) == {}

    gap_ctx = _ctx(*_cup_path(right=185, handle=178))
    gap_hi = [s for s in gap_ctx.raw if s.kind == "high" and s.index > 30]
    atr = gap_ctx.atr14[-1]
    assert atr is not None and abs(Decimal(201) - gap_hi[0].price) > pp.CUP_RIM_TOL_ATR * atr
    assert _detect_all(gap_ctx) == {}

    short_bars, short_days = _cup_path(dwell=(4, 4), rally=8)
    short_ctx = _ctx(short_bars, short_days)
    rim_idx = WARMUP_BARS
    assert pp.per_timeframe("CUP_MIN_BARS", "daily") > 4 + 4 + 4 + 8
    assert short_ctx.tf_bars[rim_idx].high == Decimal(201)
    assert _detect_all(short_ctx) == {}


def test_cup_03_v_bottom_rejected_by_dwell_proxy() -> None:
    """CUP-03: same rims and depth, V bottom with fewer dwell bars than the minimum, no cup."""
    bars, days = _v_path()
    ctx = _ctx(bars, days)
    rim_idx, low_idx = WARMUP_BARS, WARMUP_BARS + 4
    ceiling = ctx.tf_bars[low_idx].low * (Decimal(1) + pp.CUP_DWELL_BAND_PCT / Decimal(100))
    right_idx = WARMUP_BARS + 4 + 36
    dwell = sum(1 for b in ctx.tf_bars[rim_idx + 1 : right_idx] if b.low <= ceiling)
    assert dwell < pp.per_timeframe("CUP_DWELL_MIN_BARS", "daily")
    assert right_idx - rim_idx >= pp.per_timeframe("CUP_MIN_BARS", "daily")
    assert _detect_all(ctx) == {}
    rounded = _only(_ctx(*_cup_path()))
    assert _dwell(_ctx(*_cup_path()), rounded) >= pp.per_timeframe("CUP_DWELL_MIN_BARS", "daily")


def test_cup_04_handle_depth_and_duration_gates() -> None:
    """CUP-04: a handle deeper than a third of the cup, or longer than a third of its span."""
    base = _only(_ctx(*_cup_path()))
    cup_height = base.height
    handle_depth = base.anchors[2].price - base.anchors[3].price
    assert handle_depth <= pp.CUP_HANDLE_MAX_DEPTH_FRAC * cup_height

    deep_ctx = _ctx(*_cup_path(handle=165))
    raw_low = [s for s in deep_ctx.raw if s.kind == "low" and s.index > WARMUP_BARS + 40]
    assert raw_low
    assert Decimal(200) - raw_low[0].price > pp.CUP_HANDLE_MAX_DEPTH_FRAC * cup_height
    assert _detect_all(deep_ctx) == {}

    long_ctx = _ctx(*_cup_path(handle_leg=16))
    span = base.anchors[2].index - base.anchors[0].index
    assert pp.CUP_HANDLE_MAX_DURATION_FRAC * span < 16
    assert _detect_all(long_ctx) == {}


def test_cup_05_levels() -> None:
    """CUP-05: breakout at the right rim going up, invalidation at the handle low."""
    cand = _only(_ctx(*_cup_path()))
    _, _, right, handle = cand.anchors
    assert cand.level_specs == (
        LevelSpec("breakout", "up", right.price, None),
        LevelSpec("invalidation", "up", handle.price, None),
    )


def test_cup_06_height_and_points() -> None:
    """CUP-06: height, similarity, reaction_depth and duration follow the declared formulas."""
    ctx = _ctx(*_cup_path())
    cand = _only(ctx)
    left, low, right, _ = cand.anchors
    atr = cand.reference_atr
    assert cand.height == (left.price - low.price).quantize(Decimal("0.0001"))
    points = dict(cand.static_points)
    assert tuple(n for n, _ in cand.static_points) == (
        "swing_prominence", "similarity", "duration", "reaction_depth", "trend_context",
    )
    assert points["similarity"] == similarity_points(
        abs(left.price - right.price), pp.CUP_RIM_TOL_ATR * atr
    )
    assert points["reaction_depth"] == move_points(left.price - low.price, atr)
    assert points["duration"] == duration_points(
        right.index - left.index,
        pp.per_timeframe("CUP_MIN_BARS", "daily"),
        pp.per_timeframe("CUP_MAX_BARS", "daily"),
    )
    assert points["swing_prominence"] == 0  # no same-scale swing precedes the left rim


def test_cup_06_ceiling_end_to_end_never_high() -> None:
    """CUP-06 / CONF-04: even with every component at its maximum a cup is capped at medium."""
    cand = _only(_ctx(*_cup_path()))
    maxed = dataclasses.replace(
        cand,
        static_points=(
            ("swing_prominence", 2), ("similarity", 2), ("duration", 1),
            ("reaction_depth", 2), ("trend_context", 1),
        ),
    )
    levels = tuple(
        PatternLevel(s.role, s.side, s.price)
        for s in maxed.level_specs
        if s.price is not None
    )
    event = build_event(
        maxed,
        status="confirmed",
        confirmed_on=maxed.created_on,
        confirmed_side="up",
        invalidated_on=None,
        levels=levels,
        breakout_points=2,
    )
    assert sum(p for _, p in event.confidence_points) >= pp.CONF_HIGH_MIN_POINTS
    assert event.confidence == "medium"
    assert event.confidence_ceiling == "medium"
    assert event.ceiling_applied is True


def test_cup_01_only_on_handle_confirmation_bar() -> None:
    """CUP-01 / PAT-02: nothing is returned at any bar other than the handle's confirmation."""
    ctx = _ctx(*_cup_path())
    cand = _only(ctx)
    others = [c for c in range(len(ctx.tf_bars)) if c != cand.created_index]
    assert all(detect_cup(ctx, c) == () for c in others)
