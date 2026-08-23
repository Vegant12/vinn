"""engine/ops/heartbeat.py -- OPS-07's human-readable heartbeat.

`render_status_markdown` is a PURE function: rows in, a markdown string out. It opens no files
and reads no clock -- `reports/status.md` is written by the caller (`scripts/daily_engine.py`),
mirroring `engine/brief/scorecard.py`'s "pure compute + pure render" split. A human reads this
file and, in five seconds, knows whether the pipeline ran, when, and whether anything needs
attention -- OPS-04's dead-man's switch and the operator's own morning check both read it.
"""
from __future__ import annotations

import datetime as dt
from collections.abc import Sequence
from pathlib import Path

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
    rows: Sequence[RunLogRow], *, generated_at: dt.datetime
) -> str:
    """OPS-07. Render the whole run log into a one-page heartbeat: the most recent run's full
    detail plus a table of up to the last `RECENT_RUNS` runs, most recent first."""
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
        return "\n".join(lines) + "\n"

    last_run = max(rows, key=lambda r: r.date)
    lines.extend(_last_run_block(last_run))
    lines.extend(_recent_runs_table(rows))

    return "\n".join(lines) + "\n"
