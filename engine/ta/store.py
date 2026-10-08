"""engine/ta/store.py -- TA-01 / TA-23 / D-03. The ONLY module that writes or reads ta_pivots.

Consumers call `pivots_as_of`, which filters on confirmed_date alone; as_of is a required keyword
with no default. The write path is a full per-ticker replace inside one transaction (delete, then
`db.upsert_many`): price is on the adjusted basis at write time and an adj_factor recompute
rewrites history (Pitfall 3), and an upsert alone would leave ghost rows behind.

Daily-pipeline wiring (scripts/daily_engine.py) is deliberately deferred to Phase 21, when the
first TA consumer exists; this module exposes a CLI only.
"""
from __future__ import annotations

import argparse
import datetime as dt
import os
import re
import sys
from decimal import Decimal
from typing import Any, Final, cast

import psycopg

from engine.compute.adjust import adjusted_bars
from engine.compute.version import TA_ENGINE_VER
from engine.etl import calendar, db
from engine.schema.tracked_universe import load_tracked_universe
from engine.ta.pivots import pivot_rows, pivots_from_bars
from engine.ta.types import (
    TA_PIVOT_COLUMNS,
    TIMEFRAMES,
    Pivot,
    PivotKind,
    Timeframe,
)

TICKER_RE: Final = re.compile(r"^[A-Z]{4}$")
CONFLICT_KEY: Final = ("ticker", "timeframe", "formation_date", "kind")


def _validate_ticker(ticker: str) -> str:
    if not isinstance(ticker, str) or not TICKER_RE.fullmatch(ticker):
        raise ValueError(f"invalid ticker {ticker!r}: must match ^[A-Z]{{4}}$")
    return ticker


def _validate_timeframe(timeframe: str) -> Timeframe:
    if timeframe not in TIMEFRAMES:
        raise ValueError(f"invalid timeframe {timeframe!r}: must be one of {TIMEFRAMES}")
    return timeframe


def _validate_as_of(as_of: object) -> dt.date:
    if isinstance(as_of, dt.datetime) or not isinstance(as_of, dt.date):
        raise TypeError(f"as_of must be a datetime.date, got {type(as_of).__name__}")
    return as_of


def _oracle_days(conn: psycopg.Connection[Any], as_of: dt.date) -> list[dt.date]:
    lo, hi = calendar.loaded_range(conn)
    if as_of > hi:
        raise ValueError(f"as_of {as_of} is beyond the loaded trading calendar (ends {hi})")
    return [] if as_of < lo else calendar.trading_days_between(conn, lo, as_of)


def compute_ta_pivots(
    conn: psycopg.Connection[Any], *, ticker: str, as_of: dt.date
) -> dict[Timeframe, list[Pivot]]:
    _validate_ticker(ticker)
    _validate_as_of(as_of)
    row = conn.execute(
        "SELECT min(ts) FROM ohlcv WHERE ticker = %(ticker)s AND ts <= %(as_of)s",
        {"ticker": ticker, "as_of": as_of},
    ).fetchone()
    if row is None or row[0] is None:
        return {tf: [] for tf in TIMEFRAMES}
    bars = adjusted_bars(conn, ticker=ticker, start=cast(dt.date, row[0]), end=as_of)
    days = _oracle_days(conn, as_of)
    return {
        tf: pivots_from_bars(bars, timeframe=tf, as_of=as_of, trading_days=days)
        for tf in TIMEFRAMES
    }


def write_ta_pivots(
    conn: psycopg.Connection[Any], *, ticker: str, as_of: dt.date
) -> dict[Timeframe, int]:
    pivots = compute_ta_pivots(conn, ticker=ticker, as_of=as_of)
    counts: dict[Timeframe, int] = {}
    with conn.transaction():
        conn.execute("DELETE FROM ta_pivots WHERE ticker = %(ticker)s", {"ticker": ticker})
        for tf in TIMEFRAMES:
            counts[tf] = db.upsert_many(
                conn,
                table="ta_pivots",
                columns=TA_PIVOT_COLUMNS,
                conflict_key=CONFLICT_KEY,
                rows=pivot_rows(ticker, pivots[tf], computed_as_of=as_of),
            )
    return counts


def pivots_as_of(
    conn: psycopg.Connection[Any], *, ticker: str, timeframe: Timeframe, as_of: dt.date
) -> list[Pivot]:
    _validate_ticker(ticker)
    tf = _validate_timeframe(timeframe)
    _validate_as_of(as_of)
    rows = conn.execute(
        "SELECT timeframe, kind, formation_date, confirmed_date, price FROM ta_pivots "
        "WHERE ticker = %(ticker)s AND timeframe = %(timeframe)s "
        "AND confirmed_date <= %(as_of)s "
        "ORDER BY formation_date, kind",
        {"ticker": ticker, "timeframe": tf, "as_of": as_of},
    ).fetchall()
    return [
        Pivot(
            timeframe=cast(Timeframe, r[0]),
            kind=cast(PivotKind, r[1]),
            formation_date=r[2],
            confirmed_date=r[3],
            price=Decimal(str(r[4])),
        )
        for r in rows
    ]


def latest_ohlcv_date(conn: psycopg.Connection[Any], ticker: str) -> dt.date | None:
    row = conn.execute(
        "SELECT max(ts) FROM ohlcv WHERE ticker = %(ticker)s", {"ticker": ticker}
    ).fetchone()
    if row is None or row[0] is None:
        return None
    return cast(dt.date, row[0])


def _parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python -m engine.ta.store",
        description="TA-01/TA-23: compute and store confirmed pivots (daily, weekly, monthly).",
    )
    parser.add_argument("--tickers", type=str, default=None,
                        help="comma-separated ticker codes, default: universe/tracked.yml")
    parser.add_argument("--as-of", type=str, default=None,
                        help="YYYY-MM-DD, default: each ticker's latest ohlcv date")
    parser.add_argument("--dry-run", action="store_true",
                        help="compute and print counts only, writing nothing")
    parser.add_argument("--dsn", type=str, default=os.environ.get("IDX_POSTGRES_DSN"),
                        help="Postgres DSN, default: IDX_POSTGRES_DSN")
    return parser.parse_args(argv)


def main(argv: list[str]) -> int:
    args = _parse_args(argv[1:])
    tickers: tuple[str, ...]
    if args.tickers:
        tickers = tuple(t.strip().upper() for t in args.tickers.split(","))
    else:
        tickers = load_tracked_universe().codes()

    had_error = False
    with db.connect(args.dsn) as conn:
        for ticker in tickers:
            try:
                as_of = (
                    dt.date.fromisoformat(args.as_of)
                    if args.as_of
                    else latest_ohlcv_date(conn, _validate_ticker(ticker))
                )
                if as_of is None:
                    print(f"{ticker}: no ohlcv rows -- skipped")
                    continue
                if args.dry_run:
                    pivots = compute_ta_pivots(conn, ticker=ticker, as_of=as_of)
                    counts = {tf: len(p) for tf, p in pivots.items()}
                    verb = "would be written"
                else:
                    counts = dict(write_ta_pivots(conn, ticker=ticker, as_of=as_of))
                    verb = "written"
                print(
                    f"{ticker}: {sum(counts.values())} pivot row(s) {verb} "
                    f"(daily={counts['daily']}, weekly={counts['weekly']}, "
                    f"monthly={counts['monthly']}), as_of={as_of}, "
                    f"ta_engine_ver={TA_ENGINE_VER}"
                )
            except Exception as exc:  # noqa: BLE001 -- one bad ticker must not abort the rest
                print(f"{ticker}: ERROR {exc}")
                had_error = True
    return 1 if had_error else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
