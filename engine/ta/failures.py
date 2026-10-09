"""engine/ta/failures.py -- TA-17 failed breakouts and breakdowns (FAIL-01..FAIL-05).

Additive over Tier 1: never changes a BreakoutEvent status (D-21-04, D-23-06). Strictly causal:
a failure is found by forward replay of closes from the trigger bar; facts are known on failed_on.
"""
from __future__ import annotations

from collections.abc import Sequence

from engine.ta import confirm_params as cp
from engine.ta import params
from engine.ta.structure import StructureResult
from engine.ta.types import (
    FAILED_MOVES,
    BreakoutEvent,
    FailedBreakout,
    FailedMove,
    FailureKind,
    StructureRef,
    TimeframeBar,
)


def detect_failures(
    tf_bars: Sequence[TimeframeBar], structure: StructureResult, events: Sequence[BreakoutEvent]
) -> tuple[FailedBreakout, ...]:
    if len(structure.trend_by_bar) != len(tf_bars):
        raise ValueError("detect_failures: structure not aligned to bars")
    index_of_close = {b.closed_on: i for i, b in enumerate(tf_bars)}
    out: list[FailedBreakout] = []
    for e in events:
        trig = e.trigger
        if trig.trigger_date not in index_of_close:
            raise ValueError(f"detect_failures: no bar closes on {trig.trigger_date}")
        i = index_of_close[trig.trigger_date]
        up = trig.direction == "breakout"
        edge = trig.edge
        kind: FailureKind
        j: int | None = None
        if e.status == "failed":  # FAIL-01
            if e.resolved_on is None or e.resolved_on not in index_of_close:
                raise ValueError("detect_failures: failed event without a resolving bar")
            j = index_of_close[e.resolved_on]
            kind = "within_follow_through"
        elif e.status in ("confirmed", "weak"):  # FAIL-02
            kind = "after_follow_through"
            start = i + 1 + params.FOLLOW_THROUGH_BARS
            late = cp.per_timeframe("FAIL_LATE_WINDOW_BARS", trig.timeframe)
            for k in range(start, min(start + late, len(tf_bars))):  # FAIL-04 forward replay
                c = tf_bars[k].close
                if (c <= edge) if up else (c >= edge):  # at or inside, same as BRK-03
                    j = k
                    break
        else:
            continue
        if j is None:
            continue
        prior = [ev for ev in structure.events if ev.broken_on <= trig.trigger_date]
        ref = StructureRef.from_event(prior[-1]) if prior else None
        move: FailedMove = "failed_breakout" if up else "failed_breakdown"
        out.append(
            FailedBreakout(  # FAIL-03 linkage to the Tier 1 trigger and structure state
                move=move,
                failure_kind=kind,
                trigger=trig,
                failed_on=tf_bars[j].closed_on,
                bars_after_trigger=j - i,
                failure_close=tf_bars[j].close,
                trend_at_failure=structure.trend_by_bar[j],
                retest=e.retest,
                structure_at_trigger=ref,
            )
        )
    # FAIL-05: deterministic order
    out.sort(key=lambda f: (f.failed_on, f.trigger.trigger_date, FAILED_MOVES.index(f.move)))
    return tuple(out)


def failure_set(failures: Sequence[FailedBreakout]) -> tuple[FailedBreakout, ...]:
    """FAIL-05: the most recent MAX_FAILURES_REPORTED failures, read at call time."""
    return tuple(failures[-cp.MAX_FAILURES_REPORTED :])
