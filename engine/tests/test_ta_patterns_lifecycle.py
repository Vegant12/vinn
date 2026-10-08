"""engine/tests/test_ta_patterns_lifecycle.py -- PSTAT-01..07, PAT-01..09, CONF-08 (Phase 22).

Hermetic synthetic paths only; geometric preconditions are asserted so a fixture cannot pass for
the wrong reason. Fabricated candidates are injected through a monkeypatched patterns._DETECTORS.
"""
from __future__ import annotations

import dataclasses
import datetime as dt
import time
from collections.abc import Callable, Sequence
from decimal import Decimal

import pytest

from engine.compute.adjust import AdjustedBar
from engine.ta import params, patterns
from engine.ta import pattern_params as pp
from engine.ta.indicators import TimeframeIndicators, compute_tf_indicators
from engine.ta.pattern_confidence import build_event
from engine.ta.patterns import detect_patterns, pattern_evidence, pattern_set
from engine.ta.patterns_reversal import detect_reversal
from engine.ta.pivots import confirmed_as_of, detect_pivots
from engine.ta.structure import analyze_structure
from engine.ta.swings import pattern_context
from engine.ta.timeframes import to_timeframe
from engine.ta.trendlines import level_at, lines_meet_index
from engine.ta.types import (
    CONFIDENCE_COMPONENTS,
    LevelSpec,
    PatternCandidate,
    PatternContext,
    PatternFamily,
    PatternLevel,
    PatternPoint,
    PatternRecord,
    PatternSet,
    Pivot,
    TextbookBias,
    TimeframeBar,
    Trend,
)
from engine.tests.ta_fixtures import (
    deep_fixture_paths,
    load_deep_fixture,
    mirror_points,
    path_bars,
    spike_volumes,
)

_W = 20
_L = 8
Detector = Callable[[PatternContext, int], tuple[PatternCandidate, ...]]

# Double top (P1 100, N 70, P2 102): the decline settles P2 on bar 54 and keeps falling.
_DT = [100, 60, 100, 70, 102, 60, 66]
_DT_LEGS = [_W, _L, _L, _L, _L, _L]
# Double bottom whose first post-P2 swing stays under the neckline (91): created on bar 54.
_B = [60, 100, 60, 90, 58, 80, 70]
_B_LEGS = [_W, _L, _L, _L, _L, _L]
_ASC = [100, 130, 110, 130, 114, 130, 118, 130, 122]
_SYM = [100, 140, 110, 136, 114, 132, 118, 128, 122]
_TRI_LEGS = [_W] + [_L] * 7


def _parts(
    bars: Sequence[AdjustedBar], days: Sequence[dt.date]
) -> tuple[list[TimeframeBar], list[Pivot], TimeframeIndicators, tuple[Trend, ...]]:
    last = bars[-1].ts
    tf_bars = to_timeframe(bars, timeframe="daily", as_of=last, trading_days=list(days))
    pv = confirmed_as_of(detect_pivots(tf_bars), last)
    ind = compute_tf_indicators(tf_bars, trading_days=list(days))
    trend = analyze_structure(tf_bars, pv, ind.atr14).trend_by_bar
    return tf_bars, pv, ind, tuple(trend)


def _ctx_of(bars: Sequence[AdjustedBar], days: Sequence[dt.date]) -> PatternContext:
    tf_bars, pv, ind, trend = _parts(bars, days)
    return pattern_context(tf_bars, pv, ind, trend, timeframe="daily")


def _records(
    points: Sequence[int | Decimal], legs: Sequence[int], volumes: Sequence[int] | None = None
) -> tuple[PatternContext, tuple[PatternRecord, ...]]:
    bars, days = path_bars(points, legs, volumes=volumes)
    ctx = _ctx_of(bars, days)
    return ctx, detect_patterns(ctx)


def _fam(records: Sequence[PatternRecord], family: str) -> list[PatternRecord]:
    return [r for r in records if r.event.candidate.family == family]


def _one(records: Sequence[PatternRecord], family: str) -> PatternRecord:
    found = _fam(records, family)
    assert len(found) == 1, [(r.event.candidate.family, r.event.status) for r in records]
    return found[0]


def _event_bars(ctx: PatternContext) -> set[int]:
    dates = {
        s.settled_on for s in (*ctx.reversal, *ctx.converging) if s.settled_on is not None
    } | {s.confirmed_date for s in ctx.raw}
    return {i for i, b in enumerate(ctx.tf_bars) if b.closed_on in dates}


def _real_candidate(ctx: PatternContext, family: str) -> PatternCandidate:
    for c in range(len(ctx.tf_bars)):
        for cand in detect_reversal(ctx, c):
            if cand.family == family:
                return cand
    raise AssertionError(f"no {family} candidate")


def _inject(monkeypatch: pytest.MonkeyPatch, detector: Detector) -> None:
    monkeypatch.setattr(patterns, "_DETECTORS", (detector,))


def _fabricated(
    ctx: PatternContext, c: int, specs: tuple[LevelSpec, ...], *,
    family: PatternFamily = "double_bottom",
) -> PatternCandidate:
    bar = ctx.tf_bars[c]
    return PatternCandidate(
        timeframe="daily", family=family, textbook_bias="bullish",
        anchors=(PatternPoint("p1", bar.closed_on, c, bar.close),),
        lines=(), level_specs=specs, created_on=bar.closed_on, created_index=c,
        reference_atr=Decimal(4), height=Decimal(10),
        static_points=tuple((name, 0) for name in CONFIDENCE_COMPONENTS[:5]),
    )


def _margin(rec: PatternRecord) -> Decimal:
    return pp.PATTERN_CONFIRM_MARGIN_ATR * rec.event.candidate.reference_atr


def _level(rec: PatternRecord, role: str) -> Decimal:
    return next(lv.price for lv in rec.event.levels if lv.role == role)


# ---------------------------------------------------------------------------------------------
# Lifecycle: PSTAT-01..07
# ---------------------------------------------------------------------------------------------


def test_pstat_01_pstat_02_double_bottom_confirms_on_a_later_close() -> None:
    """PSTAT-01 PSTAT-02: a close beyond the neckline by the ATR margin confirms, after creation."""
    ctx, recs = _records([*_B, 110], [*_B_LEGS, _L])
    rec = _one(recs, "double_bottom")
    assert rec.event.status == "confirmed"
    assert rec.confirmed_index is not None
    assert rec.confirmed_index > rec.event.candidate.created_index
    assert rec.event.confirmed_on == ctx.tf_bars[rec.confirmed_index].closed_on
    assert rec.event.confirmed_side == "up"
    neck = _level(rec, "neckline")
    assert ctx.tf_bars[rec.confirmed_index].close > neck + _margin(rec)
    first = next(
        i for i in range(rec.event.candidate.created_index + 1, len(ctx.tf_bars))
        if ctx.tf_bars[i].close > neck + _margin(rec)
    )
    assert rec.confirmed_index == first


def test_pstat_02_close_inside_the_margin_does_not_confirm() -> None:
    """PSTAT-02: closing above the neckline by less than the margin leaves it developing."""
    ctx, recs = _records([*_B, 92], [*_B_LEGS, _L])
    rec = _one(recs, "double_bottom")
    neck = _level(rec, "neckline")
    after = [b.close for b in ctx.tf_bars[rec.event.candidate.created_index + 1:]]
    assert neck < max(after) <= neck + _margin(rec)
    assert rec.event.status == "developing"
    assert rec.confirmed_index is None


def test_pstat_02_breakout_on_the_creation_bar_confirms_next_bar() -> None:
    """PSTAT-02: a breakout close on the creation bar confirms no earlier than created + 1."""
    ctx, recs = _records(mirror_points(_DT, axis=80), _DT_LEGS)
    rec = _one(recs, "double_bottom")
    created = rec.event.candidate.created_index
    assert ctx.tf_bars[created].close > _level(rec, "neckline") + _margin(rec)
    assert rec.confirmed_index == created + 1
    assert patterns._first_eval_index(rec.event.candidate) == created + 1


def test_pstat_03_close_below_the_lows_invalidates() -> None:
    """PSTAT-03: a close below min(L1, L2) after creation yields invalidated with its date."""
    ctx, recs = _records([*_B, 40], [*_B_LEGS, _L])
    rec = _one(recs, "double_bottom")
    assert rec.event.status == "invalidated"
    assert rec.invalidated_index is not None
    assert rec.event.invalidated_on == ctx.tf_bars[rec.invalidated_index].closed_on
    assert ctx.tf_bars[rec.invalidated_index].close < _level(rec, "invalidation")
    assert rec.confirmed_index is None


def test_pstat_03_invalidation_is_checked_before_confirmation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """PSTAT-03: one close beyond both levels (breakout 100, invalidation 120) invalidates."""
    bars, days = path_bars([100, 130, 125, 110], [_W, 2, 2])
    ctx = _ctx_of(bars, days)
    c = 22
    assert c in _event_bars(ctx)
    cand = _fabricated(ctx, c, (
        LevelSpec("breakout", "up", Decimal(100), None),
        LevelSpec("invalidation", "up", Decimal(120), None),
    ))
    assert ctx.tf_bars[c].close >= Decimal(120)
    nxt = ctx.tf_bars[c + 1].close
    assert Decimal(100) + _margin_of(cand) < nxt < Decimal(120)
    _inject(monkeypatch, lambda _ctx, k: (cand,) if k == c else ())
    rec = detect_patterns(ctx)[0]
    assert rec.event.status == "invalidated"
    assert rec.invalidated_index == c + 1
    assert rec.confirmed_index is None


def _margin_of(cand: PatternCandidate) -> Decimal:
    return pp.PATTERN_CONFIRM_MARGIN_ATR * cand.reference_atr


def test_pstat_04_confirmed_pattern_keeps_status_above_the_frozen_level() -> None:
    """PSTAT-04: a close back under the neckline but above the frozen level stays confirmed."""
    ctx, recs = _records([*_B, 110, 80], [*_B_LEGS, _L, _L])
    rec = _one(recs, "double_bottom")
    assert rec.event.status == "confirmed"
    assert rec.confirmed_index is not None
    later = [b.close for b in ctx.tf_bars[rec.confirmed_index + 1:]]
    assert min(later) < _level(rec, "neckline")
    assert min(later) > _level(rec, "invalidation")


def test_pstat_04_close_beyond_the_frozen_level_invalidates_in_window() -> None:
    """PSTAT-04: a later close below the frozen invalidation level invalidates within the window."""
    ctx, recs = _records([*_B, 110, 40], [*_B_LEGS, _L, _L])
    rec = _one(recs, "double_bottom")
    assert rec.confirmed_index is not None and rec.invalidated_index is not None
    assert rec.event.status == "invalidated"
    assert rec.event.confirmed_on is not None
    assert rec.invalidated_index - rec.confirmed_index <= pp.PATTERN_REPORT_BARS_DAILY
    assert ctx.tf_bars[rec.invalidated_index].close < _level(rec, "invalidation")
    assert rec.end_index is None


def test_pstat_05_developing_pattern_expires_by_age(monkeypatch: pytest.MonkeyPatch) -> None:
    """PSTAT-05: a double bottom that never confirms expires PATTERN_MAX_AGE_BARS after creation."""
    monkeypatch.setattr(pp, "PATTERN_MAX_AGE_BARS_DAILY", 5)
    _, recs = _records(_B, _B_LEGS)
    rec = _one(recs, "double_bottom")
    created = rec.event.candidate.created_index
    assert rec.expired_index == created + 5
    assert rec.end_index == rec.expired_index
    assert rec.event.status == "developing"


def test_pstat_05_symmetrical_triangle_expires_when_the_lines_meet() -> None:
    """PSTAT-05: a symmetrical triangle expires no later than the bar its lines meet."""
    _, recs = _records([*_SYM, 126, 123, 125, 124], [*_TRI_LEGS, 3, 3, 3, 3])
    rec = _one(recs, "symmetrical_triangle")
    meet = lines_meet_index(rec.event.candidate.lines[0], rec.event.candidate.lines[1])
    assert meet is not None and rec.expired_index is not None
    assert rec.expired_index <= meet
    assert rec.expired_index - rec.event.candidate.created_index < pp.PATTERN_MAX_AGE_BARS_DAILY
    assert rec.end_index == rec.expired_index


def test_pstat_06_every_record_carries_breakout_and_invalidation_levels() -> None:
    """PSTAT-06: levels hold a breakout or neckline and an invalidation; lines project to as_of."""
    for pts, legs in (
        (_B, _B_LEGS), ([*_B, 110], [*_B_LEGS, _L]), ([*_B, 40], [*_B_LEGS, _L]),
        (_ASC, _TRI_LEGS), (_SYM, _TRI_LEGS),
    ):
        _, recs = _records(pts, legs)
        assert recs
        for rec in recs:
            roles = {lv.role for lv in rec.event.levels}
            assert roles & {"breakout", "neckline"}
            assert "invalidation" in roles
    ctx, recs = _records(_ASC, _TRI_LEGS)
    rec = _one(recs, "ascending_triangle")
    assert rec.event.status == "developing"
    upper = rec.event.candidate.lines[0]
    expected = level_at(upper, len(ctx.tf_bars) - 1).quantize(
        Decimal(1).scaleb(-params.PRICE_QUANT_DP)
    )
    assert _level(rec, "breakout") == expected


def test_pstat_07_symmetrical_triangle_confirms_one_side_only() -> None:
    """PSTAT-07: a downside break confirms the down side and only its two levels remain."""
    _, dev = _records(_SYM, _TRI_LEGS)
    rec = _one(dev, "symmetrical_triangle")
    assert rec.event.status == "developing"
    assert rec.invalidated_index is None
    assert len(rec.event.levels) == 4
    _, recs = _records([*_SYM, 90], [*_TRI_LEGS, _L])
    rec = _one(recs, "symmetrical_triangle")
    assert rec.event.status == "confirmed"
    assert rec.event.confirmed_side == "down"
    assert len(rec.event.levels) == 2
    assert {lv.side for lv in rec.event.levels} == {"down"}
    assert {lv.role for lv in rec.event.levels} == {"breakout", "invalidation"}


# ---------------------------------------------------------------------------------------------
# Creation and identity: PAT-01..05, PAT-09
# ---------------------------------------------------------------------------------------------


def test_pat_01_no_candidate_while_atr_is_unavailable() -> None:
    """PAT-01: turns that all fall inside the ATR warm-up never create a candidate."""
    ctx, recs = _records(_DT, [2, 2, 2, 2, 2, 2])
    assert all(a is None for a in ctx.atr14)
    assert recs == ()


def test_pat_02_pat_03_detectors_run_on_event_bars_and_identity_is_created_once(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """PAT-02 PAT-03: event-bar-only calls; one candidate returned twice yields one record."""
    bars, days = path_bars([*_B, 110], [*_B_LEGS, _L])
    ctx = _ctx_of(bars, days)
    cand = _real_candidate(ctx, "double_bottom")
    events = sorted(_event_bars(ctx))
    later = next(i for i in events if i > cand.created_index)
    calls: list[int] = []

    def wrapper(_ctx: PatternContext, c: int) -> tuple[PatternCandidate, ...]:
        calls.append(c)
        return (cand,) if c in (cand.created_index, later) else ()

    _inject(monkeypatch, wrapper)
    recs = detect_patterns(ctx)
    assert sorted(calls) == events
    assert len(calls) < len(ctx.tf_bars)
    assert len(recs) == 1


def test_pat_04_candidate_already_beyond_invalidation_is_not_created(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """PAT-04: a close from the last anchor to creation beyond invalidation blocks creation."""
    bars, days = path_bars(_DT, _DT_LEGS)
    ctx = _ctx_of(bars, days)
    cand = _real_candidate(ctx, "double_top")
    assert len(detect_patterns(ctx)) >= 1
    tight = dataclasses.replace(cand, level_specs=(
        LevelSpec("neckline", "down", Decimal(69), None),
        LevelSpec("invalidation", "down", Decimal(80), None),
    ))
    last_anchor = max(a.index for a in tight.anchors)
    assert max(b.close for b in ctx.tf_bars[last_anchor:tight.created_index + 1]) > Decimal(80)
    _inject(monkeypatch, lambda _ctx, c: (tight,) if c == tight.created_index else ())
    assert detect_patterns(ctx) == ()
    _inject(monkeypatch, lambda _ctx, c: (cand,) if c == cand.created_index else ())
    assert len(detect_patterns(ctx)) == 1


def test_pat_05_near_miss_double_top_yields_no_record() -> None:
    """PAT-05: a near-miss double top (peaks outside the similarity gate) is never reported."""
    pts = list(_DT)
    pts[4] = 112
    ctx, recs = _records(pts, _DT_LEGS)
    atr = ctx.atr14[-1]
    assert atr is not None
    assert Decimal(112 - 100) > pp.DOUBLE_SIMILARITY_ATR * atr
    assert not _fam(recs, "double_top")


def test_pat_09_overlapping_triangle_runs_create_one_instance_while_developing() -> None:
    """PAT-09: a second triangle run is suppressed while the first is developing, then allowed."""
    _, recs = _records(_ASC, _TRI_LEGS)
    tri = _fam(recs, "ascending_triangle")
    assert [r.event.candidate.created_index for r in tri] == [62]
    ext = [150, 143, 147, 140, 144]
    _, more = _records([*_ASC, *ext], [*_TRI_LEGS, 5, 4, 4, 4, 4])
    created = [r.event.candidate.created_index for r in _fam(more, "ascending_triangle")]
    first = _fam(more, "ascending_triangle")[0]
    assert created[0] == 62 and 70 not in created
    assert len(created) >= 2
    assert first.confirmed_index is not None and first.confirmed_index <= created[1]


# ---------------------------------------------------------------------------------------------
# Confidence at confirmation: CONF-08
# ---------------------------------------------------------------------------------------------


def _bv(rec: PatternRecord) -> int:
    return dict(rec.event.confidence_points)["breakout_volume"]


def test_conf_08_breakout_volume_scored_at_confirmation_only() -> None:
    """CONF-08: a spike on the confirmation bar scores 2; a developing record scores 0."""
    ctx, base = _records([*_B, 110], [*_B_LEGS, _L])
    rec = _one(base, "double_bottom")
    assert rec.confirmed_index is not None
    n = len(ctx.tf_bars)
    _, spiked = _records(
        [*_B, 110], [*_B_LEGS, _L], spike_volumes(n, at=[rec.confirmed_index])
    )
    srec = _one(spiked, "double_bottom")
    assert ctx.vol_ratio[rec.confirmed_index] is not None
    assert srec.confirmed_index == rec.confirmed_index
    assert _bv(srec) == 2
    _, dev = _records(_B, _B_LEGS)
    assert _bv(_one(dev, "double_bottom")) == 0


# ---------------------------------------------------------------------------------------------
# Cost
# ---------------------------------------------------------------------------------------------


def test_cost_detect_patterns_deep_daily_under_2s() -> None:
    """Cost: detect_patterns on a deep daily context stays under 2 s (called per timeframe/date)."""
    path = next(p for p in deep_fixture_paths() if p.name.startswith("bbca"))
    _, bars, days = load_deep_fixture(path)
    ctx = _ctx_of(bars, days)
    assert len(ctx.tf_bars) > 1000
    start = time.monotonic()
    detect_patterns(ctx)
    assert time.monotonic() - start < 2.0


# ---------------------------------------------------------------------------------------------
# Reporting: PAT-06, PAT-07
# ---------------------------------------------------------------------------------------------


def _base_candidate() -> tuple[PatternContext, PatternCandidate]:
    bars, days = path_bars(_DT, _DT_LEGS)
    ctx = _ctx_of(bars, days)
    return ctx, _real_candidate(ctx, "double_top")


_D = Decimal(100)


def _mk(
    base: PatternCandidate, family: PatternFamily, bias: TextbookBias, lo: int, hi: int, *,
    status: str = "developing", end: int | None = None, expired: int | None = None,
) -> PatternRecord:
    date = base.created_on
    cand = dataclasses.replace(
        base, family=family, textbook_bias=bias, created_index=hi,
        anchors=(PatternPoint("p1", date, lo, _D), PatternPoint("p2", date, hi, _D)),
    )
    confirmed = status == "confirmed"
    event = build_event(
        cand, status="confirmed" if confirmed else "developing",
        confirmed_on=date if confirmed else None, confirmed_side="up" if confirmed else None,
        invalidated_on=None,
        levels=(PatternLevel("neckline", "up", _D), PatternLevel("invalidation", "up", _D)),
        breakout_points=0,
    )
    return PatternRecord(event, None, None, expired, end)


def test_pat_07_report_cap_keeps_the_six_latest_in_order() -> None:
    """PAT-07: only reported records count, the 6 latest by creation order, in that order."""
    ctx, base = _base_candidate()
    recs = [_mk(base, "double_top", "bearish", 10 + i, 20 + i) for i in range(8)]
    recs.append(_mk(base, "double_top", "bearish", 1, 40, end=45))
    recs.append(_mk(base, "double_top", "bearish", 1, 41, expired=44))
    out = pattern_set(recs, ctx)
    assert len(out.events) == pp.MAX_PATTERNS_REPORTED == 6
    assert [e.candidate.created_index for e in out.events] == [22, 23, 24, 25, 26, 27]


def test_pat_07_confirmed_pattern_reported_for_the_window_then_retired() -> None:
    """PAT-07: a confirmed record is reported for PATTERN_REPORT_BARS bars after confirmation."""
    pts = [*_B, 110, 105]
    legs = [*_B_LEGS, _L, 30]
    ctx, recs = _records(pts, legs)
    rec = _one(recs, "double_bottom")
    assert rec.confirmed_index is not None
    assert rec.end_index == rec.confirmed_index + pp.PATTERN_REPORT_BARS_DAILY + 1
    assert rec.event not in pattern_set(recs, ctx).events
    short_ctx, short = _records([*_B, 110, 105], [*_B_LEGS, _L, 5])
    assert _one(short, "double_bottom").end_index is None
    assert _one(short, "double_bottom").event in pattern_set(short, short_ctx).events


def test_pat_06_opposite_bias_overlap_is_a_conflict() -> None:
    """PAT-06: overlapping developing double top and bottom list one conflict string."""
    ctx, base = _base_candidate()
    recs = [
        _mk(base, "double_top", "bearish", 10, 30), _mk(base, "double_bottom", "bullish", 20, 40),
    ]
    assert pattern_set(recs, ctx).conflicts == ("double_top_vs_double_bottom",)
    tri = [
        _mk(base, "ascending_triangle", "bullish", 10, 30, status="confirmed"),
        _mk(base, "double_top", "bearish", 20, 40),
    ]
    assert pattern_set(tri, ctx).conflicts == ("double_top_vs_ascending_triangle",)


def test_pat_06_wedges_neutral_and_disjoint_spans_make_no_conflict() -> None:
    """PAT-06: wedges, neutral instances and non-overlapping spans are not conflicts."""
    ctx, base = _base_candidate()
    bull = _mk(base, "double_bottom", "bullish", 10, 30)
    assert pattern_set([_mk(base, "rising_wedge", "bearish", 10, 30), bull], ctx).conflicts == ()
    assert pattern_set(
        [_mk(base, "symmetrical_triangle", "neutral", 10, 30), bull], ctx
    ).conflicts == ()
    assert pattern_set([_mk(base, "double_top", "bearish", 50, 70), bull], ctx).conflicts == ()


def test_pat_06_duplicates_collapse_and_strings_follow_family_order() -> None:
    """PAT-06: duplicate pairs collapse and the strings sort by the PATTERN_FAMILIES index pair."""
    ctx, base = _base_candidate()
    recs = [
        _mk(base, "ascending_triangle", "bullish", 10, 40),
        _mk(base, "head_and_shoulders", "bearish", 10, 40),
        _mk(base, "double_bottom", "bullish", 10, 40),
        _mk(base, "double_bottom", "bullish", 11, 41),
    ]
    assert pattern_set(recs, ctx).conflicts == (
        "double_bottom_vs_head_and_shoulders", "head_and_shoulders_vs_ascending_triangle",
    )


def test_pat_07_settled_swing_counts_match_the_context() -> None:
    """PAT-07: the set reports the number of settled swings of each scale."""
    ctx, recs = _records(_ASC, _TRI_LEGS)
    out = pattern_set(recs, ctx)
    assert out.settled_reversal_swings == sum(1 for s in ctx.reversal if s.settled_on is not None)
    assert out.settled_converging_swings == sum(
        1 for s in ctx.converging if s.settled_on is not None
    )
    assert out.settled_converging_swings > 0


def test_pat_07_pattern_evidence_equals_set_of_detected_records() -> None:
    """PAT-07: pattern_evidence is pattern_set(detect_patterns(ctx), ctx) and handles no bars."""
    bars, days = path_bars([*_B, 110], [*_B_LEGS, _L])
    tf_bars, pv, ind, trend = _parts(bars, days)
    ctx = pattern_context(tf_bars, pv, ind, trend, timeframe="daily")
    expected = pattern_set(detect_patterns(ctx), ctx)
    assert pattern_evidence(tf_bars, pv, ind, trend, timeframe="daily") == expected
    assert expected.events
    empty = compute_tf_indicators([], trading_days=[])
    assert pattern_evidence([], [], empty, [], timeframe="daily") == PatternSet((), (), 0, 0)


def test_pat_07_multiple_patterns_are_reported_side_by_side() -> None:
    """PAT-07: a confirmed ascending triangle then a pole and bull flag report both families."""
    pts = [*_ASC, 150, 143, 147, 140, 144]
    legs = [*_TRI_LEGS, 5, 4, 4, 4, 4]
    bars, days = path_bars(pts, legs)
    tf_bars, pv, ind, trend = _parts(bars, days)
    out = pattern_evidence(tf_bars, pv, ind, trend, timeframe="daily")
    fams = {e.candidate.family for e in out.events}
    assert {"ascending_triangle", "bull_flag"} <= fams
    assert any(
        e.candidate.family == "ascending_triangle" and e.status == "confirmed" for e in out.events
    )
