"""engine/etl/calendar.py -- DATA-08 read side. The trading-day oracle.

"Was this date a trading day?" is answered by the presence of an IHSG row and by nothing else --
never a weekday calculation, never a hardcoded exchange-closure calendar. Indonesia's Lebaran
closure moves every year and clusters into multi-day non-trading stretches; a weekday
approximation silently miscounts every rolling window that spans one (Phase 4, IND-06).

A date outside the loaded range raises CalendarRangeError rather than returning False, because
"we have not ingested that far back" and "the market was closed" are different facts and a caller
that cannot tell them apart will produce a wrong answer confidently.
"""
from __future__ import annotations

import datetime as dt
from typing import Any

import psycopg


class CalendarRangeError(LookupError):
    """A query fell outside the loaded index_daily range, or nothing has been loaded at all.
    "Not yet ingested" and "market was closed" are different facts -- this keeps them
    distinguishable rather than collapsing an unloaded date into a confident False."""


def loaded_range(conn: psycopg.Connection[Any]) -> tuple[dt.date, dt.date]:
    """The [min, max] of loaded IHSG dates. Raises CalendarRangeError if index_daily is empty --
    there is no meaningful range to report."""
    row = conn.execute("SELECT min(ts), max(ts) FROM trading_days").fetchone()
    if row is None or row[0] is None or row[1] is None:
        raise CalendarRangeError("no IHSG rows loaded -- trading_days is empty")
    start, end = row[0], row[1]
    return start, end


def _check_in_range(day: dt.date, loaded: tuple[dt.date, dt.date]) -> None:
    start, end = loaded
    if day < start or day > end:
        raise CalendarRangeError(
            f"{day.isoformat()} is outside the loaded range "
            f"{start.isoformat()}..{end.isoformat()}"
        )


def is_trading_day(conn: psycopg.Connection[Any], day: dt.date) -> bool:
    """True only if an IHSG row exists for `day`. Raises CalendarRangeError if `day` falls
    outside the loaded range -- an unloaded date is unknown, not "closed"."""
    loaded = loaded_range(conn)
    _check_in_range(day, loaded)
    row = conn.execute("SELECT 1 FROM trading_days WHERE ts = %(day)s", {"day": day}).fetchone()
    return row is not None


def trading_days_between(
    conn: psycopg.Connection[Any], start: dt.date, end: dt.date
) -> list[dt.date]:
    """The ordered list of loaded trading days in [start, end]. Both bounds must fall inside the
    loaded range."""
    loaded = loaded_range(conn)
    _check_in_range(start, loaded)
    _check_in_range(end, loaded)
    rows = conn.execute(
        "SELECT ts FROM trading_days WHERE ts BETWEEN %(start)s AND %(end)s ORDER BY ts",
        {"start": start, "end": end},
    ).fetchall()
    return [row[0] for row in rows]


def previous_trading_day(conn: psycopg.Connection[Any], day: dt.date) -> dt.date:
    """The greatest loaded trading day strictly before `day`. Raises CalendarRangeError if `day`
    itself is out of range, or if no loaded trading day exists before it within range."""
    loaded = loaded_range(conn)
    _check_in_range(day, loaded)
    row = conn.execute(
        "SELECT ts FROM trading_days WHERE ts < %(day)s ORDER BY ts DESC LIMIT 1", {"day": day}
    ).fetchone()
    if row is None:
        start, end = loaded
        raise CalendarRangeError(
            f"no loaded trading day strictly before {day.isoformat()} within "
            f"{start.isoformat()}..{end.isoformat()}"
        )
    previous_day: dt.date = row[0]
    return previous_day


def count_trading_days(conn: psycopg.Connection[Any], start: dt.date, end: dt.date) -> int:
    """The number of loaded trading days in [start, end]."""
    return len(trading_days_between(conn, start, end))
