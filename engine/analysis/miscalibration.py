"""engine/analysis/miscalibration.py -- PIPE-16 / D-11 / D-12: the escalation-rate circuit
breaker.

D-11: 20% and 30% are two different numbers doing two different jobs and are deliberately
NOT reconciled. 20% is blueprint 14.2's monthly-review KPI -- informational, surfaced in
reports/status.md, suppresses nothing. 30% is 09-RESEARCH Pitfall-19's circuit breaker -- a
hard automated gate that stops THIS run's LLM dispatch and files a report instead.

D-12: the report is log-only. It suspends nothing and mutes nothing. The next run
re-measures the trailing window; once the rate falls back under the gate, dispatch resumes on
its own. Changing a threshold or muting a rule stays a human edit to policy/muted_triggers.yml
or policy/thresholds -- consistent with how Phase 5/6 treat every override as human-driven.

Aggregation control flow mirrors engine/checks/ruleset_lock.py (walk records, bucket by key,
compare against a threshold) and engine/brief/scorecard.py (compute-struct-then-pure-render
split, raw counts, no interpretation). The report write shape copies
scripts/daily_engine.py::_persist_run_log verbatim: write outside the lock, then
journal_lock -> git add -> git diff --cached --quiet -> commit only when non-empty.

Why this does not go through write_analysis_artifact (mcp_servers/idx_journal/tools/writes.py):
that tool's path convention is analysis/<ticker>/<date>/<agent>.md, which does not fit a
whole-book monthly report, and no LLM produces this file -- it is pure aggregation
(09-RESEARCH.md Architectural Responsibility Map: "Miscalibration report | Compute | -- | Pure
aggregation over triggers/trigger_runs, no LLM"). Routing a Python-computed file through an MCP
round trip would add a stdio hop for no guarantee. It still goes through the journal's own write
primitive (journal_lock + git), which is what PIPE-17 protects.
"""
from __future__ import annotations

import datetime as dt
import subprocess
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import psycopg

from engine.analysis.routing import analyst_for, load_routing
from engine.etl.calendar import CalendarRangeError, loaded_range, trading_days_between
from engine.journal.cas import JournalLockUnavailable, git, journal_lock
from engine.schema.routing import DISPATCHING_ANALYSTS, RoutingFile
from engine.schema.trigger import (
    TRIGGER_COLUMNS,
    TRIGGER_RUN_COLUMNS,
    TriggerRow,
    TriggerRowAdapter,
    TriggerRunRow,
    TriggerRunRowAdapter,
)

# blueprint 14.2, informational -- surfaced in reports/status.md, suppresses nothing.
ESCALATION_RATE_KPI = 0.20
# 09-RESEARCH Pitfall 19, hard gate -- stops this run's LLM dispatch and files a report instead.
ESCALATION_RATE_GATE = 0.30
# 60 trading days is ~3 calendar months. PIPE-16 says "SUSTAINED high escalation rate"; a single
# calendar month is ~20 trading days, where one noisy week is a third of the sample. 60 makes a
# breach mean a regime, not a week.
ESCALATION_WINDOW_TRADING_DAYS = 60
# Below this many evaluated days the gate cannot fire at all. Without it, a system three weeks
# old with two triggered days reads 40% and blocks itself before the trigger set has ever been
# exercised.
MIN_EVALUATED_DAYS_FOR_GATE = 20
MISCALIBRATION_DIR = Path("reports/miscalibration")


@dataclass(frozen=True)
class EscalationStats:
    window_start: dt.date
    window_end: dt.date
    evaluated_days: int
    escalated_days: int
    by_ticker: tuple[tuple[str, int], ...]   # (ticker, escalating-trigger count), sorted
    by_class: tuple[tuple[str, int], ...]    # (trigger_class, count), sorted

    @property
    def rate(self) -> float:
        return (self.escalated_days / self.evaluated_days) if self.evaluated_days else 0.0

    @property
    def insufficient_sample(self) -> bool:
        return self.evaluated_days < MIN_EVALUATED_DAYS_FOR_GATE

    @property
    def kpi_breached(self) -> bool:
        # Strictly greater: 20.0% exactly is not a KPI breach. A threshold you sit exactly on is
        # not "above" it.
        return (not self.insufficient_sample) and self.rate > ESCALATION_RATE_KPI

    @property
    def gate_breached(self) -> bool:
        # Strictly greater: 30.0% exactly is not a gate breach.
        return (not self.insufficient_sample) and self.rate > ESCALATION_RATE_GATE


def compute_escalation_stats(
    *,
    run_rows: Sequence[TriggerRunRow],
    trigger_rows: Sequence[TriggerRow],
    routing: RoutingFile,
    window_start: dt.date,
    window_end: dt.date,
) -> EscalationStats:
    """Pure -- no database, no I/O. Three passes mirroring engine/brief/gaps.py::classify_gaps.

    1. Escalating-trigger pass: keep rows that are unmuted, within the window, and whose class
       routes to a DISPATCHING analyst. A T_STALE/T_FLAG/T_VALUE_DRY/T_AUTO_REJECT day is a
       trigger day but NOT an escalation day: those classes route to no_analyst and surface
       deterministically in the brief with zero tokens (D-05), so counting them would measure
       the deterministic engine's noise rather than the LLM tier's.
    2. Day pass: evaluated_days from run_rows in the window; escalated_days is the count of
       distinct dates among the kept rows.
    3. Bucket pass: by_ticker/by_class from collections.Counter over the kept rows, sorted by
       (-count, name) for determinism.
    """
    kept = [
        row
        for row in trigger_rows
        if not row.muted
        and window_start <= row.ts <= window_end
        and analyst_for(routing, row.trigger_class) in DISPATCHING_ANALYSTS
    ]

    evaluated_days = len([r for r in run_rows if window_start <= r.ts <= window_end])
    escalated_days = len({row.ts for row in kept})

    ticker_counts = Counter(row.ticker for row in kept)
    class_counts = Counter(row.trigger_class for row in kept)
    by_ticker = tuple(sorted(ticker_counts.items(), key=lambda kv: (-kv[1], kv[0])))
    by_class = tuple(sorted(class_counts.items(), key=lambda kv: (-kv[1], kv[0])))

    return EscalationStats(
        window_start=window_start,
        window_end=window_end,
        evaluated_days=evaluated_days,
        escalated_days=escalated_days,
        by_ticker=by_ticker,
        by_class=by_class,
    )


def _load_run_rows(
    conn: psycopg.Connection[Any], *, start: dt.date, end: dt.date
) -> tuple[TriggerRunRow, ...]:
    """Same _rows_as query style engine/brief/load.py already uses for this table."""
    columns = TRIGGER_RUN_COLUMNS
    query = (
        "SELECT " + ", ".join(columns) + " FROM trigger_runs "
        "WHERE ts BETWEEN %(start)s AND %(end)s"
    )
    return tuple(
        TriggerRunRowAdapter.validate_python(dict(zip(columns, row, strict=True)))
        for row in conn.execute(query, {"start": start, "end": end}).fetchall()
    )


def _load_trigger_rows(
    conn: psycopg.Connection[Any], *, start: dt.date, end: dt.date
) -> tuple[TriggerRow, ...]:
    """Same _rows_as query style engine/brief/load.py already uses for this table."""
    columns = TRIGGER_COLUMNS
    query = (
        "SELECT " + ", ".join(columns) + " FROM triggers "
        "WHERE ts BETWEEN %(start)s AND %(end)s"
    )
    return tuple(
        TriggerRowAdapter.validate_python(dict(zip(columns, row, strict=True)))
        for row in conn.execute(query, {"start": start, "end": end}).fetchall()
    )


def load_escalation_stats(
    conn: psycopg.Connection[Any],
    *,
    day: dt.date,
    window_trading_days: int = ESCALATION_WINDOW_TRADING_DAYS,
    routing: RoutingFile | None = None,
) -> EscalationStats:
    """The only database access in this module. Resolves window_start as the earliest of the
    last `window_trading_days` trading days at or before `day`, using the calendar oracle --
    never plain calendar-day subtraction from `day`, which would be weekday arithmetic
    (IND-06). If the calendar oracle raises CalendarRangeError (the loaded range does not reach
    back that far), clamps window_start to the earliest loaded trading day rather than failing
    -- a young database is a thin sample, which `insufficient_sample` already handles."""
    resolved_routing = routing if routing is not None else load_routing()

    try:
        candidate_days = trading_days_between(
            conn, day - dt.timedelta(days=window_trading_days * 3), day
        )
    except CalendarRangeError:
        loaded_start, _loaded_end = loaded_range(conn)
        candidate_days = trading_days_between(conn, loaded_start, day)

    window_days = candidate_days[-window_trading_days:]
    window_start = window_days[0] if window_days else day

    run_rows = _load_run_rows(conn, start=window_start, end=day)
    trigger_rows = _load_trigger_rows(conn, start=window_start, end=day)

    return compute_escalation_stats(
        run_rows=run_rows,
        trigger_rows=trigger_rows,
        routing=resolved_routing,
        window_start=window_start,
        window_end=day,
    )


def render_miscalibration_report(stats: EscalationStats, *, generated_at: dt.datetime) -> str:
    """Pure function, lines: list[str] accumulation exactly like
    engine/brief/scorecard.py::render_scorecard."""
    month_label = f"{stats.window_end:%Y-%m}"
    kpi_status = "BREACHED" if stats.kpi_breached else "OK"
    gate_status = "BREACHED" if stats.gate_breached else "OK"

    lines: list[str] = [
        "---",
        "model_version: deterministic",
        f"generated_at: {generated_at.isoformat(timespec='seconds')}",
        "pipeline: miscalibration",
        "---",
        "",
        f"# THRESHOLDS_MISCALIBRATED — {month_label}",
        "",
    ]

    if stats.insufficient_sample:
        lines.append(
            f"Escalation rate **{stats.rate:.1%}** over {stats.evaluated_days} evaluated "
            f"trading days ({stats.window_start.isoformat()} to "
            f"{stats.window_end.isoformat()})."
        )
        lines.append("")
        lines.append(
            f"**INSUFFICIENT SAMPLE** -- {stats.evaluated_days} evaluated days is below the "
            f"{MIN_EVALUATED_DAYS_FOR_GATE}-day minimum; neither threshold below is evaluated."
        )
    else:
        lines.append(
            f"Escalation rate **{stats.rate:.1%}** over {stats.evaluated_days} evaluated "
            f"trading days ({stats.window_start.isoformat()} to "
            f"{stats.window_end.isoformat()})."
        )
    lines.append("")

    lines.extend(
        [
            "## Thresholds",
            "",
            f"- 20% — informational KPI (blueprint 14.2). Status: {kpi_status}",
            f"- 30% — automated gate (PIPE-16). Status: {gate_status}",
            "",
        ]
    )

    lines.extend(["## Tickers over-firing", "", "| Ticker | Escalating triggers |", "|---|---|"])
    if stats.by_ticker:
        for ticker, count in stats.by_ticker:
            lines.append(f"| {ticker} | {count} |")
    else:
        lines.append("| _none_ | |")
    lines.append("")

    lines.extend(
        ["## Trigger classes over-firing", "", "| Class | Escalating triggers |", "|---|---|"]
    )
    if stats.by_class:
        for trigger_class, count in stats.by_class:
            lines.append(f"| {trigger_class} | {count} |")
    else:
        lines.append("| _none_ | |")
    lines.append("")

    lines.extend(
        [
            "## What this report does NOT do",
            "",
            "This report is log-only (D-12). It suspends no ticker, mutes no rule, and blocks "
            "no future run -- the next run re-measures the trailing window, and once the rate "
            "falls back under the gate, dispatch resumes on its own with no human action "
            "required. Changing a threshold or muting a rule stays a human edit to "
            "`policy/muted_triggers.yml` (bounded, expiring) or a retune through Phase 5's "
            "append-only ruleset lock -- never an automatic consequence of this file existing.",
        ]
    )

    while lines and lines[-1] == "":
        lines.pop()
    return "\n".join(lines) + "\n"


def write_miscalibration_report(
    repo_root: Path, stats: EscalationStats, *, generated_at: dt.datetime
) -> tuple[bool, str | None]:
    """Write and commit reports/miscalibration/<YYYY-MM>.md. Returns (committed, sha).

    Copies scripts/daily_engine.py::_persist_run_log's shape exactly: mkdir, write the file
    OUTSIDE the lock, then inside journal_lock(repo_root) do git add -> git diff --cached
    --quiet -> commit only when the diff is non-empty. Re-raises JournalLockUnavailable with the
    month attached, mirroring _persist_run_log. Does NOT push here -- the caller's existing
    _push handles that, and network I/O must never hold the lock. Path is
    MISCALIBRATION_DIR / f"{stats.window_end:%Y-%m}.md"; a rerun in the same month overwrites,
    matching brief_path_for's one-file-per-period discipline."""
    rel_dir = MISCALIBRATION_DIR
    abs_dir = repo_root / rel_dir
    abs_dir.mkdir(parents=True, exist_ok=True)
    rel_path = rel_dir / f"{stats.window_end:%Y-%m}.md"
    abs_path = repo_root / rel_path

    abs_path.write_text(
        render_miscalibration_report(stats, generated_at=generated_at),
        encoding="utf-8",
        newline="\n",
    )

    try:
        with journal_lock(repo_root):
            git(repo_root, "add", str(rel_path))
            diff_check = subprocess.run(
                ["git", "diff", "--cached", "--quiet"], cwd=repo_root, capture_output=True
            )
            if diff_check.returncode == 0:
                return False, None
            git(
                repo_root,
                "commit",
                "-m",
                f"ops(PIPE-16): {stats.window_end.isoformat()} escalation rate "
                f"{stats.rate:.1%} over gate",
            )
            sha = git(repo_root, "rev-parse", "--short", "HEAD")
            return True, sha
    except JournalLockUnavailable as exc:
        raise JournalLockUnavailable(
            f"{stats.window_end:%Y-%m} miscalibration report commit could not acquire the "
            f"journal lock: {exc}"
        ) from exc
