"""Phase 22: every Tier 2 output passes the Phase 20 walk-forward harness.

Hermetic, no integration mark.
"""
from __future__ import annotations

import datetime as dt
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from functools import cache
from pathlib import Path

import pytest

import engine.ta.patterns as patterns_module
from engine.compute.adjust import AdjustedBar
from engine.ta.indicators import compute_tf_indicators
from engine.ta.patterns import detect_patterns, pattern_set
from engine.ta.pivots import pivots_from_bars
from engine.ta.structure import analyze_structure
from engine.ta.swings import pattern_context
from engine.ta.timeframes import to_timeframe
from engine.ta.types import (
    PATTERN_FAMILIES,
    PatternCandidate,
    PatternContext,
    PatternRecord,
    PatternSet,
    PatternStatus,
    Timeframe,
)
from engine.tests.ta_fixtures import (
    deep_fixture_paths,
    load_deep_fixture,
    load_replay_bars,
    load_replay_trading_days,
    path_bars,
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

TICKERS = ("BBCA", "BBRI", "CBDK")
PERTURBS = (spike_future, crash_future)
REPLAY_STEP = 5
DEEP_STEP = 25
REPLAY_TFS: tuple[Timeframe, ...] = ("daily", "weekly")
ALL_TFS: tuple[Timeframe, ...] = ("daily", "weekly", "monthly")

Days = Sequence[dt.date]
Bars = Sequence[AdjustedBar]


@cache
def _replay(ticker: str) -> tuple[list[AdjustedBar], list[dt.date]]:
    return load_replay_bars(ticker), load_replay_trading_days()


@cache
def _deep(path: Path) -> tuple[str, list[AdjustedBar], list[dt.date]]:
    return load_deep_fixture(path)


def _deep_cases() -> list[tuple[str, Timeframe]]:
    return [(p.stem, tf) for p in deep_fixture_paths() for tf in ALL_TFS]


def _load_deep(name: str) -> tuple[list[AdjustedBar], list[dt.date]]:
    path = next(p for p in deep_fixture_paths() if p.stem == name)
    _, bars, days = _deep(path)
    return bars, days


def _ctx(tf: Timeframe, bars: Bars, d: dt.date, td: Days) -> PatternContext:
    tf_bars = to_timeframe(bars, timeframe=tf, as_of=d, trading_days=td)
    pv = pivots_from_bars(bars, timeframe=tf, as_of=d, trading_days=td)
    ind = compute_tf_indicators(tf_bars, trading_days=[x for x in td if x <= d])
    trend = analyze_structure(tf_bars, pv, ind.atr14).trend_by_bar
    return pattern_context(tf_bars, pv, ind, trend, timeframe=tf)


_REC_CACHE: dict[tuple[Timeframe, dt.date, tuple[AdjustedBar, ...]], tuple[
    PatternContext, tuple[PatternRecord, ...]]] = {}


def _records(
    tf: Timeframe, bars: Bars, d: dt.date, td: Days
) -> tuple[PatternContext, tuple[PatternRecord, ...]]:
    """Context and records as of d; the creation and transition streams share one detection."""
    key = (tf, d, tuple(bars))
    hit = _REC_CACHE.get(key)
    if hit is None:
        ctx = _ctx(tf, bars, d, td)
        hit = (ctx, detect_patterns(ctx))
        _REC_CACHE[key] = hit
    return hit


def set_fn(tf: Timeframe) -> Callable[[Bars, dt.date, Days], PatternSet]:
    def fn(bars: Bars, d: dt.date, td: Days) -> PatternSet:
        ctx = _ctx(tf, bars, d, td)
        return pattern_set(detect_patterns(ctx), ctx)

    return fn


def _akey(c: PatternCandidate) -> tuple[int, int, tuple[int, ...]]:
    return (c.created_index, PATTERN_FAMILIES.index(c.family), tuple(a.index for a in c.anchors))


def creations_fn(tf: Timeframe) -> Callable[[Bars, dt.date, Days], list[PatternCandidate]]:
    def fn(bars: Bars, d: dt.date, td: Days) -> list[PatternCandidate]:
        _, recs = _records(tf, bars, d, td)
        return sorted((r.event.candidate for r in recs), key=_akey)

    return fn


@dataclass(frozen=True)
class _Transition:
    on: dt.date
    kind: str
    family: str
    created_on: dt.date
    anchors: tuple[int, ...]


def _transitions(ctx: PatternContext, recs: Sequence[PatternRecord]) -> list[_Transition]:
    out: list[_Transition] = []
    for r in recs:
        c = r.event.candidate
        for kind, idx in (
            ("confirmation", r.confirmed_index),
            ("invalidation", r.invalidated_index),
            ("expiry", r.expired_index),
        ):
            if idx is not None:
                out.append(_Transition(
                    ctx.tf_bars[idx].closed_on, kind, c.family, c.created_on,
                    tuple(a.index for a in c.anchors),
                ))
    out.sort(key=lambda t: (
        t.on, t.created_on, PATTERN_FAMILIES.index(t.family), t.anchors, t.kind,
    ))
    return out


def transitions_fn(tf: Timeframe) -> Callable[[Bars, dt.date, Days], list[_Transition]]:
    def fn(bars: Bars, d: dt.date, td: Days) -> list[_Transition]:
        ctx, recs = _records(tf, bars, d, td)
        return _transitions(ctx, recs)

    return fn


# ---------------------------------------------------------------------------------------------
# PAT-08: future invariance
# ---------------------------------------------------------------------------------------------


@pytest.mark.parametrize("perturb", PERTURBS)
@pytest.mark.parametrize("tf", REPLAY_TFS)
@pytest.mark.parametrize("ticker", TICKERS)
def test_pat_08_replay_pattern_set_is_future_invariant(
    ticker: str, tf: Timeframe, perturb: PerturbFn
) -> None:
    """PAT-08: the pattern set as of d is identical whether later bars are absent, spiked or
    crashed (BBCA, BBRI, CBDK replay)."""
    bars, days = _replay(ticker)
    dates = decimate(walk_forward_dates(bars), step=REPLAY_STEP)
    assert len(dates) >= 10
    report = assert_future_invariant(set_fn(tf), bars, days, dates, perturb=perturb)
    assert report.dates_with_future == report.dates_checked - 1


@pytest.mark.parametrize("perturb", PERTURBS)
@pytest.mark.parametrize(("name", "tf"), _deep_cases())
def test_pat_08_deep_pattern_set_is_future_invariant(
    name: str, tf: Timeframe, perturb: PerturbFn
) -> None:
    """PAT-08: future invariance on every deep fixture and timeframe."""
    bars, days = _load_deep(name)
    dates = decimate(walk_forward_dates(bars), step=DEEP_STEP)
    assert len(dates) >= 5
    assert_future_invariant(set_fn(tf), bars, days, dates, perturb=perturb)


# ---------------------------------------------------------------------------------------------
# PAT-03 / PSTAT-03: creation and transition streams never change once known
# ---------------------------------------------------------------------------------------------


@pytest.mark.parametrize("tf", REPLAY_TFS)
@pytest.mark.parametrize("ticker", TICKERS)
def test_pat_03_replay_creations_walk_forward(ticker: str, tf: Timeframe) -> None:
    """PAT-03: a pattern created by date d is identical in every later run."""
    bars, days = _replay(ticker)
    dates = decimate(walk_forward_dates(bars), step=REPLAY_STEP)
    assert_events_walk_forward(
        creations_fn(tf), bars, days, dates, known_on=lambda k: k.created_on
    )


@pytest.mark.parametrize("name", [p.stem for p in deep_fixture_paths()])
def test_pat_03_deep_creations_walk_forward(name: str) -> None:
    """PAT-03: creations stream on deep daily history."""
    bars, days = _load_deep(name)
    dates = decimate(walk_forward_dates(bars), step=DEEP_STEP)
    assert_events_walk_forward(
        creations_fn("daily"), bars, days, dates, known_on=lambda k: k.created_on
    )


@pytest.mark.parametrize("tf", REPLAY_TFS)
@pytest.mark.parametrize("ticker", TICKERS)
def test_pstat_03_replay_transitions_walk_forward(ticker: str, tf: Timeframe) -> None:
    """PSTAT-03: confirmations, invalidations and expiries known by d never change later."""
    bars, days = _replay(ticker)
    dates = decimate(walk_forward_dates(bars), step=REPLAY_STEP)
    assert_events_walk_forward(
        transitions_fn(tf), bars, days, dates, known_on=lambda t: t.on
    )


@pytest.mark.parametrize("name", [p.stem for p in deep_fixture_paths()])
def test_pstat_03_deep_transitions_walk_forward(name: str) -> None:
    """PSTAT-03: transitions stream on deep daily history."""
    bars, days = _load_deep(name)
    dates = decimate(walk_forward_dates(bars), step=DEEP_STEP)
    assert_events_walk_forward(
        transitions_fn("daily"), bars, days, dates, known_on=lambda t: t.on
    )


def test_pat_03_non_vacuity() -> None:
    """PAT-03: the deep BBCA and BBRI daily histories hold patterns, and the creations
    walk-forward sees events on some checked date (it is not comparing empty to empty)."""
    seen_events = 0
    for prefix in ("bbca", "bbri"):
        name = next(p.stem for p in deep_fixture_paths() if p.name.startswith(prefix))
        bars, days = _load_deep(name)
        last = bars[-1].ts
        _, recs = _records("daily", bars, last, days)
        assert len(recs) >= 1, name
        dates = decimate(walk_forward_dates(bars), step=DEEP_STEP)
        rep = assert_events_walk_forward(
            creations_fn("daily"), bars, days, dates, known_on=lambda k: k.created_on
        )
        seen_events += rep.dates_with_events
    assert seen_events > 0


# ---------------------------------------------------------------------------------------------
# Leak mutants (every one has a positive control)
# ---------------------------------------------------------------------------------------------

# Double top: warm-up fall, P1, N, P2, a two-bar decline that crosses the neckline before the
# P2 swing settles, then a slow drift.
_DT = [100, 60, 100, 70, 102, 20, 25]
_DT_LEGS = [20, 8, 8, 8, 2, 8]
# Same top left developing: the decline stops short of the neckline.
_DEV = [100, 60, 100, 70, 102, 90, 92]
_DEV_LEGS = [20, 8, 8, 8, 8, 8]


def test_pstat_02_confirmation_before_creation_mutant_is_rejected(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """PSTAT-02: a pattern evaluated from its last anchor, not the bar after creation, confirms
    before it exists; the transitions walk-forward rejects it."""
    bars, days = path_bars(_DT, _DT_LEGS)
    dates = walk_forward_dates(bars)
    ctx, recs = _records("daily", bars, bars[-1].ts, days)
    assert any(r.event.candidate.family == "double_top" for r in recs)
    top = next(r for r in recs if r.event.candidate.family == "double_top")
    assert top.confirmed_index is not None
    # the decline closes below the neckline before the creation bar
    neckline = next(lv.price for lv in top.event.levels if lv.role == "neckline")
    assert any(ctx.tf_bars[i].close < neckline for i in range(top.event.candidate.created_index))

    def fn(b: Bars, d: dt.date, td: Days) -> list[_Transition]:
        c, r = _records("daily", b, d, td)  # fresh cache entries per patched run
        return _transitions(c, r)

    assert_events_walk_forward(fn, bars, days, dates, known_on=lambda t: t.on)  # control
    _REC_CACHE.clear()
    monkeypatch.setattr(
        patterns_module, "_first_eval_index", lambda k: max(a.index for a in k.anchors)
    )
    with pytest.raises(WalkForwardViolation):
        assert_events_walk_forward(fn, bars, days, dates, known_on=lambda t: t.on)
    monkeypatch.undo()
    _REC_CACHE.clear()


def _peek_next_close(bars: Bars) -> list[AdjustedBar]:
    """Mutant input: each close replaced by the next bar's close from everything passed in."""
    out = list(bars)
    return [
        replace(b, close=out[i + 1].close) if i + 1 < len(out) else b
        for i, b in enumerate(out)
    ]


def test_pstat_01_next_bar_peek_mutant_is_rejected() -> None:
    """PSTAT-01: a breakout evaluated on the next bar's close depends on the future."""
    bars, days = path_bars(_DEV, _DEV_LEGS)
    # checked dates: the top exists and is developing
    all_dates = walk_forward_dates(bars)
    ctx0, recs0 = _records("daily", bars, bars[-1].ts, days)
    tops = [r for r in recs0 if r.event.candidate.family == "double_top"]
    assert tops
    first = tops[0].event.candidate.created_index
    dates = [d for i, d in enumerate(all_dates) if first <= i <= first + 3]
    assert len(dates) >= 2

    def honest(b: Bars, d: dt.date, td: Days) -> PatternSet:
        return set_fn("daily")(b, d, td)

    def mutant(b: Bars, d: dt.date, td: Days) -> PatternSet:
        return set_fn("daily")(_peek_next_close(b), d, td)

    assert_future_invariant(honest, bars, days, dates, perturb=spike_future)  # control
    with pytest.raises(WalkForwardViolation):
        assert_future_invariant(mutant, bars, days, dates, perturb=spike_future)
    assert ctx0 is not None


def test_swing_04_final_history_context_mutant_is_rejected() -> None:
    """SWING-04: swings and lines drawn from bars after the as-of date repaint the report."""
    bars, days = _replay("BBCA")
    dates = decimate(walk_forward_dates(bars), step=REPLAY_STEP)

    def mutant(b: Bars, d: dt.date, td: Days) -> tuple[PatternStatus, ...]:
        ctx = _ctx("daily", b, b[-1].ts, td)  # as of the last PASSED bar, tail included
        recs = [r for r in detect_patterns(ctx) if r.event.candidate.created_on <= d]
        return tuple(e.status for e in pattern_set(recs, ctx).events)

    def honest(b: Bars, d: dt.date, td: Days) -> tuple[PatternStatus, ...]:
        ctx = _ctx("daily", b, d, td)
        return tuple(e.status for e in pattern_set(detect_patterns(ctx), ctx).events)

    assert_future_invariant(honest, bars, days, dates, perturb=spike_future)  # control
    with pytest.raises(WalkForwardViolation):
        assert_future_invariant(mutant, bars, days, dates, perturb=spike_future)
