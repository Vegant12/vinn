"""Tests for engine/etl/db.py -- the only Postgres access path for Phase 3.

Offline tests use FakeConn/FakeCursor doubles that record the generated SQL/params without
touching a real database. The one integration test needs a live Postgres via `pg_conn`
(engine/tests/conftest.py), skipped without `--run-integration`.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any, cast

import psycopg
import pytest

from engine.config import Settings
from engine.etl.db import resolve_dsn, upsert_many


class FakeCursor:
    def __init__(self) -> None:
        self.sql: str = ""
        self.params_seq: list[Mapping[str, object]] = []

    def __enter__(self) -> FakeCursor:
        return self

    def __exit__(self, *exc_info: object) -> None:
        return None

    def executemany(self, sql: str, params_seq: Sequence[Mapping[str, object]]) -> None:
        self.sql = sql
        self.params_seq = list(params_seq)


class FakeConn:
    def __init__(self) -> None:
        self.cursor_obj = FakeCursor()

    def cursor(self) -> FakeCursor:
        return self.cursor_obj


def _fake() -> tuple[psycopg.Connection[Any], FakeCursor]:
    conn = FakeConn()
    return cast("psycopg.Connection[Any]", conn), conn.cursor_obj


def test_upsert_sql_is_parameterized() -> None:
    conn, cursor = _fake()
    rows = [{"ticker": "BBCA", "ts": "2026-08-13", "close": 8050.0, "source": "idx"}]

    upsert_many(
        conn,
        table="ohlcv",
        columns=["ticker", "ts", "close", "source"],
        conflict_key=["ticker", "ts"],
        rows=rows,
    )

    assert "%(ticker)s" in cursor.sql
    assert "%(ts)s" in cursor.sql
    assert "%(close)s" in cursor.sql
    assert "%(source)s" in cursor.sql
    # No literal row value ever appears in the SQL text -- only in the bound params.
    assert "BBCA" not in cursor.sql
    assert "8050" not in cursor.sql
    assert cursor.params_seq == rows


def test_identifier_validation_rejects_injection() -> None:
    conn, _ = _fake()

    with pytest.raises(ValueError):
        upsert_many(
            conn,
            table="ohlcv; DROP TABLE ohlcv--",
            columns=["ticker"],
            conflict_key=["ticker"],
            rows=[{"ticker": "BBCA"}],
        )

    with pytest.raises(ValueError):
        upsert_many(
            conn,
            table="ohlcv",
            columns=['close"]; --'],
            conflict_key=["ticker"],
            rows=[{"ticker": "BBCA"}],
        )


def test_do_nothing_when_update_columns_empty() -> None:
    conn, cursor = _fake()
    rows = [{"id": "abc", "ticker": "BBCA"}]

    upsert_many(
        conn,
        table="announcements",
        columns=["id", "ticker"],
        conflict_key=["id"],
        update_columns=[],
        rows=rows,
    )

    assert "ON CONFLICT (id) DO NOTHING" in cursor.sql


def test_resolve_dsn_raises_when_unset() -> None:
    settings = Settings(egress_label="test", postgres_dsn=None)

    with pytest.raises(ValueError, match="IDX_POSTGRES_DSN"):
        resolve_dsn(settings)


@pytest.mark.integration
def test_upsert_is_idempotent(pg_conn: psycopg.Connection[Any]) -> None:
    columns = ["series_id", "ts", "value", "source", "as_of"]
    rows = [
        {
            "series_id": "BI_RATE",
            "ts": "2026-01-02",
            "value": 6.0,
            "source": "test",
            "as_of": "2026-01-02",
        },
        {
            "series_id": "USDIDR_BUY",
            "ts": "2026-01-02",
            "value": 15000.0,
            "source": "test",
            "as_of": "2026-01-02",
        },
    ]

    written = upsert_many(
        pg_conn, table="macro", columns=columns, conflict_key=["series_id", "ts"], rows=rows
    )
    assert written == 2
    count = pg_conn.execute("SELECT count(*) FROM macro").fetchone()
    assert count is not None
    assert count[0] == 2

    changed_rows = [dict(rows[0], value=6.25), rows[1]]
    upsert_many(
        pg_conn,
        table="macro",
        columns=columns,
        conflict_key=["series_id", "ts"],
        rows=changed_rows,
    )
    count_after = pg_conn.execute("SELECT count(*) FROM macro").fetchone()
    assert count_after is not None
    assert count_after[0] == 2

    value_row = pg_conn.execute(
        "SELECT value FROM macro WHERE series_id = 'BI_RATE'"
    ).fetchone()
    assert value_row is not None
    assert float(value_row[0]) == 6.25
