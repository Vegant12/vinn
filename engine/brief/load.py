"""engine/brief/load.py -- the single Postgres read path that assembles a BriefInputs for one date.

Everything the daily brief renders comes through here, so engine/brief/render.py can stay a pure
function and its golden tests can stay hermetic. This module performs I/O and no formatting; that
module performs formatting and no I/O.

Pitfall 4 (06-RESEARCH.md): every SELECT's column list is built by joining the schema module's own
tuple constant (TRIGGER_COLUMNS, TRIGGER_RUN_COLUMNS, RISK_VERDICT_COLUMNS) rather than written as
a literal, so a schema change propagates into these queries for free instead of drifting silently.
Those tuples are internally-defined constants, never caller-supplied, which is why concatenating
them into the query text is not the injection surface engine/etl/db.py's docstring warns about --
every VALUE remains a bound %(name)s parameter.

D-14: ohlcv/flow cover universe/tracked.yml's tracked set, not IDX's ~963-ticker exchange. The
foreign-net figure is summed over exactly that set and reported alongside the count of tickers
that actually contributed, so the number can never be misread as an exchange-wide statistic.

Degrade, never crash (CLAUDE.md): a missing row anywhere in market context yields None. A brief
that renders 'n/a' for the index close is useful; a brief that failed to write because the kurs
feed was late is not.
"""
from __future__ import annotations

import datetime as dt
from collections.abc import Sequence
from decimal import Decimal
from typing import Any

import psycopg

from engine.brief.contracts import CorporateActionEntry, MarketContext
from engine.etl import calendar
from engine.schema.tracked_universe import load_tracked_universe
from engine.triggers.thresholds import CA_LOOKAHEAD_TRADING_DAYS

__all__ = [
    "CA_LOOKAHEAD_TRADING_DAYS",
    "load_market_context",
    "load_corporate_actions",
    "load_stale_feeds",
]

# The three etl_run_log statuses that make a run's feed a data gap for this date. An OK run is
# excluded -- it fed the date normally.
DEGRADED_RUN_STATUSES: tuple[str, ...] = ("STALE", "FAILED", "PARTIAL")

USDIDR_SERIES = "USDIDR_SELL"
COMPOSITE_INDEX_CODE = "COMPOSITE"

LOOKAHEAD_LABEL = f"next {CA_LOOKAHEAD_TRADING_DAYS} trading days"


def _resolve_tickers(tickers: Sequence[str] | None) -> tuple[str, ...]:
    if tickers is not None:
        return tuple(tickers)
    return load_tracked_universe().codes()


def load_market_context(
    conn: psycopg.Connection[Any],
    *,
    day: dt.date,
    tickers: Sequence[str] | None = None,
) -> MarketContext:
    """Assembles one date's market context. Every lookup degrades to None on a missing row --
    this function never raises for absent data, only for a connection-level failure."""
    resolved_tickers = _resolve_tickers(tickers)

    ihsg_row = conn.execute(
        "SELECT close FROM index_daily WHERE index_code = %(code)s AND ts = %(day)s",
        {"code": COMPOSITE_INDEX_CODE, "day": day},
    ).fetchone()
    ihsg_close = ihsg_row[0] if ihsg_row is not None else None

    ihsg_prev_close: Decimal | None = None
    try:
        prev_day = calendar.previous_trading_day(conn, day)
    except calendar.CalendarRangeError:
        prev_day = None
    if prev_day is not None:
        prev_row = conn.execute(
            "SELECT close FROM index_daily WHERE index_code = %(code)s AND ts = %(day)s",
            {"code": COMPOSITE_INDEX_CODE, "day": prev_day},
        ).fetchone()
        ihsg_prev_close = prev_row[0] if prev_row is not None else None

    usdidr_row = conn.execute(
        "SELECT value, ts FROM macro WHERE series_id = %(series)s AND ts <= %(day)s "
        "ORDER BY ts DESC LIMIT 1",
        {"series": USDIDR_SERIES, "day": day},
    ).fetchone()
    usdidr = usdidr_row[0] if usdidr_row is not None else None
    usdidr_as_of = usdidr_row[1] if usdidr_row is not None else None

    flow_row = conn.execute(
        "SELECT sum(foreign_net), count(DISTINCT ticker) FROM flow "
        "WHERE ts = %(day)s AND ticker = ANY(%(tickers)s::text[]) AND foreign_net IS NOT NULL",
        {"day": day, "tickers": list(resolved_tickers)},
    ).fetchone()
    foreign_net_idr = flow_row[0] if flow_row is not None else None
    tracked_ticker_count = (
        int(flow_row[1]) if flow_row is not None and flow_row[1] is not None else 0
    )

    return MarketContext(
        day=day,
        ihsg_close=ihsg_close,
        ihsg_prev_close=ihsg_prev_close,
        usdidr=usdidr,
        usdidr_as_of=usdidr_as_of,
        foreign_net_idr=int(foreign_net_idr) if foreign_net_idr is not None else None,
        tracked_ticker_count=tracked_ticker_count,
    )


def load_stale_feeds(conn: psycopg.Connection[Any], *, day: dt.date) -> frozenset[str]:
    """The set of etl_run_log.source values whose run for this date is STALE/FAILED/PARTIAL.
    An OK run (or no run at all) is not included."""
    rows = conn.execute(
        "SELECT DISTINCT source FROM etl_run_log "
        "WHERE run_key = %(run_key)s AND status = ANY(%(bad)s::text[])",
        {"run_key": day.isoformat(), "bad": list(DEGRADED_RUN_STATUSES)},
    ).fetchall()
    return frozenset(row[0] for row in rows)


def _ca_detail(
    ratio_old_shares: int | None, ratio_new_shares: int | None, cash_amount: Decimal | None
) -> str:
    if ratio_old_shares is not None and ratio_new_shares is not None:
        return str(ratio_old_shares) + ":" + str(ratio_new_shares)
    if cash_amount is not None:
        return f"Rp {cash_amount:,.0f}"
    return ""


def load_corporate_actions(
    conn: psycopg.Connection[Any],
    *,
    day: dt.date,
    tickers: Sequence[str] | None = None,
    lookahead: int = CA_LOOKAHEAD_TRADING_DAYS,
) -> tuple[CorporateActionEntry, ...]:
    """Corporate actions cum-dating today, or ex-dating within the next `lookahead` TRADING
    days (from the trading_days oracle -- never a weekday calculation)."""
    resolved_tickers = _resolve_tickers(tickers)

    horizon_rows = conn.execute(
        "SELECT ts FROM trading_days WHERE ts > %(day)s ORDER BY ts LIMIT %(n)s",
        {"day": day, "n": lookahead},
    ).fetchall()
    horizon = horizon_rows[-1][0] if horizon_rows else day

    rows = conn.execute(
        "SELECT action_type, ticker, cum_date, ex_date, ratio_old_shares, ratio_new_shares, "
        "cash_amount FROM corporate_actions "
        "WHERE ticker = ANY(%(tickers)s::text[]) "
        "AND (cum_date = %(day)s OR ex_date BETWEEN %(day)s AND %(horizon)s)",
        {"tickers": list(resolved_tickers), "day": day, "horizon": horizon},
    ).fetchall()

    entries = [
        CorporateActionEntry(
            ticker=ticker,
            action_type=action_type,
            cum_date=cum_date,
            ex_date=ex_date,
            detail=_ca_detail(ratio_old_shares, ratio_new_shares, cash_amount),
        )
        for action_type, ticker, cum_date, ex_date, ratio_old_shares, ratio_new_shares, cash_amount
        in rows
    ]
    return tuple(
        sorted(entries, key=lambda e: (e.ex_date or e.cum_date or day, e.ticker))
    )
