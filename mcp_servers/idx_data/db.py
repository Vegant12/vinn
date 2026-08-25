"""mcp_servers/idx_data/db.py -- the single Postgres access path for idx-data.

DSVC-04: the ONLY thing that survives across tool calls in one process is this connection
pool. No query result, no row, no derived value is ever cached in module state -- a stale
cached row surviving from an earlier call in the same session would silently disagree with a
concurrent daily_engine.py write to the same tables. A fresh subprocess = a fresh pool = no
cross-session state, which is exactly what "stateless, survives cold starts" means here.

Every value reaches SQL as a bound `%(name)s` parameter, matching engine/etl/db.py's
discipline. There is no identifier interpolation anywhere in idx-data: each tool's SQL text is
fixed at authoring time (DSVC-03), only bound values vary.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

import psycopg
from fastmcp import Context
from psycopg_pool import ConnectionPool

from engine.etl.db import resolve_dsn

POOL_KEY = "pool"


def open_pool() -> ConnectionPool[psycopg.Connection[tuple[Any, ...]]]:
    return ConnectionPool(resolve_dsn(), min_size=1, max_size=4, open=True)


def pool_from(ctx: Context) -> ConnectionPool[psycopg.Connection[tuple[Any, ...]]]:
    pool: ConnectionPool[psycopg.Connection[tuple[Any, ...]]] = ctx.lifespan_context[POOL_KEY]
    return pool


def fetch_one(
    ctx: Context, sql: str, params: Mapping[str, Any]
) -> tuple[Any, ...] | None:
    with pool_from(ctx).connection() as conn, conn.cursor() as cur:
        cur.execute(sql, params)
        return cur.fetchone()


def fetch_all(
    ctx: Context, sql: str, params: Mapping[str, Any]
) -> Sequence[tuple[Any, ...]]:
    with pool_from(ctx).connection() as conn, conn.cursor() as cur:
        cur.execute(sql, params)
        return cur.fetchall()
