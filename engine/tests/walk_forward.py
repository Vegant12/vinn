"""engine/tests/walk_forward.py -- TA-24 / D-09 / D-10. The walk-forward harness.

For each as-of date d: recompute from bars AND trading_days truncated at d (only data available
as of d) and compare with the full-history result restricted to what was confirmed by d.
A snapshot test compares one run against a stored answer and cannot see repainting; this
compares every historical run against the final answer. Phases 21-24 reuse it unchanged.
"""
from __future__ import annotations

import datetime as dt
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from engine.compute.adjust import AdjustedBar
from engine.ta.pivots import pivots_from_bars
from engine.ta.timeframes import to_timeframe
from engine.ta.types import Pivot, Timeframe, TimeframeBar

BarFn = Callable[[Sequence[AdjustedBar], dt.date, Sequence[dt.date]], list[TimeframeBar]]
PivotFn = Callable[[Sequence[AdjustedBar], dt.date, Sequence[dt.date]], list[Pivot]]
AccessorFn = Callable[[Sequence[Pivot], dt.date], list[Pivot]]


class WalkForwardViolation(AssertionError):
    """The function under test used data from after the as-of date, or repainted history."""


@dataclass(frozen=True)
class WalkForwardReport:
    dates_checked: int
    full_count: int
    lag_bites: int


def _key(p: Pivot) -> tuple[dt.date, str]:
    return (p.formation_date, p.kind)


def walk_forward_dates(bars: Sequence[AdjustedBar], *, last_n: int = 250) -> list[dt.date]:
    return [b.ts for b in bars][-last_n:]


def truncate(
    bars: Sequence[AdjustedBar], trading_days: Sequence[dt.date], as_of: dt.date
) -> tuple[list[AdjustedBar], list[dt.date]]:
    return [b for b in bars if b.ts <= as_of], [d for d in trading_days if d <= as_of]


def real_bar_fn(timeframe: Timeframe) -> BarFn:
    return lambda b, d, td: to_timeframe(b, timeframe=timeframe, as_of=d, trading_days=td)


def real_pivot_fn(timeframe: Timeframe) -> PivotFn:
    return lambda b, d, td: pivots_from_bars(b, timeframe=timeframe, as_of=d, trading_days=td)


def assert_bars_walk_forward(
    bar_fn: BarFn,
    bars: Sequence[AdjustedBar],
    trading_days: Sequence[dt.date],
    dates: Sequence[dt.date],
) -> WalkForwardReport:
    last = bars[-1].ts
    fb, ftd = truncate(bars, trading_days, last)
    full = bar_fn(fb, last, ftd)
    for d in dates:
        tb, td = truncate(bars, trading_days, d)
        got = bar_fn(tb, d, td)
        late = [b for b in got if b.closed_on > d]
        if late:
            raise WalkForwardViolation(f"{d}: bar not closed by as_of emitted: {late[:3]}")
        expected = [b for b in full if b.closed_on <= d]
        if got != expected:
            idx = next(
                (i for i, (a, b) in enumerate(zip(got, expected, strict=False)) if a != b),
                min(len(got), len(expected)),
            )
            raise WalkForwardViolation(
                f"{d}: bars repainted or missing; first diff at index {idx}"
            )
    return WalkForwardReport(len(dates), len(full), 0)


def assert_pivots_walk_forward(
    pivot_fn: PivotFn,
    bars: Sequence[AdjustedBar],
    trading_days: Sequence[dt.date],
    dates: Sequence[dt.date],
) -> WalkForwardReport:
    last = bars[-1].ts
    fb, ftd = truncate(bars, trading_days, last)
    full = set(pivot_fn(fb, last, ftd))
    lag_bites = 0
    for d in dates:
        tb, td = truncate(bars, trading_days, d)
        got = set(pivot_fn(tb, d, td))
        unconfirmed = {p for p in got if p.confirmed_date > d}
        if unconfirmed:
            raise WalkForwardViolation(
                f"{d}: unconfirmed pivots emitted: {sorted(unconfirmed, key=_key)[:3]}"
            )
        expected = {p for p in full if p.confirmed_date <= d}
        if got != expected:
            raise WalkForwardViolation(
                f"{d}: repainted; only-truncated={sorted(got - expected, key=_key)[:3]}, "
                f"only-full={sorted(expected - got, key=_key)[:3]}"
            )
        if expected != {p for p in full if p.formation_date <= d}:
            lag_bites += 1
    return WalkForwardReport(len(dates), len(full), lag_bites)


def assert_accessor_walk_forward(
    accessor_fn: AccessorFn,
    pivot_fn: PivotFn,
    bars: Sequence[AdjustedBar],
    trading_days: Sequence[dt.date],
    dates: Sequence[dt.date],
) -> WalkForwardReport:
    last = bars[-1].ts
    fb, ftd = truncate(bars, trading_days, last)
    full = pivot_fn(fb, last, ftd)
    lag_bites = 0
    for d in dates:
        tb, td = truncate(bars, trading_days, d)
        expected = set(pivot_fn(tb, d, td))
        got = set(accessor_fn(full, d))
        if got != expected:
            raise WalkForwardViolation(
                f"{d}: accessor disagrees with truncated recompute; "
                f"only-accessor={sorted(got - expected, key=_key)[:3]}, "
                f"only-truncated={sorted(expected - got, key=_key)[:3]}"
            )
        if expected != {p for p in full if p.formation_date <= d}:
            lag_bites += 1
    return WalkForwardReport(len(dates), len(full), lag_bites)
