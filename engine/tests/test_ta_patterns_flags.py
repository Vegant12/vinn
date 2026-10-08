"""engine/tests/test_ta_patterns_flags.py -- FLAG-01..07 (Phase 22, plan 22-09).

Hermetic: synthetic path_bars scenarios only, no integration mark.
"""
from __future__ import annotations

import dataclasses
import datetime as dt
from collections.abc import Sequence
from decimal import Decimal

import pytest

from engine.compute.adjust import AdjustedBar
from engine.ta import params
from engine.ta import pattern_params as pp
from engine.ta.indicators import compute_tf_indicators
from engine.ta.pattern_confidence import duration_points, move_points, touch_points
from engine.ta.patterns_flags import (
    consolidation,
    detect_flags,
    pole_for,
    retrace_points,
)
from engine.ta.pivots import pivots_from_bars
from engine.ta.structure import analyze_structure
from engine.ta.swings import pattern_context
from engine.ta.timeframes import to_timeframe
from engine.ta.trendlines import slope_atr, touches
from engine.ta.types import TIMEFRAMES, LevelSpec, PatternCandidate, PatternContext
from engine.tests.ta_fixtures import mirror_points, path_bars, turn_indices

FLAT = pp.FLAT_SLOPE_ATR_PER_BAR
AXIS = 115  # mirror axis keeping every mirrored price positive

# Bull flag: warm-up, 5-bar pole 102 -> 130, then a falling parallel channel (slope -0.375/bar on
# both lines): highs 131 -> 128, lows 122 -> 119, then one trailing leg to confirm the last low.
BULL = [100, 102, 130, 123, 127, 120, 124]
BULL_LEGS = [20, 5, 4, 4, 4, 4]
# Same channel rising with the pole: highs 131 -> 133, lows 122 -> 124.
RISING = [100, 102, 130, 123, 132, 125, 128]
# Converging consolidation: highs 131 -> 128 (falling), lows 120 -> 122 (rising).
PENNANT = [100, 102, 130, 121, 127, 123, 125]
# Deep retracement: lows 112 -> 109 against a 28.5 pole.
DEEP = [100, 102, 130, 113, 127, 110, 120]


def _ctx(bars: Sequence[AdjustedBar], days: Sequence[dt.date]) -> PatternContext:
    d = bars[-1].ts
    tf_bars = to_timeframe(bars, timeframe="daily", as_of=d, trading_days=days)
    pv = pivots_from_bars(bars, timeframe="daily", as_of=d, trading_days=days)
    ind = compute_tf_indicators(tf_bars, trading_days=list(days))
    trend = analyze_structure(tf_bars, pv, ind.atr14).trend_by_bar
    return pattern_context(tf_bars, pv, ind, trend, timeframe="daily")


def _scenario(
    points: Sequence[int | Decimal], legs: Sequence[int]
) -> tuple[PatternContext, int]:
    """Context plus the bar on which the last turning point is confirmed (k=2 later)."""
    bars, days = path_bars(points, legs)
    return _ctx(bars, days), turn_indices(legs)[-2] + 2


def _one(ctx: PatternContext, c: int) -> PatternCandidate:
    found = detect_flags(ctx, c)
    assert len(found) == 1, [k.family for k in found]
    return found[0]


def _atr(ctx: PatternContext, c: int) -> Decimal:
    atr = ctx.atr14[c]
    assert atr is not None
    return atr


def _pole_end(ctx: PatternContext, kind: str) -> int:
    return next(i for i, s in enumerate(ctx.raw) if s.kind == kind)


# -------------------------------------------------------------------------------------------
# Task 1: pole and consolidation gates
# -------------------------------------------------------------------------------------------


def test_flag_01_upward_pole_from_lowest_close() -> None:
    """FLAG-01 the pole starts at the lowest close in the window and is measured on closes."""
    ctx, c = _scenario(BULL, BULL_LEGS)
    end = ctx.raw[0]
    atr = _atr(ctx, c)
    pole = pole_for(ctx, end, atr)
    assert pole is not None
    start, height, bars_in_pole = pole
    window = range(end.index - pp.per_timeframe("POLE_MAX_BARS", "daily"), end.index)
    assert start == min(window, key=lambda i: (ctx.tf_bars[i].close, i))
    assert height == ctx.tf_bars[end.index].close - ctx.tf_bars[start].close
    assert bars_in_pole == end.index - start
    assert height >= pp.POLE_MIN_ATR * atr


def test_flag_01_threshold_boundary_and_tie() -> None:
    """FLAG-01 height exactly POLE_MIN_ATR x ATR passes, a hair under fails; ties pick earliest."""
    ctx, c = _scenario(BULL, BULL_LEGS)
    end = ctx.raw[0]
    pole = pole_for(ctx, end, _atr(ctx, c))
    assert pole is not None
    height = pole[1]
    assert pole_for(ctx, end, height / pp.POLE_MIN_ATR) is not None
    assert pole_for(ctx, end, height / pp.POLE_MIN_ATR + Decimal(1).scaleb(-6)) is None
    window = range(end.index - pp.per_timeframe("POLE_MAX_BARS", "daily"), end.index)
    bars = list(ctx.tf_bars)
    for i in list(window)[:4]:
        bars[i] = dataclasses.replace(bars[i], close=Decimal(90))
    tied = dataclasses.replace(ctx, tf_bars=tuple(bars))
    tied_pole = pole_for(tied, end, Decimal(1))
    assert tied_pole is not None
    assert tied_pole[0] == window[0]


def test_flag_01_downward_pole_from_highest_close() -> None:
    """FLAG-01 a pivot low ends a downward pole that starts at the highest close."""
    ctx, c = _scenario(mirror_points(BULL, axis=AXIS), BULL_LEGS)
    end = ctx.raw[0]
    assert end.kind == "low"
    pole = pole_for(ctx, end, _atr(ctx, c))
    assert pole is not None
    start, height, _ = pole
    assert height == ctx.tf_bars[start].close - ctx.tf_bars[end.index].close
    window = range(end.index - pp.per_timeframe("POLE_MAX_BARS", "daily"), end.index)
    assert start == min(window, key=lambda i: (-ctx.tf_bars[i].close, i))


def test_flag_02_consolidation_pivots_and_on_bound() -> None:
    """FLAG-02 the pole-end pivot leads its side; only pivots known by `on` are used."""
    ctx, c = _scenario(BULL, BULL_LEGS)
    end = ctx.raw[0]
    on = ctx.tf_bars[c].closed_on
    highs, lows = consolidation(ctx, end, on)
    assert highs[0] == end
    assert [s.index for s in highs] == [25, 33]
    assert [s.index for s in lows] == [29, 37]
    early = ctx.tf_bars[c - 1].closed_on
    highs_e, lows_e = consolidation(ctx, end, early)
    assert [s.index for s in highs_e] == [25, 33]
    assert [s.index for s in lows_e] == [29]
    assert detect_flags(ctx, c - 1) == ()  # fewer than two lows, and nothing confirms there


def test_flag_03_span_and_retrace_gates() -> None:
    """FLAG-03 window caps, the pole multiple and the retrace cap reject; the control passes."""
    assert len(detect_flags(*_scenario(BULL, BULL_LEGS))) == 1
    # span 12 -> 24 bars: above FLAG_MAX_BARS_DAILY
    too_long = _scenario(BULL, [20, 5, 6, 6, 12, 4])
    assert detect_flags(*too_long) == ()
    # a short pole (5 bars) caps the span at 3 x 5 = 15: span 15 passes, 16 rejects
    pts = [110, 100, 130, 123, 127, 120, 124]
    ok = _scenario(pts, [20, 5, 5, 5, 5, 4])
    assert pp.FLAG_POLE_BARS_MULTIPLE * 5 == 15
    assert len(detect_flags(*ok)) == 1
    over = _scenario(pts, [20, 5, 5, 5, 6, 4])
    assert detect_flags(*over) == ()
    # retracement 0.74 > 0.50
    ctx, c = _scenario(DEEP, BULL_LEGS)
    end = ctx.raw[0]
    pole = pole_for(ctx, end, _atr(ctx, c))
    assert pole is not None
    low = min(s.price for s in ctx.raw if s.kind == "low")
    assert (ctx.tf_bars[end.index].close - low) / pole[1] > pp.FLAG_MAX_RETRACE
    assert detect_flags(ctx, c) == ()


def test_flag_03_span_below_minimum_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    """FLAG-03 a consolidation shorter than FLAG_MIN_BARS is rejected (span 12 vs minimum 13)."""
    ctx, c = _scenario(BULL, BULL_LEGS)
    assert len(detect_flags(ctx, c)) == 1
    monkeypatch.setattr(pp, "FLAG_MIN_BARS_DAILY", 13)
    assert detect_flags(ctx, c) == ()


def test_flag_07_retrace_points_boundaries() -> None:
    """FLAG-07 reaction_depth is 2 at 0.25, 1 at 0.26 and 0.38, 0 at 0.39."""
    assert retrace_points(Decimal("0.25")) == 2
    assert retrace_points(Decimal("0.26")) == 1
    assert retrace_points(Decimal("0.38")) == 1
    assert retrace_points(Decimal("0.39")) == 0


def test_flag_03_flag_window_disjoint_from_triangle_window() -> None:
    """FLAG-03 FLAG_MAX_BARS stays below TRIANGLE_MIN_BARS on every timeframe (exclusivity)."""
    for tf in TIMEFRAMES:
        assert pp.per_timeframe("FLAG_MAX_BARS", tf) < pp.per_timeframe("TRIANGLE_MIN_BARS", tf)


# -------------------------------------------------------------------------------------------
# Task 2: detect_flags
# -------------------------------------------------------------------------------------------


def test_flag_04_bull_flag_detected_and_bear_mirror() -> None:
    """FLAG-04 a falling parallel channel after an up-pole is a bull flag; mirror is a bear flag."""
    ctx, c = _scenario(BULL, BULL_LEGS)
    atr = _atr(ctx, c)
    cand = _one(ctx, c)
    assert cand.family == "bull_flag"
    assert cand.textbook_bias == "bullish"
    su, sl = (slope_atr(line, atr) for line in cand.lines)
    assert su <= FLAT and sl <= FLAT
    assert abs(su - sl) <= pp.FLAG_PARALLEL_TOL_ATR_PER_BAR
    assert cand.created_on == ctx.tf_bars[c].closed_on
    assert cand.created_index == c
    assert cand.reference_atr == atr
    mctx, mc = _scenario(mirror_points(BULL, axis=AXIS), BULL_LEGS)
    mirror = _one(mctx, mc)
    assert mirror.family == "bear_flag"
    assert mirror.textbook_bias == "bearish"
    msu, msl = (slope_atr(line, _atr(mctx, mc)) for line in mirror.lines)
    assert msu >= -FLAT and msl >= -FLAT


def test_flag_04_near_misses_rising_channel_and_weak_pole() -> None:
    """FLAG-04 a channel rising with the pole and a 4-ATR pole both yield nothing."""
    ctx, c = _scenario(RISING, BULL_LEGS)
    atr = _atr(ctx, c)
    pole = pole_for(ctx, ctx.raw[0], atr)
    assert pole is not None
    highs = [s for s in ctx.raw if s.kind == "high"]
    rise = (highs[-1].price - highs[0].price) / (highs[-1].index - highs[0].index) / atr
    assert rise > FLAT
    assert detect_flags(ctx, c) == ()
    weak, wc = _scenario([100, 102, 110, 106, 108, 104, 106], BULL_LEGS)
    wend = weak.raw[0]
    assert pole_for(weak, wend, _atr(weak, wc)) is None
    ratio = (weak.tf_bars[wend.index].close - min(b.close for b in weak.tf_bars[15:26])) / _atr(
        weak, wc
    )
    assert ratio < pp.POLE_MIN_ATR
    assert detect_flags(weak, wc) == ()


def test_flag_05_pennant_in_both_directions_and_exclusive() -> None:
    """FLAG-05 a converging consolidation is a pennant with the pole's bias, never also a flag."""
    ctx, c = _scenario(PENNANT, BULL_LEGS)
    atr = _atr(ctx, c)
    found = detect_flags(ctx, c)
    assert [k.family for k in found] == ["pennant"]
    pen = found[0]
    su, sl = (slope_atr(line, atr) for line in pen.lines)
    assert su < 0 < sl
    assert pen.textbook_bias == "bullish"
    mctx, mc = _scenario(mirror_points(PENNANT, axis=AXIS), BULL_LEGS)
    mfound = detect_flags(mctx, mc)
    assert [k.family for k in mfound] == ["pennant"]
    assert mfound[0].textbook_bias == "bearish"


def test_flag_06_levels_for_each_family() -> None:
    """FLAG-06 explicit breakout and invalidation levels per family and pole direction."""
    ctx, c = _scenario(BULL, BULL_LEGS)
    bull = _one(ctx, c)
    upper, lower = bull.lines
    lows = [s for s in ctx.raw if s.kind == "low"]
    assert bull.level_specs == (
        LevelSpec("breakout", "up", None, upper),
        LevelSpec("invalidation", "up", min(s.price for s in lows), None),
    )
    mctx, mc = _scenario(mirror_points(BULL, axis=AXIS), BULL_LEGS)
    bear = _one(mctx, mc)
    b_upper, b_lower = bear.lines
    b_highs = [s for s in mctx.raw if s.kind == "high"]
    assert bear.level_specs == (
        LevelSpec("breakout", "down", None, b_lower),
        LevelSpec("invalidation", "down", max(s.price for s in b_highs), None),
    )
    pctx, pc = _scenario(PENNANT, BULL_LEGS)
    up = _one(pctx, pc)
    assert up.level_specs == (
        LevelSpec("breakout", "up", None, up.lines[0]),
        LevelSpec("invalidation", "up", None, up.lines[1]),
    )
    dctx, dc = _scenario(mirror_points(PENNANT, axis=AXIS), BULL_LEGS)
    down = _one(dctx, dc)
    assert down.level_specs == (
        LevelSpec("breakout", "down", None, down.lines[1]),
        LevelSpec("invalidation", "down", None, down.lines[0]),
    )
    assert b_upper.a_index < b_upper.b_index


def test_flag_07_static_points_and_height() -> None:
    """FLAG-07 components come from the pole, touches, span and retracement; height is the pole."""
    ctx, c = _scenario(BULL, BULL_LEGS)
    atr = _atr(ctx, c)
    cand = _one(ctx, c)
    end = ctx.raw[0]
    pole = pole_for(ctx, end, atr)
    assert pole is not None
    height = pole[1]
    highs = [s for s in ctx.raw if s.kind == "high"]
    lows = [s for s in ctx.raw if s.kind == "low"]
    upper, lower = cand.lines
    span = max(highs[-1].index, lows[-1].index) - end.index
    retrace = (ctx.tf_bars[end.index].close - min(s.price for s in lows)) / height
    assert dict(cand.static_points) == {
        "swing_prominence": move_points(height, atr),
        "similarity": touch_points(
            touches(upper, highs, atr_ref=atr), touches(lower, lows, atr_ref=atr)
        ),
        "duration": duration_points(
            span,
            pp.per_timeframe("FLAG_MIN_BARS", "daily"),
            pp.per_timeframe("FLAG_MAX_BARS", "daily"),
        ),
        "reaction_depth": retrace_points(retrace),
        "trend_context": cand.static_points[4][1],
    }
    assert [n for n, _ in cand.static_points] == [
        "swing_prominence", "similarity", "duration", "reaction_depth", "trend_context",
    ]
    assert cand.height == height.quantize(Decimal(1).scaleb(-params.PRICE_QUANT_DP))


def test_flag_07_anchor_roles_and_order() -> None:
    """FLAG-07 anchors are pole_start, pole_end, then consolidation pivots in confirmation order."""
    ctx, c = _scenario(BULL, BULL_LEGS)
    cand = _one(ctx, c)
    assert [a.role for a in cand.anchors] == ["pole_start", "pole_end", "lower", "upper", "lower"]
    start = cand.anchors[0]
    assert start.index == 15
    assert start.price == ctx.tf_bars[15].close
    assert start.formed_on == ctx.tf_bars[15].ts
    assert [a.index for a in cand.anchors[1:]] == [25, 29, 33, 37]


def test_flag_02_evaluated_only_on_confirmation_bar_and_atr_guard() -> None:
    """FLAG-02 no candidate off the confirmation bar (PAT-02) or without ATR14 (PAT-01)."""
    ctx, c = _scenario(BULL, BULL_LEGS)
    assert len(detect_flags(ctx, c)) == 1
    assert detect_flags(ctx, c + 1) == ()
    assert detect_flags(ctx, c - 1) == ()
    assert ctx.atr14[3] is None
    assert detect_flags(ctx, 3) == ()
    zeroed = dataclasses.replace(
        ctx, atr14=tuple(Decimal(0) if i == c else a for i, a in enumerate(ctx.atr14))
    )
    assert detect_flags(zeroed, c) == ()


def test_flag_06_results_sorted_by_pole_end() -> None:
    """FLAG-06 candidates are returned sorted by pole-end index."""
    for pts in (BULL, PENNANT):
        ctx, c = _scenario(pts, BULL_LEGS)
        found = detect_flags(ctx, c)
        assert [k.anchors[1].index for k in found] == sorted(k.anchors[1].index for k in found)
