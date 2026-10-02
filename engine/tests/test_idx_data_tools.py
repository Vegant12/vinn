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
from psycopg.types.json import Jsonb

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


# ---------------------------------------------------------------------------
# get_flow / get_ownership / get_macro / get_index (Task 3)
# ---------------------------------------------------------------------------


def insert_flow(
    conn: psycopg.Connection[Any],
    *,
    ticker: str,
    ts: dt.date,
    foreign_buy: int | None = 1_000_000,
    foreign_sell: int | None = 800_000,
    source: str = "test",
    as_of: dt.date | None = None,
) -> None:
    conn.execute(
        "INSERT INTO flow (ticker, ts, foreign_buy, foreign_sell, source, as_of) "
        "VALUES (%(ticker)s, %(ts)s, %(foreign_buy)s, %(foreign_sell)s, %(source)s, "
        "%(as_of)s)",
        {
            "ticker": ticker,
            "ts": ts,
            "foreign_buy": foreign_buy,
            "foreign_sell": foreign_sell,
            "source": source,
            "as_of": as_of or ts,
        },
    )


def insert_ownership(
    conn: psycopg.Connection[Any],
    *,
    ticker: str,
    period: dt.date,
    local_shares: int | None = 700_000_000,
    foreign_shares: int | None = 300_000_000,
    total_shares: int | None = 1_000_000_000,
    local_pct: float | None = 70.0,
    foreign_pct: float | None = 30.0,
    breakdown: dict[str, object] | None = None,
    source: str = "test",
    as_of: dt.date | None = None,
) -> None:
    conn.execute(
        "INSERT INTO ownership (ticker, period, local_shares, foreign_shares, "
        "total_shares, local_pct, foreign_pct, breakdown, source, as_of) VALUES "
        "(%(ticker)s, %(period)s, %(local_shares)s, %(foreign_shares)s, "
        "%(total_shares)s, %(local_pct)s, %(foreign_pct)s, %(breakdown)s, %(source)s, "
        "%(as_of)s)",
        {
            "ticker": ticker,
            "period": period,
            "local_shares": local_shares,
            "foreign_shares": foreign_shares,
            "total_shares": total_shares,
            "local_pct": local_pct,
            "foreign_pct": foreign_pct,
            "breakdown": Jsonb(breakdown or {}),
            "source": source,
            "as_of": as_of or period,
        },
    )


def insert_macro(
    conn: psycopg.Connection[Any],
    *,
    series_id: str,
    ts: dt.date,
    value: float = 5.75,
    source: str = "test",
    as_of: dt.date | None = None,
) -> None:
    conn.execute(
        "INSERT INTO macro (series_id, ts, value, source, as_of) VALUES "
        "(%(series_id)s, %(ts)s, %(value)s, %(source)s, %(as_of)s)",
        {
            "series_id": series_id,
            "ts": ts,
            "value": value,
            "source": source,
            "as_of": as_of or ts,
        },
    )


def insert_index_daily(
    conn: psycopg.Connection[Any],
    *,
    index_code: str,
    ts: dt.date,
    close: float,
    source: str = "test",
    as_of: dt.date | None = None,
) -> None:
    conn.execute(
        "INSERT INTO index_daily (index_code, ts, close, source, as_of) VALUES "
        "(%(index_code)s, %(ts)s, %(close)s, %(source)s, %(as_of)s)",
        {
            "index_code": index_code,
            "ts": ts,
            "close": close,
            "source": source,
            "as_of": as_of or ts,
        },
    )


def test_get_flow_returns_ascending_rows_with_generated_foreign_net(
    mcp_server: Any, pg_conn: psycopg.Connection[Any]
) -> None:
    for day in range(1, 4):
        insert_flow(
            pg_conn,
            ticker="BBCA",
            ts=dt.date(2026, 8, day),
            foreign_buy=1_000_000 * day,
            foreign_sell=500_000,
        )

    env = call_tool(mcp_server, "get_flow", ticker="BBCA", days=60)

    points = env["data"]["points"]
    assert [p["ts"] for p in points] == [
        dt.date(2026, 8, 1).isoformat(),
        dt.date(2026, 8, 2).isoformat(),
        dt.date(2026, 8, 3).isoformat(),
    ]
    assert points[0]["foreign_net"] == 500_000


def test_get_flow_clamps_days_and_reports_truncated(
    mcp_server: Any, pg_conn: psycopg.Connection[Any]
) -> None:
    base = dt.date(2024, 1, 1)
    for i in range(510):
        insert_flow(pg_conn, ticker="BBCA", ts=base + dt.timedelta(days=i))

    env = call_tool(mcp_server, "get_flow", ticker="BBCA", days=500)

    data = env["data"]
    assert len(data["points"]) == 500
    assert data["truncated"] is True


def test_get_flow_missing_ticker_returns_gap_envelope(mcp_server: Any) -> None:
    env = call_tool(mcp_server, "get_flow", ticker="ZZZZ")

    assert env == {"as_of": None, "source": "postgres:flow", "data": None}


def test_get_flow_exact_limit_row_count_is_not_truncated(
    mcp_server: Any, pg_conn: psycopg.Connection[Any]
) -> None:
    """WR-01 regression: exactly `days` rows available must report truncated=False, not
    a false positive from `len(rows) >= limit` on a query already bound by LIMIT."""
    base = dt.date(2024, 1, 1)
    for i in range(5):
        insert_flow(pg_conn, ticker="BBCA", ts=base + dt.timedelta(days=i))

    env = call_tool(mcp_server, "get_flow", ticker="BBCA", days=5)

    data = env["data"]
    assert len(data["points"]) == 5
    assert data["truncated"] is False


def test_get_ownership_returns_month_end_rows_with_breakdown_preserved(
    mcp_server: Any, pg_conn: psycopg.Connection[Any]
) -> None:
    insert_ownership(
        pg_conn,
        ticker="BBCA",
        period=dt.date(2026, 7, 31),
        breakdown={"pension_fund": 10.0, "insurance": 5.0},
    )

    env = call_tool(mcp_server, "get_ownership", ticker="BBCA", months=12)

    point = env["data"]["points"][0]
    assert point["period"] == dt.date(2026, 7, 31).isoformat()
    assert point["breakdown"] == {"pension_fund": 10.0, "insurance": 5.0}


def test_get_ownership_missing_ticker_returns_gap_envelope(mcp_server: Any) -> None:
    env = call_tool(mcp_server, "get_ownership", ticker="ZZZZ")

    assert env == {"as_of": None, "source": "postgres:ownership", "data": None}


def test_get_macro_returns_one_group_per_requested_id(
    mcp_server: Any, pg_conn: psycopg.Connection[Any]
) -> None:
    insert_macro(pg_conn, series_id="BI_RATE", ts=dt.date(2026, 8, 20), value=5.75)

    env = call_tool(mcp_server, "get_macro", series_ids=["BI_RATE", "USDIDR_BUY"], days=90)

    groups = {g["series_id"]: g for g in env["data"]["groups"]}
    assert groups["BI_RATE"]["has_data"] is True
    assert groups["BI_RATE"]["points"][0]["value"] == 5.75
    assert groups["USDIDR_BUY"]["has_data"] is False
    assert groups["USDIDR_BUY"]["points"] == []


def test_get_macro_empty_series_ids_rejected(mcp_server: Any) -> None:
    with pytest.raises(Exception) as excinfo:  # noqa: PT011 -- Pydantic min_length=1 gate
        call_tool(mcp_server, "get_macro", series_ids=[], days=90)
    assert "Unknown tool" not in str(excinfo.value)


def test_get_macro_invalid_series_id_rejected_before_sql(mcp_server: Any) -> None:
    with pytest.raises(Exception) as excinfo:  # noqa: PT011 -- Literal type gate
        call_tool(mcp_server, "get_macro", series_ids=["DROP TABLE"], days=90)
    assert "Unknown tool" not in str(excinfo.value)


def test_get_index_returns_ihsg_close_series(
    mcp_server: Any, pg_conn: psycopg.Connection[Any]
) -> None:
    for day in range(1, 4):
        insert_index_daily(
            pg_conn, index_code="COMPOSITE", ts=dt.date(2026, 8, day), close=7000.0 + day
        )

    env = call_tool(
        mcp_server,
        "get_index",
        index_code="COMPOSITE",
        start=dt.date(2026, 8, 1).isoformat(),
        end=dt.date(2026, 8, 3).isoformat(),
    )

    points = env["data"]["points"]
    assert [p["ts"] for p in points] == [
        dt.date(2026, 8, 1).isoformat(),
        dt.date(2026, 8, 2).isoformat(),
        dt.date(2026, 8, 3).isoformat(),
    ]
    assert points[-1]["close"] == 7003.0


def test_get_index_missing_returns_gap_envelope(mcp_server: Any) -> None:
    env = call_tool(mcp_server, "get_index", index_code="COMPOSITE")

    assert env == {"as_of": None, "source": "postgres:index_daily", "data": None}


# ---------------------------------------------------------------------------
# get_financials / get_announcements / get_corporate_actions (Task 1, 08-04)
# ---------------------------------------------------------------------------


def insert_financials(
    conn: psycopg.Connection[Any],
    *,
    ticker: str,
    period: str,
    statement: str = "IS",
    payload: dict[str, object] | None = None,
    xbrl_format: str | None = "inline_html",
    unmapped_tags: list[object] | None = None,
    filed_at: dt.datetime | None = None,
    source: str = "test",
    as_of: dt.date | None = None,
) -> None:
    conn.execute(
        "INSERT INTO financials (ticker, period, statement, payload, xbrl_format, "
        "unmapped_tags, filed_at, source, as_of) VALUES "
        "(%(ticker)s, %(period)s, %(statement)s, %(payload)s, %(xbrl_format)s, "
        "%(unmapped_tags)s, %(filed_at)s, %(source)s, %(as_of)s)",
        {
            "ticker": ticker,
            "period": period,
            "statement": statement,
            "payload": Jsonb(payload or {"revenue": 100}),
            "xbrl_format": xbrl_format,
            "unmapped_tags": Jsonb(unmapped_tags or []),
            "filed_at": filed_at,
            "source": source,
            "as_of": as_of or dt.date(2026, 8, 20),
        },
    )


def insert_announcement(
    conn: psycopg.Connection[Any],
    *,
    ticker: str,
    id_: str,
    published_at: dt.datetime,
    title: str = "Test Announcement",
    url: str = "https://www.idx.co.id/StaticData/test.pdf",
    category: str | None = "material",
    attachments: list[object] | None = None,
    source: str = "test",
    as_of: dt.date | None = None,
) -> None:
    conn.execute(
        "INSERT INTO announcements (id, ticker, published_at, title, url, category, "
        "attachments, source, as_of) VALUES "
        "(%(id)s, %(ticker)s, %(published_at)s, %(title)s, %(url)s, %(category)s, "
        "%(attachments)s, %(source)s, %(as_of)s)",
        {
            "id": id_,
            "ticker": ticker,
            "published_at": published_at,
            "title": title,
            "url": url,
            "category": category,
            "attachments": Jsonb(attachments or []),
            "source": source,
            "as_of": as_of or published_at.date(),
        },
    )


def insert_corporate_action(
    conn: psycopg.Connection[Any],
    *,
    ticker: str,
    id_: str,
    action_type: str = "DIVIDEND",
    ex_date: dt.date | None = None,
    ratio_old_shares: int | None = None,
    ratio_new_shares: int | None = None,
    cash_amount: float | None = 10.0,
    subscription_price: float | None = None,
    ratio_confidence: str | None = None,
    evidence: str | None = None,
    source: str = "test",
    as_of: dt.date | None = None,
) -> None:
    conn.execute(
        "INSERT INTO corporate_actions (id, ticker, action_type, ex_date, "
        "ratio_old_shares, ratio_new_shares, cash_amount, subscription_price, "
        "ratio_confidence, evidence, source, as_of) VALUES "
        "(%(id)s, %(ticker)s, %(action_type)s, %(ex_date)s, %(ratio_old_shares)s, "
        "%(ratio_new_shares)s, %(cash_amount)s, %(subscription_price)s, "
        "%(ratio_confidence)s, %(evidence)s, %(source)s, %(as_of)s)",
        {
            "id": id_,
            "ticker": ticker,
            "action_type": action_type,
            "ex_date": ex_date,
            "ratio_old_shares": ratio_old_shares,
            "ratio_new_shares": ratio_new_shares,
            "cash_amount": cash_amount,
            "subscription_price": subscription_price,
            "ratio_confidence": ratio_confidence,
            "evidence": evidence,
            "source": source,
            "as_of": as_of or (ex_date or dt.date(2026, 8, 20)),
        },
    )


def test_get_financials_returns_most_recent_periods_all_statements(
    mcp_server: Any, pg_conn: psycopg.Connection[Any]
) -> None:
    insert_financials(pg_conn, ticker="BBCA", period="2025FY", statement="IS")
    insert_financials(pg_conn, ticker="BBCA", period="2025FY", statement="BS")
    insert_financials(pg_conn, ticker="BBCA", period="2024FY", statement="IS")

    env = call_tool(mcp_server, "get_financials", ticker="BBCA", periods=8, statement="ALL")

    assert env["data"] is not None
    periods = {s["period"] for s in env["data"]["statements"]}
    assert periods == {"2025FY", "2024FY"}


def test_get_financials_filters_by_statement(
    mcp_server: Any, pg_conn: psycopg.Connection[Any]
) -> None:
    insert_financials(pg_conn, ticker="BBCA", period="2025FY", statement="IS")
    insert_financials(pg_conn, ticker="BBCA", period="2025FY", statement="BS")

    env = call_tool(mcp_server, "get_financials", ticker="BBCA", periods=8, statement="IS")

    statements = env["data"]["statements"]
    assert all(s["statement"] == "IS" for s in statements)


def test_get_financials_surfaces_unmapped_tags_not_dropped(
    mcp_server: Any, pg_conn: psycopg.Connection[Any]
) -> None:
    insert_financials(
        pg_conn,
        ticker="BBCA",
        period="2025FY",
        statement="IS",
        unmapped_tags=[{"tag": "idx-cor:SomeWeirdTag", "value": "123"}],
    )

    env = call_tool(mcp_server, "get_financials", ticker="BBCA")

    assert env["data"]["statements"][0]["unmapped_tags"] == [
        {"tag": "idx-cor:SomeWeirdTag", "value": "123"}
    ]


def test_get_financials_exact_limit_row_count_is_not_truncated(
    mcp_server: Any, pg_conn: psycopg.Connection[Any]
) -> None:
    """WR-01 regression: `limit = min(periods * 4, MAX_SERIES_ROWS)` rows available must
    report truncated=False, not a false positive from `len(rows) >= limit`."""
    for i in range(4):
        insert_financials(pg_conn, ticker="BBCA", period=f"202{i}FY", statement="IS")

    env = call_tool(mcp_server, "get_financials", ticker="BBCA", periods=1, statement="IS")

    data = env["data"]
    assert len(data["statements"]) == 4
    assert data["truncated"] is False


def test_get_financials_missing_ticker_returns_gap_envelope(mcp_server: Any) -> None:
    env = call_tool(mcp_server, "get_financials", ticker="ZZZZ")

    assert env == {"as_of": None, "source": "postgres:financials", "data": None}


def test_get_financials_rejects_invalid_statement_literal(mcp_server: Any) -> None:
    with pytest.raises(Exception) as excinfo:  # noqa: PT011 -- Literal type gate
        call_tool(mcp_server, "get_financials", ticker="BBCA", statement="DROP")
    assert "Unknown tool" not in str(excinfo.value)


def test_get_announcements_returns_newest_first_with_attachments(
    mcp_server: Any, pg_conn: psycopg.Connection[Any]
) -> None:
    insert_announcement(
        pg_conn,
        ticker="BBCA",
        id_="ann1",
        published_at=dt.datetime(2026, 8, 10, 9, 0, tzinfo=dt.UTC),
        attachments=[{"FullSavePath": "https://www.idx.co.id/StaticData/a.pdf"}],
    )
    insert_announcement(
        pg_conn,
        ticker="BBCA",
        id_="ann2",
        published_at=dt.datetime(2026, 8, 20, 9, 0, tzinfo=dt.UTC),
    )

    env = call_tool(
        mcp_server, "get_announcements", ticker="BBCA", since=dt.date(2026, 1, 1).isoformat()
    )

    announcements = env["data"]["announcements"]
    assert [a["id"] for a in announcements] == ["ann2", "ann1"]
    assert announcements[1]["attachments"] == [
        {"FullSavePath": "https://www.idx.co.id/StaticData/a.pdf"}
    ]


def test_get_announcements_exact_limit_row_count_is_not_truncated(
    mcp_server: Any, pg_conn: psycopg.Connection[Any]
) -> None:
    """WR-01 regression: exactly `limit` rows available must report truncated=False, not
    a false positive from `len(rows) >= limit`."""
    for i in range(3):
        insert_announcement(
            pg_conn,
            ticker="BBCA",
            id_=f"ann{i}",
            published_at=dt.datetime(2026, 8, 10 + i, 9, 0, tzinfo=dt.UTC),
        )

    env = call_tool(
        mcp_server,
        "get_announcements",
        ticker="BBCA",
        since=dt.date(2026, 1, 1).isoformat(),
        limit=3,
    )

    data = env["data"]
    assert len(data["announcements"]) == 3
    assert data["truncated"] is False


def test_get_announcements_missing_ticker_returns_gap_envelope(mcp_server: Any) -> None:
    env = call_tool(
        mcp_server, "get_announcements", ticker="ZZZZ", since=dt.date(2026, 1, 1).isoformat()
    )

    assert env == {"as_of": None, "source": "postgres:announcements", "data": None}


def test_get_corporate_actions_returns_structured_ratio_pair(
    mcp_server: Any, pg_conn: psycopg.Connection[Any]
) -> None:
    insert_corporate_action(
        pg_conn,
        ticker="BBRI",
        id_="ca1",
        action_type="RIGHTS",
        ex_date=dt.date(2021, 9, 20),
        ratio_old_shares=5,
        ratio_new_shares=1,
        cash_amount=None,
        subscription_price=1000.0,
        ratio_confidence="high",
    )

    env = call_tool(
        mcp_server, "get_corporate_actions", ticker="BBRI", since=dt.date(2021, 1, 1).isoformat()
    )

    action = env["data"]["actions"][0]
    assert action["ratio_old_shares"] == 5
    assert action["ratio_new_shares"] == 1
    assert action["subscription_price"] == 1000.0
    assert action["ratio_confidence"] == "high"


def test_get_corporate_actions_subscription_price_null_for_non_rights(
    mcp_server: Any, pg_conn: psycopg.Connection[Any]
) -> None:
    insert_corporate_action(
        pg_conn,
        ticker="BBCA",
        id_="ca2",
        action_type="DIVIDEND",
        ex_date=dt.date(2026, 6, 1),
        cash_amount=50.0,
    )

    env = call_tool(
        mcp_server, "get_corporate_actions", ticker="BBCA", since=dt.date(2026, 1, 1).isoformat()
    )

    action = env["data"]["actions"][0]
    assert action["subscription_price"] is None
    assert action["cash_amount"] == 50.0


def test_get_corporate_actions_exact_limit_row_count_is_not_truncated(
    mcp_server: Any, pg_conn: psycopg.Connection[Any]
) -> None:
    """WR-01 regression: exactly `limit` rows available must report truncated=False, not
    a false positive from `len(rows) >= limit`."""
    for i in range(3):
        insert_corporate_action(
            pg_conn,
            ticker="BBCA",
            id_=f"ca{i}",
            ex_date=dt.date(2026, 6, 1 + i),
        )

    env = call_tool(
        mcp_server,
        "get_corporate_actions",
        ticker="BBCA",
        since=dt.date(2026, 1, 1).isoformat(),
        limit=3,
    )

    data = env["data"]
    assert len(data["actions"]) == 3
    assert data["truncated"] is False


def test_get_corporate_actions_missing_ticker_returns_gap_envelope(mcp_server: Any) -> None:
    env = call_tool(
        mcp_server,
        "get_corporate_actions",
        ticker="ZZZZ",
        since=dt.date(2021, 1, 1).isoformat(),
    )

    assert env == {"as_of": None, "source": "postgres:corporate_actions", "data": None}


# ---------------------------------------------------------------------------
# get_triggers / get_risk_report (Task 2, 08-04)
# ---------------------------------------------------------------------------


def insert_trigger_run(
    conn: psycopg.Connection[Any],
    *,
    ts: dt.date,
    tickers_evaluated: int = 7,
    trigger_count: int = 1,
    muted_count: int = 0,
    unevaluable_count: int = 0,
    ruleset_ver: str = "v1",
    source: str = "test",
    as_of: dt.date | None = None,
) -> None:
    conn.execute(
        "INSERT INTO trigger_runs (ts, tickers_evaluated, trigger_count, muted_count, "
        "unevaluable_count, ruleset_ver, source, as_of) VALUES "
        "(%(ts)s, %(tickers_evaluated)s, %(trigger_count)s, %(muted_count)s, "
        "%(unevaluable_count)s, %(ruleset_ver)s, %(source)s, %(as_of)s)",
        {
            "ts": ts,
            "tickers_evaluated": tickers_evaluated,
            "trigger_count": trigger_count,
            "muted_count": muted_count,
            "unevaluable_count": unevaluable_count,
            "ruleset_ver": ruleset_ver,
            "source": source,
            "as_of": as_of or ts,
        },
    )


def insert_trigger(
    conn: psycopg.Connection[Any],
    *,
    ticker: str,
    ts: dt.date,
    trigger_id: str = "T_MOVE",
    trigger_class: str = "Price",
    always_escalates: bool = False,
    muted: bool = False,
    evidence: dict[str, object] | None = None,
    ruleset_ver: str = "v1",
    source: str = "test",
    as_of: dt.date | None = None,
) -> None:
    conn.execute(
        "INSERT INTO triggers (ticker, ts, trigger_id, trigger_class, always_escalates, "
        "muted, evidence, ruleset_ver, source, as_of) VALUES "
        "(%(ticker)s, %(ts)s, %(trigger_id)s, %(trigger_class)s, %(always_escalates)s, "
        "%(muted)s, %(evidence)s, %(ruleset_ver)s, %(source)s, %(as_of)s)",
        {
            "ticker": ticker,
            "ts": ts,
            "trigger_id": trigger_id,
            "trigger_class": trigger_class,
            "always_escalates": always_escalates,
            "muted": muted,
            "evidence": Jsonb(evidence or {"note": "test"}),
            "ruleset_ver": ruleset_ver,
            "source": source,
            "as_of": as_of or ts,
        },
    )


def insert_risk_verdict(
    conn: psycopg.Connection[Any],
    *,
    ts: dt.date,
    check_id: str = "single_position",
    subject: str = "BBCA",
    verdict: str = "PASS",
    limit_value: str | None = "15%",
    observed_value: str | None = "12%",
    grandfathered: bool = False,
    evidence: dict[str, object] | None = None,
    ruleset_ver: str = "v1",
    source: str = "COMPUTED",
    as_of: dt.date | None = None,
) -> None:
    conn.execute(
        "INSERT INTO risk_verdicts (ts, check_id, subject, verdict, limit_value, "
        "observed_value, grandfathered, evidence, ruleset_ver, source, as_of) VALUES "
        "(%(ts)s, %(check_id)s, %(subject)s, %(verdict)s, %(limit_value)s, "
        "%(observed_value)s, %(grandfathered)s, %(evidence)s, %(ruleset_ver)s, %(source)s, "
        "%(as_of)s)",
        {
            "ts": ts,
            "check_id": check_id,
            "subject": subject,
            "verdict": verdict,
            "limit_value": limit_value,
            "observed_value": observed_value,
            "grandfathered": grandfathered,
            "evidence": Jsonb(evidence or {}),
            "ruleset_ver": ruleset_ver,
            "source": source,
            "as_of": as_of or ts,
        },
    )


def test_get_triggers_no_args_returns_latest_run_and_its_triggers(
    mcp_server: Any, pg_conn: psycopg.Connection[Any]
) -> None:
    insert_trigger_run(pg_conn, ts=dt.date(2026, 8, 19), trigger_count=0)
    insert_trigger_run(pg_conn, ts=dt.date(2026, 8, 20), trigger_count=1)
    insert_trigger(pg_conn, ticker="BBCA", ts=dt.date(2026, 8, 20), trigger_id="T_MOVE")

    env = call_tool(mcp_server, "get_triggers")

    assert env["data"]["ts"] == dt.date(2026, 8, 20).isoformat()
    assert len(env["data"]["triggers"]) == 1
    assert env["data"]["triggers"][0]["ticker"] == "BBCA"
    assert env["data"]["quiet"] is False


def test_get_triggers_ticker_filter_keeps_run_level_counts(
    mcp_server: Any, pg_conn: psycopg.Connection[Any]
) -> None:
    insert_trigger_run(pg_conn, ts=dt.date(2026, 8, 20), trigger_count=2, tickers_evaluated=7)
    insert_trigger(pg_conn, ticker="BBCA", ts=dt.date(2026, 8, 20), trigger_id="T_MOVE")
    insert_trigger(pg_conn, ticker="BBRI", ts=dt.date(2026, 8, 20), trigger_id="T_GAP")

    env = call_tool(mcp_server, "get_triggers", ticker="BBCA")

    assert len(env["data"]["triggers"]) == 1
    assert env["data"]["triggers"][0]["ticker"] == "BBCA"
    # Run-level counts stay whole-run, not filtered to the ticker.
    assert env["data"]["trigger_count"] == 2
    assert env["data"]["tickers_evaluated"] == 7


def test_get_triggers_explicit_date_returns_that_run(
    mcp_server: Any, pg_conn: psycopg.Connection[Any]
) -> None:
    insert_trigger_run(pg_conn, ts=dt.date(2026, 8, 12), trigger_count=1)
    insert_trigger(pg_conn, ticker="BBCA", ts=dt.date(2026, 8, 12))
    insert_trigger_run(pg_conn, ts=dt.date(2026, 8, 20), trigger_count=0)

    env = call_tool(mcp_server, "get_triggers", date=dt.date(2026, 8, 12).isoformat())

    assert env["data"]["ts"] == dt.date(2026, 8, 12).isoformat()
    assert len(env["data"]["triggers"]) == 1


def test_get_triggers_quiet_run_returns_empty_list_not_gap(
    mcp_server: Any, pg_conn: psycopg.Connection[Any]
) -> None:
    insert_trigger_run(pg_conn, ts=dt.date(2026, 8, 20), trigger_count=0)

    env = call_tool(mcp_server, "get_triggers", date=dt.date(2026, 8, 20).isoformat())

    assert env["data"] is not None
    assert env["data"]["quiet"] is True
    assert env["data"]["triggers"] == []


def test_get_triggers_no_run_for_date_returns_gap_envelope(
    mcp_server: Any, pg_conn: psycopg.Connection[Any]
) -> None:
    insert_trigger_run(pg_conn, ts=dt.date(2026, 8, 19))

    env = call_tool(mcp_server, "get_triggers", date=dt.date(2026, 8, 20).isoformat())

    assert env == {"as_of": None, "source": "postgres:trigger_runs+triggers", "data": None}


def test_get_risk_report_returns_latest_verdicts_including_pass(
    mcp_server: Any, pg_conn: psycopg.Connection[Any]
) -> None:
    insert_risk_verdict(
        pg_conn, ts=dt.date(2026, 8, 20), check_id="ticker_flag", subject="BBCA",
        verdict="PASS",
    )
    insert_risk_verdict(
        pg_conn, ts=dt.date(2026, 8, 20), check_id="liquidity", subject="BBRI", verdict="WARN",
        grandfathered=True,
    )

    env = call_tool(mcp_server, "get_risk_report")

    assert env["data"]["ts"] == dt.date(2026, 8, 20).isoformat()
    verdicts = {v["subject"]: v for v in env["data"]["verdicts"]}
    assert verdicts["BBCA"]["verdict"] == "PASS"
    assert verdicts["BBRI"]["grandfathered"] is True
    assert env["data"]["passes"] == 1
    assert env["data"]["warns"] == 1


def test_get_risk_report_explicit_date(
    mcp_server: Any, pg_conn: psycopg.Connection[Any]
) -> None:
    insert_risk_verdict(pg_conn, ts=dt.date(2026, 8, 10), check_id="ticker_flag",
                         subject="BBCA", verdict="PASS")
    insert_risk_verdict(pg_conn, ts=dt.date(2026, 8, 20), check_id="ticker_flag",
                         subject="BBCA", verdict="PASS")

    env = call_tool(mcp_server, "get_risk_report", date=dt.date(2026, 8, 10).isoformat())

    assert env["data"]["ts"] == dt.date(2026, 8, 10).isoformat()


def test_get_risk_report_excludes_retired_check_ids(
    mcp_server: Any, pg_conn: psycopg.Connection[Any]
) -> None:
    insert_risk_verdict(pg_conn, ts=dt.date(2026, 8, 20), check_id="liquidity",
                         subject="BBCA", verdict="PASS")
    insert_risk_verdict(pg_conn, ts=dt.date(2026, 8, 20), check_id="single_position",
                         subject="BBRI", verdict="WARN")

    env = call_tool(mcp_server, "get_risk_report")

    assert [v["check_id"] for v in env["data"]["verdicts"]] == ["liquidity"]
    assert env["data"]["warns"] == 0


def test_get_risk_report_no_verdicts_returns_gap_envelope(mcp_server: Any) -> None:
    env = call_tool(mcp_server, "get_risk_report")

    assert env == {"as_of": None, "source": "postgres:risk_verdicts", "data": None}
