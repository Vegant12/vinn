"""engine/tests/walk_forward.py -- TA-24 / D-09 / D-10. The walk-forward harness.

For each as-of date d: recompute from bars AND trading_days truncated at d (only data available
as of d) and compare with the full-history result restricted to what was confirmed by d.
A snapshot test compares one run against a stored answer and cannot see repainting; this
compares every historical run against the final answer. Phases 21-24 reuse it unchanged.

Phase 21 adds two modes. `assert_events_walk_forward` is for IMMUTABLE facts (swing labels,
BOS/CHoCH, breakout triggers): the truncated recompute must equal the full-history events known
by d. `assert_future_invariant` is for EVOLVING state (zone set, breakout status, alignment):
legitimate evolution is not repainting, but a peek at the future is (Pitfall 2), so output as of
d must be identical whether the later bars are absent or replaced by an adversarial tail.
"""
from __future__ import annotations

import dataclasses
import datetime as dt
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from decimal import Decimal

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


# ---------------------------------------------------------------------------------------------
# Phase 21 modes
# ---------------------------------------------------------------------------------------------

type EvidenceFn[T] = Callable[[Sequence[AdjustedBar], dt.date, Sequence[dt.date]], T]
PerturbFn = Callable[[Sequence[AdjustedBar], dt.date], list[AdjustedBar]]

_PRICE_Q = Decimal("0.0001")


@dataclass(frozen=True)
class EventWalkForwardReport:
    dates_checked: int
    full_count: int
    dates_with_events: int  # non-vacuity: dates where expected was non-empty


@dataclass(frozen=True)
class FutureInvarianceReport:
    dates_checked: int
    dates_with_future: int  # dates where perturb() returned at least one bar


def decimate(dates: Sequence[dt.date], *, step: int) -> list[dt.date]:
    """Every step-th date counting back from the last (always includes dates[-1]), ascending."""
    if step < 1:
        raise ValueError(f"step must be >= 1, got {step}")
    return [dates[i] for i in range(len(dates) - 1, -1, -step)][::-1]


def spike_future(bars: Sequence[AdjustedBar], as_of: dt.date) -> list[AdjustedBar]:
    """Adversarial tail: every bar after as_of has high and close tripled, volume inflated."""
    return [
        dataclasses.replace(
            b,
            high=b.high * 3,
            close=b.high * 3,
            volume=b.volume * 10 + 1,
            value=b.value * 10 + 1,
        )
        for b in bars
        if b.ts > as_of
    ]


def crash_future(bars: Sequence[AdjustedBar], as_of: dt.date) -> list[AdjustedBar]:
    """Adversarial tail: every bar after as_of has low and close cut to a third."""
    out: list[AdjustedBar] = []
    for b in bars:
        if b.ts <= as_of:
            continue
        px = max((b.low / 3).quantize(_PRICE_Q), _PRICE_Q)
        out.append(
            dataclasses.replace(
                b, low=px, close=px, volume=b.volume * 10 + 1, value=b.value * 10 + 1
            )
        )
    return out


def assert_events_walk_forward[E](
    event_fn: EvidenceFn[Sequence[E]],
    bars: Sequence[AdjustedBar],
    trading_days: Sequence[dt.date],
    dates: Sequence[dt.date],
    *,
    known_on: Callable[[E], dt.date],
) -> EventWalkForwardReport:
    last = bars[-1].ts
    fb, ftd = truncate(bars, trading_days, last)
    full = list(event_fn(fb, last, ftd))
    with_events = 0
    for d in dates:
        tb, td = truncate(bars, trading_days, d)
        got = list(event_fn(tb, d, td))
        late = [e for e in got if known_on(e) > d]
        if late:
            raise WalkForwardViolation(f"{d}: event known after as_of emitted: {late[:3]}")
        expected = [e for e in full if known_on(e) <= d]
        if expected:
            with_events += 1
        if got != expected:
            i = next(
                (i for i, (a, b) in enumerate(zip(got, expected, strict=False)) if a != b),
                min(len(got), len(expected)),
            )
            raise WalkForwardViolation(
                f"{d}: events repainted; first diff at index {i}: "
                f"got={got[i : i + 1]} expected={expected[i : i + 1]}"
            )
    return EventWalkForwardReport(len(dates), len(full), with_events)


def assert_future_invariant[T](
    fn: EvidenceFn[T],
    bars: Sequence[AdjustedBar],
    trading_days: Sequence[dt.date],
    dates: Sequence[dt.date],
    *,
    perturb: PerturbFn,
) -> FutureInvarianceReport:
    with_future = 0
    for d in dates:
        tb, td = truncate(bars, trading_days, d)
        clean = fn(tb, d, td)
        tail = perturb(bars, d)
        if tail:
            with_future += 1
        # FULL oracle on purpose: the oracle is calendar data, not a price peek.
        poisoned = fn([*tb, *tail], d, list(trading_days))
        if clean != poisoned:
            raise WalkForwardViolation(f"{d}: output depends on data after as_of")
    return FutureInvarianceReport(len(dates), with_future)
