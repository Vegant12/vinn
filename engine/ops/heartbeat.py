"""engine/ops/heartbeat.py -- OPS-07's human-readable heartbeat.

`render_status_markdown` is a PURE function: rows in, a markdown string out. It opens no files
and reads no clock -- `reports/status.md` is written by the caller (`scripts/daily_engine.py`),
mirroring `engine/brief/scorecard.py`'s "pure compute + pure render" split. A human reads this
file and, in five seconds, knows whether the pipeline ran, when, and whether anything needs
attention -- OPS-04's dead-man's switch and the operator's own morning check both read it.

PIPE-16: an optional `escalation` argument (an `EscalationStats`, engine/analysis/
miscalibration.py) adds a "## Escalation rate (KPI)" section naming the 20% informational KPI
and, when breached, the 30% automated gate. Keyword-only with a `None` default so every existing
caller and every existing test keeps working unchanged.
"""
from __future__ import annotations

import datetime as dt
from collections.abc import Sequence
from pathlib import Path

from engine.analysis.miscalibration import MIN_EVALUATED_DAYS_FOR_GATE, EscalationStats
from engine.schema.run_log import RunLogRow

STATUS_PATH = Path("reports/status.md")
RECENT_RUNS = 10

_HEADER = "pipeline: daily-engine-heartbeat"
_EM_DASH = "—"


def _yes_no(value: bool) -> str:
    return "yes" if value else "no"


def _ts(value: dt.datetime | None) -> str:
    return _EM_DASH if value is None else value.isoformat(timespec="seconds")


def _tickers(tickers: tuple[str, ...]) -> str:
    if not tickers:
        return f"{_EM_DASH} (0)"
    return f"{', '.join(tickers)} ({len(tickers)})"


def _committed(row: RunLogRow) -> str:
    if row.committed and row.commit_sha:
        return f"yes ({row.commit_sha})"
    if row.committed:
        return "yes"
    return "no"


def _last_run_block(row: RunLogRow) -> list[str]:
    lines = [
        "## Last run",
        "",
        f"- **date:** {row.date.isoformat()}",
        f"- **status:** {row.status}",
    ]
    if row.skip_reason is not None:
        lines.append(f"- **skipped:** {row.skip_reason}")
    lines.extend(
        [
            f"- **started:** {_ts(row.started_at)}",
            f"- **finished:** {_ts(row.finished_at)}",
            f"- **duration:** {row.duration_s:.1f}s",
            f"- **tickers covered:** {_tickers(row.tickers_covered)}",
            f"- **decisions:** {row.decisions}",
            f"- **blocking gap:** {_yes_no(row.blocking_gap)}",
            f"- **graded:** {row.graded}",
            f"- **token usage:** {row.token_usage}",
            f"- **committed:** {_committed(row)}",
            f"- **acknowledged:** {_ts(row.ack_at)}",
        ]
    )

    if row.errors:
        lines.append("")
        lines.append("## Errors")
        lines.append("")
        lines.extend(f"- {error}" for error in row.errors)

    return lines


def _escalation_block(stats: EscalationStats) -> list[str]:
    """PIPE-16's D-11 KPI section. Mirrors `_last_run_block`'s bullet-list shape."""
    lines = [
        "",
        "## Escalation rate (KPI)",
        "",
        f"- Trailing window: {stats.evaluated_days} evaluated trading days "
        f"({stats.window_start.isoformat()} to {stats.window_end.isoformat()})",
        f"- Escalation rate: {stats.rate:.1%}",
    ]
    if stats.insufficient_sample:
        lines.append(
            f"- INSUFFICIENT SAMPLE — {stats.evaluated_days} evaluated days is below the "
            f"{MIN_EVALUATED_DAYS_FOR_GATE}-day minimum; neither threshold is evaluated"
        )
        return lines

    kpi_status = "BREACHED" if stats.kpi_breached else "OK"
    lines.append(f"- 20% informational KPI (blueprint 14.2): {kpi_status}")
    if stats.gate_breached:
        lines.append(
            "- 30% automated gate (PIPE-16): BREACHED — LLM dispatch suppressed; see "
            f"reports/miscalibration/{stats.window_end:%Y-%m}.md"
        )
    return lines


def _recent_runs_table(rows: Sequence[RunLogRow]) -> list[str]:
    ordered = sorted(rows, key=lambda r: r.date, reverse=True)[:RECENT_RUNS]
    lines = [
        "",
        "## Recent runs",
        "",
        "| date | status | duration | decisions | blocking gap | acknowledged |",
        "|------|--------|----------|-----------|--------------|--------------|",
    ]
    for row in ordered:
        lines.append(
            f"| {row.date.isoformat()} | {row.status} | {row.duration_s:.1f}s | "
            f"{row.decisions} | {_yes_no(row.blocking_gap)} | {_ts(row.ack_at)} |"
        )
    return lines


def render_status_markdown(
    rows: Sequence[RunLogRow],
    *,
    generated_at: dt.datetime,
    escalation: EscalationStats | None = None,
) -> str:
    """OPS-07. Render the whole run log into a one-page heartbeat: the most recent run's full
    detail plus a table of up to the last `RECENT_RUNS` runs, most recent first.

    `escalation` is keyword-only with a `None` default (PIPE-16): every existing caller and
    every existing test keeps working unchanged. When supplied, a "## Escalation rate (KPI)"
    section is appended after the recent-runs table so the heartbeat's most-read content stays
    at the top."""
    lines = [
        "---",
        f"generated_at: {generated_at.isoformat(timespec='seconds')}",
        _HEADER,
        "---",
        "",
        "# Daily engine — heartbeat",
        "",
    ]

    if not rows:
        lines.extend(
            [
                "## Last run",
                "",
                "**NO RUNS RECORDED** — the pipeline has never logged a run in this "
                "repository.",
            ]
        )
        if escalation is not None:
            lines.extend(_escalation_block(escalation))
        return "\n".join(lines) + "\n"

    last_run = max(rows, key=lambda r: r.date)
    lines.extend(_last_run_block(last_run))
    lines.extend(_recent_runs_table(rows))

    if escalation is not None:
        lines.extend(_escalation_block(escalation))

    return "\n".join(lines) + "\n"
