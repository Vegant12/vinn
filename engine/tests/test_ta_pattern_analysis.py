"""D-23-16: one detector run feeds Tier 2 and Tier 3. Hermetic."""
from __future__ import annotations

import dataclasses
import datetime as dt

import pytest

from engine.compute.adjust import AdjustedBar
from engine.ta import patterns
from engine.ta.indicators import compute_tf_indicators
from engine.ta.patterns import (
    PatternAnalysis,
    detect_patterns,
    pattern_analysis,
    pattern_evidence,
    pattern_set,
)
from engine.ta.pivots import confirmed_as_of, detect_pivots
from engine.ta.structure import analyze_structure
from engine.ta.swings import pattern_context
from engine.ta.timeframes import to_timeframe
from engine.ta.types import Timeframe
from engine.tests.ta_fixtures import deep_fixture_paths, load_deep_fixture

TIMEFRAMES: tuple[Timeframe, ...] = ("daily", "weekly", "monthly")


def _inputs(bars: list[AdjustedBar], days: list[dt.date], tf: Timeframe):  # type: ignore[no-untyped-def]
    last = bars[-1].ts
    tf_bars = to_timeframe(bars, timeframe=tf, as_of=last, trading_days=days)
    pv = confirmed_as_of(detect_pivots(tf_bars), last)
    ind = compute_tf_indicators(tf_bars, trading_days=days)
    trend = tuple(analyze_structure(tf_bars, pv, ind.atr14).trend_by_bar)
    return tf_bars, pv, ind, trend


@pytest.fixture(scope="module", params=[p.stem for p in deep_fixture_paths()])
def deep(request: pytest.FixtureRequest) -> tuple[list[AdjustedBar], list[dt.date]]:
    path = next(p for p in deep_fixture_paths() if p.stem == request.param)
    _, bars, days = load_deep_fixture(path)
    return bars, days


def test_deep_fixtures_include_expected_tickers() -> None:
    assert len(deep_fixture_paths()) >= 3


@pytest.mark.parametrize("tf", TIMEFRAMES)
def test_analysis_equals_evidence_and_parts(
    deep: tuple[list[AdjustedBar], list[dt.date]], tf: Timeframe
) -> None:
    tf_bars, pv, ind, trend = _inputs(*deep, tf)
    a = pattern_analysis(tf_bars, pv, ind, trend, timeframe=tf)
    ctx = pattern_context(tf_bars, pv, ind, trend, timeframe=tf)
    assert a.ctx == ctx
    assert a.records == detect_patterns(ctx)
    assert a.pattern_set == pattern_set(a.records, ctx)
    assert a.pattern_set == pattern_evidence(tf_bars, pv, ind, trend, timeframe=tf)


def test_detector_runs_once(
    deep: tuple[list[AdjustedBar], list[dt.date]], monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[int] = []
    real = patterns.detect_patterns

    def counting(ctx):  # type: ignore[no-untyped-def]
        calls.append(1)
        return real(ctx)

    monkeypatch.setattr(patterns, "detect_patterns", counting)
    tf_bars, pv, ind, trend = _inputs(*deep, "daily")
    pattern_analysis(tf_bars, pv, ind, trend, timeframe="daily")
    assert len(calls) == 1


def test_pattern_analysis_frozen_and_hashable(
    deep: tuple[list[AdjustedBar], list[dt.date]],
) -> None:
    tf_bars, pv, ind, trend = _inputs(*deep, "weekly")
    a = pattern_analysis(tf_bars, pv, ind, trend, timeframe="weekly")
    assert isinstance(a, PatternAnalysis)
    with pytest.raises(dataclasses.FrozenInstanceError):
        a.records = ()  # type: ignore[misc]
    hash(a)
