"""engine/tests/test_brief_load.py -- 06-07. Postgres -> BriefInputs read-path coverage.

`build_matured_views` is pure (no I/O) and gets a plain unit test. Everything else touches
Postgres and is `@pytest.mark.integration`, using the shared `pg_conn` fixture
(engine/tests/conftest.py) -- seed with `db.upsert_many`/raw INSERTs, then call the real loader.
"""
from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

import psycopg
import pytest

from engine.brief import load
from engine.etl import db

DAY = dt.date(2026, 6, 15)  # a Monday
TICKERS = ("BBCA", "BBRI", "CBDK", "PANI", "PTRO", "AMMN", "RAJA")


def _calendar_dates(end: dt.date, n: int, *, skip: set[dt.date] | None = None) -> list[dt.date]:
    skipped = skip or set()
    all_dates = [end - dt.timedelta(days=i) for i in range(n - 1, -1, -1)]
    return [d for d in all_dates if d not in skipped]


def _seed_index_daily(
    conn: psycopg.Connection[Any],
    dates: list[dt.date],
    *,
    closes: dict[dt.date, Decimal] | None = None,
) -> None:
    resolved_closes = closes or {}
    rows = [
        {
            "index_code": "COMPOSITE",
            "ts": ts,
            "close": resolved_closes.get(ts, Decimal("7000.0000")),
            "source": "TEST",
            "as_of": ts,
        }
        for ts in dates
    ]
    db.upsert_many(
        conn, table="index_daily", columns=("index_code", "ts", "close", "source", "as_of"),
        conflict_key=("index_code", "ts"), rows=rows,
    )


def _seed_flow(
    conn: psycopg.Connection[Any], *, ticker: str, day: dt.date, buy: int, sell: int
) -> None:
    db.upsert_many(
        conn, table="flow",
        columns=("ticker", "ts", "foreign_buy", "foreign_sell", "source", "as_of"),
        conflict_key=("ticker", "ts"),
        rows=[{"ticker": ticker, "ts": day, "foreign_buy": buy, "foreign_sell": sell,
               "source": "TEST", "as_of": day}],
    )


def _seed_macro(
    conn: psycopg.Connection[Any], *, series_id: str, day: dt.date, value: Decimal
) -> None:
    db.upsert_many(
        conn, table="macro", columns=("series_id", "ts", "value", "source", "as_of"),
        conflict_key=("series_id", "ts"),
        rows=[{"series_id": series_id, "ts": day, "value": value, "source": "TEST", "as_of": day}],
    )


def _seed_etl_run_log(
    conn: psycopg.Connection[Any], *, source: str, run_key: str, status: str
) -> None:
    db.upsert_many(
        conn, table="etl_run_log", columns=("source", "run_key", "status"),
        conflict_key=("source", "run_key"),
        rows=[{"source": source, "run_key": run_key, "status": status}],
    )


def _seed_corporate_action(
    conn: psycopg.Connection[Any],
    *,
    ticker: str,
    action_type: str,
    cum_date: dt.date | None,
    ex_date: dt.date | None,
    ratio_old_shares: int | None = None,
    ratio_new_shares: int | None = None,
    cash_amount: Decimal | None = None,
) -> None:
    action_id = f"{ticker}|{action_type}|{ex_date}|{cum_date}|{uuid.uuid4()}"
    row: dict[str, object] = {
        "id": action_id, "ticker": ticker, "action_type": action_type,
        "cum_date": cum_date, "ex_date": ex_date,
        "ratio_old_shares": ratio_old_shares, "ratio_new_shares": ratio_new_shares,
        "cash_amount": cash_amount, "source": "TEST", "as_of": DAY,
    }
    db.upsert_many(
        conn, table="corporate_actions", columns=tuple(row), conflict_key=("id",), rows=[row],
    )


# --- Task 1: market context, stale feeds, corporate-action lookahead -----------------------


@pytest.mark.integration
def test_market_context_computes_ihsg_change_pct(pg_conn: psycopg.Connection[Any]) -> None:
    dates = _calendar_dates(DAY, 200)
    closes = {DAY: Decimal("7100.0000"), dates[-2]: Decimal("7000.0000")}
    _seed_index_daily(pg_conn, dates, closes=closes)

    market = load.load_market_context(pg_conn, day=DAY, tickers=TICKERS)

    assert market.ihsg_close == Decimal("7100.0000")
    assert market.ihsg_prev_close == Decimal("7000.0000")
    assert market.ihsg_change_pct is not None
    assert round(float(market.ihsg_change_pct), 4) == pytest.approx(
        (7100.0 - 7000.0) / 7000.0 * 100, rel=1e-6
    )


@pytest.mark.integration
def test_market_context_no_ihsg_row_degrades_to_none(pg_conn: psycopg.Connection[Any]) -> None:
    dates = _calendar_dates(DAY, 200, skip={DAY})
    _seed_index_daily(pg_conn, dates)

    market = load.load_market_context(pg_conn, day=DAY, tickers=TICKERS)

    assert market.ihsg_close is None
    assert market.ihsg_change_pct is None


@pytest.mark.integration
def test_market_context_usdidr_resolves_latest_at_or_before(
    pg_conn: psycopg.Connection[Any],
) -> None:
    dates = _calendar_dates(DAY, 200)
    _seed_index_daily(pg_conn, dates)
    stale_kurs_day = DAY - dt.timedelta(days=3)
    _seed_macro(pg_conn, series_id="USDIDR_SELL", day=stale_kurs_day, value=Decimal("16200.00"))

    market = load.load_market_context(pg_conn, day=DAY, tickers=TICKERS)

    assert market.usdidr == Decimal("16200.00")
    assert market.usdidr_as_of == stale_kurs_day


@pytest.mark.integration
def test_market_context_no_usdidr_row_degrades_to_none(pg_conn: psycopg.Connection[Any]) -> None:
    dates = _calendar_dates(DAY, 200)
    _seed_index_daily(pg_conn, dates)

    market = load.load_market_context(pg_conn, day=DAY, tickers=TICKERS)

    assert market.usdidr is None
    assert market.usdidr_as_of is None


@pytest.mark.integration
def test_market_context_foreign_net_covers_only_tracked_universe(
    pg_conn: psycopg.Connection[Any],
) -> None:
    dates = _calendar_dates(DAY, 200)
    _seed_index_daily(pg_conn, dates)
    _seed_flow(pg_conn, ticker="BBCA", day=DAY, buy=1_000_000, sell=400_000)
    _seed_flow(pg_conn, ticker="BBRI", day=DAY, buy=500_000, sell=500_000)
    _seed_flow(pg_conn, ticker="CBDK", day=DAY, buy=200_000, sell=100_000)
    # An untracked ticker's flow row must never contribute to the sum or the count.
    _seed_flow(pg_conn, ticker="ZZZZ", day=DAY, buy=9_999_999, sell=0)

    market = load.load_market_context(pg_conn, day=DAY, tickers=TICKERS)

    assert market.tracked_ticker_count == 3
    assert market.foreign_net_idr == (1_000_000 - 400_000) + 0 + (200_000 - 100_000)


@pytest.mark.integration
def test_market_context_no_flow_rows_is_none_not_zero(pg_conn: psycopg.Connection[Any]) -> None:
    dates = _calendar_dates(DAY, 200)
    _seed_index_daily(pg_conn, dates)

    market = load.load_market_context(pg_conn, day=DAY, tickers=TICKERS)

    assert market.foreign_net_idr is None
    assert market.tracked_ticker_count == 0


@pytest.mark.integration
def test_load_stale_feeds_excludes_ok_runs(pg_conn: psycopg.Connection[Any]) -> None:
    _seed_etl_run_log(pg_conn, source="ohlcv_flow", run_key=DAY.isoformat(), status="STALE")
    _seed_etl_run_log(pg_conn, source="macro", run_key=DAY.isoformat(), status="FAILED")
    _seed_etl_run_log(pg_conn, source="ihsg", run_key=DAY.isoformat(), status="PARTIAL")
    _seed_etl_run_log(pg_conn, source="announcements", run_key=DAY.isoformat(), status="OK")

    stale = load.load_stale_feeds(pg_conn, day=DAY)

    assert stale == frozenset({"ohlcv_flow", "macro", "ihsg"})


@pytest.mark.integration
def test_corporate_action_detail_formatting(pg_conn: psycopg.Connection[Any]) -> None:
    dates = _calendar_dates(DAY, 200)
    _seed_index_daily(pg_conn, dates)
    _seed_corporate_action(
        pg_conn, ticker="BBCA", action_type="SPLIT", cum_date=DAY, ex_date=None,
        ratio_old_shares=1, ratio_new_shares=5,
    )
    _seed_corporate_action(
        pg_conn, ticker="BBRI", action_type="DIVIDEND", cum_date=DAY, ex_date=None,
        cash_amount=Decimal("120.0000"),
    )
    _seed_corporate_action(
        pg_conn, ticker="CBDK", action_type="MERGER", cum_date=DAY, ex_date=None,
    )

    entries = load.load_corporate_actions(pg_conn, day=DAY, tickers=TICKERS)

    by_ticker = {e.ticker: e for e in entries}
    assert by_ticker["BBCA"].detail == "1:5"
    assert by_ticker["BBRI"].detail == "Rp 120"
    assert by_ticker["CBDK"].detail == ""


@pytest.mark.integration
def test_corporate_action_lookahead_uses_trading_days_not_weekdays(
    pg_conn: psycopg.Connection[Any],
) -> None:
    """A trading-day gap (seeded absence, mimicking a multi-day exchange closure) inside the
    lookahead window must not shrink the horizon the way skipping weekends would."""
    dates = _calendar_dates(DAY, 200)
    # Leave a 4-trading-day gap immediately after DAY, then continue -- this is NOT a weekend;
    # it directly exercises the "trading_days table, never a weekday calc" contract.
    gap = {DAY + dt.timedelta(days=i) for i in range(1, 5)}
    extra_dates = [
        DAY + dt.timedelta(days=i) for i in range(1, 12)
        if (DAY + dt.timedelta(days=i)) not in gap
    ]
    _seed_index_daily(pg_conn, dates + extra_dates)

    # ex_date lands on the 5th actual trading day after DAY (skipping the gap) -- with
    # CA_LOOKAHEAD_TRADING_DAYS=5 this must be included.
    horizon_rows = pg_conn.execute(
        "SELECT ts FROM trading_days WHERE ts > %(day)s ORDER BY ts LIMIT 5", {"day": DAY}
    ).fetchall()
    ex_date = horizon_rows[-1][0]
    _seed_corporate_action(
        pg_conn, ticker="BBCA", action_type="DIVIDEND", cum_date=None, ex_date=ex_date,
        cash_amount=Decimal("50.0000"),
    )

    entries = load.load_corporate_actions(pg_conn, day=DAY, tickers=TICKERS)

    assert any(e.ticker == "BBCA" and e.ex_date == ex_date for e in entries)
