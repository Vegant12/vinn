"""engine/tests/test_idx_data_cold_start.py -- DSVC-04.

A fresh subprocess = a fresh connection pool = no cross-session state (mcp_servers/idx_data/
db.py's module docstring). This file proves that property rather than asserting it by
convention:

- `test_first_call_on_a_fresh_server_succeeds` / `test_second_fresh_server_sees_a_concurrent_
  write` need a live Postgres (`pg_conn`) and are individually marked `integration` -- NOT via
  a module-level `pytestmark`, so `test_no_module_level_result_cache` and the import-time
  stdout smoke test (neither touches Postgres) still run in the default `uv run pytest -q`
  suite per 08-04-PLAN.md's explicit requirement for the smoke test.
"""
from __future__ import annotations

import ast
import importlib
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import anyio
import psycopg
import pytest
from fastmcp import Client

from engine.config import get_settings

MCP_SERVERS_ROOT = Path(__file__).resolve().parents[2] / "mcp_servers"

# Exact-name allow-list: module-level constants that happen to match the cache-shaped name
# pattern below but are fixed, immutable-in-spirit configuration, never a query result cache.
ALLOWED_CACHE_LIKE_NAMES = {
    "POOL_KEY",
    "MAX_SERIES_ROWS",
    "SRC_OHLCV",
    "SRC_OHLCV_FLAGS",
    "SRC_INDICATORS",
    "SRC_FLOW",
    "SRC_OWNERSHIP",
    "SRC_FLAGS",
    "SRC_MACRO",
    "SRC_INDEX",
    "SRC_FINANCIALS",
    "SRC_ANNOUNCEMENTS",
    "SRC_CORPORATE_ACTIONS",
    "SRC_TRIGGERS",
    "SRC_RISK",
    "SRC_FRONTMATTER",
    "SRC_POLICY",
    "SRC_LEDGER",
    "SRC_ANALYSIS",
    "SRC_COMMIT",
}
_CACHE_NAME_RE = re.compile(r"(?i)(cache|_memo|_results?|_store)$")


def call_tool(mcp_server: Any, name: str, **kwargs: object) -> dict[str, Any]:
    async def _run() -> dict[str, Any]:
        async with Client(mcp_server) as client:
            result = await client.call_tool(name, kwargs)
            return dict(result.structured_content or {})

    return anyio.run(_run)


@pytest.mark.integration
def test_first_call_on_a_fresh_server_succeeds(
    pg_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    import datetime as dt

    ts = dt.date(2026, 8, 20)
    pg_conn.execute(
        "INSERT INTO ohlcv (ticker, ts, open, high, low, close, prev_close, volume, value, "
        "frequency, listed_shares, adj_factor, source, as_of) VALUES "
        "('BBCA', %(ts)s, 99, 101, 98, 105, 100, 1000000, 100000000, 500, 1000000000, "
        "NULL, 'test', %(ts)s)",
        {"ts": ts},
    )

    test_dsn = os.environ["IDX_POSTGRES_TEST_DSN"]
    monkeypatch.setenv("IDX_POSTGRES_DSN", test_dsn)
    get_settings.cache_clear()

    import mcp_servers.idx_data.server as server_module

    importlib.reload(server_module)

    env = call_tool(server_module.mcp, "get_quote", ticker="BBCA")

    assert env["data"] is not None
    assert env["data"]["close"] == 105.0

    get_settings.cache_clear()


@pytest.mark.integration
def test_second_fresh_server_sees_a_concurrent_write(
    pg_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """No cached row from an earlier fresh server survives to disagree with a concurrent
    daily_engine.py-style write -- the property statelessness actually buys (DSVC-04)."""
    import datetime as dt

    test_dsn = os.environ["IDX_POSTGRES_TEST_DSN"]
    monkeypatch.setenv("IDX_POSTGRES_DSN", test_dsn)
    get_settings.cache_clear()

    ts1 = dt.date(2026, 8, 20)
    pg_conn.execute(
        "INSERT INTO ohlcv (ticker, ts, open, high, low, close, prev_close, volume, value, "
        "frequency, listed_shares, adj_factor, source, as_of) VALUES "
        "('BBRI', %(ts)s, 99, 101, 98, 105, 100, 1000000, 100000000, 500, 1000000000, "
        "NULL, 'test', %(ts)s)",
        {"ts": ts1},
    )

    import mcp_servers.idx_data.server as server_module

    importlib.reload(server_module)
    first_env = call_tool(server_module.mcp, "get_quote", ticker="BBRI")
    assert first_env["data"]["close"] == 105.0

    # A concurrent write lands after the first fresh server already answered.
    ts2 = dt.date(2026, 8, 21)
    pg_conn.execute(
        "INSERT INTO ohlcv (ticker, ts, open, high, low, close, prev_close, volume, value, "
        "frequency, listed_shares, adj_factor, source, as_of) VALUES "
        "('BBRI', %(ts)s, 99, 101, 98, 130, 105, 1000000, 100000000, 500, 1000000000, "
        "NULL, 'test', %(ts)s)",
        {"ts": ts2},
    )

    importlib.reload(server_module)
    second_env = call_tool(server_module.mcp, "get_quote", ticker="BBRI")

    assert second_env["data"]["close"] == 130.0
    assert second_env["data"]["ts"] == ts2.isoformat()

    get_settings.cache_clear()


def test_no_module_level_result_cache() -> None:
    """No module under mcp_servers/ holds a module-level mutable cache of query results --
    walk the AST rather than trusting a hand-maintained inventory (assert on the pattern)."""
    offenders: list[str] = []
    for path in sorted(MCP_SERVERS_ROOT.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in tree.body:  # module-level statements only, not nested in a function/class
            if not isinstance(node, ast.Assign):
                continue
            if not isinstance(node.value, (ast.Dict, ast.List, ast.Set)):
                continue
            for target in node.targets:
                if not isinstance(target, ast.Name):
                    continue
                if target.id in ALLOWED_CACHE_LIKE_NAMES:
                    continue
                if _CACHE_NAME_RE.search(target.id):
                    offenders.append(f"{path}:{node.lineno}:{target.id}")
    assert offenders == [], f"module-level cache-shaped assignment(s) found: {offenders}"


def test_import_writes_nothing_to_stdout() -> None:
    """Pitfall 3: a stray import-time print() corrupts the JSON-RPC stream the moment
    .mcp.json spawns this module as a subprocess, with no other symptom. NOT marked
    integration -- needs no Postgres, only a clean subprocess import."""
    result = subprocess.run(
        [sys.executable, "-c", "import mcp_servers.idx_data.server"],
        capture_output=True,
        text=True,
        cwd=Path(__file__).resolve().parents[2],
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout == "", f"import wrote to stdout: {result.stdout!r}"
