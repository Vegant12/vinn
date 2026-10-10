"""Phase 23 TA-16 divergence. Hermetic."""
from __future__ import annotations

import dataclasses
import datetime as dt
from collections.abc import Callable, Sequence
from decimal import Decimal
from functools import cache
from pathlib import Path

import pytest

import engine.ta.divergence as divergence_module
from engine.compute.adjust import AdjustedBar
from engine.ta import confirm_params as cp
from engine.ta.breakouts import detect_breakouts
from engine.ta.divergence import (
    _live,
    _resolve,
    detect_divergences,
    divergence_facts,
    divergence_set,
    pair_divergence,
)
from engine.ta.indicators import compute_tf_indicators
from engine.ta.levels import level_context
from engine.ta.momentum import TimeframeMomentum, compute_tf_momentum
from engine.ta.pivots import pivots_from_bars
from engine.ta.structure import StructureResult, analyze_structure
from engine.ta.swings import pattern_context
from engine.ta.timeframes import to_timeframe
from engine.ta.types import (
    BreakoutEvent,
    BreakoutTrigger,
    DivergenceEvent,
    DivergenceFact,
    PatternContext,
    StructureEvent,
    Swing,
    Timeframe,
    TimeframeBar,
)
from engine.tests.ta_fixtures import (
    WARMUP_BARS,
    deep_fixture_paths,
    divergence_path,
    load_deep_fixture,
    load_replay_bars,
    load_replay_trading_days,
    path_bars,
    turn_indices,
)
from engine.tests.walk_forward import (
    PerturbFn,
    WalkForwardViolation,
    assert_events_walk_forward,
    assert_future_invariant,
    crash_future,
    decimate,
    spike_future,
    walk_forward_dates,
)

Days = Sequence[dt.date]
Bars = Sequence[AdjustedBar]


def _inputs_as_of(
    bars: Bars, d: dt.date, td: Days, tf: Timeframe = "daily"
) -> tuple[PatternContext, TimeframeMomentum, StructureResult, list[BreakoutEvent]]:
    """Every input as of d, exactly as compute_ta_evidence builds it."""
    days = [x for x in td if x <= d]
    tf_bars = to_timeframe(bars, timeframe=tf, as_of=d, trading_days=days)
    pv = pivots_from_bars(bars, timeframe=tf, as_of=d, trading_days=days)
    ind = compute_tf_indicators(tf_bars, trading_days=days)
    structure = analyze_structure(tf_bars, pv, ind.atr14)
    events = detect_breakouts(level_context(tf_bars, pv, ind), structure)
    ctx = pattern_context(tf_bars, pv, ind, structure.trend_by_bar, timeframe=tf)
    return ctx, compute_tf_momentum(tf_bars), structure, events


def _inputs(
    bars: Bars, days: Days, tf: Timeframe = "daily"
) -> tuple[PatternContext, TimeframeMomentum, StructureResult, list[BreakoutEvent]]:
    return _inputs_as_of(bars, bars[-1].ts, days, tf)


def _facts(bars: Bars, days: Days) -> tuple[DivergenceFact, ...]:
    ctx, mom, _, _ = _inputs(bars, days)
    return divergence_facts(ctx, mom)


def _by(facts: Sequence[DivergenceFact], indicator: str, kind: str) -> list[DivergenceFact]:
    return [f for f in facts if f.indicator == indicator and f.kind == kind]


@pytest.mark.parametrize("kind", ["bearish", "bullish"])
def test_div_01_positive_fixtures_four_way(kind: str) -> None:
    """DIV-01: the fixture yields the divergence for both RSI and MACD over its two settled
    swings (bearish and bullish)."""
    bars, days, (i1, i2) = divergence_path(kind)  # type: ignore[arg-type]
    facts = _facts(bars, days)
    for ind in ("rsi", "macd"):
        got = _by(facts, ind, kind)
        assert len(got) == 1, (ind, facts)
        assert (got[0].first_index, got[0].second_index) == (i1, i2)


def test_div_01_anchors_are_settled_consecutive_same_kind_swings() -> None:
    """DIV-01: facts pair consecutive same-kind settled reversal swings only."""
    bars, days, _ = divergence_path("bearish")
    ctx, mom, _, _ = _inputs(bars, days)
    settled = [s for s in ctx.reversal if s.settled_on is not None]
    pairs = {
        (a.index, b.index)
        for kind in ("high", "low")
        for a, b in zip(
            [s for s in settled if s.kind == kind], [s for s in settled if s.kind == kind][1:],
            strict=False,
        )
    }
    facts = divergence_facts(ctx, mom)
    assert facts
    assert all((f.first_index, f.second_index) in pairs for f in facts)


def test_div_02_values_are_read_at_the_pivot_bar() -> None:
    """DIV-02: first/second values are the indicator at the pivot bar, not the confirmation bar."""
    bars, days, (i1, i2) = divergence_path("bearish")
    ctx, mom, _, _ = _inputs(bars, days)
    facts = divergence_facts(ctx, mom)
    for f in facts:
        series = mom.rsi14 if f.indicator == "rsi" else mom.macd
        assert f.first_value == series[f.first_index]
        assert f.second_value == series[f.second_index]
    assert mom.rsi14[i1] != mom.rsi14[i1 + 2]  # a confirmation-bar read would differ


def test_div_01_span_window() -> None:
    """DIV-01: a span above DIV_MAX_SPAN_BARS_DAILY yields no fact."""
    bars, days, _ = divergence_path("bearish", second_leg_bars=140)
    assert _by(_facts(bars, days), "rsi", "bearish") == []
    assert _by(_facts(bars, days), "macd", "bearish") == []


def test_div_01_pair_span_below_minimum() -> None:
    """DIV-01: pair_divergence rejects a span below the minimum."""
    bars, days, (i1, i2) = divergence_path("bearish")
    ctx, mom, _, _ = _inputs(bars, days)
    a = next(s for s in ctx.reversal if s.index == i1)
    b = next(s for s in ctx.reversal if s.index == i2)
    assert pair_divergence(a, b, mom.rsi14, ctx.atr14, indicator="rsi", timeframe="daily") == (
        "bearish"
    )
    close: Swing = Swing(
        b.timeframe, b.kind, b.formed_on, b.confirmed_date, b.price, i1 + 1, b.settled_on
    )
    assert (
        pair_divergence(a, close, mom.rsi14, ctx.atr14, indicator="rsi", timeframe="daily")
        is None
    )


def test_div_03_lower_high_is_not_bearish_divergence() -> None:
    """DIV-03: a lower second high is not a regular bearish divergence."""
    bars, days, _ = divergence_path("bearish", second=155)
    assert _by(_facts(bars, days), "rsi", "bearish") == []
    assert _by(_facts(bars, days), "macd", "bearish") == []


def test_div_03_equal_high_inside_price_threshold() -> None:
    """DIV-03: an equal high is inside DIV_PRICE_MIN_ATR, so no divergence."""
    bars, days, _ = divergence_path("bearish", second=160)
    assert _by(_facts(bars, days), "rsi", "bearish") == []
    assert _by(_facts(bars, days), "macd", "bearish") == []


def test_div_01_provisional_second_swing_gives_no_fact() -> None:
    """DIV-01: the second high is provisional (unsettled), so no fact is built from it."""
    bars, days, _ = divergence_path("bearish", settle=False)
    assert _facts(bars, days) == ()


def test_div_04_indicators_are_independent(monkeypatch: pytest.MonkeyPatch) -> None:
    """DIV-04: raising the RSI delta removes only the RSI fact; the MACD fact remains."""
    bars, days, _ = divergence_path("bearish")
    monkeypatch.setattr(cp, "DIV_RSI_MIN_DELTA", Decimal("90"))
    facts = _facts(bars, days)
    assert _by(facts, "rsi", "bearish") == []
    assert len(_by(facts, "macd", "bearish")) == 1


def test_div_04_macd_warmup_unavailable_is_not_an_error() -> None:
    """DIV-04: a series too short for MACD yields no macd fact, never an error."""
    bars, days, _ = divergence_path("bearish")
    short_bars, short_days = bars[:30], days[:30]
    facts = _facts(short_bars, short_days)
    assert _by(facts, "macd", "bearish") == []
    assert _by(facts, "macd", "bullish") == []


def test_div_05_detected_on_is_second_anchor_settled_on_and_order() -> None:
    """DIV-05: detected_on == the second anchor's settled_on; facts are ordered."""
    bars, days, (_, i2) = divergence_path("bearish")
    ctx, mom, _, _ = _inputs(bars, days)
    facts = divergence_facts(ctx, mom)
    second = next(s for s in ctx.reversal if s.index == i2)
    assert second.settled_on is not None
    assert all(f.detected_on == second.settled_on for f in facts)
    assert [f.indicator for f in facts] == ["rsi", "macd"]


# ---------------------------------------------------------------------------------------------
# DIV-06 / DIV-07: status replay and reporting
# ---------------------------------------------------------------------------------------------

_BASE_PTS = [150, 100, 160, 130, 165, 120, 140]
_BASE_LEGS = [WARMUP_BARS, 20, 6, 15, 10, 6]


def _events_for(pts: Sequence[int], legs: Sequence[int]) -> tuple[DivergenceEvent, ...]:
    bars, days = path_bars(pts, legs)
    ctx, mom, st, ev = _inputs(bars, days)
    return detect_divergences(ctx, mom, st, ev)


def _tbar(i: int, close: int) -> TimeframeBar:
    d = dt.date(2024, 1, 1) + dt.timedelta(days=i)
    px = Decimal(close)
    return TimeframeBar("daily", d, d, d, px, px, px, px, 1000, 1000, 1)


def _fact(detected: dt.date, kind: str = "bearish") -> DivergenceFact:
    return DivergenceFact(
        "daily", "rsi", kind, detected, detected, 0, 5,  # type: ignore[arg-type]
        Decimal(160), Decimal(165), Decimal(70), Decimal(60), 5, detected,
    )


def _sevent(on: dt.date, direction: str = "bearish") -> StructureEvent:
    return StructureEvent(
        "daily", "BOS", direction, "bearish", "low", Decimal(120),  # type: ignore[arg-type]
        on, on, on, Decimal(119),
    )


def _trigger(on: dt.date, direction: str = "breakdown") -> BreakoutTrigger:
    return BreakoutTrigger(
        "daily", direction, on, Decimal(100), Decimal(101), (), Decimal(100),  # type: ignore[arg-type]
        Decimal(99), None, None, "bearish",
    )


def test_div06_replay_order_pin() -> None:
    """DIV-06: invalidation beats a same-bar structure event, and a structure event beats a
    same-bar trigger."""
    bars = [_tbar(i, c) for i, c in enumerate([150, 150, 150, 170])]
    status, resolved, sref, trig = _resolve(
        _fact(bars[2].closed_on), bars,
        [_sevent(bars[3].closed_on)], [_trigger(bars[3].closed_on)],
    )
    assert (status, resolved, sref, trig) == ("invalidated", bars[3].closed_on, None, None)

    bars2 = [_tbar(i, c) for i, c in enumerate([150, 150, 150, 140])]
    status, resolved, sref, trig = _resolve(
        _fact(bars2[2].closed_on), bars2,
        [_sevent(bars2[3].closed_on)], [_trigger(bars2[3].closed_on)],
    )
    assert status == "confirmed" and sref is not None and trig is None
    assert resolved == bars2[3].closed_on

    # wrong-direction structure event and trigger do not confirm
    status, resolved, sref, trig = _resolve(
        _fact(bars2[2].closed_on), bars2,
        [_sevent(bars2[3].closed_on, "bullish")], [_trigger(bars2[3].closed_on, "breakout")],
    )
    assert (status, resolved, sref, trig) == ("detected", None, None, None)


def test_div06_confirmed_invalidated_expired() -> None:
    """DIV-06: a decline through the low confirms via a Tier 1 reference, a rally through the
    second high invalidates, and a quiet drift for DIV_MAX_AGE bars expires."""
    confirmed = _events_for([*_BASE_PTS, 100], [*_BASE_LEGS, 10])
    assert {e.status for e in confirmed} == {"confirmed"}
    for e in confirmed:
        assert (e.confirmed_by_structure is None) != (e.confirmed_by_trigger is None)
        assert e.resolved_on is not None

    invalid = _events_for([*_BASE_PTS, 175], [*_BASE_LEGS, 10])
    assert {e.status for e in invalid} == {"invalidated"}

    age = cp.DIV_MAX_AGE_BARS_DAILY
    expired = _events_for([*_BASE_PTS, 131, 132], [*_BASE_LEGS, 2, age + 1])
    assert {e.status for e in expired} == {"expired"}
    assert all(e.resolved_on is not None for e in expired)

    pending = _events_for(_BASE_PTS, _BASE_LEGS)
    assert {e.status for e in pending} == {"detected"}
    assert all(e.resolved_on is None for e in pending)


def test_div07_reported_bound() -> None:
    """DIV-07: divergence_set keeps only the most recent MAX_DIVERGENCES_REPORTED events."""
    ev = _events_for(_BASE_PTS, _BASE_LEGS)
    fake = tuple(ev) * 5
    out = divergence_set(fake)
    assert len(out) == cp.MAX_DIVERGENCES_REPORTED
    assert out == fake[-cp.MAX_DIVERGENCES_REPORTED :]
    assert divergence_set(ev) == ev


# ---------------------------------------------------------------------------------------------
# Walk-forward, future invariance and mutants
# ---------------------------------------------------------------------------------------------

TICKERS = ("BBCA", "BBRI", "CBDK")
PERTURBS = (spike_future, crash_future)
REPLAY_STEP = 5
DEEP_STEP = 25
REPLAY_TFS: tuple[Timeframe, ...] = ("daily", "weekly")


@cache
def _replay(ticker: str) -> tuple[list[AdjustedBar], list[dt.date]]:
    return load_replay_bars(ticker), load_replay_trading_days()


@cache
def _deep(path: Path) -> tuple[str, list[AdjustedBar], list[dt.date]]:
    return load_deep_fixture(path)


def _load_deep(name: str) -> tuple[list[AdjustedBar], list[dt.date]]:
    path = next(p for p in deep_fixture_paths() if p.stem == name)
    _, bars, days = _deep(path)
    return bars, days


def _facts_fn(tf: Timeframe) -> Callable[[Bars, dt.date, Days], list[DivergenceFact]]:
    def fn(b: Bars, d: dt.date, td: Days) -> list[DivergenceFact]:
        ctx, mom, st, ev = _inputs_as_of(b, d, td, tf)
        return [e.fact for e in detect_divergences(ctx, mom, st, ev)]

    return fn


def _set_fn(tf: Timeframe) -> Callable[[Bars, dt.date, Days], tuple[DivergenceEvent, ...]]:
    def fn(b: Bars, d: dt.date, td: Days) -> tuple[DivergenceEvent, ...]:
        ctx, mom, st, ev = _inputs_as_of(b, d, td, tf)
        return divergence_set(detect_divergences(ctx, mom, st, ev))

    return fn


@pytest.mark.parametrize("tf", REPLAY_TFS)
@pytest.mark.parametrize("ticker", TICKERS)
def test_div_walk_forward_facts_replay(ticker: str, tf: Timeframe) -> None:
    """DIV-05: divergence facts known by d are identical in every later run (replay)."""
    bars, days = _replay(ticker)
    dates = decimate(walk_forward_dates(bars), step=REPLAY_STEP)
    assert_events_walk_forward(
        _facts_fn(tf), bars, days, dates, known_on=lambda f: f.detected_on
    )


@pytest.mark.parametrize("name", [p.stem for p in deep_fixture_paths()])
def test_div_walk_forward_facts_deep(name: str) -> None:
    """DIV-05: facts walk-forward on deep daily history."""
    bars, days = _load_deep(name)
    dates = decimate(walk_forward_dates(bars), step=DEEP_STEP)
    assert_events_walk_forward(
        _facts_fn("daily"), bars, days, dates, known_on=lambda f: f.detected_on
    )


@pytest.mark.parametrize("perturb", PERTURBS)
@pytest.mark.parametrize("tf", REPLAY_TFS)
@pytest.mark.parametrize("ticker", TICKERS)
def test_div_future_invariant_replay(ticker: str, tf: Timeframe, perturb: PerturbFn) -> None:
    """DIV-06: the divergence set as of d is identical whether later bars are absent, spiked or
    crashed (replay)."""
    bars, days = _replay(ticker)
    dates = decimate(walk_forward_dates(bars), step=REPLAY_STEP)
    assert_future_invariant(_set_fn(tf), bars, days, dates, perturb=perturb)


@pytest.mark.parametrize("perturb", PERTURBS)
@pytest.mark.parametrize("name", [p.stem for p in deep_fixture_paths()])
def test_div_future_invariant_deep(name: str, perturb: PerturbFn) -> None:
    """DIV-06: future invariance on deep daily history."""
    bars, days = _load_deep(name)
    dates = decimate(walk_forward_dates(bars), step=DEEP_STEP)
    assert_future_invariant(_set_fn("daily"), bars, days, dates, perturb=perturb)


# bearish divergence whose second high (165) is left provisional by a 5-point dip, then replaced
# by a higher high (175); a settling drop and a rise follow.
_PROV_PTS = [150, 100, 160, 130, 165, 160, 175, 120, 140]
_PROV_LEGS = [WARMUP_BARS, 20, 6, 15, 3, 8, 10, 6]


def _leaky_anchors(ctx: PatternContext) -> tuple[Swing, ...]:
    """Mutant: the provisional tail is treated as final on its confirmation date."""
    return tuple(
        dataclasses.replace(s, settled_on=s.settled_on or s.confirmed_date) for s in ctx.reversal
    )


def test_div_provisional_tail_mutant_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    """DIV-01: treating the provisional tail as final repaints divergence history (T-23-17)."""
    bars, days = path_bars(_PROV_PTS, _PROV_LEGS)
    i2 = turn_indices(_PROV_LEGS)[4]
    dates = [b.ts for b in bars][i2 + 2 :]
    fn = _facts_fn("daily")
    # positive control: the real anchors pass the same series and dates
    assert_events_walk_forward(fn, bars, days, dates, known_on=lambda f: f.detected_on)

    monkeypatch.setattr(divergence_module, "_anchors", _leaky_anchors)
    with pytest.raises(WalkForwardViolation):
        assert_events_walk_forward(fn, bars, days, dates, known_on=lambda f: f.detected_on)


def test_div_provisional_tail_mutant_on_bbca_deep_is_informational(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """DIV-01 (informational, not asserted): does the mutant also bite on BBCA deep daily."""
    name = next(p.stem for p in deep_fixture_paths() if p.name.startswith("bbca"))
    bars, days = _load_deep(name)
    dates = decimate(walk_forward_dates(bars), step=REPLAY_STEP)
    monkeypatch.setattr(divergence_module, "_anchors", _leaky_anchors)
    try:
        assert_events_walk_forward(
            _facts_fn("daily"), bars, days, dates, known_on=lambda f: f.detected_on
        )
        bit = False
    except WalkForwardViolation:
        bit = True
    print(f"provisional-tail mutant bites on BBCA deep daily: {bit}")


def _assert_settled_anchor_pairs(facts: Sequence[DivergenceFact], ctx: PatternContext) -> None:
    """Every fact is built from two consecutive same-kind settled reversal swings."""
    settled = [s for s in ctx.reversal if s.settled_on is not None]
    pairs: set[tuple[int, int]] = set()
    for kind in ("high", "low"):
        same = [s for s in settled if s.kind == kind]
        pairs |= {(a.index, b.index) for a, b in zip(same, same[1:], strict=False)}
    for f in facts:
        assert (f.first_index, f.second_index) in pairs, (
            f"divergence {f.indicator}/{f.kind} {f.first_index}->{f.second_index} "
            "is not over consecutive settled swings"
        )


def _adjacent_candle_facts(ctx: PatternContext, mom: TimeframeMomentum) -> list[DivergenceFact]:
    """Test-local buggy detector: compares each bar's high with the previous bar's high and RSI."""
    out: list[DivergenceFact] = []
    for j in range(1, len(ctx.tf_bars)):
        a, b = ctx.tf_bars[j - 1], ctx.tf_bars[j]
        v1, v2 = mom.rsi14[j - 1], mom.rsi14[j]
        if v1 is None or v2 is None:
            continue
        if b.high > a.high and v2 < v1:
            out.append(
                DivergenceFact(
                    ctx.timeframe, "rsi", "bearish", a.ts, b.ts, j - 1, j,
                    a.high, b.high, v1, v2, 1, b.closed_on,
                )
            )
    return out


def test_div_adjacent_candle_mutant_is_rejected() -> None:
    """DIV-01: the real detector passes the settled-pair property on every deep fixture; an
    adjacent-candle detector fails it (T-23-19)."""
    seen = 0
    for p in deep_fixture_paths():
        bars, days = _load_deep(p.stem)
        ctx, mom, st, ev = _inputs(bars, days)
        facts = [e.fact for e in detect_divergences(ctx, mom, st, ev)]
        _assert_settled_anchor_pairs(facts, ctx)
        bad = _adjacent_candle_facts(ctx, mom)
        if bad:
            seen += 1
            with pytest.raises(AssertionError):
                _assert_settled_anchor_pairs(bad, ctx)
    assert seen >= 1


def test_div_nonvacuous_on_deep_fixtures() -> None:
    """DIV-01: BBCA and BBRI deep daily histories hold at least one real divergence."""
    counts: dict[str, int] = {}
    for prefix in ("bbca", "bbri"):
        name = next(p.stem for p in deep_fixture_paths() if p.name.startswith(prefix))
        bars, days = _load_deep(name)
        ctx, mom, _, _ = _inputs(bars, days)
        for f in divergence_facts(ctx, mom):
            key = f"{prefix}/{f.indicator}/{f.kind}"
            counts[key] = counts.get(key, 0) + 1
    assert sum(counts.values()) >= 1, counts
    print(f"deep divergence counts: {counts}")


def test_divergence_tests_are_not_integration_marked() -> None:
    """The divergence tests are hermetic and carry no integration mark."""
    src = Path(__file__).read_text(encoding="utf-8")
    assert "pytest.mark." + "integration" not in src


def test_div08_live_window(monkeypatch: pytest.MonkeyPatch) -> None:
    """DIV-08: a confirmed divergence is live for DIV_CONFIRMED_LIVE_BARS bars from its
    confirmation bar, the as-of bar included; detected is live; invalidated and expired are not."""
    bars = [_tbar(i, 150) for i in range(30)]
    n = cp.DIV_CONFIRMED_LIVE_BARS_DAILY
    assert _live("confirmed", bars[-n].closed_on, bars, "daily") is True
    assert _live("confirmed", bars[-n - 1].closed_on, bars, "daily") is False
    assert _live("detected", None, bars, "daily") is True
    assert _live("invalidated", bars[-1].closed_on, bars, "daily") is False
    assert _live("expired", bars[-1].closed_on, bars, "daily") is False
    monkeypatch.setattr(cp, "DIV_CONFIRMED_LIVE_BARS_DAILY", 0)
    assert _live("confirmed", bars[-1].closed_on, bars, "daily") is False


def test_div08_liveness_never_changes_fact_or_status(monkeypatch: pytest.MonkeyPatch) -> None:
    """DIV-08: liveness never removes a divergence from the reported set or changes its status."""
    def run(n: int) -> tuple[DivergenceEvent, ...]:
        monkeypatch.setattr(cp, "DIV_CONFIRMED_LIVE_BARS_DAILY", n)
        return _events_for([*_BASE_PTS, 100], [*_BASE_LEGS, 10])

    off, on = run(0), run(100000)
    assert off and len(off) == len(on)

    def key(e: DivergenceEvent) -> tuple[object, ...]:
        return (e.fact, e.status, e.resolved_on, e.confirmed_by_structure, e.confirmed_by_trigger)

    assert [key(e) for e in off] == [key(e) for e in on]
    assert all(e.status == "confirmed" for e in off)
    assert not any(e.live for e in off) and all(e.live for e in on)


def test_div06_unknown_detection_date_is_a_value_error() -> None:
    """DIV-06: a detection date that is not a bar of the timeframe raises a descriptive ValueError, never a bare KeyError."""  # noqa: E501
    with pytest.raises(ValueError, match=r"^divergence: detected_on 1999-01-01 not in tf_bars"):
        _resolve(_fact(dt.date(1999, 1, 1)), [_tbar(i, 150) for i in range(30)], (), ())
