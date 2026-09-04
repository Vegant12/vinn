"""engine/checks/watchdog_logic.py -- OPS-04's dead-man's switch decision core, extracted from
the GitHub Actions workflow so it can be unit-tested (the YAML itself cannot). It answers one
question -- "did today's run land cleanly?" -- and returns human-readable problems, empty meaning
all clear. It delegates alert-worthiness entirely to `engine.checks.alert_gate.alert_reasons`
(D-07/D-08): this module adds only the WIB "today" resolution, the file read, and the fail-closed
behaviour on a corrupt log.
"""
from __future__ import annotations

import datetime as dt
import sys
import zoneinfo
from collections.abc import Sequence

from engine.checks.alert_gate import alert_reasons
from engine.ledger.run_log_store import RUN_LOG_PATH, RunLogFormatError, read_run_log
from engine.schema.run_log import RunLogRow

JAKARTA_TZ = zoneinfo.ZoneInfo("Asia/Jakarta")


def watchdog_decision(rows: Sequence[RunLogRow], *, today: dt.date) -> list[str]:
    """Problems with today's run (empty == all clear). Pure: no I/O, no clock."""
    row = next((r for r in rows if r.date == today), None)
    return alert_reasons(row, day=today)


def today_wib(now: dt.datetime | None = None) -> dt.date:
    """The WIB calendar date. The GitHub runner is UTC; at the 21:20 WIB cutoff that is 14:20 UTC
    on the SAME date, but resolving in Asia/Jakarta explicitly removes the class of bug where a
    cutoff shifted past midnight UTC checks the wrong day."""
    return (now or dt.datetime.now(JAKARTA_TZ)).astimezone(JAKARTA_TZ).date()


def main(argv: Sequence[str]) -> int:
    """`python -m engine.checks.watchdog_logic [YYYY-MM-DD]`. Returns 1 (failing the workflow,
    which IS the alert -- GitHub's own failed-scheduled-run notification) when today's run did not
    land cleanly."""
    if argv:
        try:
            day = dt.date.fromisoformat(argv[0])
        except ValueError:
            print(f"::error title=watchdog::--date must be an ISO date (YYYY-MM-DD): {argv[0]!r}",
                  file=sys.stderr)
            return 1
    else:
        day = today_wib()

    try:
        rows = read_run_log(RUN_LOG_PATH)
    except RunLogFormatError as exc:
        problems = [f"run log is unreadable, treating today as FAILED (fail closed): {exc}"]
    else:
        problems = watchdog_decision(rows, today=day)

    for problem in problems:
        print(f"::error title=watchdog::{problem}", file=sys.stderr)

    if not problems:
        print(f"watchdog: {day.isoformat()} run landed cleanly")

    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
