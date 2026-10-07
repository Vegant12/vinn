"""engine/tests/test_ta_walk_forward.py -- TA-24 / D-08 / D-09 / D-10.

Positive controls (real functions pass), mutants (leaky functions fail), and the deep-fixture
walk-forward. No database, no integration mark: runs in the CI tests job on every push.
"""
from __future__ import annotations

import dataclasses
import datetime as dt
import re
from collections.abc import Sequence
from decimal import Decimal
from functools import cache
from pathlib import Path

import pytest

from engine.compute.adjust import AdjustedBar
from engine.compute.indicators import FRACTAL_K
from engine.ta.pivots import confirmed_as_of, pivots_from_bars
from engine.ta.timeframes import HigherTimeframe, period_close_date, period_key, to_timeframe
from engine.ta.types import TIMEFRAMES, Pivot, Timeframe, TimeframeBar
from engine.tests.ta_fixtures import (
    deep_fixture_paths,
    load_bbca_2022_2023,
    load_deep_fixture,
    load_replay_bars,
    load_replay_trading_days,
)
from engine.tests.walk_forward import (
    BarFn,
    PerturbFn,
    PivotFn,
    WalkForwardViolation,
    assert_accessor_walk_forward,
    assert_bars_walk_forward,
    assert_events_walk_forward,
    assert_future_invariant,
    assert_pivots_walk_forward,
    crash_future,
    decimate,
    real_bar_fn,
    real_pivot_fn,
    spike_future,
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


# ---------------------------------------------------------------------------------------------
# Mutants: deliberately leaky implementations. Each MUST make the harness fail (D-09).
# ---------------------------------------------------------------------------------------------


def _leaky_right_window_pivot_fn(tf: Timeframe) -> PivotFn:
    """Models a right window shorter than k at the series edge (Pattern 3, mutant 1)."""

    def fn(
        bars: Sequence[AdjustedBar], d: dt.date, td: Sequence[dt.date]
    ) -> list[Pivot]:
        tb = to_timeframe(bars, timeframe=tf, as_of=d, trading_days=td)
        n = len(tb)
        out: list[Pivot] = []
        for i in range(FRACTAL_K, n):
            left = tb[i - FRACTAL_K : i]
            right = tb[i + 1 : i + FRACTAL_K + 1]  # may be SHORTER than k: the leak
            confirmed = tb[min(i + FRACTAL_K, n - 1)].closed_on
            if all(tb[i].high > b.high for b in left) and all(tb[i].high > b.high for b in right):
                out.append(Pivot(tf, "high", tb[i].ts, confirmed, tb[i].high))
            if all(tb[i].low < b.low for b in left) and all(tb[i].low < b.low for b in right):
                out.append(Pivot(tf, "low", tb[i].ts, confirmed, tb[i].low))
        return [p for p in out if p.confirmed_date <= d]

    return fn


def _instant_confirmation_pivot_fn(tf: Timeframe) -> PivotFn:
    """Models ignoring the confirmation lag (Pattern 3, mutant 2)."""

    def fn(
        bars: Sequence[AdjustedBar], d: dt.date, td: Sequence[dt.date]
    ) -> list[Pivot]:
        real = pivots_from_bars(bars, timeframe=tf, as_of=d, trading_days=td)
        return [dataclasses.replace(p, confirmed_date=p.formation_date) for p in real]

    return fn


def _formation_date_accessor(full: Sequence[Pivot], d: dt.date) -> list[Pivot]:
    """Models an as-of accessor keyed on formation_date not confirmed_date (Pattern 3, mutant 3)."""
    return [p for p in full if p.formation_date <= d]


def _oracle_last_day_closes_period_bar_fn(tf: Timeframe) -> BarFn:
    """Models Pitfall 1: the last truncated oracle day is taken to close its period."""

    def fn(
        bars: Sequence[AdjustedBar], d: dt.date, td: Sequence[dt.date]
    ) -> list[TimeframeBar]:
        if td:
            if tf == "daily":
                raise ValueError("daily has no period to close")
            as_of = period_close_date(period_key(max(td), _higher(tf)), _higher(tf))
        else:
            as_of = d
        return to_timeframe(bars, timeframe=tf, as_of=as_of, trading_days=td)

    return fn


def _higher(tf: Timeframe) -> HigherTimeframe:
    if tf == "weekly":
        return "weekly"
    if tf == "monthly":
        return "monthly"
    raise ValueError(tf)


@pytest.mark.parametrize("tf", ["daily", "weekly"])
@pytest.mark.parametrize("ticker", TICKERS)
def test_mutant_short_right_window_is_caught(ticker: str, tf: Timeframe) -> None:
    bars, oracle = _replay(ticker)
    dates = walk_forward_dates(bars)
    assert_pivots_walk_forward(real_pivot_fn(tf), bars, oracle, dates)
    with pytest.raises(WalkForwardViolation):
        assert_pivots_walk_forward(_leaky_right_window_pivot_fn(tf), bars, oracle, dates)


def test_mutant_short_right_window_is_caught_synthetic() -> None:
    bars, oracle = _synthetic()
    dates = [b.ts for b in bars]
    assert_pivots_walk_forward(real_pivot_fn("daily"), bars, oracle, dates)
    with pytest.raises(WalkForwardViolation):
        assert_pivots_walk_forward(_leaky_right_window_pivot_fn("daily"), bars, oracle, dates)


def test_mutant_instant_confirmation_is_caught() -> None:
    bars, oracle = _replay("BBCA")
    dates = walk_forward_dates(bars)
    assert_pivots_walk_forward(real_pivot_fn("daily"), bars, oracle, dates)
    with pytest.raises(WalkForwardViolation):
        assert_pivots_walk_forward(_instant_confirmation_pivot_fn("daily"), bars, oracle, dates)


@pytest.mark.parametrize("tf", ["daily", "weekly"])
@pytest.mark.parametrize("ticker", TICKERS)
def test_mutant_formation_date_accessor_is_caught(ticker: str, tf: Timeframe) -> None:
    bars, oracle = _replay(ticker)
    dates = walk_forward_dates(bars)
    assert_accessor_walk_forward(
        lambda full, d: confirmed_as_of(full, d), real_pivot_fn(tf), bars, oracle, dates
    )
    with pytest.raises(WalkForwardViolation):
        assert_accessor_walk_forward(
            _formation_date_accessor, real_pivot_fn(tf), bars, oracle, dates
        )


@pytest.mark.parametrize("tf", HIGHER)
def test_mutant_oracle_closure_bars_is_caught(tf: Timeframe) -> None:
    bars, oracle = _replay("BBCA")
    dates = walk_forward_dates(bars)
    assert_bars_walk_forward(real_bar_fn(tf), bars, oracle, dates)
    with pytest.raises(WalkForwardViolation):
        assert_bars_walk_forward(_oracle_last_day_closes_period_bar_fn(tf), bars, oracle, dates)


def _peek_pivot_fn(tf: Timeframe) -> PivotFn:
    """Models keeping pivots whose confirmation needs bars after as_of.

    Phase 21 future-invariance mutant.
    """

    def fn(
        bars: Sequence[AdjustedBar], d: dt.date, td: Sequence[dt.date]
    ) -> list[Pivot]:
        real = pivots_from_bars(bars, timeframe=tf, as_of=bars[-1].ts, trading_days=td)
        return [
            dataclasses.replace(p, confirmed_date=p.formation_date)
            for p in real
            if p.formation_date <= d
        ]

    return fn


PERTURBS = (spike_future, crash_future)


@pytest.mark.parametrize("timeframe", TIMEFRAMES)
@pytest.mark.parametrize("ticker", TICKERS)
def test_real_pivots_pass_events_mode(ticker: str, timeframe: Timeframe) -> None:
    bars, oracle = _replay(ticker)
    report = assert_events_walk_forward(
        real_pivot_fn(timeframe), bars, oracle, walk_forward_dates(bars),
        known_on=lambda p: p.confirmed_date,
    )
    assert report.dates_checked == 250
    if timeframe == "daily":
        assert report.full_count > 0
        assert report.dates_with_events > 0


def test_mutant_short_right_window_is_caught_events_mode() -> None:
    bars, oracle = _replay("BBCA")
    dates = walk_forward_dates(bars)
    assert_events_walk_forward(
        real_pivot_fn("daily"), bars, oracle, dates, known_on=lambda p: p.confirmed_date
    )
    with pytest.raises(WalkForwardViolation):
        assert_events_walk_forward(
            _leaky_right_window_pivot_fn("daily"), bars, oracle, dates,
            known_on=lambda p: p.confirmed_date,
        )


@pytest.mark.parametrize("perturb", PERTURBS)
@pytest.mark.parametrize("timeframe", TIMEFRAMES)
@pytest.mark.parametrize("ticker", TICKERS)
def test_real_pivots_are_future_invariant(
    ticker: str, timeframe: Timeframe, perturb: PerturbFn
) -> None:
    bars, oracle = _replay(ticker)
    dates = walk_forward_dates(bars)
    report = assert_future_invariant(
        real_pivot_fn(timeframe), bars, oracle, dates, perturb=perturb
    )
    assert report.dates_with_future == report.dates_checked - 1


@pytest.mark.parametrize("perturb", PERTURBS)
@pytest.mark.parametrize("tf", ["daily", "weekly"])
def test_mutant_peek_is_caught_future_invariance(tf: Timeframe, perturb: PerturbFn) -> None:
    bars, oracle = _replay("BBCA")
    dates = walk_forward_dates(bars)
    assert_future_invariant(real_pivot_fn(tf), bars, oracle, dates, perturb=perturb)
    with pytest.raises(WalkForwardViolation):
        assert_future_invariant(_peek_pivot_fn(tf), bars, oracle, dates, perturb=perturb)


def test_mutant_oracle_closure_is_caught_future_invariance() -> None:
    bars, oracle = _replay("BBCA")
    dates = walk_forward_dates(bars)
    assert_future_invariant(real_bar_fn("weekly"), bars, oracle, dates, perturb=spike_future)
    with pytest.raises(WalkForwardViolation):
        assert_future_invariant(
            _oracle_last_day_closes_period_bar_fn("weekly"), bars, oracle, dates,
            perturb=spike_future,
        )


def test_perturbations_shape() -> None:
    bars, _ = _replay("BBCA")
    d = bars[-10].ts
    future = [b for b in bars if b.ts > d]
    q = Decimal("0.0001")
    spiked = spike_future(bars, d)
    crashed = crash_future(bars, d)
    for out in (spiked, crashed):
        assert [b.ts for b in out] == [b.ts for b in future]
        assert all(b.volume == o.volume * 10 + 1 for o, b in zip(future, out, strict=True))
        assert all(b.low > 0 for b in out)
    assert all(
        b.high == o.high * 3 and b.close == o.high * 3
        for o, b in zip(future, spiked, strict=True)
    )
    assert all(
        b.low == b.close == max((o.low / 3).quantize(q), q)
        for o, b in zip(future, crashed, strict=True)
    )
    assert spike_future(bars, bars[-1].ts) == [] and crash_future(bars, bars[-1].ts) == []


def test_decimate() -> None:
    dates = [dt.date(2024, 1, 1) + dt.timedelta(days=i) for i in range(23)]
    out = decimate(dates, step=5)
    assert out[-1] == dates[-1] and out == sorted(out) and len(out) == 5
    assert decimate(dates, step=1) == dates
    with pytest.raises(ValueError):
        decimate(dates, step=0)


def test_walk_forward_tests_are_not_integration_marked() -> None:
    """A mark.integration decorator would drop the harness from the CI tests job (T-20-27)."""
    source = Path(__file__).read_text(encoding="utf-8")
    names = re.findall(r"^def (test_\w+)\(", source, flags=re.MULTILINE)
    assert names
    for name in names:
        index = source.index(f"def {name}(")
        preceding = source[:index].rsplit("\n\n", 1)[-1]
        assert "mark.integration" not in preceding, f"{name} must run in CI"


@pytest.mark.parametrize("path", deep_fixture_paths(), ids=lambda p: p.stem)
def test_walk_forward_deep_fixture(path: Path) -> None:
    _, bars, oracle = load_deep_fixture(path)
    dates = walk_forward_dates(bars)
    monthly = None
    for tf in TIMEFRAMES:
        report = assert_pivots_walk_forward(real_pivot_fn(tf), bars, oracle, dates)
        if tf == "monthly":
            monthly = report
        if tf != "daily":
            assert_bars_walk_forward(real_bar_fn(tf), bars, oracle, dates)
    assert monthly is not None and monthly.full_count >= 1
