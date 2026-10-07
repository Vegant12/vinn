"""engine/tests/test_ta_alignment.py -- TA-07 (MTF-01..05).

No database, no integration mark: runs in the CI tests job on every push.
"""
from __future__ import annotations

import datetime as dt
import re
from collections.abc import Sequence
from functools import cache
from pathlib import Path

import pytest

from engine.compute.adjust import AdjustedBar
from engine.ta.alignment import timeframe_state
from engine.ta.timeframes import HigherTimeframe, period_close_date, period_key, to_timeframe
from engine.ta.types import Timeframe, TimeframeBar, TimeframeState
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
HIGHER: tuple[HigherTimeframe, ...] = ("weekly", "monthly")
PERTURBS = (spike_future, crash_future)


@cache
def _replay(ticker: str) -> tuple[list[AdjustedBar], list[dt.date]]:
    return load_replay_bars(ticker), load_replay_trading_days()


@cache
def _deep(name: str) -> tuple[list[AdjustedBar], list[dt.date]]:
    for p in deep_fixture_paths():
        if p.name == name:
            _, bars, days = load_deep_fixture(p)
            return bars, days
    raise KeyError(name)


def _state(
    ticker: str, tf: Timeframe, as_of: dt.date
) -> tuple[TimeframeState, list[TimeframeBar]]:
    bars, td = _deep("bbca_5y.json") if ticker == "BBCA" else _replay(ticker)
    tf_bars = to_timeframe(bars, timeframe=tf, as_of=as_of, trading_days=td)
    return timeframe_state(tf_bars, timeframe=tf, as_of=as_of, trading_days=td), tf_bars


def _bbca_traded(d: dt.date) -> bool:
    return d in set(_deep("bbca_5y.json")[1])


def test_fixture_names() -> None:
    """MTF-01 precondition: the BBCA 5y deep fixture exists with the holiday week."""
    assert "bbca_5y.json" in [p.name for p in deep_fixture_paths()]
    assert _bbca_traded(dt.date(2024, 12, 27)) and not _bbca_traded(dt.date(2024, 12, 25))


def test_mtf01_daily_never_provisional() -> None:
    """MTF-01: daily as_of_bar is the last bar, sessions 0, provisional always False."""
    as_of = dt.date(2024, 5, 15)
    st, tf_bars = _state("BBCA", "daily", as_of)
    assert st == TimeframeState("daily", "ok", tf_bars[-1].closed_on, 0, False)
    assert st.as_of_bar == as_of


def test_mtf01_daily_suspended_counts_sessions_but_not_provisional() -> None:
    """MTF-01: a daily series that stopped before as_of counts oracle days, never provisional."""
    bars, td = _deep("bbca_5y.json")
    as_of = dt.date(2024, 5, 15)
    cut = [b for b in bars if b.ts <= dt.date(2024, 5, 10)]
    tf_bars = to_timeframe(cut, timeframe="daily", as_of=as_of, trading_days=td)
    st = timeframe_state(tf_bars, timeframe="daily", as_of=as_of, trading_days=td)
    assert st.as_of_bar == dt.date(2024, 5, 8)
    assert st.sessions_since_bar_close == 3 and st.provisional is False


def test_mtf01_weekly_mid_week_is_provisional() -> None:
    """MTF-01: Wednesday as_of gives previous Friday, 3 sessions, provisional."""
    as_of = dt.date(2024, 5, 15)
    assert all(_bbca_traded(dt.date(2024, 5, d)) for d in (13, 14, 15))
    st, _ = _state("BBCA", "weekly", as_of)
    assert st.as_of_bar == dt.date(2024, 5, 10)
    assert st.sessions_since_bar_close == 3 and st.provisional is True


def test_mtf01_weekly_friday_is_not_provisional() -> None:
    """MTF-01: on the Friday the week closes, as_of_bar is that Friday and provisional is False."""
    as_of = dt.date(2024, 5, 17)
    assert _bbca_traded(as_of)
    st, _ = _state("BBCA", "weekly", as_of)
    assert st.as_of_bar == as_of and st.sessions_since_bar_close == 0
    assert st.provisional is False


def test_mtf01_holiday_week_2024_w52() -> None:
    """MTF-01: 2024-W52 traded only 12-23, 12-24 and 12-27; staleness counts trading sessions."""
    for as_of, bar, sessions, prov in (
        (dt.date(2024, 12, 24), dt.date(2024, 12, 20), 2, True),
        (dt.date(2024, 12, 25), dt.date(2024, 12, 20), 2, True),
        (dt.date(2024, 12, 27), dt.date(2024, 12, 27), 0, False),
    ):
        st, _ = _state("BBCA", "weekly", as_of)
        assert (st.as_of_bar, st.sessions_since_bar_close, st.provisional) == (bar, sessions, prov)


def test_mtf01_month_end() -> None:
    """MTF-01: last weekday of the month closes the month; next trading day is provisional."""
    end = dt.date(2024, 5, 31)
    nxt = dt.date(2024, 6, 3)
    assert _bbca_traded(end) and _bbca_traded(nxt)
    st, _ = _state("BBCA", "monthly", end)
    assert st.as_of_bar == end and st.sessions_since_bar_close == 0 and st.provisional is False
    st2, _ = _state("BBCA", "monthly", nxt)
    assert st2.as_of_bar == end and st2.sessions_since_bar_close == 1 and st2.provisional is True


def test_mtf01_no_bars() -> None:
    """MTF-01: no closed bars gives status no_closed_bars and no staleness numbers."""
    st = timeframe_state([], timeframe="weekly", as_of=dt.date(2024, 1, 3), trading_days=[])
    assert st == TimeframeState("weekly", "no_closed_bars", None, None, False)


def test_mtf01_guards() -> None:
    """MTF-01: a bar closed after as_of, or a datetime as_of, raises ValueError."""
    bars, td = _deep("bbca_5y.json")
    tf_bars = to_timeframe(bars, timeframe="weekly", as_of=dt.date(2024, 5, 17), trading_days=td)
    with pytest.raises(ValueError, match="MTF-01"):
        timeframe_state(tf_bars, timeframe="weekly", as_of=dt.date(2024, 5, 15), trading_days=td)
    with pytest.raises(ValueError, match="MTF-01"):
        timeframe_state(
            tf_bars, timeframe="weekly",
            as_of=dt.datetime(2024, 5, 17, 12, 0), trading_days=td,
        )


def _state_fn(tf: Timeframe):  # type: ignore[no-untyped-def]
    def fn(
        bars: Sequence[AdjustedBar], d: dt.date, td: Sequence[dt.date]
    ) -> tuple[TimeframeState, TimeframeBar | None]:
        tf_bars = to_timeframe(bars, timeframe=tf, as_of=d, trading_days=td)
        return (
            timeframe_state(tf_bars, timeframe=tf, as_of=d, trading_days=td),
            tf_bars[-1] if tf_bars else None,
        )

    return fn


def _in_progress_period_as_closed_fn(tf: Timeframe):  # type: ignore[no-untyped-def]
    """Models Pitfall 6: the in-progress period is treated as closed (as_of moved to its close)."""

    def fn(
        bars: Sequence[AdjustedBar], d: dt.date, td: Sequence[dt.date]
    ) -> tuple[None, TimeframeBar | None]:
        h: HigherTimeframe = "weekly" if tf == "weekly" else "monthly"
        tf_bars = to_timeframe(
            bars, timeframe=tf, as_of=period_close_date(period_key(d, h), h), trading_days=td
        )
        return (None, tf_bars[-1] if tf_bars else None)

    return fn


@pytest.mark.parametrize("perturb", PERTURBS)
@pytest.mark.parametrize("tf", HIGHER)
@pytest.mark.parametrize("ticker", TICKERS)
def test_mtf01_state_is_future_invariant_replay(
    ticker: str, tf: Timeframe, perturb: PerturbFn
) -> None:
    """MTF-01: timeframe state and last bar never depend on bars after as_of (replay)."""
    bars, td = _replay(ticker)
    dates = decimate(walk_forward_dates(bars), step=5)
    report = assert_future_invariant(_state_fn(tf), bars, td, dates, perturb=perturb)
    assert report.dates_with_future > 0


@pytest.mark.parametrize("perturb", PERTURBS)
@pytest.mark.parametrize("tf", HIGHER)
@pytest.mark.parametrize("path", deep_fixture_paths(), ids=lambda p: p.name)
def test_mtf01_state_is_future_invariant_deep(path, tf: Timeframe, perturb: PerturbFn) -> None:  # type: ignore[no-untyped-def]
    """MTF-01: timeframe state future-invariance on every deep fixture."""
    _, bars, td = load_deep_fixture(path)
    dates = decimate(walk_forward_dates(bars), step=25)
    assert_future_invariant(_state_fn(tf), bars, td, dates, perturb=perturb)


@pytest.mark.parametrize("tf", HIGHER)
def test_mtf01_mutant_in_progress_period_is_caught(tf: Timeframe) -> None:
    """MTF-01: a function treating the in-progress period as closed leaks and must fail."""
    bars, td = _replay("BBCA")
    dates = walk_forward_dates(bars)
    assert_future_invariant(_state_fn(tf), bars, td, dates, perturb=spike_future)
    with pytest.raises(WalkForwardViolation):
        assert_future_invariant(
            _in_progress_period_as_closed_fn(tf), bars, td, dates, perturb=spike_future
        )


def test_alignment_tests_are_not_integration_marked() -> None:
    """MTF-01: a mark.integration decorator would drop these tests from the CI tests job."""
    source = Path(__file__).read_text(encoding="utf-8")
    names = re.findall(r"^def (test_\w+)\(", source, flags=re.MULTILINE)
    assert names
    for name in names:
        index = source.index(f"def {name}(")
        preceding = source[:index].rsplit("\n\n", 1)[-1]
        assert "mark.integration" not in preceding, f"{name} must run in CI"
