"""Tests for engine/etl/run_log.py -- DATA-17 (source, run_key) idempotency gate.

Offline tests use a FakeConn double recording executed (sql, params) pairs. The four
integration tests need a live Postgres via `pg_conn`, skipped without `--run-integration`.
"""
from __future__ import annotations

from typing import Any, cast

import psycopg
import pytest

from engine.etl import run_log
from engine.etl.run_log import already_done, finish_run, run, start_run


class FakeCursorResult:
    def __init__(self, result: tuple[int] | None) -> None:
        self._result = result

    def fetchone(self) -> tuple[int] | None:
        return self._result


class FakeConn:
    def __init__(self, fetchone_result: tuple[int] | None = None) -> None:
        self.calls: list[tuple[str, object]] = []
        self._fetchone_result = fetchone_result

    def execute(self, sql: str, params: object = None) -> FakeCursorResult:
        self.calls.append((sql, params))
        return FakeCursorResult(self._fetchone_result)


def _fake(fetchone_result: tuple[int] | None = None) -> tuple[psycopg.Connection[Any], FakeConn]:
    conn = FakeConn(fetchone_result=fetchone_result)
    return cast("psycopg.Connection[Any]", conn), conn


def test_run_key_conventions_documented() -> None:
    doc = run_log.__doc__ or ""
    assert "YYYY-MM-DD" in doc
    assert "YYYY-MM" in doc
    assert "TICKER:YYYY:periode" in doc
    assert "TICKER:YYYY-MM-DD" in doc


def test_already_done_uses_bound_parameters_not_interpolation() -> None:
    conn, fake = _fake(fetchone_result=None)

    result = already_done(conn, source="ohlcv_flow", run_key="2026-08-13")

    assert result is False
    sql, params = fake.calls[0]
    assert "%(source)s" in sql
    assert "%(run_key)s" in sql
    assert "ohlcv_flow" not in sql
    assert "2026-08-13" not in sql
    assert params == {"source": "ohlcv_flow", "run_key": "2026-08-13"}


def test_already_done_true_when_row_found() -> None:
    conn, _ = _fake(fetchone_result=(1,))
    assert already_done(conn, source="ohlcv_flow", run_key="2026-08-13") is True


@pytest.mark.integration
def test_gate_skips_only_completed_runs(pg_conn: psycopg.Connection[Any]) -> None:
    start_run(pg_conn, source="ohlcv_flow", run_key="2026-08-13")
    finish_run(pg_conn, source="ohlcv_flow", run_key="2026-08-13", status="OK", rows_written=10)
    assert already_done(pg_conn, source="ohlcv_flow", run_key="2026-08-13") is True

    for i, status in enumerate(["PARTIAL", "FAILED", "STALE"]):
        run_key = f"2026-08-1{i}"
        start_run(pg_conn, source="ohlcv_flow", run_key=run_key)
        finish_run(pg_conn, source="ohlcv_flow", run_key=run_key, status=status)  # type: ignore[arg-type]
        assert already_done(pg_conn, source="ohlcv_flow", run_key=run_key) is False


@pytest.mark.integration
def test_run_context_records_failure(pg_conn: psycopg.Connection[Any]) -> None:
    with pytest.raises(ValueError, match="boom"), run(
        pg_conn, source="ticker_flags", run_key="2026-08-13"
    ) as handle:
        handle.rows_written = 3
        raise ValueError("boom")

    row = pg_conn.execute(
        "SELECT status, detail FROM etl_run_log WHERE source = %(s)s AND run_key = %(r)s",
        {"s": "ticker_flags", "r": "2026-08-13"},
    ).fetchone()
    assert row is not None
    status, detail = row
    assert status == "FAILED"
    assert detail["exception_type"] == "ValueError"


@pytest.mark.integration
def test_run_context_skips_when_done(pg_conn: psycopg.Connection[Any]) -> None:
    with run(pg_conn, source="announcements", run_key="2026-08-13") as handle:
        handle.rows_written = 5

    with run(pg_conn, source="announcements", run_key="2026-08-13") as handle2:
        assert handle2.skipped is True

    row = pg_conn.execute(
        "SELECT rows_written FROM etl_run_log WHERE source = %(s)s AND run_key = %(r)s",
        {"s": "announcements", "r": "2026-08-13"},
    ).fetchone()
    assert row is not None
    assert row[0] == 5
