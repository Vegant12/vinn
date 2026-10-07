"""engine/tests/test_ta_indicators.py -- Phase 21 plan 03: timeframe-generic indicators."""
from __future__ import annotations

import datetime as dt
import functools
from decimal import Decimal

import pytest

from engine.compute.adjust import AdjustedBar
from engine.compute.indicators import compute_from_bars
from engine.ta.indicators import compute_tf_indicators
from engine.ta.timeframes import to_timeframe
from engine.ta.types import TimeframeBar
from engine.tests.ta_fixtures import (
    deep_fixture_paths,
    load_deep_fixture,
    load_replay_bars,
    load_replay_trading_days,
)

KEYS = ("atr14", "vol_ratio", "sma200", "high_52w", "low_52w")


@functools.cache
def _replay() -> tuple[list[AdjustedBar], list[dt.date]]:
    return load_replay_bars("BBCA"), load_replay_trading_days()


def _daily(bars: list[AdjustedBar], days: list[dt.date]) -> list[TimeframeBar]:
    return to_timeframe(bars, timeframe="daily", as_of=bars[-1].ts, trading_days=days)


def _assert_matches(bars: list[AdjustedBar], days: list[dt.date], ticker: str) -> None:
    rows = compute_from_bars(bars, ticker=ticker, trading_days=days, as_of=bars[-1].ts)
    got = compute_tf_indicators(_daily(bars, days), trading_days=days)
    for key in KEYS:
        assert list(getattr(got, key)) == [r[key] for r in rows], key


def test_daily_matches_compute_from_bars_replay() -> None:
    bars, days = _replay()
    _assert_matches(bars, days, "BBCA")


@pytest.mark.parametrize("path", deep_fixture_paths(), ids=lambda p: p.name)
def test_daily_matches_compute_from_bars_deep(path: object) -> None:
    ticker, bars, days = load_deep_fixture(path)  # type: ignore[arg-type]
    _assert_matches(bars, days, ticker)


@pytest.mark.parametrize("timeframe", ["weekly", "monthly"])
def test_higher_timeframes_daily_only_fields_none(timeframe: str) -> None:
    bars, days = _replay()
    tf = to_timeframe(
        bars, timeframe=timeframe, as_of=bars[-1].ts, trading_days=days  # type: ignore[arg-type]
    )
    got = compute_tf_indicators(tf, trading_days=days)
    n = len(tf)
    assert len(got.atr14) == n
    assert set(got.sma200) == {None} and set(got.high_52w) == {None} and set(got.low_52w) == {None}
    if n >= 15:
        assert got.atr14[14] is not None
        assert all(v is None for v in got.atr14[:14])


def test_insufficient_history_is_none() -> None:
    bars, days = _replay()
    got = compute_tf_indicators(_daily(bars, days)[:14], trading_days=days)
    assert set(got.atr14) == {None}
    got = compute_tf_indicators(_daily(bars, days)[:19], trading_days=days)
    assert set(got.vol_ratio) == {None}


def _flat(n: int) -> list[TimeframeBar]:
    start = dt.date(2025, 1, 1)
    out = []
    for i in range(n):
        d = start + dt.timedelta(days=i)
        p = Decimal("100")
        out.append(TimeframeBar("daily", d, d, d, p, p, p, p, 0, 0, 1))
    return out


def test_flat_bars_zero_atr_and_no_ratio() -> None:
    got = compute_tf_indicators(_flat(30), trading_days=[])
    assert got.atr14[14] == Decimal("0.0000")
    assert set(got.vol_ratio) == {None}


def test_empty_and_invalid_input() -> None:
    got = compute_tf_indicators([], trading_days=[])
    assert got == compute_tf_indicators([], trading_days=[])
    assert all(getattr(got, k) == () for k in KEYS)
    bars = _flat(3)
    with pytest.raises(ValueError):
        compute_tf_indicators([bars[1], bars[0]], trading_days=[])
    one = Decimal(1)
    d = bars[2].ts
    weekly = TimeframeBar("weekly", d, d, d, one, one, one, one, 0, 0, 1)
    with pytest.raises(ValueError):
        compute_tf_indicators([bars[0], weekly], trading_days=[])


def test_causality_prefix_equal() -> None:
    bars, days = _replay()
    tf = _daily(bars, days)
    full = compute_tf_indicators(tf, trading_days=days)
    for k in (20, 100, len(tf) - 1):
        part = compute_tf_indicators(tf[:k], trading_days=days)
        for key in KEYS:
            assert list(getattr(part, key)) == list(getattr(full, key))[:k], (key, k)
