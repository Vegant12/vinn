"""Phase 23 TA-17 failed breakouts. Hermetic."""
from __future__ import annotations

import dataclasses
import datetime as dt
from collections.abc import Sequence
from decimal import Decimal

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
from engine.ta.types import BreakoutEvent, FailedBreakout, StructureRef, Timeframe, TimeframeBar
from engine.tests.ta_fixtures import breakout_series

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
