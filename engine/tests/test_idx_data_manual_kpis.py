"""engine/tests/test_idx_data_manual_kpis.py -- DATA-19. get_manual_kpis over the manual_kpis
table via the in-memory FastMCP Client. Synthetic values only."""
from __future__ import annotations

import datetime as dt
import os
from typing import Any

import anyio
import psycopg
import pytest
from fastmcp import Client

from engine.config import get_settings

pytestmark = pytest.mark.integration


@pytest.fixture
def mcp_server(pg_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch) -> Any:
    monkeypatch.setenv("IDX_POSTGRES_DSN", os.environ["IDX_POSTGRES_TEST_DSN"])
    get_settings.cache_clear()

    from mcp_servers.idx_data.server import mcp

    yield mcp
    get_settings.cache_clear()


def call_tool(mcp_server: Any, name: str, **kwargs: object) -> dict[str, Any]:
    async def _run() -> dict[str, Any]:
        async with Client(mcp_server) as client:
            result = await client.call_tool(name, kwargs)
            return dict(result.structured_content or {})

    return anyio.run(_run)


def seed(
    conn: psycopg.Connection[Any],
    *,
    ticker: str = "CBDK",
    kpi_key: str = "marketing_sales",
    period: str,
    value: float = 123.5,
    disclosed_on: dt.date,
) -> None:
    conn.execute(
        "INSERT INTO manual_kpis (ticker, kpi_key, period, basis, value, unit, disclosed_on, "
        "source_title, source_url, entered_at, entered_reason, source, as_of) "
        "VALUES (%(t)s, %(k)s, %(p)s, 'discrete_quarter', %(v)s, 'IDR_bn', %(d)s, "
        "'Synthetic investor update', 'https://example.invalid/update', now(), 'test', "
        "'manual', %(d)s)",
        {"t": ticker, "k": kpi_key, "p": period, "v": value, "d": disclosed_on},
    )
    conn.commit()


def test_miss_returns_gap(mcp_server: Any) -> None:
    out = call_tool(mcp_server, "get_manual_kpis", ticker="ZZZZ")
    assert out["data"] is None
    assert out["as_of"] is None
    assert out["source"] == "postgres:manual_kpis"


def test_rows_ordered_period_desc(
    mcp_server: Any, pg_conn: psycopg.Connection[Any]
) -> None:
    seed(pg_conn, period="2026Q1", disclosed_on=dt.date(2026, 4, 20))
    seed(pg_conn, period="2026Q2", disclosed_on=dt.date(2026, 7, 20))
    out = call_tool(mcp_server, "get_manual_kpis", ticker="CBDK")
    data = out["data"]
    assert [k["period"] for k in data["kpis"]] == ["2026Q2", "2026Q1"]
    first = data["kpis"][0]
    assert first["value"] == 123.5
    assert first["unit"] == "IDR_bn"
    assert first["basis"] == "discrete_quarter"
    assert first["source_url"] == "https://example.invalid/update"
    assert first["disclosed_on"] == "2026-07-20"
    assert first["entered_at"]
    assert out["as_of"] == "2026-07-20"
    assert data["truncated"] is False


def test_kpi_key_filter(mcp_server: Any, pg_conn: psycopg.Connection[Any]) -> None:
    seed(pg_conn, period="2026Q1", disclosed_on=dt.date(2026, 4, 20))
    seed(pg_conn, kpi_key="other_kpi", period="2026Q1", disclosed_on=dt.date(2026, 4, 20))
    out = call_tool(mcp_server, "get_manual_kpis", ticker="CBDK", kpi_key="marketing_sales")
    assert [k["kpi_key"] for k in out["data"]["kpis"]] == ["marketing_sales"]


def test_invalid_args_rejected(mcp_server: Any) -> None:
    with pytest.raises(Exception):  # noqa: PT011, B017 -- ToolError validation gate
        call_tool(mcp_server, "get_manual_kpis", ticker="CBDK", kpi_key="DROP TABLE")
    with pytest.raises(Exception):  # noqa: PT011, B017
        call_tool(mcp_server, "get_manual_kpis", ticker="cbdk")


def test_periods_clamp_truncates(
    mcp_server: Any, pg_conn: psycopg.Connection[Any]
) -> None:
    for q in range(1, 6):
        seed(pg_conn, period=f"2025Q{q}", disclosed_on=dt.date(2025, 1, q))
    out = call_tool(mcp_server, "get_manual_kpis", ticker="CBDK", periods=1)
    assert out["data"]["row_limit"] == 4
    assert len(out["data"]["kpis"]) == 4
    assert out["data"]["truncated"] is True
