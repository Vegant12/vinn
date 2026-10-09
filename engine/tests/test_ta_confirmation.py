"""Phase 23 assembler. Hermetic."""
from __future__ import annotations

import dataclasses
import datetime as dt
import json
import time
from collections.abc import Sequence
from pathlib import Path

import pytest

from engine.compute.adjust import AdjustedBar
from engine.ta.breakouts import detect_breakouts
from engine.ta.confirmation import confirmation_evidence
from engine.ta.evidence import _jsonable
from engine.ta.indicators import compute_tf_indicators
from engine.ta.levels import level_context
from engine.ta.patterns import pattern_analysis
from engine.ta.pivots import confirmed_as_of, detect_pivots
from engine.ta.structure import analyze_structure
from engine.ta.timeframes import to_timeframe
from engine.ta.types import (
    CONFLICT_NAMES,
    TIMEFRAMES,
    ConfirmationSet,
    MomentumState,
    Timeframe,
    VolumeSet,
)
from engine.tests.ta_fixtures import deep_fixture_paths, flat_bars, load_deep_fixture


def _confirm(
    bars: Sequence[AdjustedBar], days: Sequence[dt.date], tf: Timeframe
) -> ConfirmationSet:
    as_of = bars[-1].ts
    tfb = to_timeframe(bars, timeframe=tf, as_of=as_of, trading_days=days)
    pv = confirmed_as_of(detect_pivots(tfb), as_of)
    ind = compute_tf_indicators(tfb, trading_days=days)
    st = analyze_structure(tfb, pv, ind.atr14)
    events = detect_breakouts(level_context(tfb, pv, ind), st)
    analysis = pattern_analysis(tfb, pv, ind, st.trend_by_bar, timeframe=tf)
    return confirmation_evidence(tfb, ind, st, events, analysis, timeframe=tf)


def _leaves(value: object) -> list[object]:
    if isinstance(value, dict):
        return [x for v in value.values() for x in _leaves(v)]
    if isinstance(value, list):
        return [x for v in value for x in _leaves(v)]
    return [value]


def test_empty_series_returns_neutral_set() -> None:
    """TA-15: no closed bar -> neutral ConfirmationSet, no exception."""
    bars, days = flat_bars(10)
    # A monthly series with no closed bar yet: as_of inside the first month.
    tfb = to_timeframe(bars, timeframe="monthly", as_of=bars[-1].ts, trading_days=days)
    assert tfb == []
    ind = compute_tf_indicators(tfb, trading_days=days)
    st = analyze_structure(tfb, [], ind.atr14)
    analysis = pattern_analysis(tfb, [], ind, st.trend_by_bar, timeframe="monthly")
    got = confirmation_evidence(tfb, ind, st, [], analysis, timeframe="monthly")
    assert got == ConfirmationSet(
        MomentumState(None, None, None, None, 0, 0, None, None),
        VolumeSet(None, None, (), (), None, (), ()),
        (), (), (),
    )


@pytest.mark.parametrize("path", deep_fixture_paths(), ids=lambda p: Path(p).stem)
def test_assembler_on_deep_fixtures(path: Path) -> None:
    """TA-16: runs on every deep fixture and timeframe; hashable; JSON leaves are plain."""
    _, bars, days = load_deep_fixture(path)
    for tf in TIMEFRAMES:
        got = _confirm(bars, days, tf)
        hash(got)
        payload = _jsonable(dataclasses.asdict(got))
        json.dumps(payload)
        assert all(x is None or isinstance(x, (str, int, bool)) for x in _leaves(payload))
        names = [c.name for c in got.conflicts]
        assert names == sorted(names, key=CONFLICT_NAMES.index)  # CFL-01 structural


def test_bbca_daily_within_time_budget() -> None:
    """T-23-28: confirmation_evidence on BBCA deep daily under 1.0 s."""
    path = next(p for p in deep_fixture_paths() if "BBCA" in p.stem.upper())
    _, bars, days = load_deep_fixture(path)
    as_of = bars[-1].ts
    tfb = to_timeframe(bars, timeframe="daily", as_of=as_of, trading_days=days)
    pv = confirmed_as_of(detect_pivots(tfb), as_of)
    ind = compute_tf_indicators(tfb, trading_days=days)
    st = analyze_structure(tfb, pv, ind.atr14)
    events = detect_breakouts(level_context(tfb, pv, ind), st)
    analysis = pattern_analysis(tfb, pv, ind, st.trend_by_bar, timeframe="daily")
    t0 = time.perf_counter()
    confirmation_evidence(tfb, ind, st, events, analysis, timeframe="daily")
    assert time.perf_counter() - t0 < 1.0
