"""engine/ta/timeframes.py -- TA-06. Weekly and monthly bars derived from adjusted daily bars.

Invariants:
1. Input is ADJUSTED daily bars from engine.compute.adjust (D-04), never the vendor
   adjusted-close column.
2. Bars are derived on demand and never stored (D-07).
3. Only CLOSED periods are emitted (D-05), under ASSUMPTION A1 (`period_close_date`), pending
   operator confirmation in plan 20-09: a period is closed iff its last Mon-Fri weekday is
   <= as_of. Reading D-06 literally against the trading_days oracle leaks (Pitfall 1): on a
   live Wednesday the oracle has no Thursday/Friday rows yet, so Wednesday would look like the
   week's last trading day and the in-progress week would be emitted as closed.
4. ISO week (year from isocalendar) and calendar month (D-06); holiday-shortened and one-day
   periods are valid bars.
5. `value` is summed raw (never adjusted); aggregation is Decimal-exact, no pandas.

The FIRST period of an input series is dropped when its first daily bar falls after that
period's first Mon-Fri weekday: the window started mid-period (left-edge analogue of D-05).
"""
from __future__ import annotations

import calendar as _cal
import datetime as dt
from collections.abc import Sequence
from typing import Literal

from engine.compute.adjust import AdjustedBar
from engine.ta.types import TIMEFRAMES, Timeframe, TimeframeBar

HigherTimeframe = Literal["weekly", "monthly"]


class TimeframeAlignmentError(ValueError):
    """A daily bar is dated on a day the trading_days oracle says did not trade."""


def period_key(ts: dt.date, timeframe: HigherTimeframe) -> tuple[int, int]:
    if timeframe == "weekly":
        iso = ts.isocalendar()
        return (iso[0], iso[1])
    return (ts.year, ts.month)


def period_first_weekday(key: tuple[int, int], timeframe: HigherTimeframe) -> dt.date:
    if timeframe == "weekly":
        return dt.date.fromisocalendar(key[0], key[1], 1)
    d = dt.date(key[0], key[1], 1)
    while d.weekday() > 4:
        d += dt.timedelta(days=1)
    return d


def period_close_date(key: tuple[int, int], timeframe: HigherTimeframe) -> dt.date:
    """ASSUMPTION A1: a period closes on its last Mon-Fri weekday, regardless of holidays.
    Isolated here so plan 20-09's decision can swap the rule without touching anything else."""
    if timeframe == "weekly":
        return dt.date.fromisocalendar(key[0], key[1], 5)
    d = dt.date(key[0], key[1], _cal.monthrange(key[0], key[1])[1])
    while d.weekday() > 4:
        d -= dt.timedelta(days=1)
    return d


def _aggregate(
    group: Sequence[AdjustedBar], timeframe: HigherTimeframe, key: tuple[int, int]
) -> TimeframeBar:
    return TimeframeBar(
        timeframe=timeframe,
        first_ts=group[0].ts,
        ts=group[-1].ts,
        closed_on=period_close_date(key, timeframe),
        open=group[0].open,
        high=max(b.high for b in group),
        low=min(b.low for b in group),
        close=group[-1].close,
        volume=sum(b.volume for b in group),
        value=sum(b.value for b in group),
        bar_count=len(group),
    )


def to_timeframe(
    bars: Sequence[AdjustedBar],
    *,
    timeframe: Timeframe,
    as_of: dt.date,
    trading_days: Sequence[dt.date],
) -> list[TimeframeBar]:
    if timeframe not in TIMEFRAMES:
        raise ValueError(f"unknown timeframe {timeframe!r}")
    for a, b in zip(bars, bars[1:], strict=False):
        if a.ts >= b.ts:
            raise ValueError("bars must be strictly increasing by ts")
    window = [b for b in bars if b.ts <= as_of]

    if trading_days:
        lo, hi = min(trading_days), max(trading_days)
        td = set(trading_days)
        for b in window:
            if lo <= b.ts <= hi and b.ts not in td:
                raise TimeframeAlignmentError(
                    f"{b.ts.isoformat()} is not a trading day per the trading_days oracle"
                )

    if timeframe == "daily":
        return [
            TimeframeBar(
                timeframe="daily", first_ts=b.ts, ts=b.ts, closed_on=b.ts,
                open=b.open, high=b.high, low=b.low, close=b.close,
                volume=b.volume, value=b.value, bar_count=1,
            )
            for b in window
        ]

    groups: list[tuple[tuple[int, int], list[AdjustedBar]]] = []
    for b in window:
        key = period_key(b.ts, timeframe)
        if groups and groups[-1][0] == key:
            groups[-1][1].append(b)
        else:
            groups.append((key, [b]))

    # Leading-period rule: the window started mid-period, so the first bar would be built
    # from a fraction of its period.
    if groups and groups[0][1][0].ts > period_first_weekday(groups[0][0], timeframe):
        groups = groups[1:]

    return [
        _aggregate(group, timeframe, key)
        for key, group in groups
        if period_close_date(key, timeframe) <= as_of
    ]
