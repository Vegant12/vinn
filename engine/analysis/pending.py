"""engine/analysis/pending.py -- PIPE-12: the open-pending-decision query (D-06/D-07/D-08).

**What "open" means (D-07/D-08).** A `PENDING_DECISION` row in a position's `## Event log` is
OPEN when no `DECISION` row appears AFTER it in the same table. `commit_decision` is the only
writer of a `DECISION` row, so a later `commit_decision` call on that ticker is itself the
resolution signal -- there is no explicit "resolved" flag anywhere, by D-07. Table ORDER is
authoritative rather than date, because the event log is append-only (STATE-07, enforced in
CI by `engine/checks/event_log.py`) and two events can legitimately share a date.
A `REVIEW` or `OVERRIDE` row does not resolve a pending decision: reviewing a parked thesis
again is not deciding it.

This module reuses `engine.checks.event_log.event_rows` for the section slice-and-filter --
there is exactly one place in the codebase that knows how to find the `## Event log` table, and
this module never re-implements that scan. A malformed row (wrong column count, or an
unparseable date) is the STATE-07 CI check's problem, not this query's -- it is skipped here
rather than raising, so a brief load never crashes on a position file some *other* gate should
have already rejected.
"""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from pathlib import Path

from engine.checks.event_log import event_rows

PENDING_EVENT_TYPE = "PENDING_DECISION"
RESOLVING_EVENT_TYPES: frozenset[str] = frozenset({"DECISION"})

_EMPTY_REPORT_CELLS: frozenset[str] = frozenset({"—", "-", ""})


@dataclass(frozen=True)
class EventRow:
    index: int  # position in the table, 0-based -- append-only, so this is ordering
    date: dt.date
    event_type: str
    note: str
    report_path: str | None


@dataclass(frozen=True)
class PendingDecision:
    ticker: str
    raised_on: dt.date
    note: str
    report_path: str | None
    row_index: int


def _split_row(row: str) -> list[str] | None:
    """Strip the leading/trailing '|' and split on an unescaped pipe, restoring '\\|' to a
    literal '|' in each cell. Returns None when the row does not yield exactly four cells."""
    inner = row.strip()
    if inner.startswith("|"):
        inner = inner[1:]
    if inner.endswith("|"):
        inner = inner[:-1]
    # Temporarily substitute the escaped pipe so it survives the split, then restore it.
    sentinel = "\x00"
    protected = inner.replace(r"\|", sentinel)
    cells = [cell.replace(sentinel, "|").strip() for cell in protected.split("|")]
    if len(cells) != 4:
        return None
    return cells


def parse_position_events(markdown: str) -> tuple[EventRow, ...]:
    """Parse the '## Event log' table (via engine.checks.event_log.event_rows) into typed,
    ordered EventRow tuples. Returns () when the section is absent -- a watchlist file that
    legitimately has no event log must not crash this query; STATE-07 already fails that file
    for positions/ where a section is required."""
    rows: list[EventRow] = []
    for row in event_rows(markdown):
        cells = _split_row(row)
        if cells is None:
            continue
        date_str, event_type, note, report_cell = cells
        try:
            date = dt.date.fromisoformat(date_str)
        except ValueError:
            continue
        report_path = None if report_cell in _EMPTY_REPORT_CELLS else report_cell
        rows.append(
            EventRow(
                index=len(rows),
                date=date,
                event_type=event_type,
                note=note,
                report_path=report_path,
            )
        )
    return tuple(rows)


def open_pending_decisions(ticker: str, markdown: str) -> tuple[PendingDecision, ...]:
    """Walk the parsed event log in table order. Every PENDING_DECISION is tentatively open;
    any RESOLVING_EVENT_TYPES row clears the most-recently-seen open one. Returns the surviving
    open items in table order."""
    rows = parse_position_events(markdown)
    open_row: EventRow | None = None
    results: list[PendingDecision] = []
    for row in rows:
        if row.event_type in RESOLVING_EVENT_TYPES:
            open_row = None
            continue
        if row.event_type == PENDING_EVENT_TYPE:
            if open_row is not None:
                results.append(
                    PendingDecision(
                        ticker=ticker,
                        raised_on=open_row.date,
                        note=open_row.note,
                        report_path=open_row.report_path,
                        row_index=open_row.index,
                    )
                )
            open_row = row
    if open_row is not None:
        results.append(
            PendingDecision(
                ticker=ticker,
                raised_on=open_row.date,
                note=open_row.note,
                report_path=open_row.report_path,
                row_index=open_row.index,
            )
        )
    return tuple(results)


def load_open_pending_decisions(
    *, repo_root: Path, positions_glob: str = "positions/*.md"
) -> tuple[PendingDecision, ...]:
    """The only I/O in this module. A file that cannot be read raises -- a silently skipped
    position file would lose exactly the thesis this feature exists to preserve. Sorted by
    (raised_on, ticker) so the brief renders the oldest unresolved item first."""
    items: list[PendingDecision] = []
    for path in sorted(repo_root.glob(positions_glob)):
        markdown = path.read_text(encoding="utf-8")
        ticker = path.stem
        items.extend(open_pending_decisions(ticker, markdown))
    return tuple(sorted(items, key=lambda p: (p.raised_on, p.ticker)))
