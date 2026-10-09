"""Phase 23: every Tier 3 output passes the Phase 20 walk-forward harness through
compute_ta_evidence. Hermetic, no integration mark.
"""
from __future__ import annotations

import datetime as dt
from collections.abc import Sequence
from functools import cache
from pathlib import Path

import pytest

from engine.compute.adjust import AdjustedBar
from engine.ta import confirm_params as cp
from engine.ta.breakouts import detect_breakouts
from engine.ta.confirmation import confirmation_evidence
from engine.ta.divergence import detect_divergences
from engine.ta.evidence import compute_ta_evidence
from engine.ta.failures import detect_failures
from engine.ta.indicators import compute_tf_indicators
from engine.ta.levels import level_context
from engine.ta.momentum import compute_tf_momentum
from engine.ta.patterns import pattern_analysis
from engine.ta.pivots import confirmed_as_of, detect_pivots
from engine.ta.structure import analyze_structure
from engine.ta.timeframes import to_timeframe
from engine.ta.types import TIMEFRAMES, DivergenceFact, FailedBreakout, Timeframe
from engine.tests.ta_fixtures import (
    deep_fixture_paths,
    load_deep_fixture,
    load_replay_bars,
    load_replay_trading_days,
)
from engine.tests.walk_forward import (
    PerturbFn,
    WalkForwardViolation,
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
CAPPED_TICKERS = ("bbca", "bbri")


@cache
def _replay(ticker: str) -> tuple[list[AdjustedBar], list[dt.date]]:
    return load_replay_bars(ticker), load_replay_trading_days()


@cache
def _deep(path: Path) -> tuple[str, list[AdjustedBar], list[dt.date]]:
    return load_deep_fixture(path)


def _cases() -> list[tuple[str, int]]:
    return [(t, REPLAY_STEP) for t in TICKERS] + [
        (p.stem, DEEP_STEP) for p in deep_fixture_paths()
    ]


def _load(name: str) -> tuple[list[AdjustedBar], list[dt.date]]:
    if name in TICKERS:
        return _replay(name)
    path = next(p for p in deep_fixture_paths() if p.stem == name)
    _, bars, days = _deep(path)
    return bars, days


def _ticker(name: str) -> str:
    return name if name in TICKERS else name.split("_")[0].upper()


def _confirmations(b: Sequence[AdjustedBar], d: dt.date, td: Sequence[dt.date]) -> object:
    return tuple(t.confirmation for t in compute_ta_evidence("BBCA", b, td, d).timeframes)


def _full_history(
    tf: Timeframe, bars: Sequence[AdjustedBar], days: Sequence[dt.date]
) -> tuple[tuple[DivergenceFact, ...], tuple[FailedBreakout, ...]]:
    """Tier 1 build idiom as of the last bar, then the uncapped detector lists."""
    last = bars[-1].ts
    dd = [d for d in days if d <= last]
    tf_bars = to_timeframe(bars, timeframe=tf, as_of=last, trading_days=dd)
    pv = confirmed_as_of(detect_pivots(tf_bars), last)
    ind = compute_tf_indicators(tf_bars, trading_days=dd)
    structure = analyze_structure(tf_bars, pv, ind.atr14)
    events = detect_breakouts(level_context(tf_bars, pv, ind), structure)
    analysis = pattern_analysis(tf_bars, pv, ind, structure.trend_by_bar, timeframe=tf)
    mom = compute_tf_momentum(tf_bars)
    divs = tuple(e.fact for e in detect_divergences(analysis.ctx, mom, structure, events))
    fails = detect_failures(tf_bars, structure, events)
    return divs, fails


def _fail_key(f: FailedBreakout) -> tuple[object, ...]:
    return (f.move, f.failure_kind, f.trigger, f.failed_on, f.bars_after_trigger, f.failure_close)


@pytest.mark.parametrize("perturb", PERTURBS)
@pytest.mark.parametrize(("name", "step"), _cases())
def test_confirmation_is_future_invariant(name: str, step: int, perturb: PerturbFn) -> None:
    bars, days = _load(name)
    dates = decimate(walk_forward_dates(bars), step=step)
    assert len(dates) >= 10
    report = assert_future_invariant(_confirmations, bars, days, dates, perturb=perturb)
    assert report.dates_with_future == report.dates_checked - 1


def _capped_cases() -> list[str]:
    return [p.stem for p in deep_fixture_paths() if p.stem.lower().startswith(CAPPED_TICKERS)]


@cache
def _full(
    name: str, tf: Timeframe
) -> tuple[tuple[DivergenceFact, ...], tuple[FailedBreakout, ...]]:
    bars, days = _load(name)
    return _full_history(tf, bars, days)


@pytest.mark.parametrize("name", _capped_cases())
def test_capped_divergences_equal_full_history_known_by_date(name: str) -> None:
    """DIV-07: reported divergences are the last MAX_DIVERGENCES_REPORTED known by each date."""
    bars, days = _load(name)
    for d in decimate(walk_forward_dates(bars), step=DEEP_STEP):
        ev = compute_ta_evidence(_ticker(name), [b for b in bars if b.ts <= d], days, d)
        for tfe in ev.timeframes:
            assert tfe.confirmation is not None
            known = tuple(f for f in _full(name, tfe.timeframe)[0] if f.detected_on <= d)
            got = tuple(e.fact for e in tfe.confirmation.divergences)
            assert got == known[-cp.MAX_DIVERGENCES_REPORTED :], (d, tfe.timeframe)


@pytest.mark.parametrize("name", _capped_cases())
def test_capped_failures_equal_full_history_known_by_date(name: str) -> None:
    """FAIL-04: reported failures are the last MAX_FAILURES_REPORTED known by each date."""
    bars, days = _load(name)
    for d in decimate(walk_forward_dates(bars), step=DEEP_STEP):
        ev = compute_ta_evidence(_ticker(name), [b for b in bars if b.ts <= d], days, d)
        for tfe in ev.timeframes:
            assert tfe.confirmation is not None
            known = [f for f in _full(name, tfe.timeframe)[1] if f.failed_on <= d]
            got = [_fail_key(f) for f in tfe.confirmation.failures]
            assert got == [_fail_key(f) for f in known[-cp.MAX_FAILURES_REPORTED :]], (
                d, tfe.timeframe,
            )


def _leaky_confirmations(b: Sequence[AdjustedBar], d: dt.date, td: Sequence[dt.date]) -> object:
    """Assembler leak mutant: timeframe bars built from ALL passed bars, as of the last one."""
    last = b[-1].ts
    dd = [x for x in td if x <= last]
    out = []
    for tf in TIMEFRAMES:
        tf_bars = to_timeframe(b, timeframe=tf, as_of=last, trading_days=dd)
        pv = confirmed_as_of(detect_pivots(tf_bars), last)
        ind = compute_tf_indicators(tf_bars, trading_days=dd)
        structure = analyze_structure(tf_bars, pv, ind.atr14)
        events = detect_breakouts(level_context(tf_bars, pv, ind), structure)
        analysis = pattern_analysis(tf_bars, pv, ind, structure.trend_by_bar, timeframe=tf)
        out.append(confirmation_evidence(tf_bars, ind, structure, events, analysis, timeframe=tf))
    return tuple(out)


def test_assembler_leak_mutant_is_rejected() -> None:
    bars, days = _replay("BBCA")
    dates = decimate(walk_forward_dates(bars), step=REPLAY_STEP)
    # positive control: the real path passes the same dates
    assert_future_invariant(_confirmations, bars, days, dates, perturb=spike_future)
    with pytest.raises(WalkForwardViolation):
        assert_future_invariant(_leaky_confirmations, bars, days, dates, perturb=spike_future)


def test_confirmation_is_not_vacuous() -> None:
    divs = fails = confl = 0
    for name in [p.stem for p in deep_fixture_paths() if p.stem.lower().startswith(TICKERS_LOWER)]:
        bars, days = _load(name)
        for d in decimate(walk_forward_dates(bars), step=DEEP_STEP):
            ev = compute_ta_evidence(_ticker(name), [b for b in bars if b.ts <= d], days, d)
            for tfe in ev.timeframes:
                assert tfe.confirmation is not None
                divs += bool(tfe.confirmation.divergences)
                fails += bool(tfe.confirmation.failures)
                confl += bool(tfe.confirmation.conflicts)
    assert divs > 0 and fails > 0 and confl > 0, (divs, fails, confl)


TICKERS_LOWER = tuple(t.lower() for t in TICKERS)
