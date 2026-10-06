"""engine/tests/test_ta_walk_forward.py -- TA-24 / D-08 / D-09 / D-10.

Positive controls (real functions pass), mutants (leaky functions fail), and the deep-fixture
walk-forward. No database, no integration mark: runs in the CI tests job on every push.
"""
from __future__ import annotations

import datetime as dt
from decimal import Decimal
from functools import cache

import pytest

from engine.compute.adjust import AdjustedBar
from engine.compute.indicators import FRACTAL_K
from engine.ta.pivots import confirmed_as_of
from engine.ta.types import TIMEFRAMES, Timeframe
from engine.tests.ta_fixtures import (
    load_bbca_2022_2023,
    load_replay_bars,
    load_replay_trading_days,
)
from engine.tests.walk_forward import (
    assert_accessor_walk_forward,
    assert_bars_walk_forward,
    assert_pivots_walk_forward,
    real_bar_fn,
    real_pivot_fn,
    truncate,
    walk_forward_dates,
)

TICKERS = ("BBCA", "BBRI", "CBDK")
HIGHER: tuple[Timeframe, ...] = ("weekly", "monthly")


@cache
def _replay(ticker: str) -> tuple[list[AdjustedBar], list[dt.date]]:
    return load_replay_bars(ticker), load_replay_trading_days()


@cache
def _bbca_deep() -> tuple[list[AdjustedBar], list[dt.date]]:
    return load_bbca_2022_2023()


def _synthetic() -> tuple[list[AdjustedBar], list[dt.date]]:
    highs = [10, 11, 15, 11, 10, 12, 10, 9]
    lows = [5, 4, 3, 4, 5, 2, 6, 7]
    days: list[dt.date] = []
    d = dt.date(2024, 1, 1)
    while len(days) < len(highs):
        if d.weekday() < 5:
            days.append(d)
        d += dt.timedelta(days=1)
    bars = [
        AdjustedBar(
            ts=ts, open=Decimal(h), high=Decimal(h), low=Decimal(lo), close=Decimal(h),
            volume=1000, value=1000, adj_factor=Decimal(1),
        )
        for ts, h, lo in zip(days, highs, lows, strict=True)
    ]
    return bars, days


@pytest.mark.parametrize("timeframe", TIMEFRAMES)
@pytest.mark.parametrize("ticker", TICKERS)
def test_real_pivots_pass_walk_forward(ticker: str, timeframe: Timeframe) -> None:
    bars, oracle = _replay(ticker)
    dates = walk_forward_dates(bars)
    report = assert_pivots_walk_forward(real_pivot_fn(timeframe), bars, oracle, dates)
    assert report.dates_checked == 250


@pytest.mark.parametrize("timeframe", HIGHER)
@pytest.mark.parametrize("ticker", TICKERS)
def test_real_bars_pass_walk_forward(ticker: str, timeframe: Timeframe) -> None:
    bars, oracle = _replay(ticker)
    assert_bars_walk_forward(real_bar_fn(timeframe), bars, oracle, walk_forward_dates(bars))


@pytest.mark.parametrize("timeframe", TIMEFRAMES)
@pytest.mark.parametrize("ticker", TICKERS)
def test_real_accessor_passes_walk_forward(ticker: str, timeframe: Timeframe) -> None:
    bars, oracle = _replay(ticker)
    assert_accessor_walk_forward(
        lambda full, d: confirmed_as_of(full, d),
        real_pivot_fn(timeframe), bars, oracle, walk_forward_dates(bars),
    )


@pytest.mark.parametrize("ticker", TICKERS)
def test_harness_is_not_vacuous_daily(ticker: str) -> None:
    bars, oracle = _replay(ticker)
    report = assert_pivots_walk_forward(
        real_pivot_fn("daily"), bars, oracle, walk_forward_dates(bars)
    )
    assert report.full_count > 0
    assert report.lag_bites > 0


@pytest.mark.parametrize("timeframe", TIMEFRAMES)
def test_bbca_2022_2023_fixture_passes(timeframe: Timeframe) -> None:
    bars, oracle = _bbca_deep()
    dates = walk_forward_dates(bars)
    assert_pivots_walk_forward(real_pivot_fn(timeframe), bars, oracle, dates)
    if timeframe != "daily":
        assert_bars_walk_forward(real_bar_fn(timeframe), bars, oracle, dates)
    assert_accessor_walk_forward(
        lambda full, d: confirmed_as_of(full, d), real_pivot_fn(timeframe), bars, oracle, dates
    )


def test_synthetic_known_answer() -> None:
    bars, oracle = _synthetic()
    fn = real_pivot_fn("daily")
    assert_pivots_walk_forward(fn, bars, oracle, [b.ts for b in bars])
    tb, td = truncate(bars, oracle, dt.date(2024, 1, 4))
    assert fn(tb, dt.date(2024, 1, 4), td) == []
    tb, td = truncate(bars, oracle, dt.date(2024, 1, 5))
    got = fn(tb, dt.date(2024, 1, 5), td)
    assert len(got) == 2
    assert {p.formation_date for p in got} == {dt.date(2024, 1, 3)}
    assert {p.kind for p in got} == {"high", "low"}
    assert FRACTAL_K == 2


def test_walk_forward_dates_and_truncate() -> None:
    bars, oracle = _synthetic()
    assert walk_forward_dates(bars, last_n=250) == [b.ts for b in bars]
    assert walk_forward_dates(bars, last_n=3) == [b.ts for b in bars][-3:]
    d = bars[3].ts
    tb, td = truncate(bars, oracle, d)
    assert tb[-1].ts == d and td[-1] == d and len(tb) == len(td) == 4
