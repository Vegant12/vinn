"""engine/etl/db.py -- the single Postgres access path for Phase 3.

Raw parameterized SQL over psycopg3, no ORM (CLAUDE.md stack table: "the ORM would be pure
overhead" for this schema). Every value reaches SQL as a bound parameter -- an f-string or
%-format of a scraped value into SQL text is the SQL-injection vector named in 03-RESEARCH's
Security Domain (ASVS V5) and is forbidden in this package.

Identifiers (table/column names) cannot be bound parameters, so they get their own control:
every identifier that reaches `upsert_many` is checked against `_IDENT_RE` and rejected with a
`ValueError` if it does not match -- a caller-supplied string can never reach SQL text unchecked.
"""
from __future__ import annotations

import re
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import psycopg

from engine.config import Settings, get_settings

SCHEMA_PATH = Path(__file__).resolve().parents[2] / "infra" / "schema.sql"

# Identifiers (table/column names) are never bound parameters -- SQL does not support that --
# so they are whitelisted by regex instead. Anything that doesn't match is rejected outright.
_IDENT_RE = re.compile(r"^[a-z_][a-z0-9_]*$")


def _validate_identifier(name: str) -> str:
    if not _IDENT_RE.match(name):
        raise ValueError(f"invalid SQL identifier: {name!r}")
    return name


def resolve_dsn(settings: Settings | None = None) -> str:
    """Fail loudly on an unset DSN -- never fall back to a default database."""
    resolved_settings = settings if settings is not None else get_settings()
    if resolved_settings.postgres_dsn is None:
        raise ValueError(
            "IDX_POSTGRES_DSN is not set. Set it in .env (or the environment) before running "
            "any engine.etl job -- there is deliberately no default database to fall back to."
        )
    return resolved_settings.postgres_dsn.get_secret_value()


@contextmanager
def connect(
    dsn: str | None = None, *, autocommit: bool = True
) -> Iterator[psycopg.Connection[Any]]:
    """Open a Postgres connection, resolving the DSN from Settings when none is given."""
    resolved_dsn = dsn if dsn is not None else resolve_dsn()
    conn: psycopg.Connection[Any] = psycopg.connect(resolved_dsn, autocommit=autocommit)
    try:
        yield conn
    finally:
        conn.close()


def apply_schema(conn: psycopg.Connection[Any], path: Path = SCHEMA_PATH) -> None:
    """Apply infra/schema.sql (or an equivalent DDL file). Idempotent -- every statement in
    the schema is `CREATE TABLE IF NOT EXISTS` / `CREATE OR REPLACE`."""
    conn.execute(path.read_text(encoding="utf-8"))


def upsert_many(
    conn: psycopg.Connection[Any],
    *,
    table: str,
    columns: Sequence[str],
    conflict_key: Sequence[str],
    update_columns: Sequence[str] | None = None,
    rows: Sequence[Mapping[str, object]],
) -> int:
    """Build `INSERT INTO {table} ({columns}) VALUES (%(col)s, ...)
    ON CONFLICT ({conflict_key}) DO UPDATE SET col = EXCLUDED.col, ...` and executemany it.

    `table`, `columns`, `conflict_key` and `update_columns` are IDENTIFIERS, never values: each
    is validated against `_IDENT_RE` and raises `ValueError` otherwise, so no caller-supplied
    string can reach SQL text unchecked. Row VALUES are always bound parameters -- `rows` is
    passed straight to `cursor.executemany`, never interpolated into the SQL text. Returns the
    number of rows submitted (0 for an empty `rows`, which skips the SQL round-trip entirely).

    Pass `update_columns=[]` to get `ON CONFLICT ... DO NOTHING` (announcements, DATA-14).
    """
    _validate_identifier(table)
    for column in columns:
        _validate_identifier(column)
    for column in conflict_key:
        _validate_identifier(column)

    if update_columns is None:
        conflict_set = set(conflict_key)
        resolved_update_columns = [
            column
            for column in columns
            if column not in conflict_set and column != "ingested_at"
        ]
    else:
        for column in update_columns:
            _validate_identifier(column)
        resolved_update_columns = list(update_columns)

    if not rows:
        return 0

    column_list = ", ".join(columns)
    placeholder_list = ", ".join(f"%({column})s" for column in columns)
    conflict_list = ", ".join(conflict_key)

    if resolved_update_columns:
        set_clause = ", ".join(
            f"{column} = EXCLUDED.{column}" for column in resolved_update_columns
        )
        conflict_clause = f"ON CONFLICT ({conflict_list}) DO UPDATE SET {set_clause}"
    else:
        conflict_clause = f"ON CONFLICT ({conflict_list}) DO NOTHING"

    sql = f"INSERT INTO {table} ({column_list}) VALUES ({placeholder_list}) {conflict_clause}"

    with conn.cursor() as cur:
        cur.executemany(sql, rows)
    return len(rows)
