"""engine/tests/test_ta_swings.py -- SWING-01..05 (Phase 22).

Hermetic: committed fixtures and synthetic builders only, no integration mark.
"""
from __future__ import annotations

import dataclasses
import datetime as dt
from collections.abc import Callable, Sequence
from decimal import Decimal
from functools import cache
from pathlib import Path

import pytest

from engine.compute.adjust import AdjustedBar
from engine.ta import pattern_params as pp
from engine.ta.indicators import compute_tf_indicators
from engine.ta.pivots import confirmed_as_of, detect_pivots, pivots_from_bars, swing_order
from engine.ta.structure import analyze_structure
from engine.ta.swings import (
    known_raw,
    pattern_context,
    raw_swings,
    settled_by,
    significant_swings,
)
from engine.ta.timeframes import to_timeframe
from engine.ta.types import TIMEFRAMES, PatternContext, Pivot, Swing, SwingScale, Timeframe
from engine.tests.ta_fixtures import (
    deep_fixture_paths,
    load_deep_fixture,
    load_replay_bars,
    load_replay_trading_days,
    path_bars,
)
from engine.tests.walk_forward import (
    WalkForwardViolation,
    assert_events_walk_forward,
    decimate,
    walk_forward_dates,
)

TICKERS = ("BBCA", "BBRI", "CBDK")


@cache
def _replay(ticker: str) -> tuple[list[AdjustedBar], list[dt.date]]:
    return load_replay_bars(ticker), load_replay_trading_days()


@cache
def _deep(path: Path) -> tuple[list[AdjustedBar], list[dt.date]]:
    _, bars, days = load_deep_fixture(path)
    return bars, days


def _confirmed(bars: list[AdjustedBar], days: list[dt.date], tf: Timeframe) -> list[Pivot]:
    last = bars[-1].ts
    tf_bars = to_timeframe(bars, timeframe=tf, as_of=last, trading_days=days)
    return confirmed_as_of(detect_pivots(tf_bars), last)


def _order_ok(pv: list[Pivot]) -> bool:
    if sorted(pv, key=lambda p: (p.confirmed_date, p.kind)) != swing_order(pv):
        return False
    by_formation = swing_order(pv)
    for a, b in zip(by_formation, by_formation[1:], strict=False):
        if a.formation_date < b.formation_date:
            if not a.confirmed_date < b.confirmed_date:
                return False
        elif a.confirmed_date != b.confirmed_date:
            return False
    return True


@pytest.mark.parametrize("tf", TIMEFRAMES)
@pytest.mark.parametrize("ticker", TICKERS)
def test_swing_01_confirmation_order_equals_formation_order_replay(
    ticker: str, tf: Timeframe
) -> None:
    """SWING-01 confirmation order equals formation order on the replay fixtures (A14, D-22-03)."""
    bars, days = _replay(ticker)
    pv = _confirmed(bars, days, tf)
    assert pv
    assert _order_ok(pv)


@pytest.mark.parametrize("tf", TIMEFRAMES)
@pytest.mark.parametrize("path", deep_fixture_paths(), ids=lambda p: p.name)
def test_swing_01_confirmation_order_equals_formation_order_deep(
    path: Path, tf: Timeframe
) -> None:
    """SWING-01 confirmation order equals formation order on the deep fixtures (A14, D-22-03)."""
    bars, days = _deep(path)
    pv = _confirmed(bars, days, tf)
    assert pv
    assert _order_ok(pv)


def test_swing_01_order_check_bites() -> None:
    """SWING-01 the order check rejects a later-formed pivot with an earlier confirmed date."""
    early = Pivot("daily", "high", dt.date(2024, 1, 2), dt.date(2024, 1, 10), Decimal(100))
    late = Pivot("daily", "low", dt.date(2024, 1, 5), dt.date(2024, 1, 8), Decimal(90))
    assert not _order_ok([early, late])


# ---------------------------------------------------------------------------------------------
# Plan 22-03: significant swings, settled prefix, PatternContext
# ---------------------------------------------------------------------------------------------
DEEP_STEP = 25


def _settled_on(s: Swing) -> dt.date:
    assert s.settled_on is not None
    return s.settled_on


def _ctx(
    tf: Timeframe, bars: Sequence[AdjustedBar], d: dt.date, td: Sequence[dt.date]
) -> PatternContext:
    tf_bars = to_timeframe(bars, timeframe=tf, as_of=d, trading_days=td)
    pv = pivots_from_bars(bars, timeframe=tf, as_of=d, trading_days=td)
    ind = compute_tf_indicators(tf_bars, trading_days=[x for x in td if x <= d])
    trend = analyze_structure(tf_bars, pv, ind.atr14).trend_by_bar
    return pattern_context(tf_bars, pv, ind, trend, timeframe=tf)


def _synthetic(points: Sequence[int], legs: Sequence[int]) -> PatternContext:
    bars, days = path_bars(points, legs)
    return _ctx("daily", bars, bars[-1].ts, days)


def settled_fn(
    tf: Timeframe, scale: SwingScale
) -> Callable[[Sequence[AdjustedBar], dt.date, Sequence[dt.date]], list[Swing]]:
    def fn(bars: Sequence[AdjustedBar], d: dt.date, td: Sequence[dt.date]) -> list[Swing]:
        return [s for s in getattr(_ctx(tf, bars, d, td), scale) if s.settled_on is not None]

    return fn


def _tail_settled_fn(
    tf: Timeframe, scale: SwingScale
) -> Callable[[Sequence[AdjustedBar], dt.date, Sequence[dt.date]], list[Swing]]:
    """Mutant: the provisional tail is marked settled the moment it is confirmed."""

    def fn(bars: Sequence[AdjustedBar], d: dt.date, td: Sequence[dt.date]) -> list[Swing]:
        series = list(getattr(_ctx(tf, bars, d, td), scale))
        if series and series[-1].settled_on is None:
            series[-1] = dataclasses.replace(series[-1], settled_on=series[-1].confirmed_date)
        return series

    return fn


def test_swing_01_raw_order_and_index() -> None:
    """SWING-01 raw swings are in (confirmed_date, kind) order; index is the pivot bar."""
    ctx = _synthetic([100, 160, 120, 170, 110], [20, 6, 6, 6])
    keys = [(s.confirmed_date, s.kind) for s in ctx.raw]
    assert keys == sorted(keys)
    assert all(s.settled_on is None for s in ctx.raw)
    for s in ctx.raw:
        assert ctx.tf_bars[s.index].ts == s.formed_on
        assert ctx.tf_bars[s.index + 2].closed_on == s.confirmed_date
    assert [s.index for s in ctx.raw] == [20, 26, 32]


def test_swing_01_raw_swings_rejects_foreign_pivot() -> None:
    """SWING-01 a pivot of another timeframe or matching no bar is rejected."""
    bars, days = path_bars([100, 160, 120], [20, 6])
    tf_bars = to_timeframe(bars, timeframe="daily", as_of=bars[-1].ts, trading_days=days)
    weekly = Pivot("weekly", "high", bars[0].ts, bars[5].ts, Decimal(1))
    with pytest.raises(ValueError):
        raw_swings(tf_bars, [weekly])
    stray = Pivot("daily", "high", bars[0].ts, dt.date(1999, 1, 1), Decimal(1))
    with pytest.raises(ValueError):
        raw_swings(tf_bars, [stray])


def test_swing_02_higher_high_replaces_tail_and_small_pullback_ignored() -> None:
    """SWING-02 the 160 high is replaced by 170; the 153 low is under 3 ATR; 110 is appended."""
    ctx = _synthetic([100, 160, 153, 170, 110, 140], [20, 6, 6, 6, 6])
    assert [(s.kind, s.price) for s in ctx.reversal] == [
        ("high", Decimal(171)),
        ("low", Decimal(109)),
    ]


def test_swing_02_same_kind_less_extreme_ignored() -> None:
    """SWING-02 a same-kind pivot that is not more extreme does not replace the tail."""
    ctx = _synthetic([100, 170, 164, 168, 110], [20, 6, 6, 6])
    highs = [s for s in ctx.reversal if s.kind == "high"]
    assert [s.price for s in highs] == [Decimal(171)]


def test_swing_03_pivot_before_atr_warmup_dropped() -> None:
    """SWING-03 a pivot confirmed while ATR14 is None is not in the series."""
    bars, days = path_bars([100, 160, 100, 170], [4, 4, 12])
    ctx = _ctx("daily", bars, bars[-1].ts, days)
    early = [s for s in ctx.raw if ctx.atr14[s.index + 2] is None]
    assert early
    assert not set(early) & set(ctx.converging)
    assert not set(early) & set(ctx.reversal)


def test_swing_04_settled_on_chain() -> None:
    """SWING-04 each swing but the last settles when the next one is appended."""
    ctx = _synthetic([100, 160, 100, 170, 110], [20, 6, 6, 6])
    sw = ctx.reversal
    assert len(sw) >= 3
    for a, b in zip(sw, sw[1:], strict=False):
        assert a.settled_on == b.confirmed_date
    assert sw[-1].settled_on is None
    on = sw[1].confirmed_date
    assert settled_by(sw, on) == (sw[0],)
    assert settled_by(sw, dt.date(1999, 1, 1)) == ()
    assert known_raw(ctx.raw, on) == tuple(s for s in ctx.raw if s.confirmed_date <= on)


def test_swing_05_converging_superset_and_param_read_at_call_time(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """SWING-05 converging (2.0 ATR) has at least as many swings as reversal (3.0)."""
    bars, td = _replay("BBCA")
    ctx = _ctx("daily", bars, bars[-1].ts, td)
    assert len(ctx.converging) >= len(ctx.reversal)
    before = significant_swings(ctx.raw, ctx.atr14, scale="reversal")
    monkeypatch.setattr(pp, "SWING_MIN_ATR_REVERSAL", Decimal(1))
    after = significant_swings(ctx.raw, ctx.atr14, scale="reversal")
    assert after != before


def test_swing_04_context_validation() -> None:
    """SWING-04 pattern_context rejects misaligned series and look-ahead pivots."""
    bars, days = path_bars([100, 160, 120, 170], [20, 6, 6])
    tf_bars = to_timeframe(bars, timeframe="daily", as_of=bars[-1].ts, trading_days=days)
    ind = compute_tf_indicators(tf_bars, trading_days=days)
    trend = analyze_structure(tf_bars, [], ind.atr14).trend_by_bar
    pv = pivots_from_bars(bars, timeframe="daily", as_of=bars[-1].ts, trading_days=days)
    with pytest.raises(ValueError):
        pattern_context(tf_bars, pv, ind, trend[:-1], timeframe="daily")
    short = dataclasses.replace(ind, atr14=ind.atr14[:-1])
    with pytest.raises(ValueError):
        pattern_context(tf_bars, pv, short, trend, timeframe="daily")
    short_v = dataclasses.replace(ind, vol_ratio=ind.vol_ratio[:-1])
    with pytest.raises(ValueError):
        pattern_context(tf_bars, pv, short_v, trend, timeframe="daily")
    future = Pivot(
        "daily", "high", bars[0].ts, tf_bars[-1].closed_on + dt.timedelta(days=3), Decimal(1)
    )
    with pytest.raises(ValueError):
        pattern_context(tf_bars, [*pv, future], ind, trend, timeframe="daily")


@pytest.mark.parametrize("tf", ("daily", "weekly"))
@pytest.mark.parametrize("ticker", TICKERS)
def test_swing_walk_forward_replay(ticker: str, tf: Timeframe) -> None:
    """SWING-04 the settled prefix of both scales is append-only on the replay fixtures."""
    bars, td = _replay(ticker)
    dates = walk_forward_dates(bars)
    for scale in ("reversal", "converging"):
        assert_events_walk_forward(
            settled_fn(tf, scale), bars, td, dates, known_on=_settled_on
        )


def test_swing_walk_forward_non_vacuous() -> None:
    """SWING-04 at least one replay case has dates with settled swings."""
    best = 0
    for ticker in TICKERS:
        bars, td = _replay(ticker)
        rep = assert_events_walk_forward(
            settled_fn("daily", "converging"), bars, td, walk_forward_dates(bars),
            known_on=_settled_on,
        )
        best = max(best, rep.dates_with_events)
    assert best > 0


@pytest.mark.parametrize("tf", ("daily", "weekly"))
@pytest.mark.parametrize("path", deep_fixture_paths(), ids=lambda p: p.stem)
def test_swing_walk_forward_deep(path: Path, tf: Timeframe) -> None:
    """SWING-04 the settled prefix is append-only on the deep fixtures (decimated)."""
    _, bars, td = load_deep_fixture(path)
    dates = decimate(walk_forward_dates(bars), step=DEEP_STEP)
    for scale in ("reversal", "converging"):
        assert_events_walk_forward(
            settled_fn(tf, scale), bars, td, dates, known_on=_settled_on
        )


@pytest.mark.parametrize("path", deep_fixture_paths(), ids=lambda p: p.stem)
def test_swing_05_counts_recorded(path: Path) -> None:
    """SWING-05 print swing counts per scale and timeframe for the operator gate."""
    ticker, bars, td = load_deep_fixture(path)
    for tf in TIMEFRAMES:
        ctx = _ctx(tf, bars, bars[-1].ts, td)
        rev = sum(s.settled_on is not None for s in ctx.reversal)
        con = sum(s.settled_on is not None for s in ctx.converging)
        print(
            f"SWING-COUNTS {ticker} {tf}: raw={len(ctx.raw)} "
            f"reversal_settled={rev} converging_settled={con}"
        )
        assert len(ctx.converging) >= len(ctx.reversal)


def test_mutant_provisional_tail_settled_is_rejected() -> None:
    """T-22-08 marking the provisional tail settled repaints and is rejected (control passes)."""
    bars, td = _replay("BBCA")
    dates = walk_forward_dates(bars)
    assert_events_walk_forward(
        settled_fn("daily", "reversal"), bars, td, dates, known_on=_settled_on
    )
    with pytest.raises(WalkForwardViolation):
        assert_events_walk_forward(
            _tail_settled_fn("daily", "reversal"), bars, td, dates, known_on=_settled_on
        )
