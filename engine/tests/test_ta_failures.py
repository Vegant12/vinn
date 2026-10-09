"""Phase 23 TA-17 failed breakouts. Hermetic."""
from __future__ import annotations

import dataclasses
import datetime as dt
import functools
import re
from collections.abc import Callable, Sequence
from decimal import Decimal
from pathlib import Path

import pytest

from engine.compute.adjust import AdjustedBar
from engine.ta import confirm_params as cp
from engine.ta.breakouts import detect_breakouts
from engine.ta.failures import detect_failures, failure_set
from engine.ta.indicators import compute_tf_indicators
from engine.ta.levels import level_context
from engine.ta.pivots import pivots_from_bars
from engine.ta.structure import StructureResult, analyze_structure
from engine.ta.timeframes import to_timeframe
from engine.ta.types import (
    BREAKOUT_STATUSES,
    BreakoutEvent,
    FailedBreakout,
    StructureRef,
    Timeframe,
    TimeframeBar,
)
from engine.tests.ta_fixtures import (
    breakout_series,
    deep_fixture_paths,
    load_deep_fixture,
    load_replay_bars,
    load_replay_trading_days,
)
from engine.tests.walk_forward import (
    WalkForwardViolation,
    assert_events_walk_forward,
    assert_future_invariant,
    crash_future,
    decimate,
    spike_future,
    walk_forward_dates,
)

D = Decimal
STRONG_VOL = [1000, 1000, 3000, 1000, 1000, 1000]


def _tier1(
    bars: Sequence[AdjustedBar], days: Sequence[dt.date], tf: Timeframe = "daily"
) -> tuple[list[TimeframeBar], StructureResult, list[BreakoutEvent]]:
    d = bars[-1].ts
    tfb = to_timeframe(bars, timeframe=tf, as_of=d, trading_days=days)
    pv = pivots_from_bars(bars, timeframe=tf, as_of=d, trading_days=days)
    ind = compute_tf_indicators(tfb, trading_days=[x for x in days if x <= d])
    ctx = level_context(tfb, pv, ind)
    st = analyze_structure(tfb, pv, ind.atr14)
    return list(tfb), st, detect_breakouts(ctx, st)


def _fails(
    tail: Sequence[int | Decimal], vols: Sequence[int] | None = None, *, mirror: bool = False
) -> tuple[tuple[FailedBreakout, ...], list[BreakoutEvent], list[TimeframeBar], StructureResult]:
    bars, days = breakout_series(tail, vols, mirror=mirror)
    tfb, st, ev = _tier1(bars, days)
    return detect_failures(tfb, st, ev), ev, tfb, st


LATE = [100, 100, 120, 120, 120, 120, 120, 108]
LATE_VOLS = [1000, 1000, 3000, 1000, 1000, 1000, 1000, 1000]


def test_fail01_within_follow_through() -> None:
    """FAIL-01: a close back inside during follow-through is a failed_breakout."""
    f, ev, tfb, _st = _fails([100, 100, 120, 108])
    assert len(f) == 1
    x = f[0]
    assert x.move == "failed_breakout" and x.failure_kind == "within_follow_through"
    assert ev[0].status == "failed"
    assert x.failed_on == ev[0].resolved_on
    assert x.bars_after_trigger == 1 and x.failure_close == D(108)


def test_fail02_after_follow_through() -> None:
    """FAIL-02: a close back inside after the follow-through window is reported, Tier 1 stays."""
    f, ev, tfb, _st = _fails(LATE, LATE_VOLS)
    assert len(f) == 1
    x = f[0]
    assert x.failure_kind == "after_follow_through" and x.move == "failed_breakout"
    assert ev[0].status == "confirmed"
    assert x.failed_on == tfb[-1].closed_on and x.bars_after_trigger == 5


def test_fail02_negatives() -> None:
    """FAIL-02: holding, failing after the late window, and developing events report nothing."""
    assert _fails([100, 100, 120, 120, 120, 120, 120, 120], LATE_VOLS)[0] == ()
    too_late = cp.FAIL_LATE_WINDOW_BARS_DAILY + 3 + 1  # bars after the trigger
    tail = [100, 100] + [120] * too_late + [108]
    assert _fails(tail)[0] == ()
    inside = [100, 100] + [120] * (too_late - 1) + [108]
    assert len(_fails(inside)[0]) == 1
    assert _fails([100, 100, 120, 120, 120])[0] == ()


def test_fail01_edge_equal_counts_as_inside() -> None:
    """FAIL-01: a close exactly at the edge is back inside (BRK-03)."""
    edge = _fails([100, 100, 120])[1][0].trigger.edge
    f = _fails([100, 100, 120, edge])[0]
    assert len(f) == 1 and f[0].failure_close == edge


def test_fail05_mirror() -> None:
    """FAIL-05: breakdown mirror reports failed_breakdown in and after follow-through."""
    f = _fails([100, 100, 80, 92], mirror=True)[0]
    assert len(f) == 1
    assert f[0].move == "failed_breakdown" and f[0].failure_kind == "within_follow_through"
    g = _fails([100, 100, 80, 80, 80, 80, 80, 92], LATE_VOLS, mirror=True)[0]
    assert len(g) == 1
    assert g[0].move == "failed_breakdown" and g[0].failure_kind == "after_follow_through"


def test_fail03_linkage() -> None:
    """FAIL-03: failure carries the Tier 1 trigger, retest, trend and structure state."""
    for tail, vols in (([100, 100, 120, 108], None), (LATE, LATE_VOLS)):
        f, ev, tfb, st = _fails(tail, vols)
        x = f[0]
        assert x.trigger == ev[0].trigger and x.retest == ev[0].retest
        j = next(i for i, b in enumerate(tfb) if b.closed_on == x.failed_on)
        assert x.trend_at_failure == st.trend_by_bar[j]
        prior = [e for e in st.events if e.broken_on <= x.trigger.trigger_date]
        expected = StructureRef.from_event(prior[-1]) if prior else None
        assert x.structure_at_trigger == expected


def test_fail05_one_per_trigger_order_and_cap(monkeypatch: pytest.MonkeyPatch) -> None:
    """FAIL-05: at most one failure per trigger, ordered, capped by MAX_FAILURES_REPORTED."""
    f = _fails(LATE, LATE_VOLS)[0]
    assert len({x.trigger for x in f}) == len(f)
    a, _ev, _tfb, _st = _fails([100, 100, 120, 108])
    b = dataclasses.replace(a[0], failed_on=a[0].failed_on + dt.timedelta(days=5))
    pair = (a[0], b)
    assert failure_set(pair) == pair
    monkeypatch.setattr(cp, "MAX_FAILURES_REPORTED", 1)
    assert failure_set(pair) == (b,)


def test_fail04_misaligned_and_unmatched_raise() -> None:
    """FAIL-04: misaligned structure or an unmatched trigger date raises ValueError."""
    _f, ev, tfb, st = _fails([100, 100, 120, 108])
    short = dataclasses.replace(st, trend_by_bar=st.trend_by_bar[:-1])
    with pytest.raises(ValueError):
        detect_failures(tfb, short, ev)
    bad_trig = dataclasses.replace(ev[0].trigger, trigger_date=dt.date(1999, 1, 1))
    with pytest.raises(ValueError):
        detect_failures(tfb, st, [dataclasses.replace(ev[0], trigger=bad_trig)])


def test_fail02_late_window_read_at_call_time(monkeypatch: pytest.MonkeyPatch) -> None:
    """FAIL-02: FAIL_LATE_WINDOW_BARS_DAILY is read at call time."""
    assert len(_fails(LATE, LATE_VOLS)[0]) == 1
    monkeypatch.setattr(cp, "FAIL_LATE_WINDOW_BARS_DAILY", 1)
    assert _fails(LATE, LATE_VOLS)[0] == ()


# ---------------------------------------------------------------------------------------------
# Task 2: real fixtures, Tier 1 unchanged, walk-forward, future invariance, peek mutant
# ---------------------------------------------------------------------------------------------
TICKERS = ("BBCA", "BBRI", "CBDK")
PERTURBS = (spike_future, crash_future)
REPLAY_STEP = 5
DEEP_STEP = 25
type FailFn = Callable[[Sequence[AdjustedBar], dt.date, Sequence[dt.date]], list[FailedBreakout]]


def _events_for(
    b: Sequence[AdjustedBar], d: dt.date, td: Sequence[dt.date], tf: Timeframe
) -> tuple[list[TimeframeBar], StructureResult, list[BreakoutEvent]]:
    tfb = to_timeframe(b, timeframe=tf, as_of=d, trading_days=td)
    pv = pivots_from_bars(b, timeframe=tf, as_of=d, trading_days=td)
    ind = compute_tf_indicators(tfb, trading_days=[x for x in td if x <= d])
    ctx = level_context(tfb, pv, ind)
    st = analyze_structure(tfb, pv, ind.atr14)
    return list(tfb), st, detect_breakouts(ctx, st)


def failures_fn(tf: Timeframe) -> FailFn:
    return lambda b, d, td: list(detect_failures(*_events_for(b, d, td, tf)))


@functools.cache
def _replay(ticker: str) -> tuple[list[AdjustedBar], list[dt.date]]:
    return load_replay_bars(ticker), load_replay_trading_days()


@functools.cache
def _deep(name: str) -> tuple[list[AdjustedBar], list[dt.date]]:
    for p in deep_fixture_paths():
        t, bars, td = load_deep_fixture(p)
        if t == name:
            return bars, td
    raise AssertionError(f"no deep fixture for {name}")


def _cases() -> list[tuple[str, Timeframe, str, int]]:
    out: list[tuple[str, Timeframe, str, int]] = []
    for t in TICKERS:
        for tf in ("daily", "weekly"):
            out.append((t, tf, "replay", REPLAY_STEP))
        out.append((t, "daily", "deep", DEEP_STEP))
    return out


def _load(ticker: str, kind: str) -> tuple[list[AdjustedBar], list[dt.date]]:
    return _replay(ticker) if kind == "replay" else _deep(ticker)


CASES = _cases()
IDS = [f"{t}-{tf}-{k}" for t, tf, k, _s in CASES]


def test_fail_nonvacuous_on_deep_fixtures() -> None:
    counts: dict[str, tuple[int, int]] = {}
    for t in TICKERS:
        bars, td = _deep(t)
        f = detect_failures(*_events_for(bars, bars[-1].ts, td, "daily"))
        counts[t] = (
            sum(x.failure_kind == "within_follow_through" for x in f),
            sum(x.failure_kind == "after_follow_through" for x in f),
        )
    within = sum(c[0] for c in counts.values())
    after = sum(c[1] for c in counts.values())
    assert within >= 1 and after >= 1, f"(within, after) per ticker: {counts}"


def test_fail01_tier1_statuses_unchanged() -> None:
    """FAIL-01: Tier 1 output is identical before and after detect_failures; statuses agree."""
    for t in TICKERS:
        bars, td = _deep(t)
        tfb, st, before = _events_for(bars, bars[-1].ts, td, "daily")
        fails = detect_failures(tfb, st, before)
        _tfb2, _st2, after = _events_for(bars, bars[-1].ts, td, "daily")
        assert before == after
        assert all(e.status in BREAKOUT_STATUSES for e in after)
        by_trigger = {e.trigger: e for e in before}
        for f in fails:
            status = by_trigger[f.trigger].status
            if f.failure_kind == "within_follow_through":
                assert status == "failed"
            else:
                assert status in ("confirmed", "weak")


def test_fail03_links_to_tier1_trigger_on_real_data() -> None:
    """FAIL-03: every failure's trigger is a Tier 1 trigger and fails after it."""
    for t in TICKERS:
        bars, td = _deep(t)
        tfb, st, events = _events_for(bars, bars[-1].ts, td, "daily")
        triggers = [e.trigger for e in events]
        index = {b.closed_on: i for i, b in enumerate(tfb)}
        for f in detect_failures(tfb, st, events):
            assert f.trigger in triggers
            assert f.trigger.zone_low < f.trigger.zone_high
            assert index[f.failed_on] > index[f.trigger.trigger_date]


@pytest.mark.parametrize(("ticker", "tf", "kind", "step"), CASES, ids=IDS)
def test_fail04_walk_forward(ticker: str, tf: Timeframe, kind: str, step: int) -> None:
    """FAIL-04: failures are known on failed_on and never repaint."""
    bars, td = _load(ticker, kind)
    dates = decimate(walk_forward_dates(bars), step=step)
    assert_events_walk_forward(
        failures_fn(tf), bars, td, dates, known_on=lambda f: f.failed_on
    )


@pytest.mark.parametrize("perturb", PERTURBS, ids=lambda p: p.__name__)
@pytest.mark.parametrize(("ticker", "tf", "kind", "step"), CASES, ids=IDS)
def test_fail04_future_invariant(
    ticker: str, tf: Timeframe, kind: str, step: int, perturb: Callable[..., list[AdjustedBar]]
) -> None:
    """FAIL-04: failure output ignores bars after the as-of date."""
    bars, td = _load(ticker, kind)
    dates = decimate(walk_forward_dates(bars), step=step)
    fn = failures_fn(tf)
    assert_future_invariant(
        lambda b, d, t: failure_set(fn(b, d, t)), bars, td, dates, perturb=perturb
    )


def test_fail04_peek_mutant_is_rejected() -> None:
    """FAIL-04: a function that classifies from all passed bars leaks and is rejected."""
    bars, td = _replay("BBCA")
    dates = decimate(walk_forward_dates(bars), step=REPLAY_STEP)
    real = failures_fn("daily")
    assert_future_invariant(real, bars, td, dates, perturb=spike_future)  # positive control

    def peek(b: Sequence[AdjustedBar], d: dt.date, t: Sequence[dt.date]) -> list[FailedBreakout]:
        return [f for f in real(b, b[-1].ts, t) if f.trigger.trigger_date <= d]

    with pytest.raises(WalkForwardViolation):
        assert_future_invariant(peek, bars, td, dates, perturb=spike_future)


def test_failure_tests_are_not_integration_marked() -> None:
    """A mark.integration decorator would drop these tests from the CI tests job."""
    source = Path(__file__).read_text(encoding="utf-8")
    names = re.findall(r"^def (test_\w+)\(", source, flags=re.MULTILINE)
    assert names
    for name in names:
        index = source.index(f"def {name}(")
        preceding = source[:index].rsplit("\n\n", 1)[-1]
        assert "mark.integration" not in preceding, f"{name} must run in CI"
