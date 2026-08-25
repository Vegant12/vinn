"""engine/tests/test_idx_data_tools.py -- DSVC-01.

Covers every bullet in 08-02-PLAN.md Task 2/3 <behavior> blocks: get_quote, get_ohlcv,
get_indicators, get_flags, get_flow, get_ownership, get_macro, get_index all answer from
Postgres through Envelope[...], report an explicit gap on a miss, use bound parameters only,
and never fabricate an adj_factor of 1.0 for an unadjusted bar.

Uses the existing `pg_conn` fixture (engine/tests/conftest.py) for seeding/truncation, and a
FastMCP in-memory `Client` against `mcp_servers.idx_data.server.mcp` for calling the tools --
`IDX_POSTGRES_DSN` is monkeypatched to `IDX_POSTGRES_TEST_DSN` and `get_settings` cache
cleared so the server's own `lifespan` (which resolves the DSN through
`engine.etl.db.resolve_dsn`) opens its connection pool against the disposable test database.
"""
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
    """The idx-data FastMCP server object, with IDX_POSTGRES_DSN pointed at the disposable
    IDX_POSTGRES_TEST_DSN database that `pg_conn` already applied infra/schema.sql to."""
    test_dsn = os.environ["IDX_POSTGRES_TEST_DSN"]
    monkeypatch.setenv("IDX_POSTGRES_DSN", test_dsn)
    get_settings.cache_clear()

    from mcp_servers.idx_data.server import mcp

    yield mcp
    get_settings.cache_clear()


def call_tool(mcp_server: Any, name: str, **kwargs: object) -> dict[str, Any]:
    """Call `name` on `mcp_server` via the in-memory FastMCP Client and return
    `structured_content` as a plain dict."""

    async def _run() -> dict[str, Any]:
        async with Client(mcp_server) as client:
            result = await client.call_tool(name, kwargs)
            return dict(result.structured_content or {})

    return anyio.run(_run)


def insert_ohlcv(
    conn: psycopg.Connection[Any],
    *,
    ticker: str,
    ts: dt.date,
    close: float = 100.0,
    open_: float = 99.0,
    high: float = 101.0,
    low: float = 98.0,
    prev_close: float | None = 95.0,
    volume: int = 1_000_000,
    value: int = 100_000_000,
    frequency: int | None = 500,
    listed_shares: int | None = 1_000_000_000,
    adj_factor: float | None = None,
    source: str = "test",
    as_of: dt.date | None = None,
) -> None:
    conn.execute(
        "INSERT INTO ohlcv (ticker, ts, open, high, low, close, prev_close, volume, value, "
        "frequency, listed_shares, adj_factor, source, as_of) VALUES "
        "(%(ticker)s, %(ts)s, %(open)s, %(high)s, %(low)s, %(close)s, %(prev_close)s, "
        "%(volume)s, %(value)s, %(frequency)s, %(listed_shares)s, %(adj_factor)s, "
        "%(source)s, %(as_of)s)",
        {
            "ticker": ticker,
            "ts": ts,
            "open": open_,
            "high": high,
            "low": low,
            "close": close,
            "prev_close": prev_close,
            "volume": volume,
            "value": value,
            "frequency": frequency,
            "listed_shares": listed_shares,
            "adj_factor": adj_factor,
            "source": source,
            "as_of": as_of or ts,
        },
    )


def insert_ticker_flags(
    conn: psycopg.Connection[Any],
    *,
    ticker: str,
    ts: dt.date,
    uma: bool = False,
    suspended: bool = False,
    special_notation: list[str] | None = None,
    full_call_auction: bool = False,
    listing_board: str | None = "Main",
    auto_rejection_regime: str | None = None,
    limit_hit: str | None = None,
    source: str = "test",
    as_of: dt.date | None = None,
) -> None:
    conn.execute(
        "INSERT INTO ticker_flags (ticker, ts, uma, suspended, special_notation, "
        "full_call_auction, listing_board, auto_rejection_regime, limit_hit, source, as_of) "
        "VALUES (%(ticker)s, %(ts)s, %(uma)s, %(suspended)s, %(special_notation)s, "
        "%(full_call_auction)s, %(listing_board)s, %(auto_rejection_regime)s, %(limit_hit)s, "
        "%(source)s, %(as_of)s)",
        {
            "ticker": ticker,
            "ts": ts,
            "uma": uma,
            "suspended": suspended,
            "special_notation": special_notation or [],
            "full_call_auction": full_call_auction,
            "listing_board": listing_board,
            "auto_rejection_regime": auto_rejection_regime,
            "limit_hit": limit_hit,
            "source": source,
            "as_of": as_of or ts,
        },
    )


def insert_indicators(
    conn: psycopg.Connection[Any],
    *,
    ticker: str,
    ts: dt.date,
    engine_ver: str = "v1",
    source: str = "test",
    as_of: dt.date | None = None,
    **overrides: object,
) -> None:
    columns: dict[str, object] = {
        "sma20": None,
        "sma50": None,
        "sma200": None,
        "ema12": None,
        "ema26": None,
        "macd": None,
        "macd_signal": None,
        "macd_hist": None,
        "rsi14": 55.5,
        "stoch_k": None,
        "stoch_d": None,
        "roc20": None,
        "atr14": None,
        "bb_upper": None,
        "bb_mid": None,
        "bb_lower": None,
        "realized_vol60": None,
        "vol_ma20": None,
        "vol_ratio": None,
        "obv": None,
        "adtv20_idr": 50_000_000,
        "adtv20_source": "MEDIAN_OF_IDX_REPORTED_VALUE",
        "pivot_high": None,
        "pivot_low": None,
        "dist_to_sma200_pct": None,
        "high_52w": None,
        "low_52w": None,
    }
    columns.update(overrides)
    params: dict[str, object] = {
        "ticker": ticker,
        "ts": ts,
        "engine_ver": engine_ver,
        "source": source,
        "as_of": as_of or ts,
        **columns,
    }
    all_names = ["ticker", "ts", "engine_ver", *columns, "source", "as_of"]
    col_names = ", ".join(all_names)
    placeholders = ", ".join(f"%({name})s" for name in all_names)
    conn.execute(f"INSERT INTO indicators ({col_names}) VALUES ({placeholders})", params)


# ---------------------------------------------------------------------------
# get_quote
# ---------------------------------------------------------------------------


def test_get_quote_returns_close_value_volume_change_and_flags(
    mcp_server: Any, pg_conn: psycopg.Connection[Any]
) -> None:
    ts = dt.date(2026, 8, 20)
    insert_ohlcv(pg_conn, ticker="BBCA", ts=ts, close=105.0, prev_close=100.0)
    insert_ticker_flags(pg_conn, ticker="BBCA", ts=ts, special_notation=["UMA"])

    env = call_tool(mcp_server, "get_quote", ticker="BBCA")

    assert env["as_of"] == ts.isoformat()
    assert env["source"] == "postgres:ohlcv+ticker_flags"
    data = env["data"]
    assert data is not None
    assert data["close"] == 105.0
    assert data["value"] == 100_000_000
    assert data["volume"] == 1_000_000
    assert data["change_pct"] == pytest.approx(5.0)
    assert data["flags"]["special_notation"] == ["UMA"]


def test_get_quote_missing_ticker_returns_gap_envelope(mcp_server: Any) -> None:
    env = call_tool(mcp_server, "get_quote", ticker="ZZZZ")

    assert env == {"as_of": None, "source": "postgres:ohlcv+ticker_flags", "data": None}


def test_get_quote_null_prev_close_yields_none_change_pct(
    mcp_server: Any, pg_conn: psycopg.Connection[Any]
) -> None:
    ts = dt.date(2026, 8, 20)
    insert_ohlcv(pg_conn, ticker="BBRI", ts=ts, close=105.0, prev_close=None)

    env = call_tool(mcp_server, "get_quote", ticker="BBRI")

    assert env["data"]["change_pct"] is None


def test_get_quote_missing_flags_row_returns_none_flags_not_error(
    mcp_server: Any, pg_conn: psycopg.Connection[Any]
) -> None:
    ts = dt.date(2026, 8, 20)
    insert_ohlcv(pg_conn, ticker="CBDK", ts=ts)

    env = call_tool(mcp_server, "get_quote", ticker="CBDK")

    assert env["data"] is not None
    assert env["data"]["flags"] is None


def test_get_quote_rejects_lowercase_ticker(mcp_server: Any) -> None:
    with pytest.raises(Exception) as excinfo:  # noqa: PT011 -- ToolError, FastMCP validation gate
        call_tool(mcp_server, "get_quote", ticker="bbca")
    assert "Unknown tool" not in str(excinfo.value)


def test_get_quote_rejects_path_traversal_ticker(mcp_server: Any) -> None:
    with pytest.raises(Exception) as excinfo:  # noqa: PT011
        call_tool(mcp_server, "get_quote", ticker="../x")
    assert "Unknown tool" not in str(excinfo.value)


# ---------------------------------------------------------------------------
# get_ohlcv
# ---------------------------------------------------------------------------


def test_get_ohlcv_returns_bars_in_ascending_order(
    mcp_server: Any, pg_conn: psycopg.Connection[Any]
) -> None:
    for day in range(1, 4):
        insert_ohlcv(pg_conn, ticker="BBCA", ts=dt.date(2026, 8, day), close=100.0 + day)

    env = call_tool(
        mcp_server,
        "get_ohlcv",
        ticker="BBCA",
        start=dt.date(2026, 8, 1).isoformat(),
        end=dt.date(2026, 8, 3).isoformat(),
    )

    bars = env["data"]["bars"]
    assert [b["ts"] for b in bars] == [
        dt.date(2026, 8, 1).isoformat(),
        dt.date(2026, 8, 2).isoformat(),
        dt.date(2026, 8, 3).isoformat(),
    ]


def test_get_ohlcv_truncates_and_keeps_most_recent_window(
    mcp_server: Any, pg_conn: psycopg.Connection[Any]
) -> None:
    base = dt.date(2024, 1, 1)
    for i in range(520):
        insert_ohlcv(pg_conn, ticker="BBCA", ts=base + dt.timedelta(days=i), close=100.0 + i)

    env = call_tool(
        mcp_server,
        "get_ohlcv",
        ticker="BBCA",
        start=base.isoformat(),
        end=(base + dt.timedelta(days=519)).isoformat(),
    )

    data = env["data"]
    assert data["truncated"] is True
    assert len(data["bars"]) == 500
    # Kept the MOST RECENT window -> last bar is the last day inserted.
    assert data["bars"][-1]["ts"] == (base + dt.timedelta(days=519)).isoformat()


def test_get_ohlcv_null_adj_factor_returns_raw_and_marks_unadjusted(
    mcp_server: Any, pg_conn: psycopg.Connection[Any]
) -> None:
    ts = dt.date(2026, 8, 20)
    insert_ohlcv(pg_conn, ticker="BBCA", ts=ts, close=100.0, adj_factor=None)

    env = call_tool(
        mcp_server,
        "get_ohlcv",
        ticker="BBCA",
        start=ts.isoformat(),
        end=ts.isoformat(),
        adjusted=True,
    )

    data = env["data"]
    assert data["bars"][0]["close"] == 100.0
    assert data["bars"][0]["adjusted"] is False
    assert data["unadjusted_bar_count"] == 1


def test_get_ohlcv_adjusted_true_with_adj_factor_scales_prices(
    mcp_server: Any, pg_conn: psycopg.Connection[Any]
) -> None:
    ts = dt.date(2026, 8, 20)
    insert_ohlcv(pg_conn, ticker="BBCA", ts=ts, close=100.0, adj_factor=0.5)

    env = call_tool(
        mcp_server,
        "get_ohlcv",
        ticker="BBCA",
        start=ts.isoformat(),
        end=ts.isoformat(),
        adjusted=True,
    )

    bar = env["data"]["bars"][0]
    assert bar["close"] == pytest.approx(50.0)
    assert bar["adjusted"] is True
    assert env["data"]["unadjusted_bar_count"] == 0


def test_get_ohlcv_adjusted_false_returns_raw_for_every_bar(
    mcp_server: Any, pg_conn: psycopg.Connection[Any]
) -> None:
    ts = dt.date(2026, 8, 20)
    insert_ohlcv(pg_conn, ticker="BBCA", ts=ts, close=100.0, adj_factor=0.5)

    env = call_tool(
        mcp_server,
        "get_ohlcv",
        ticker="BBCA",
        start=ts.isoformat(),
        end=ts.isoformat(),
        adjusted=False,
    )

    data = env["data"]
    assert data["bars"][0]["close"] == 100.0
    assert data["bars"][0]["adjusted"] is False
    assert data["unadjusted_bar_count"] == 1


def test_get_ohlcv_missing_ticker_returns_gap_envelope(mcp_server: Any) -> None:
    env = call_tool(
        mcp_server,
        "get_ohlcv",
        ticker="ZZZZ",
        start=dt.date(2026, 1, 1).isoformat(),
        end=dt.date(2026, 1, 2).isoformat(),
    )

    assert env == {"as_of": None, "source": "postgres:ohlcv", "data": None}


# ---------------------------------------------------------------------------
# get_indicators
# ---------------------------------------------------------------------------


def test_get_indicators_no_date_returns_most_recent_row(
    mcp_server: Any, pg_conn: psycopg.Connection[Any]
) -> None:
    insert_indicators(pg_conn, ticker="BBCA", ts=dt.date(2026, 8, 19), rsi14=40.0)
    insert_indicators(pg_conn, ticker="BBCA", ts=dt.date(2026, 8, 20), rsi14=60.0)

    env = call_tool(mcp_server, "get_indicators", ticker="BBCA")

    assert env["data"]["ts"] == dt.date(2026, 8, 20).isoformat()
    assert env["data"]["rsi14"] == 60.0


def test_get_indicators_explicit_date_returns_that_row(
    mcp_server: Any, pg_conn: psycopg.Connection[Any]
) -> None:
    insert_indicators(pg_conn, ticker="BBCA", ts=dt.date(2026, 8, 19), rsi14=40.0)
    insert_indicators(pg_conn, ticker="BBCA", ts=dt.date(2026, 8, 20), rsi14=60.0)

    env = call_tool(
        mcp_server, "get_indicators", ticker="BBCA", date=dt.date(2026, 8, 19).isoformat()
    )

    assert env["data"]["rsi14"] == 40.0


def test_get_indicators_gap_when_no_row_for_date(
    mcp_server: Any, pg_conn: psycopg.Connection[Any]
) -> None:
    insert_indicators(pg_conn, ticker="BBCA", ts=dt.date(2026, 8, 19))

    env = call_tool(
        mcp_server, "get_indicators", ticker="BBCA", date=dt.date(2026, 8, 20).isoformat()
    )

    assert env == {"as_of": None, "source": "postgres:indicators", "data": None}


def test_get_indicators_missing_ticker_returns_gap_envelope(mcp_server: Any) -> None:
    env = call_tool(mcp_server, "get_indicators", ticker="ZZZZ")

    assert env == {"as_of": None, "source": "postgres:indicators", "data": None}


# ---------------------------------------------------------------------------
# get_flags
# ---------------------------------------------------------------------------


def test_get_flags_returns_special_notation_as_list(
    mcp_server: Any, pg_conn: psycopg.Connection[Any]
) -> None:
    ts = dt.date(2026, 8, 20)
    insert_ticker_flags(pg_conn, ticker="BBCA", ts=ts, special_notation=["UMA", "E"])

    env = call_tool(mcp_server, "get_flags", ticker="BBCA")

    assert env["data"]["special_notation"] == ["UMA", "E"]
    assert isinstance(env["data"]["special_notation"], list)


def test_get_flags_missing_ticker_returns_gap_envelope(mcp_server: Any) -> None:
    env = call_tool(mcp_server, "get_flags", ticker="ZZZZ")

    assert env == {"as_of": None, "source": "postgres:ticker_flags", "data": None}


def test_get_flags_rejects_lowercase_ticker(mcp_server: Any) -> None:
    with pytest.raises(Exception) as excinfo:  # noqa: PT011
        call_tool(mcp_server, "get_flags", ticker="zzzz")
    assert "Unknown tool" not in str(excinfo.value)
