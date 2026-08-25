"""engine/tests/test_idx_data_peers.py -- D-09 get_peers.

Deliberately a SEPARATE file from test_idx_data_tools.py: that file carries a module-level
`pytestmark = pytest.mark.integration` (Postgres required for every other idx-data tool), but
08-04-PLAN.md's Task 2 is explicit that get_peers' tests "need a tmp_path repo with two
positions/*.md files sharing a sector and monkeypatch.chdir(tmp_path) -- no Postgres, so those
tests must NOT carry the integration mark." Splitting the file is how that requirement is
satisfied without weakening or reinterpreting it -- get_peers needs no live database and these
tests run in the default `uv run pytest -q` suite, unmarked.

`Settings.egress_label` is a REQUIRED field (engine/config.py) checked the moment ANY tool is
called through a real FastMCP `Client` session, because entering the session runs
`mcp_servers/idx_data/server.py`'s `lifespan`, which opens the (shared, DB-wide) connection
pool regardless of which tool is about to be invoked -- confirmed empirically: `mcp.list_tools()`
called directly on the FastMCP object (no Client, no session) never touches Settings, but
`Client(mcp).call_tool(...)` always does. `get_peers` itself never touches Postgres (it only
globs frontmatter), but the pool is still opened; `psycopg_pool.ConnectionPool(open=True)`
against an unreachable/fake DSN does not raise or block (verified: opens in ~0.02s, background
connection errors go to stderr only) because nothing here ever calls `.connection()`. The
`no_db_settings` fixture below sets both required env vars to disposable, unreachable-DSN
values via `monkeypatch` (never touching a real `.env`) so this file needs neither a live
Postgres nor `--run-integration`.
"""
from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import Any

import anyio
import pytest
from fastmcp import Client

from engine.config import get_settings

FRONTMATTER_TEMPLATE = """---
ticker: {ticker}
name: {name}
sector: {sector}
status: {status}
last_reviewed: {last_reviewed}
---

## Thesis
Test fixture.
"""


def write_position(
    repo: Path,
    *,
    ticker: str,
    name: str = "Test Co",
    sector: str = "Financials",
    status: str = "HOLDING",
    last_reviewed: dt.date = dt.date(2026, 8, 1),
    directory: str = "positions",
) -> None:
    d = repo / directory
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{ticker}.md").write_text(
        FRONTMATTER_TEMPLATE.format(
            ticker=ticker,
            name=name,
            sector=sector,
            status=status,
            last_reviewed=last_reviewed.isoformat(),
        ),
        encoding="utf-8",
    )


@pytest.fixture
def no_db_settings(monkeypatch: pytest.MonkeyPatch) -> Any:
    """Satisfies Settings' required `egress_label` and `postgres_dsn` fields with disposable,
    unreachable values so the server's `lifespan` can open its pool (never actually connected
    -- get_peers never calls .connection()) without a live Postgres or --run-integration."""
    monkeypatch.setenv("IDX_EGRESS_LABEL", "test-no-db")
    monkeypatch.setenv("IDX_POSTGRES_DSN", "postgresql://fake:fake@127.0.0.1:1/fake")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def call_tool(mcp_server: Any, name: str, **kwargs: object) -> dict[str, Any]:
    async def _run() -> dict[str, Any]:
        async with Client(mcp_server) as client:
            result = await client.call_tool(name, kwargs)
            return dict(result.structured_content or {})

    return anyio.run(_run)


def test_get_peers_returns_same_sector_tickers_from_both_directories(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, no_db_settings: None
) -> None:
    write_position(tmp_path, ticker="BBCA", sector="Financials", directory="positions")
    write_position(tmp_path, ticker="BBRI", sector="Financials", directory="positions")
    write_position(
        tmp_path,
        ticker="PANI",
        sector="Financials",
        status="WATCHLIST",
        directory="watchlist",
    )
    write_position(tmp_path, ticker="CBDK", sector="Consumer", directory="positions")
    monkeypatch.chdir(tmp_path)

    from mcp_servers.idx_data.server import mcp

    env = call_tool(mcp, "get_peers", ticker="BBCA")

    assert env["data"] is not None
    peer_tickers = {p["ticker"] for p in env["data"]["peers"]}
    assert peer_tickers == {"BBRI", "PANI"}
    origins = {p["ticker"]: p["origin"] for p in env["data"]["peers"]}
    assert origins["BBRI"] == "positions"
    assert origins["PANI"] == "watchlist"


def test_get_peers_excludes_subject_ticker(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, no_db_settings: None
) -> None:
    write_position(tmp_path, ticker="BBCA", sector="Financials")
    write_position(tmp_path, ticker="BBRI", sector="Financials")
    monkeypatch.chdir(tmp_path)

    from mcp_servers.idx_data.server import mcp

    env = call_tool(mcp, "get_peers", ticker="BBCA")

    peer_tickers = {p["ticker"] for p in env["data"]["peers"]}
    assert "BBCA" not in peer_tickers


def test_get_peers_no_thesis_file_returns_gap_envelope(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, no_db_settings: None
) -> None:
    write_position(tmp_path, ticker="BBRI", sector="Financials")
    monkeypatch.chdir(tmp_path)

    from mcp_servers.idx_data.server import mcp

    env = call_tool(mcp, "get_peers", ticker="ZZZZ")

    assert env == {"as_of": None, "source": "git:frontmatter", "data": None}


def test_get_peers_scope_note_present(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, no_db_settings: None
) -> None:
    write_position(tmp_path, ticker="BBCA", sector="Financials")
    monkeypatch.chdir(tmp_path)

    from mcp_servers.idx_data.server import mcp

    env = call_tool(mcp, "get_peers", ticker="BBCA")

    assert "D-09" in env["data"]["scope_note"]
    assert "not a sector universe" in env["data"]["scope_note"]


def test_get_peers_no_watchlist_files_returns_empty_valid_list(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, no_db_settings: None
) -> None:
    write_position(tmp_path, ticker="BBCA", sector="Financials")
    monkeypatch.chdir(tmp_path)

    from mcp_servers.idx_data.server import mcp

    env = call_tool(mcp, "get_peers", ticker="BBCA")

    assert env["data"]["peers"] == []


def test_get_peers_malformed_sibling_frontmatter_is_skipped_not_fatal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, no_db_settings: None
) -> None:
    """WR-02 regression: a sibling entry missing `sector` (or another field PeerEntry
    needs) must not raise KeyError for every ticker's peer lookup -- it is simply excluded
    as a non-match, per _load_entries' documented intent."""
    write_position(tmp_path, ticker="BBCA", sector="Financials")
    write_position(tmp_path, ticker="BBRI", sector="Financials")
    # A sibling file with no `sector` key at all -- deliberately malformed frontmatter.
    (tmp_path / "positions").mkdir(parents=True, exist_ok=True)
    (tmp_path / "positions" / "BROKEN.md").write_text(
        "---\n"
        "ticker: BROKEN\n"
        "name: Broken Co\n"
        "status: HOLDING\n"
        "last_reviewed: 2026-08-01\n"
        "---\n\n"
        "## Thesis\nMissing sector field.\n",
        encoding="utf-8",
    )
    monkeypatch.chdir(tmp_path)

    from mcp_servers.idx_data.server import mcp

    env = call_tool(mcp, "get_peers", ticker="BBCA")

    assert env["data"] is not None
    peer_tickers = {p["ticker"] for p in env["data"]["peers"]}
    assert peer_tickers == {"BBRI"}
    assert "BROKEN" not in peer_tickers
