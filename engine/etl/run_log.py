"""engine/etl/run_log.py -- DATA-17 job-level idempotency, keyed (source, run_key).

Deliberately NOT the blueprint's `run_log` table: that one is the Phase 6/7 daily-brief log
(pipeline / tickers[] / status) and has no (source, date) uniqueness. Reusing it would make a
per-source ETL skip decision depend on a table another phase writes for another purpose.

run_key conventions -- one of:
    'YYYY-MM-DD'          daily jobs      (ohlcv_flow, ticker_flags, ihsg backfill by day)
    'YYYY-MM'             monthly jobs    (ownership, ihsg historical month)
    'TICKER:YYYY:periode' filing jobs     (financials, e.g. 'BBCA:2025:audit')
    'TICKER:YYYY-MM-DD'   per-ticker days (reconcile)
"""
from __future__ import annotations

from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any, Literal

import psycopg
from psycopg.types.json import Jsonb

RunStatus = Literal["OK", "PARTIAL", "FAILED", "STALE"]


def already_done(conn: psycopg.Connection[Any], *, source: str, run_key: str) -> bool:
    """True ONLY for status='OK'. PARTIAL/FAILED/STALE deliberately return False so a rerun
    retries them -- a degraded feed must not be mistaken for a completed one."""
    row = conn.execute(
        "SELECT 1 FROM etl_run_log WHERE source = %(source)s AND run_key = %(run_key)s "
        "AND status = 'OK'",
        {"source": source, "run_key": run_key},
    ).fetchone()
    return row is not None


def start_run(conn: psycopg.Connection[Any], *, source: str, run_key: str) -> None:
    """Upsert a row with status='FAILED', started_at=now(), finished_at=NULL. A crashed process
    therefore leaves a FAILED row, not a missing one -- absence of a row and failure of a run are
    different states and the log should say which happened."""
    conn.execute(
        "INSERT INTO etl_run_log (source, run_key, status, started_at, finished_at, rows_written) "
        "VALUES (%(source)s, %(run_key)s, 'FAILED', now(), NULL, 0) "
        "ON CONFLICT (source, run_key) DO UPDATE SET "
        "status = 'FAILED', started_at = now(), finished_at = NULL, rows_written = 0",
        {"source": source, "run_key": run_key},
    )


def finish_run(
    conn: psycopg.Connection[Any],
    *,
    source: str,
    run_key: str,
    status: RunStatus,
    rows_written: int = 0,
    detail: Mapping[str, object] | None = None,
) -> None:
    conn.execute(
        "UPDATE etl_run_log SET status = %(status)s, finished_at = now(), "
        "rows_written = %(rows_written)s, detail = %(detail)s "
        "WHERE source = %(source)s AND run_key = %(run_key)s",
        {
            "status": status,
            "rows_written": rows_written,
            "detail": Jsonb(dict(detail)) if detail is not None else None,
            "source": source,
            "run_key": run_key,
        },
    )


@dataclass
class RunHandle:
    """Handle yielded by `run()`. `.rows_written` is mutable so the caller can accumulate a
    count as it writes; `.mark_stale(reason)` flips the terminal status to STALE instead of the
    default OK when a job completed without raising but the feed it consumed was degraded."""

    source: str
    run_key: str
    skipped: bool = False
    rows_written: int = 0
    status: RunStatus = "OK"
    detail: dict[str, object] | None = field(default=None)

    def mark_stale(self, reason: str) -> None:
        self.status = "STALE"
        self.detail = {"reason": reason}


@contextmanager
def run(
    conn: psycopg.Connection[Any], *, source: str, run_key: str, skip_if_done: bool = True
) -> Iterator[RunHandle]:
    """start_run -> yield handle -> finish_run. The handle carries `.rows_written` and
    `.mark_stale(reason)`. An exception inside the block records FAILED with the exception type
    in `detail` and re-raises. If skip_if_done and already_done(), yields a handle whose
    `.skipped` is True and performs no writes."""
    if skip_if_done and already_done(conn, source=source, run_key=run_key):
        yield RunHandle(source=source, run_key=run_key, skipped=True)
        return

    start_run(conn, source=source, run_key=run_key)
    handle = RunHandle(source=source, run_key=run_key)
    try:
        yield handle
    except Exception as exc:
        finish_run(
            conn,
            source=source,
            run_key=run_key,
            status="FAILED",
            rows_written=handle.rows_written,
            detail={"exception_type": type(exc).__name__, "exception_message": str(exc)},
        )
        raise
    else:
        finish_run(
            conn,
            source=source,
            run_key=run_key,
            status=handle.status,
            rows_written=handle.rows_written,
            detail=handle.detail,
        )
