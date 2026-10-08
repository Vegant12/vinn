"""engine/tests/test_ta_patterns_reversal.py -- DBL-01..05 and HS-01..05 (Phase 22, TA-08).

Hermetic: synthetic path builders only. Every test asserts its geometric precondition against
the reference ATR so a fixture cannot pass for the wrong reason.
"""
from __future__ import annotations

from collections.abc import Callable, Sequence
from decimal import Decimal

import pytest

from engine.compute.adjust import AdjustedBar
from engine.ta import pattern_params as pp
from engine.ta.indicators import compute_tf_indicators
from engine.ta.pattern_confidence import (
    duration_points,
    move_points,
    similarity_points,
    trend_context_points,
)
from engine.ta.patterns_reversal import detect_reversal
from engine.ta.pivots import confirmed_as_of, detect_pivots
from engine.ta.structure import analyze_structure
from engine.ta.swings import pattern_context
from engine.ta.timeframes import to_timeframe
from engine.ta.trendlines import level_at, line_through, slope_atr
from engine.ta.types import (
    CONFIDENCE_COMPONENTS,
    TEXTBOOK_BIAS,
    LevelSpec,
    PatternCandidate,
    PatternContext,
    Swing,
)
from engine.tests.ta_fixtures import mirror_points, path_bars, turn_indices

Detector = Callable[[PatternContext, int], tuple[PatternCandidate, ...]]

# Legs of 8 bars with amplitudes of tens of price units keep ATR14 near 4-6 so the 3.0 ATR
# reversal filter accepts every intended turn; the first leg warms ATR14 up.
_WARM = 20
_LEG = 8
_Q = Decimal("0.0001")


def _ctx(bars: Sequence[AdjustedBar], days: Sequence[object]) -> PatternContext:
    last = bars[-1].ts
    tf_bars = to_timeframe(bars, timeframe="daily", as_of=last, trading_days=list(days))  # type: ignore[arg-type]
    pv = confirmed_as_of(detect_pivots(tf_bars), last)
    ind = compute_tf_indicators(tf_bars, trading_days=list(days))  # type: ignore[arg-type]
    trend = analyze_structure(tf_bars, pv, ind.atr14).trend_by_bar
    return pattern_context(tf_bars, pv, ind, trend, timeframe="daily")


def _scan(ctx: PatternContext, fn: Detector) -> list[PatternCandidate]:
    out: list[PatternCandidate] = []
    for c in range(len(ctx.tf_bars)):
        out.extend(fn(ctx, c))
    return out


def _build(points: Sequence[int | Decimal], legs: Sequence[int]) -> PatternContext:
    bars, days = path_bars(points, legs)
    return _ctx(bars, days)


def _bar_of(ctx: PatternContext, swing: Swing) -> int:
    for i, b in enumerate(ctx.tf_bars):
        if b.closed_on == swing.settled_on:
            return i
    raise AssertionError("swing never settled")


def _fam(found: Sequence[PatternCandidate], family: str) -> list[PatternCandidate]:
    return [k for k in found if k.family == family]


def _settled(ctx: PatternContext) -> list[Swing]:
    return [s for s in ctx.reversal if s.settled_on is not None]


# Double top: warm-up fall to a prior low, P1 high, N low, P2 high, decline that settles P2.
_DT = [100, 60, 100, 70, 102, 60, 66]
_DT_LEGS = [_WARM, _LEG, _LEG, _LEG, _LEG, _LEG]


def _dt_ctx(p2: int = 102) -> PatternContext:
    pts = list(_DT)
    pts[4] = p2
    return _build(pts, _DT_LEGS)


def test_dbl_01_double_top_and_bottom_detected_once() -> None:
    """DBL-01: P1 high, N low, P2 high settled by a decline -> exactly one double_top."""
    ctx = _dt_ctx()
    found = _scan(ctx, detect_reversal)
    tops = _fam(found, "double_top")
    assert len(tops) == 1
    sw = _settled(ctx)
    p2 = sw[-1]
    assert p2.kind == "high"
    cand = tops[0]
    assert cand.created_on == p2.settled_on
    assert cand.created_index == _bar_of(ctx, p2)
    turns = turn_indices(_DT_LEGS)
    assert [(a.role, a.index) for a in cand.anchors] == [
        ("p1", turns[2]), ("n", turns[3]), ("p2", turns[4]),
    ]
    assert cand.textbook_bias == TEXTBOOK_BIAS["double_top"]
    assert not _fam(found, "double_bottom")

    mirrored = _build(mirror_points(_DT, axis=80), _DT_LEGS)
    bottoms = _fam(_scan(mirrored, detect_reversal), "double_bottom")
    assert len(bottoms) == 1
    assert [a.role for a in bottoms[0].anchors] == ["p1", "n", "p2"]
    assert bottoms[0].textbook_bias == "bullish"


def test_dbl_02_similarity_tolerance_rejects_unequal_peaks() -> None:
    """DBL-02: |P2 - P1| above DOUBLE_SIMILARITY_ATR x ATR yields no candidate."""
    ok = _dt_ctx(102)
    assert len(_fam(_scan(ok, detect_reversal), "double_top")) == 1
    ctx = _dt_ctx(106)
    sw = _settled(ctx)
    p1, p2 = sw[-3], sw[-1]
    atr = ctx.atr14[_bar_of(ctx, p2)]
    assert atr is not None
    gap = abs(p2.price - p1.price)
    assert gap > pp.DOUBLE_SIMILARITY_ATR * atr
    assert not _fam(_scan(ctx, detect_reversal), "double_top")


def test_dbl_03_separation_bounds(monkeypatch: pytest.MonkeyPatch) -> None:
    """DBL-03: separation below the minimum or above the maximum span is rejected."""
    ctx = _build(_DT, [_WARM, _LEG, 5, 4, _LEG, _LEG])
    sw = _settled(ctx)
    sep = sw[-1].index - sw[-3].index
    assert sep == 9 == pp.REVERSAL_MIN_SPAN_BARS_DAILY - 1
    assert not _fam(_scan(ctx, detect_reversal), "double_top")

    wide = _dt_ctx()
    sw = _settled(wide)
    sep = sw[-1].index - sw[-3].index
    assert sep == 16
    assert len(_fam(_scan(wide, detect_reversal), "double_top")) == 1
    monkeypatch.setattr(pp, "PATTERN_MAX_SPAN_BARS_DAILY", sep - 1)
    assert not _fam(_scan(wide, detect_reversal), "double_top")


def test_dbl_04_levels() -> None:
    """DBL-04: neckline is N, invalidation the extreme of P1/P2, side follows the family."""
    ctx = _dt_ctx()
    cand = _fam(_scan(ctx, detect_reversal), "double_top")[0]
    sw = _settled(ctx)
    p1, n, p2 = sw[-3], sw[-2], sw[-1]
    assert cand.level_specs == (
        LevelSpec("neckline", "down", n.price, None),
        LevelSpec("invalidation", "down", max(p1.price, p2.price), None),
    )
    assert cand.lines == ()

    mctx = _build(mirror_points(_DT, axis=80), _DT_LEGS)
    mcand = _fam(_scan(mctx, detect_reversal), "double_bottom")[0]
    msw = _settled(mctx)
    q1, qn, q2 = msw[-3], msw[-2], msw[-1]
    assert mcand.level_specs == (
        LevelSpec("neckline", "up", qn.price, None),
        LevelSpec("invalidation", "up", min(q1.price, q2.price), None),
    )


def test_dbl_05_static_points_and_height() -> None:
    """DBL-05: similarity, reaction_depth, height, duration, prominence and trend components."""
    ctx = _dt_ctx()
    cand = _fam(_scan(ctx, detect_reversal), "double_top")[0]
    sw = _settled(ctx)
    prev, p1, n, p2 = sw[-4], sw[-3], sw[-2], sw[-1]
    atr = cand.reference_atr
    assert atr == ctx.atr14[cand.created_index]
    gap = abs(p2.price - p1.price)
    tol = pp.DOUBLE_SIMILARITY_ATR * atr
    pts = dict(cand.static_points)
    assert tuple(name for name, _ in cand.static_points) == CONFIDENCE_COMPONENTS[:5]
    assert pts["similarity"] == similarity_points(gap, tol)
    assert pts["reaction_depth"] == move_points(
        min(abs(p1.price - n.price), abs(p2.price - n.price)), atr
    )
    assert pts["swing_prominence"] == move_points(abs(p1.price - prev.price), atr)
    assert pts["duration"] == duration_points(
        p2.index - p1.index,
        pp.REVERSAL_MIN_SPAN_BARS_DAILY,
        pp.PATTERN_MAX_SPAN_BARS_DAILY,
    )
    assert pts["trend_context"] == trend_context_points(
        "double_top", "bearish", ctx.trend_by_bar[cand.created_index]
    )
    inv = max(p1.price, p2.price)
    assert cand.height == abs(inv - n.price).quantize(_Q)


def test_dbl_01_pat_01_guard_in_warmup() -> None:
    """DBL-01: inside the ATR warm-up (atr14 None) the detector returns ()."""
    ctx = _dt_ctx()
    assert ctx.atr14[0] is None
    assert detect_reversal(ctx, 0) == ()


# Head and shoulders: LS, T1, H, T2, RS with a trailing decline that settles RS.
_HS = [100, 60, 90, 70, 111, 70, 91, 60, 66]
_HS_LEGS = [_WARM, _LEG, _LEG, _LEG, _LEG, _LEG, _LEG, _LEG]


def _hs_ctx(points: Sequence[int | Decimal] = _HS) -> PatternContext:
    return _build(points, _HS_LEGS)


def test_hs_01_head_and_shoulders_and_inverse() -> None:
    """HS-01: five alternating settled swings form one head_and_shoulders at RS settle."""
    ctx = _hs_ctx()
    found = _scan(ctx, detect_reversal)
    hs = _fam(found, "head_and_shoulders")
    assert len(hs) == 1
    sw = _settled(ctx)
    assert hs[0].created_on == sw[-1].settled_on
    turns = turn_indices(_HS_LEGS)
    assert [(a.role, a.index) for a in hs[0].anchors] == [
        ("left_shoulder", turns[2]), ("t1", turns[3]), ("head", turns[4]),
        ("t2", turns[5]), ("right_shoulder", turns[6]),
    ]
    mirrored = _hs_ctx(mirror_points(_HS, axis=80))
    inv = _fam(_scan(mirrored, detect_reversal), "inverse_head_and_shoulders")
    assert len(inv) == 1
    assert inv[0].textbook_bias == "bullish"


def test_hs_01_double_and_hs_from_one_complex_top() -> None:
    """HS-01: a complex top yields a double bottom and a head and shoulders; no suppression here."""
    ctx = _hs_ctx()
    found = _scan(ctx, detect_reversal)
    families = {k.family for k in found}
    assert {"head_and_shoulders", "double_bottom"} <= families
    by_family = {k.family: k.created_index for k in found}
    assert by_family["double_bottom"] < by_family["head_and_shoulders"]


def test_hs_02_head_prominence_and_shoulder_symmetry() -> None:
    """HS-02: a weak head or unequal shoulders is rejected, never reported as weak."""
    weak = _hs_ctx([100, 60, 90, 70, 94, 70, 91, 60, 66])
    sw = _settled(weak)
    ls, head, rs = sw[-5], sw[-3], sw[-1]
    atr = weak.atr14[_bar_of(weak, rs)]
    assert atr is not None
    assert head.price - max(ls.price, rs.price) < pp.HS_HEAD_PROMINENCE_ATR * atr
    assert not _fam(_scan(weak, detect_reversal), "head_and_shoulders")

    skew = _hs_ctx([100, 60, 80, 60, 111, 60, 91, 60, 66])
    sw = _settled(skew)
    ls, rs = sw[-5], sw[-1]
    atr = skew.atr14[_bar_of(skew, rs)]
    assert atr is not None
    assert abs(ls.price - rs.price) > pp.HS_SHOULDER_TOL_ATR * atr
    assert sw[-3].price - max(ls.price, rs.price) >= pp.HS_HEAD_PROMINENCE_ATR * atr
    assert not _fam(_scan(skew, detect_reversal), "head_and_shoulders")


def test_hs_03_neckline_slope_and_span(monkeypatch: pytest.MonkeyPatch) -> None:
    """HS-03: a steep neckline or a span below the minimum yields no candidate."""
    steep = _hs_ctx([100, 60, 110, 70, 140, 92, 112, 60, 66])
    sw = _settled(steep)
    t1, t2 = sw[-4], sw[-2]
    atr = steep.atr14[_bar_of(steep, sw[-1])]
    assert atr is not None
    assert abs(slope_atr(line_through(t1, t2), atr)) > pp.NECKLINE_MAX_SLOPE_ATR_PER_BAR
    assert not _fam(_scan(steep, detect_reversal), "head_and_shoulders")

    ctx = _hs_ctx()
    sw = _settled(ctx)
    span = sw[-1].index - sw[-5].index
    assert len(_fam(_scan(ctx, detect_reversal), "head_and_shoulders")) == 1
    monkeypatch.setattr(pp, "REVERSAL_MIN_SPAN_BARS_DAILY", span + 1)
    assert not _fam(_scan(ctx, detect_reversal), "head_and_shoulders")


def test_hs_04_levels_and_line() -> None:
    """HS-04: lines == (neckline through T1, T2); neckline spec carries the line; invalidation H."""
    ctx = _hs_ctx()
    cand = _fam(_scan(ctx, detect_reversal), "head_and_shoulders")[0]
    sw = _settled(ctx)
    t1, head, t2 = sw[-4], sw[-3], sw[-2]
    neckline = line_through(t1, t2)
    assert cand.lines == (neckline,)
    assert cand.level_specs == (
        LevelSpec("neckline", "down", None, neckline),
        LevelSpec("invalidation", "down", head.price, None),
    )
    mctx = _hs_ctx(mirror_points(_HS, axis=80))
    mcand = _fam(_scan(mctx, detect_reversal), "inverse_head_and_shoulders")[0]
    assert [s.side for s in mcand.level_specs] == ["up", "up"]
    assert mcand.level_specs[1].price == _settled(mctx)[-3].price


def test_hs_05_height_and_static_points() -> None:
    """HS-05: height is head-to-neckline at the head's bar; similarity scored on the LS-RS gap."""
    ctx = _hs_ctx()
    cand = _fam(_scan(ctx, detect_reversal), "head_and_shoulders")[0]
    sw = _settled(ctx)
    prev, ls, t1, head, t2, rs = sw[-6], sw[-5], sw[-4], sw[-3], sw[-2], sw[-1]
    atr = cand.reference_atr
    neckline = line_through(t1, t2)
    height = abs(head.price - level_at(neckline, head.index))
    assert cand.height == height.quantize(_Q)
    pts = dict(cand.static_points)
    assert tuple(name for name, _ in cand.static_points) == CONFIDENCE_COMPONENTS[:5]
    assert pts["reaction_depth"] == move_points(height, atr)
    assert pts["similarity"] == similarity_points(
        abs(ls.price - rs.price), pp.HS_SHOULDER_TOL_ATR * atr
    )
    assert pts["swing_prominence"] == move_points(abs(ls.price - prev.price), atr)
    assert pts["duration"] == duration_points(
        rs.index - ls.index,
        pp.REVERSAL_MIN_SPAN_BARS_DAILY,
        pp.PATTERN_MAX_SPAN_BARS_DAILY,
    )
