"""TRI / WEDGE tests: geometry table and converging-line detection (plan 22-08)."""
from __future__ import annotations

from collections.abc import Sequence
from decimal import Decimal

import pytest

from engine.ta import pattern_params as pp
from engine.ta.indicators import compute_tf_indicators
from engine.ta.pattern_confidence import duration_points, move_points, touch_points
from engine.ta.patterns_converging import classify_geometry, detect_converging
from engine.ta.pivots import pivots_from_bars
from engine.ta.structure import analyze_structure
from engine.ta.swings import pattern_context
from engine.ta.timeframes import to_timeframe
from engine.ta.trendlines import slope_atr, touches, width_at
from engine.ta.types import (
    TEXTBOOK_BIAS,
    LevelSpec,
    PatternCandidate,
    PatternContext,
    PatternFamily,
)
from engine.tests.ta_fixtures import mirror_points, path_bars

SLOPES = tuple(
    Decimal(s)
    for s in (
        "-0.20", "-0.10", "-0.06", "-0.04", "-0.03", "-0.02", "-0.01", "0",
        "0.01", "0.02", "0.03", "0.04", "0.06", "0.10", "0.20",
    )
)


def _cls(s: Decimal) -> str:
    """Independent classification written from the TL-04 text."""
    if abs(s) <= Decimal("0.02"):
        return "flat"
    if s >= Decimal("0.04"):
        return "rising"
    if s <= Decimal("-0.04"):
        return "falling"
    return "ind"


def _oracle(u: Decimal, lo: Decimal) -> PatternFamily | None:
    cu, cl = _cls(u), _cls(lo)
    if (cu, cl) == ("flat", "rising"):
        return "ascending_triangle"
    if (cu, cl) == ("falling", "flat"):
        return "descending_triangle"
    if (cu, cl) == ("falling", "rising"):
        r = abs(u) / abs(lo)
        return "symmetrical_triangle" if Decimal("0.5") <= r <= Decimal("2.0") else None
    if (cu, cl) == ("rising", "rising"):
        return "rising_wedge" if lo > u else None
    if (cu, cl) == ("falling", "falling"):
        return "falling_wedge" if u < lo else None
    return None


def test_tri03_geometry_grid_matches_oracle() -> None:
    """TRI-03 every one of the 225 slope pairs maps to exactly the oracle outcome."""
    seen: set[PatternFamily] = set()
    count = 0
    for u in SLOPES:
        for lo in SLOPES:
            got = classify_geometry(u, lo)
            assert got == _oracle(u, lo), (u, lo)
            count += 1
            if got is not None:
                seen.add(got)
    assert count == 225
    assert seen == {
        "ascending_triangle", "descending_triangle", "symmetrical_triangle",
        "rising_wedge", "falling_wedge",
    }


def test_tri03_geometry_indeterminate_and_degenerate_are_none() -> None:
    """TRI-03 indeterminate slopes, flat/flat, parallel and diverging pairs are no pattern."""
    ind = (Decimal("0.03"), Decimal("-0.03"))
    for s in SLOPES:
        for i in ind:
            assert classify_geometry(i, s) is None
            assert classify_geometry(s, i) is None
    assert classify_geometry(Decimal(0), Decimal(0)) is None
    assert classify_geometry(Decimal("0.06"), Decimal("0.06")) is None
    assert classify_geometry(Decimal("0.06"), Decimal("-0.06")) is None
    assert classify_geometry(Decimal("-0.06"), Decimal("-0.06")) is None


def test_tri03_geometry_symmetry_boundary() -> None:
    """TRI-03 symmetrical ratio gate is inclusive at 0.5 and exclusive beyond 2.0."""
    assert classify_geometry(Decimal("-0.10"), Decimal("0.20")) == "symmetrical_triangle"
    assert classify_geometry(Decimal("-0.10"), Decimal("0.06")) == "symmetrical_triangle"
    assert classify_geometry(Decimal("-0.20"), Decimal("0.06")) is None


def test_tri03_geometry_wedge_orientation() -> None:
    """TRI-03 wedge: both lines rising with lower steeper is a rising wedge; mirrored."""
    assert classify_geometry(Decimal("0.06"), Decimal("0.10")) == "rising_wedge"
    assert classify_geometry(Decimal("0.10"), Decimal("0.06")) is None
    assert classify_geometry(Decimal("-0.10"), Decimal("-0.06")) == "falling_wedge"
    assert classify_geometry(Decimal("-0.06"), Decimal("-0.10")) is None


def test_tri03_geometry_thresholds_read_at_call_time(monkeypatch: pytest.MonkeyPatch) -> None:
    """TRI-03 patching MIN_SLOPE_ATR_PER_BAR changes the outcome (no cached threshold)."""
    assert classify_geometry(Decimal("0.06"), Decimal("0.10")) == "rising_wedge"
    monkeypatch.setattr(pp, "MIN_SLOPE_ATR_PER_BAR", Decimal("0.07"))
    assert classify_geometry(Decimal("0.06"), Decimal("0.10")) is None


# ---------------------------------------------------------------------------------------------
# Task 2: detect_converging
# ---------------------------------------------------------------------------------------------
LEGS = [20, 8, 8, 8, 8, 8, 8, 8]  # warm-up leg, then seven 8-bar legs
ASC = [100, 130, 110, 130, 114, 130, 118, 130, 122]
SYM = [100, 140, 110, 136, 114, 132, 118, 128, 122]
RWEDGE = [100, 130, 110, 134, 118, 138, 126, 142, 130]
CHANNEL = [100, 130, 110, 130, 110, 130, 110, 130, 112]
RCHANNEL = [100, 130, 110, 134, 114, 138, 118, 142, 122]
VIOLATION = [100, 130, 110, 136, 114, 130, 118, 130, 122]
SIX_RUN_BAR = 70  # bar where the sixth swing (index 60) settles in the paths above


def _ctx(points: Sequence[int | Decimal], legs: Sequence[int] = LEGS) -> PatternContext:
    bars, days = path_bars(points, legs)
    d = bars[-1].ts
    tf_bars = to_timeframe(bars, timeframe="daily", as_of=d, trading_days=days)
    pv = pivots_from_bars(bars, timeframe="daily", as_of=d, trading_days=days)
    ind = compute_tf_indicators(tf_bars, trading_days=days)
    trend = analyze_structure(tf_bars, pv, ind.atr14).trend_by_bar
    return pattern_context(tf_bars, pv, ind, trend, timeframe="daily")


def _scan(ctx: PatternContext) -> dict[int, PatternCandidate]:
    out: dict[int, PatternCandidate] = {}
    for c in range(len(ctx.tf_bars)):
        got = detect_converging(ctx, c)
        assert len(got) <= 1
        if got:
            out[c] = got[0]
    return out


def _slope_family(ctx: PatternContext, cand: PatternCandidate) -> PatternFamily | None:
    atr = ctx.atr14[cand.created_index]
    assert atr is not None
    upper, lower = cand.lines
    return classify_geometry(slope_atr(upper, atr), slope_atr(lower, atr))


def test_tri01_ascending_triangle_longest_run_first() -> None:
    """TRI-01 flat highs and rising lows give one ascending triangle; the 6-swing run wins."""
    ctx = _ctx(ASC)
    found = _scan(ctx)
    cand = found[SIX_RUN_BAR]
    assert cand.family == "ascending_triangle"
    assert _slope_family(ctx, cand) == "ascending_triangle"
    assert len(cand.anchors) == 6
    assert cand.created_on == ctx.tf_bars[SIX_RUN_BAR].closed_on
    assert cand.created_index == SIX_RUN_BAR
    assert cand.anchors[-1].index == 60
    assert set(found) == {62, 70}  # a candidate only on bars where a run's last swing settles
    assert len(found[62].anchors) == 5  # shorter run before the sixth swing exists


def test_tri01_guard_returns_nothing_without_atr_or_settled_swing() -> None:
    """TRI-01 no ATR (PAT-01) or no swing settled on the bar (PAT-02) returns no candidate."""
    ctx = _ctx(ASC)
    assert detect_converging(ctx, 3) == ()
    assert detect_converging(ctx, SIX_RUN_BAR + 1) == ()


def test_tri01_anchor_roles_and_lines() -> None:
    """TRI-01 candidate.lines == (upper, lower); anchors carry upper/lower roles in run order."""
    ctx = _ctx(ASC)
    cand = _scan(ctx)[SIX_RUN_BAR]
    assert [a.role for a in cand.anchors] == ["upper", "lower"] * 3
    upper, lower = cand.lines
    assert (upper.a_index, upper.b_index) == (20, 52)
    assert (lower.a_index, lower.b_index) == (28, 60)
    assert [a.index for a in cand.anchors] == [20, 28, 36, 44, 52, 60]


def test_tri02_containment_violation_rejects_the_run() -> None:
    """TRI-02 an intermediate high far above the upper line rejects the 6-swing ascending run."""
    ctx = _ctx(VIOLATION)
    found = _scan(ctx)
    cand = found[SIX_RUN_BAR]
    assert cand.family != "ascending_triangle"
    assert len(cand.anchors) < 6
    atr = ctx.atr14[SIX_RUN_BAR]
    assert atr is not None
    # the interior high (137) sits above the flat line (131) by more than the tolerance
    assert Decimal(137) - Decimal(131) > pp.TRENDLINE_TOL_ATR * atr


def test_tri02_span_bounds_are_gates(monkeypatch: pytest.MonkeyPatch) -> None:
    """TRI-02 a run shorter than TRIANGLE_MIN_BARS or longer than PATTERN_MAX_SPAN_BARS fails."""
    ctx = _ctx(ASC)
    assert len(_scan(ctx)[SIX_RUN_BAR].anchors) == 6
    with monkeypatch.context() as m:
        m.setattr(pp, "TRIANGLE_MIN_BARS_DAILY", 41)  # every run here spans at most 40 bars
        assert _scan(ctx) == {}
    with monkeypatch.context() as m:
        m.setattr(pp, "TRIANGLE_MIN_BARS_DAILY", 40)
        assert len(_scan(ctx)[SIX_RUN_BAR].anchors) == 6
    with monkeypatch.context() as m:
        m.setattr(pp, "PATTERN_MAX_SPAN_BARS_DAILY", 39)  # the 6-run is too long; 5-run is used
        assert len(_scan(ctx)[SIX_RUN_BAR].anchors) == 5
    with monkeypatch.context() as m:
        m.setattr(pp, "PATTERN_MAX_SPAN_BARS_DAILY", 20)
        assert _scan(ctx) == {}


@pytest.mark.parametrize("points", [CHANNEL, RCHANNEL])
def test_tri02_non_converging_lines_yield_none(points: list[int]) -> None:
    """TRI-02 parallel channels (flat or rising) never converge, so no candidate at all."""
    assert _scan(_ctx(points)) == {}


def test_tri04_ascending_levels() -> None:
    """TRI-04 ascending: break up through the upper line, lower line invalidates."""
    cand = _scan(_ctx(ASC))[SIX_RUN_BAR]
    upper, lower = cand.lines
    assert cand.level_specs == (
        LevelSpec("breakout", "up", None, upper),
        LevelSpec("invalidation", "up", None, lower),
    )


def test_tri04_descending_levels_mirror() -> None:
    """TRI-04 descending (mirror of ascending): break down through the lower line."""
    cand = _scan(_ctx(mirror_points(ASC, axis=125)))[SIX_RUN_BAR]
    assert cand.family == "descending_triangle"
    upper, lower = cand.lines
    assert cand.level_specs == (
        LevelSpec("breakout", "down", None, lower),
        LevelSpec("invalidation", "down", None, upper),
    )


def test_tri04_symmetrical_carries_both_sides() -> None:
    """TRI-04 symmetrical: four specs in order, both sides under PSTAT-07."""
    ctx = _ctx(SYM)
    cand = _scan(ctx)[SIX_RUN_BAR]
    assert cand.family == "symmetrical_triangle"
    assert _slope_family(ctx, cand) == "symmetrical_triangle"
    upper, lower = cand.lines
    assert cand.level_specs == (
        LevelSpec("breakout", "up", None, upper),
        LevelSpec("invalidation", "up", None, lower),
        LevelSpec("breakout", "down", None, lower),
        LevelSpec("invalidation", "down", None, upper),
    )
    assert cand.textbook_bias == TEXTBOOK_BIAS["symmetrical_triangle"]


def test_tri05_height_and_static_points() -> None:
    """TRI-05 height is the line gap at the first anchor; points follow CONF-05/06/10."""
    ctx = _ctx(ASC)
    cand = _scan(ctx)[SIX_RUN_BAR]
    upper, lower = cand.lines
    atr = cand.reference_atr
    assert atr == ctx.atr14[SIX_RUN_BAR]
    raw = width_at(upper, lower, cand.anchors[0].index)
    assert cand.height == raw.quantize(Decimal(1).scaleb(-4))
    highs = [s for s in ctx.converging if s.index in (20, 36, 52)]
    lows = [s for s in ctx.converging if s.index in (28, 44, 60)]
    expected = (
        ("swing_prominence", 0),
        (
            "similarity",
            touch_points(touches(upper, highs, atr_ref=atr), touches(lower, lows, atr_ref=atr)),
        ),
        ("duration", duration_points(60 - 20, 21, 130)),
        ("reaction_depth", move_points(raw, atr)),
    )
    assert cand.static_points[:4] == expected
    assert [n for n, _ in cand.static_points] == [
        "swing_prominence", "similarity", "duration", "reaction_depth", "trend_context",
    ]


def test_tri05_swing_prominence_uses_prior_converging_swing() -> None:
    """TRI-05 / CONF-05 prominence is the move from the swing just before the run's first."""
    ctx = _ctx(VIOLATION)
    cand = _scan(ctx)[62]  # 4-swing run starting at the index-28 low; prior swing = index-20 high
    assert cand.anchors[0].index == 28
    atr = cand.reference_atr
    assert cand.static_points[0] == ("swing_prominence", move_points(Decimal(22), atr))
    assert cand.static_points[0][1] == 2


def test_wedge_rising_levels_and_bias() -> None:
    """WEDGE-01 / WEDGE-02 rising wedge breaks down through the lower line, bearish bias."""
    ctx = _ctx(RWEDGE)
    cand = _scan(ctx)[SIX_RUN_BAR]
    assert cand.family == "rising_wedge"
    assert _slope_family(ctx, cand) == "rising_wedge"
    _, lower = cand.lines
    last_high = next(a.price for a in cand.anchors if a.role == "upper" and a.index == 52)
    assert cand.level_specs == (
        LevelSpec("breakout", "down", None, lower),
        LevelSpec("invalidation", "down", last_high, None),
    )
    assert cand.textbook_bias == "bearish"


def test_wedge_falling_levels_and_bias() -> None:
    """WEDGE-01 / WEDGE-02 falling wedge breaks up through the upper line, bullish bias."""
    ctx = _ctx(mirror_points(RWEDGE, axis=135))
    cand = _scan(ctx)[SIX_RUN_BAR]
    assert cand.family == "falling_wedge"
    upper, _ = cand.lines
    last_low = next(a.price for a in cand.anchors if a.role == "lower" and a.index == 52)
    assert cand.level_specs == (
        LevelSpec("breakout", "up", None, upper),
        LevelSpec("invalidation", "up", last_low, None),
    )
    assert cand.textbook_bias == "bullish"


def test_wedge_families_are_mutually_exclusive_with_triangles() -> None:
    """WEDGE-02 each synthetic shape maps to exactly one family at the six-swing bar."""
    shapes: dict[str, Sequence[int | Decimal]] = {
        "ascending_triangle": ASC,
        "descending_triangle": mirror_points(ASC, axis=125),
        "symmetrical_triangle": SYM,
        "rising_wedge": RWEDGE,
        "falling_wedge": mirror_points(RWEDGE, axis=135),
    }
    for family, pts in shapes.items():
        assert _scan(_ctx(pts))[SIX_RUN_BAR].family == family
