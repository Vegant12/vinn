"""TA-06 tests: oracle pins, loaders, and (Task 2) closed-only weekly/monthly aggregation."""
from __future__ import annotations

import datetime as dt
import json
from decimal import Decimal
from pathlib import Path

import pytest

from engine.tests.ta_fixtures import (
    bars_from_raw_rows,
    deep_fixture_paths,
    has_internal_gap,
    iso_week_days,
    load_bbca_2022_2023,
    load_deep_fixture,
    load_replay_bars,
    load_replay_trading_days,
)

D = dt.date.fromisoformat


def test_load_replay_bars_bbca() -> None:
    bars = load_replay_bars("BBCA")
    assert len(bars) == 252
    assert bars[0].ts == D("2025-07-15")
    assert bars[0].high == Decimal("8600.0000")
    assert bars[-1].ts == D("2026-07-31")
    assert all(b.adj_factor == Decimal("1") for b in bars)


def test_replay_trading_days_match_ticker_days() -> None:
    days = load_replay_trading_days()
    assert len(days) == 252
    assert days == sorted(days)
    assert days[0] == D("2025-07-15") and days[-1] == D("2026-07-31")
    for t in ("BBCA", "BBRI", "CBDK"):
        assert [b.ts for b in load_replay_bars(t)] == days


def test_bars_from_raw_rows_runs_real_adjustment() -> None:
    row = (
        D("2024-01-02"), Decimal("100"), Decimal("110"), Decimal("90"), Decimal("105"),
        1000, 123456, Decimal("0.5"),
    )
    (bar,) = bars_from_raw_rows([row])
    assert (bar.open, bar.high, bar.low, bar.close) == (
        Decimal("50.0000"), Decimal("55.0000"), Decimal("45.0000"), Decimal("52.5000"),
    )
    assert bar.volume == 2000
    assert bar.value == 123456
    assert bars_from_raw_rows([]) == []


def test_load_bbca_2022_2023() -> None:
    bars, days = load_bbca_2022_2023()
    assert len(bars) == 522 and len(days) == 529


def test_deep_fixture_loader(tmp_path: Path) -> None:
    payload = {
        "ticker": "ZZZZ",
        "columns": ["ts", "open", "high", "low", "close", "volume", "value", "adj_factor"],
        "rows": [["2024-01-02", "100.0000", "110.0000", "90.0000", "105.0000", 1000, 5000,
                  "0.50000000"]],
        "trading_days": ["2024-01-02"],
    }
    p = tmp_path / "ZZZZ_5y.json"
    p.write_text(json.dumps(payload), encoding="utf-8")
    ticker, bars, days = load_deep_fixture(p)
    assert ticker == "ZZZZ"
    assert bars[0].open == Decimal("50.0000") and bars[0].volume == 2000
    assert days == [D("2024-01-02")]


def test_deep_fixture_paths_is_list() -> None:
    assert isinstance(deep_fixture_paths(), list)


@pytest.mark.parametrize(
    ("label", "expected"),
    [
        ("2025-W52", ["2025-12-22", "2025-12-23", "2025-12-24"]),
        ("2026-W01", ["2025-12-29", "2025-12-30", "2026-01-02"]),
        ("2026-W12", ["2026-03-16", "2026-03-17"]),
        ("2026-W13", ["2026-03-25", "2026-03-26", "2026-03-27"]),
        ("2026-W22", ["2026-05-25", "2026-05-26", "2026-05-29"]),
        ("2026-W25", ["2026-06-15", "2026-06-17", "2026-06-18", "2026-06-19"]),
    ],
)
def test_committed_oracle_pins_holiday_weeks(label: str, expected: list[str]) -> None:
    assert iso_week_days(load_replay_trading_days(), label) == [D(e) for e in expected]


def test_oracle_march_2026_and_december_2025() -> None:
    days = load_replay_trading_days()
    assert len([d for d in days if (d.year, d.month) == (2026, 3)]) == 17
    assert max(d for d in days if (d.year, d.month) == (2025, 12)) == D("2025-12-30")


def test_mid_week_holiday_weeks_have_internal_gap() -> None:
    days = load_replay_trading_days()
    for label in ("2026-W01", "2026-W22", "2026-W25"):
        assert has_internal_gap(iso_week_days(days, label)), label
    assert not has_internal_gap(iso_week_days(days, "2025-W52"))


# ---------------------------------------------------------------------------
# Task 2: to_timeframe
# ---------------------------------------------------------------------------
import inspect  # noqa: E402

from engine.compute.adjust import AdjustedBar  # noqa: E402
from engine.ta import timeframes  # noqa: E402
from engine.ta.timeframes import (  # noqa: E402
    TimeframeAlignmentError,
    to_timeframe,
)
from engine.ta.types import TimeframeBar  # noqa: E402

AS_OF = D("2026-07-31")


def _tb(
    tf: str, first: str, ts: str, closed: str, o: str, h: str, lo: str, c: str,
    vol: int, val: int, n: int,
) -> TimeframeBar:
    return TimeframeBar(
        timeframe=tf,  # type: ignore[arg-type]
        first_ts=D(first), ts=D(ts), closed_on=D(closed),
        open=Decimal(o), high=Decimal(h), low=Decimal(lo), close=Decimal(c),
        volume=vol, value=val, bar_count=n,
    )


GOLDEN_WEEKLY = [
    _tb("weekly", "2025-12-22", "2025-12-24", "2025-12-26", "8050", "8175", "7975", "8025",
        228728800, 1843963060000, 3),
    _tb("weekly", "2025-12-29", "2026-01-02", "2026-01-02", "8025", "8175", "7950", "8025",
        249007400, 1999642055000, 3),
    _tb("weekly", "2026-03-16", "2026-03-17", "2026-03-20", "6850", "6875", "6700", "6775",
        288661400, 1955596535000, 2),
    _tb("weekly", "2026-03-25", "2026-03-27", "2026-03-27", "6675", "6975", "6675", "6700",
        743845300, 5057112130000, 3),
    _tb("weekly", "2026-05-25", "2026-05-29", "2026-05-29", "5950", "6175", "5700", "5700",
        1503634500, 8770836822500, 3),
    _tb("weekly", "2026-06-15", "2026-06-19", "2026-06-19", "6100", "6550", "6050", "6300",
        1546974100, 9728264852500, 4),
]
GOLDEN_MONTHLY = [
    _tb("monthly", "2025-12-01", "2025-12-30", "2025-12-31", "8450", "8450", "7850", "8075",
        1962451500, 15973196612500, 20),
    _tb("monthly", "2026-03-02", "2026-03-31", "2026-03-31", "7075", "7150", "6350", "6450",
        2693217000, 18386721085000, 17),
]


def test_golden_weekly_and_monthly_bbca() -> None:
    bars, days = load_replay_bars("BBCA"), load_replay_trading_days()
    weekly = {b.first_ts: b for b in to_timeframe(bars, timeframe="weekly", as_of=AS_OF,
                                                  trading_days=days)}
    for g in GOLDEN_WEEKLY:
        assert weekly[g.first_ts] == g
    monthly = {b.first_ts: b for b in to_timeframe(bars, timeframe="monthly", as_of=AS_OF,
                                                   trading_days=days)}
    for g in GOLDEN_MONTHLY:
        assert monthly[g.first_ts] == g


def _run(as_of: str, tf: str, upto: str | None = None) -> list[TimeframeBar]:
    bars, days = load_replay_bars("BBCA"), load_replay_trading_days()
    if upto:
        bars = [b for b in bars if b.ts <= D(upto)]
        days = [d for d in days if d <= D(upto)]
    return to_timeframe(bars, timeframe=tf, as_of=D(as_of), trading_days=days)  # type: ignore[arg-type]


def test_a1_lag() -> None:
    assert D("2025-12-22") not in [b.first_ts for b in _run("2025-12-24", "weekly")]
    got = [b for b in _run("2025-12-29", "weekly") if b.first_ts == D("2025-12-22")]
    assert got and got[0].closed_on == D("2025-12-26")


def test_month_closure() -> None:
    assert D("2026-03-02") not in [b.first_ts for b in _run("2026-03-30", "monthly")]
    assert D("2026-03-02") in [b.first_ts for b in _run("2026-03-31", "monthly")]
    assert D("2025-12-01") not in [b.first_ts for b in _run("2025-12-30", "monthly")]
    assert D("2025-12-01") in [b.first_ts for b in _run("2026-01-02", "monthly")]


def test_pitfall1_wednesday_truncation() -> None:
    weekly = _run("2026-07-29", "weekly", upto="2026-07-29")
    assert weekly[-1].ts == D("2026-07-24")
    assert not any(b.first_ts >= D("2026-07-27") for b in weekly)
    assert _run("2026-07-29", "monthly", upto="2026-07-29")[-1].ts == D("2026-06-30")
    assert _run("2026-07-31", "weekly")[-1].ts == D("2026-07-31")
    assert _run("2026-07-31", "monthly")[-1].ts == D("2026-07-31")


def test_leading_period_dropped() -> None:
    assert _run("2026-07-31", "weekly")[0].first_ts == D("2025-07-21")
    assert _run("2026-07-31", "monthly")[0].first_ts == D("2025-08-01")


def _bar(ts: str, o: str, h: str, lo: str, c: str, v: int = 100, val: int = 1000) -> AdjustedBar:
    return AdjustedBar(
        ts=D(ts), open=Decimal(o), high=Decimal(h), low=Decimal(lo), close=Decimal(c),
        volume=v, value=val, adj_factor=Decimal("1"),
    )


def test_one_day_week() -> None:
    dates = [f"2024-01-0{i}" for i in range(1, 6)] + ["2024-01-10"] + [
        f"2024-01-{i}" for i in range(15, 20)
    ]
    bars = [_bar(d, "10", "12", "9", "11") for d in dates]
    bars[5] = _bar("2024-01-10", "20", "25", "19", "22")
    out = to_timeframe(bars, timeframe="weekly", as_of=D("2024-01-19"),
                       trading_days=[b.ts for b in bars])
    assert len(out) == 3
    mid = out[1]
    assert mid.bar_count == 1 and mid.first_ts == mid.ts == D("2024-01-10")
    assert mid.closed_on == D("2024-01-12")
    assert (mid.open, mid.high, mid.low, mid.close) == (
        Decimal("20"), Decimal("25"), Decimal("19"), Decimal("22"))


def _check_invariants(bars: list[AdjustedBar], days: list[dt.date], as_of: dt.date) -> None:
    by_ts = {b.ts: b for b in bars}
    dset = set(days)
    for tf in ("weekly", "monthly"):
        out = to_timeframe(bars, timeframe=tf, as_of=as_of, trading_days=days)
        assert out
        prev: dt.date | None = None
        for bar in out:
            rng = [b for b in bars if bar.first_ts <= b.ts <= bar.ts]
            assert bar.value == sum(b.value for b in rng)
            assert bar.high == max(b.high for b in rng)
            assert bar.low == min(b.low for b in rng)
            assert bar.open == by_ts[bar.first_ts].open
            assert bar.close == by_ts[bar.ts].close
            assert bar.volume == sum(b.volume for b in rng)
            assert bar.bar_count == len(rng)
            assert bar.ts in dset and bar.first_ts in dset
            assert bar.closed_on <= as_of
            if tf == "weekly":
                assert bar.closed_on.weekday() == 4
            else:
                assert bar.closed_on.weekday() <= 4
            assert prev is None or bar.ts > prev
            prev = bar.ts


@pytest.mark.parametrize("ticker", ["BBCA", "BBRI", "CBDK"])
def test_invariants_replay(ticker: str) -> None:
    _check_invariants(load_replay_bars(ticker), load_replay_trading_days(), AS_OF)


def test_invariants_bbca_2022_2023() -> None:
    bars, days = load_bbca_2022_2023()
    _check_invariants(bars, days, bars[-1].ts)


def test_daily() -> None:
    bars = load_replay_bars("BBCA")
    out = to_timeframe(bars, timeframe="daily", as_of=D("2025-08-01"),
                       trading_days=load_replay_trading_days())
    assert len(out) == len([b for b in bars if b.ts <= D("2025-08-01")])
    assert all(o.first_ts == o.ts == o.closed_on and o.bar_count == 1 for o in out)


def test_errors() -> None:
    a, b = _bar("2024-01-02", "1", "1", "1", "1"), _bar("2024-01-03", "1", "1", "1", "1")
    with pytest.raises(ValueError, match="strictly increasing"):
        to_timeframe([b, a], timeframe="weekly", as_of=D("2024-01-31"), trading_days=[])
    with pytest.raises(ValueError, match="strictly increasing"):
        to_timeframe([a, a], timeframe="weekly", as_of=D("2024-01-31"), trading_days=[])
    sat = _bar("2024-01-06", "1", "1", "1", "1")
    days = [D("2024-01-02"), D("2024-01-03"), D("2024-01-08")]
    with pytest.raises(TimeframeAlignmentError):
        to_timeframe([a, sat], timeframe="weekly", as_of=D("2024-01-31"), trading_days=days)
    late = _bar("2024-01-09", "1", "1", "1", "1")
    to_timeframe([a, late], timeframe="weekly", as_of=D("2024-01-31"), trading_days=days)
    with pytest.raises(ValueError, match="unknown timeframe"):
        to_timeframe([a], timeframe="hourly", as_of=D("2024-01-31"),  # type: ignore[arg-type]
                     trading_days=[])


def test_purity() -> None:
    src = inspect.getsource(timeframes)
    for bad in ("psycopg", "INSERT", "resample", "import pandas", "Adj Close", "date.today"):
        assert bad not in src, bad


@pytest.mark.parametrize("path", deep_fixture_paths(), ids=lambda p: p.name)
def test_deep_fixture_holiday_weeks(path: Path) -> None:
    _, bars, days = load_deep_fixture(path)
    as_of = max(days)
    weekly = {b.first_ts: b for b in to_timeframe(bars, timeframe="weekly", as_of=as_of,
                                                  trading_days=days)}
    by_week: dict[tuple[int, int], list[dt.date]] = {}
    for d in days:
        by_week.setdefault(d.isocalendar()[:2], []).append(d)
    checked = 0
    for wk in by_week.values():
        if not has_internal_gap(wk):
            continue
        bar = weekly.get(wk[0])
        if bar is None:  # leading or still-open week
            continue
        checked += 1
        assert bar.bar_count == len(wk) and bar.ts == wk[-1]
        assert bar.closed_on == dt.date.fromisocalendar(*wk[0].isocalendar()[:2], 5)
    assert checked >= 1
