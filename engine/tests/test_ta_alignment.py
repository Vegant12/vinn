"""engine/tests/test_ta_alignment.py -- TA-07 (MTF-01..05).

No database, no integration mark: runs in the CI tests job on every push.
"""
from __future__ import annotations

import datetime as dt
import itertools
import re
from collections.abc import Callable, Sequence
from decimal import Decimal
from functools import cache
from pathlib import Path

import pytest

from engine.compute.adjust import AdjustedBar
from engine.ta.alignment import (
    align,
    alignment_label,
    higher_timeframe_proximity,
    timeframe_state,
    trend_conflicts,
)
from engine.ta.timeframes import HigherTimeframe, period_close_date, period_key, to_timeframe
from engine.ta.types import (
    ALIGNMENT_LABELS,
    TIMEFRAMES,
    TRENDS,
    Timeframe,
    TimeframeBar,
    TimeframeEvidence,
    TimeframeState,
    Trend,
    Zone,
)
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
    """MTF-01: a bar closed after as_of raises ValueError; a datetime as_of raises TypeError."""
    bars, td = _deep("bbca_5y.json")
    tf_bars = to_timeframe(bars, timeframe="weekly", as_of=dt.date(2024, 5, 17), trading_days=td)
    with pytest.raises(ValueError, match="MTF-01"):
        timeframe_state(tf_bars, timeframe="weekly", as_of=dt.date(2024, 5, 15), trading_days=td)
    with pytest.raises(TypeError, match="MTF-01"):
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


# ---------------------------------------------------------------------------------------------
# Task 2: alignment decision table (MTF-02..MTF-05)
# ---------------------------------------------------------------------------------------------
_OPPOSITE: dict[str, str] = {"bullish": "bearish", "bearish": "bullish"}
Case = tuple[Trend, Trend, Trend, bool, bool]


def _h(c: Case) -> list[str]:
    return [t for t in (c[1], c[2]) if t != "insufficient_data"]


def _p_insufficient(c: Case) -> bool:
    return c[0] == "insufficient_data"


def _p_insufficient_htf(c: Case) -> bool:
    return c[0] != "insufficient_data" and not _h(c)


def _all_agree(c: Case, trend: str) -> bool:
    return c[0] == trend and bool(_h(c)) and all(h == trend for h in _h(c))


def _p_aligned_bull(c: Case) -> bool:
    return _all_agree(c, "bullish") and not c[3]


def _p_bull_htf_res(c: Case) -> bool:
    return _all_agree(c, "bullish") and c[3]


def _p_aligned_bear(c: Case) -> bool:
    return _all_agree(c, "bearish") and not c[4]


def _p_bear_htf_sup(c: Case) -> bool:
    return _all_agree(c, "bearish") and c[4]


def _p_counter(c: Case) -> bool:
    return c[0] in _OPPOSITE and any(h == _OPPOSITE[c[0]] for h in _h(c))


def _p_mixed(c: Case) -> bool:
    return (
        c[0] != "insufficient_data"
        and bool(_h(c))
        and not _all_agree(c, "bullish")
        and not _all_agree(c, "bearish")
        and not _p_counter(c)
    )


_PREDICATES: dict[str, Callable[[Case], bool]] = {
    "insufficient_data": _p_insufficient,
    "insufficient_higher_timeframe": _p_insufficient_htf,
    "aligned_bullish": _p_aligned_bull,
    "bullish_short_term_with_higher_timeframe_resistance": _p_bull_htf_res,
    "aligned_bearish": _p_aligned_bear,
    "bearish_short_term_with_higher_timeframe_support": _p_bear_htf_sup,
    "daily_counter_trend_to_higher_timeframe": _p_counter,
    "mixed": _p_mixed,
}


def _cases() -> list[Case]:
    return [
        (d, w, m, r, s)
        for (d, w, m), (r, s) in itertools.product(
            itertools.product(TRENDS, repeat=3), itertools.product((False, True), repeat=2)
        )
    ]


def test_mtf02_exhaustive_label_table() -> None:
    """MTF-02/MTF-05: all 256 cases map to exactly one independent predicate and its label."""
    cases = _cases()
    assert len(cases) == 256
    assert set(_PREDICATES) == set(ALIGNMENT_LABELS)
    seen: set[str] = set()
    for c in cases:
        holding = [name for name, p in _PREDICATES.items() if p(c)]
        assert len(holding) == 1, (c, holding)
        got = alignment_label(c[0], c[1], c[2], near_resistance=c[3], near_support=c[4])
        assert got == holding[0], (c, got, holding)
        seen.add(got)
    assert seen == set(ALIGNMENT_LABELS)


def test_mtf05_insufficient_higher_timeframe_excluded() -> None:
    """MTF-05: an insufficient_data higher timeframe is excluded, not counted either way."""
    f = alignment_label
    no = {"near_resistance": False, "near_support": False}
    assert f("bullish", "bullish", "insufficient_data", **no) == "aligned_bullish"
    assert (
        f("bullish", "insufficient_data", "insufficient_data", **no)
        == "insufficient_higher_timeframe"
    )
    assert (
        f("bearish", "bullish", "insufficient_data", **no)
        == "daily_counter_trend_to_higher_timeframe"
    )


def test_mtf04_conflicts() -> None:
    """MTF-04: only bullish-vs-bearish pairs conflict, in a fixed pair order."""
    t: dict[Timeframe, Trend] = {"daily": "bullish", "weekly": "bearish", "monthly": "bullish"}
    assert trend_conflicts(t) == (
        "daily_bullish_vs_weekly_bearish",
        "weekly_bearish_vs_monthly_bullish",
    )
    t2: dict[Timeframe, Trend] = {"daily": "bearish", "weekly": "bullish", "monthly": "bullish"}
    assert trend_conflicts(t2) == (
        "daily_bearish_vs_weekly_bullish",
        "daily_bearish_vs_monthly_bullish",
    )
    for quiet in ("sideways", "insufficient_data"):
        q: dict[Timeframe, Trend] = {"daily": "bullish", "weekly": quiet, "monthly": quiet}
        assert trend_conflicts(q) == ()


def _zone(low: str, high: str, tf: Timeframe = "weekly") -> Zone:
    return Zone(
        timeframe=tf, type="resistance", price_low=Decimal(low), price_high=Decimal(high),
        band_basis="members", sources=("pivot_high",), member_count=2, touch_count=2,
        last_tested=None, strength_points=(), strength="weak",
        distance_pct=Decimal("0"), distance_atr=None,
    )


def _ev(
    tf: Timeframe,
    trend: Trend = "sideways",
    *,
    atr: str | None = "5",
    zones: tuple[Zone, ...] = (),
) -> TimeframeEvidence:
    return TimeframeEvidence(
        timeframe=tf,
        state=TimeframeState(tf, "ok", dt.date(2024, 5, 17), 0, False),
        bar_count=100, close=Decimal("100"),
        atr14=None if atr is None else Decimal(atr),
        trend=trend, swings=(), structure_events=(), last_break=None,
        zones=zones, breakouts=(),
    )


def _evs(
    weekly: TimeframeEvidence | None = None, monthly: TimeframeEvidence | None = None
) -> list[TimeframeEvidence]:
    return [_ev("daily"), weekly or _ev("weekly"), monthly or _ev("monthly")]


def test_mtf03_proximity() -> None:
    """MTF-03: nearest zone entirely above/below price within MTF_NEAR_ATR x ATR14."""
    price = Decimal("100")
    near = _evs(weekly=_ev("weekly", zones=(_zone("106", "108"),)))
    assert higher_timeframe_proximity(near, price=price) == (True, False)
    far = _evs(weekly=_ev("weekly", zones=(_zone("111", "113"),)))
    assert higher_timeframe_proximity(far, price=price) == (False, False)
    straddle = _evs(weekly=_ev("weekly", zones=(_zone("98", "102"),)))
    assert higher_timeframe_proximity(straddle, price=price) == (False, False)
    below = _evs(weekly=_ev("weekly", zones=(_zone("90", "95"),)))
    assert higher_timeframe_proximity(below, price=price) == (False, True)
    monthly = _evs(monthly=_ev("monthly", zones=(_zone("104", "105", "monthly"),)))
    assert higher_timeframe_proximity(monthly, price=price) == (True, False)
    boundary = _evs(weekly=_ev("weekly", zones=(_zone("110", "112"),)))
    assert higher_timeframe_proximity(boundary, price=price) == (True, False)


def test_mtf03_proximity_missing_inputs() -> None:
    """MTF-03: missing price or missing atr14 gives (False, False)."""
    zoned = _evs(weekly=_ev("weekly", zones=(_zone("106", "108"),)))
    assert higher_timeframe_proximity(zoned, price=None) == (False, False)
    no_atr = _evs(weekly=_ev("weekly", atr=None, zones=(_zone("106", "108"),)))
    assert higher_timeframe_proximity(no_atr, price=Decimal("100")) == (False, False)


def test_mtf02_align_assembles_alignment() -> None:
    """MTF-02/MTF-04: align returns label, ordered trends, conflicts and proximity flags."""
    evs = [
        _ev("daily", "bullish"),
        _ev("weekly", "bullish", zones=(_zone("106", "108"),)),
        _ev("monthly", "bullish"),
    ]
    a = align(evs, price=Decimal("100"))
    assert a.label == "bullish_short_term_with_higher_timeframe_resistance"
    assert a.trends == (("daily", "bullish"), ("weekly", "bullish"), ("monthly", "bullish"))
    assert a.conflicts == ()
    assert a.near_higher_timeframe_resistance and not a.near_higher_timeframe_support
    conflicted = align(
        [_ev("daily", "bullish"), _ev("weekly", "bearish"), _ev("monthly", "bullish")],
        price=None,
    )
    assert conflicted.label == "daily_counter_trend_to_higher_timeframe"
    assert conflicted.conflicts == (
        "daily_bullish_vs_weekly_bearish", "weekly_bearish_vs_monthly_bullish",
    )


def test_mtf02_align_requires_one_per_timeframe_in_order() -> None:
    """MTF-02: align rejects missing, duplicated or out-of-order timeframes."""
    ok = _evs()
    with pytest.raises(ValueError):
        align(ok[:2], price=None)
    with pytest.raises(ValueError):
        align([ok[1], ok[0], ok[2]], price=None)
    with pytest.raises(ValueError):
        align([ok[0], ok[0], ok[2]], price=None)
    assert [ev.timeframe for ev in ok] == list(TIMEFRAMES)
