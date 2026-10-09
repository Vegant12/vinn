"""Phase 23 TA-16 divergence. Hermetic."""
from __future__ import annotations

import datetime as dt
from collections.abc import Sequence
from decimal import Decimal

import pytest

from engine.compute.adjust import AdjustedBar
from engine.ta import confirm_params as cp
from engine.ta.breakouts import detect_breakouts
from engine.ta.divergence import (
    divergence_facts,
    pair_divergence,
)
from engine.ta.indicators import compute_tf_indicators
from engine.ta.levels import level_context
from engine.ta.momentum import TimeframeMomentum, compute_tf_momentum
from engine.ta.pivots import pivots_from_bars
from engine.ta.structure import StructureResult, analyze_structure
from engine.ta.swings import pattern_context
from engine.ta.timeframes import to_timeframe
from engine.ta.types import BreakoutEvent, DivergenceFact, PatternContext, Swing, Timeframe
from engine.tests.ta_fixtures import divergence_path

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
