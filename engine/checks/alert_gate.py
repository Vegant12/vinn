"""engine/checks/alert_gate.py -- D-07's alert-worthiness gate, the single place that decides
what is loud enough to interrupt a human. It is deliberately a pure function over a `RunLogRow`
so the GitHub Actions watchdog and any future notifier share one definition. It introduces NO new
tuning knob (D-08) -- it reads the `blocking_gap` boolean that `daily_engine.py` derives from
Phase 6's existing `GapReport.blocking`, and it never inspects STRUCTURAL or DEGRADED tiers.
"""
from __future__ import annotations

import datetime as dt

from engine.schema.run_log import RunLogRow, RunStatus

ALERT_STATUSES: tuple[RunStatus, ...] = ("PARTIAL", "FAILED")


def alert_reasons(row: RunLogRow | None, *, day: dt.date) -> list[str]:
    """Human-readable reasons `day` should raise an operational alert. Empty list == quiet day.

    D-07's three conditions, and only these three:
      1. no run   -- no row for `day` at all (the dead-man's switch, OPS-04)
      2. partial/failed run (OPS-05: a partial run is as loud as a failed one)
      3. completed but a BLOCKING data gap refused a rating change (BRIEF-09)

    STRUCTURAL and DEGRADED gap tiers deliberately do NOT alert -- they stay visible as the
    existing inline caution markers inside the brief (D-07/D-08, OPS-06's ~1 alert/week target).
    """
    if row is None or row.date != day:
        return [f"OPS-04: no run_log row for {day.isoformat()} -- the daily pipeline did not run"]

    reasons: list[str] = []
    if row.status in ALERT_STATUSES:
        reasons.append(
            f"OPS-05: run for {row.date.isoformat()} finished {row.status}: "
            + "; ".join(row.errors)
        )
    if row.blocking_gap:
        reasons.append(
            f"BRIEF-09: run for {row.date.isoformat()} hit a BLOCKING data gap -- a rating "
            "change was refused"
        )
    return reasons
