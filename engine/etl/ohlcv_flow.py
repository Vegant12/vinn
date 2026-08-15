"""engine/etl/ohlcv_flow.py -- DATA-01/02/03/16/17: OHLCV, IDX-reported turnover/frequency,
and foreign buy/sell ingestion, resumable and idempotent.

One `GetStockSummary` call per trading date returns all ~963 tickers; this job filters to the
tracked universe (universe/tracked.yml, D-01/D-02) and upserts two tables: `ohlcv` (DATA-01) and
`flow` (DATA-03). `value` (IDR turnover, DATA-02) and `frequency` (trade count, DATA-02) are
copied verbatim from IDX's own `Value`/`Frequency` fields -- this module must never derive
turnover from price and shares traded (CLAUDE.md 3.3: `adtv20_idr` is uncomputable from a
derived proxy, which is exactly why yfinance is not the authority here).

`adj_factor` is deliberately absent from every produced row: it stays NULL until Phase 4
(DATA-06) computes it from the `corporate_actions` table. A `1.0` default here would make an
unadjusted row look adjusted -- see infra/schema.sql's own comment on the column.

DATA-17: `run_for_date` is gated by `etl_run_log` (source='ohlcv_flow'), so a rerun for an
already-OK date performs zero fetches and zero writes. DATA-16: every row carries `source` and
`as_of`. A Cloudflare-degraded feed records STALE and moves on -- never a crash, never a
partial silent write (ACCESS-04).
"""
from __future__ import annotations

import argparse
import datetime as dt
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any, cast

import psycopg

from engine.config import Settings, load_settings
from engine.etl import db, run_log
from engine.etl.idx_sources import fetch_stock_summary, rows_for_tickers, summary_records
from engine.etl.run_log import RunStatus
from engine.ingest.idx_fetch import CurlCffiFetcher, Fetcher, pace
from engine.ingest.result import StaleData
from engine.schema.tracked_universe import load_tracked_universe

SOURCE = "IDX_GETSTOCKSUMMARY"
ETL_SOURCE = "ohlcv_flow"  # etl_run_log.source

OHLCV_COLUMNS = (
    "ticker",
    "ts",
    "open",
    "high",
    "low",
    "close",
    "prev_close",
    "volume",
    "value",
    "frequency",
    "listed_shares",
    "source",
    "as_of",
)
FLOW_COLUMNS = ("ticker", "ts", "foreign_buy", "foreign_sell", "source", "as_of")


def _num(value: object) -> Decimal | None:
    """Tolerant numeric coercion. Strips ',' and surrounding whitespace; returns None for
    None, '', '-', or anything that still fails to parse -- never raises."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, int | float):
        try:
            return Decimal(str(value))
        except InvalidOperation:
            return None
    if isinstance(value, str):
        cleaned = value.replace(",", "").strip()
        if cleaned in ("", "-"):
            return None
        try:
            return Decimal(cleaned)
        except InvalidOperation:
            return None
    return None


def _int(value: object) -> int | None:
    num = _num(value)
    if num is None:
        return None
    try:
        return int(num)
    except (ValueError, OverflowError):
        return None


def _ticker(record: Mapping[str, object]) -> str | None:
    code = record.get("StockCode")
    if not isinstance(code, str):
        return None
    normalized = code.strip().upper()
    return normalized or None


def to_ohlcv_row(
    record: Mapping[str, object], *, ts: dt.date, as_of: dt.date
) -> dict[str, object] | None:
    """Map one GetStockSummary record to an `ohlcv` insert row. Total: any malformed shape
    returns None rather than raising. A record with Close 0/None is a non-traded/suspended
    bar -- a gap, not a zero-price bar -- and also returns None so the caller records it as
    missing rather than writing a false zero row."""
    ticker = _ticker(record)
    if ticker is None:
        return None

    close = _num(record.get("Close"))
    if close is None or close == 0:
        return None

    open_price = _num(record.get("OpenPrice"))
    high = _num(record.get("High"))
    low = _num(record.get("Low"))
    volume = _int(record.get("Volume"))
    value = _int(record.get("Value"))
    if open_price is None or high is None or low is None or volume is None or value is None:
        return None

    row: dict[str, object] = {
        "ticker": ticker,
        "ts": ts,
        "open": open_price,
        "high": high,
        "low": low,
        "close": close,
        "prev_close": _num(record.get("Previous")),
        "volume": volume,
        "value": value,
        "frequency": _int(record.get("Frequency")),
        "listed_shares": _int(record.get("ListedShares")),
        "source": SOURCE,
        "as_of": as_of,
    }
    return row


def to_flow_row(
    record: Mapping[str, object], *, ts: dt.date, as_of: dt.date
) -> dict[str, object] | None:
    """Map one GetStockSummary record to a `flow` insert row. `foreign_net` is never computed
    here -- it is a GENERATED column in SQL (infra/schema.sql)."""
    ticker = _ticker(record)
    if ticker is None:
        return None

    return {
        "ticker": ticker,
        "ts": ts,
        "foreign_buy": _int(record.get("ForeignBuy")),
        "foreign_sell": _int(record.get("ForeignSell")),
        "source": SOURCE,
        "as_of": as_of,
    }


@dataclass(frozen=True)
class RunOutcome:
    day: dt.date
    status: str  # 'OK' | 'PARTIAL' | 'STALE' | 'SKIPPED'
    ohlcv_rows: int
    flow_rows: int
    missing: tuple[str, ...]
    reason: str | None


def run_for_date(
    conn: psycopg.Connection[Any],
    fetcher: Fetcher,
    day: dt.date,
    *,
    tickers: Sequence[str],
    as_of: dt.date,
    force: bool = False,
) -> RunOutcome:
    """One trading date, DATA-17-gated by etl_run_log(source='ohlcv_flow', run_key=day).

    - Already OK and not force: zero fetches, status='SKIPPED'.
    - Degraded feed (StaleData, e.g. a Cloudflare challenge mid-backfill): zero upserts,
      status='STALE', never raises -- this is the expected ACCESS-04 path, not exceptional.
    - Otherwise: upsert ohlcv/flow for every tracked ticker present with a valid bar;
      status='OK' when every tracked ticker produced a row, 'PARTIAL' otherwise, with the
      missing ticker codes recorded in the run_log detail -- a missing ticker is a recorded
      gap, never a zero row.
    """
    run_key = day.isoformat()
    with run_log.run(conn, source=ETL_SOURCE, run_key=run_key, skip_if_done=not force) as handle:
        if handle.skipped:
            return RunOutcome(
                day=day, status="SKIPPED", ohlcv_rows=0, flow_rows=0, missing=(), reason=None
            )

        result = fetch_stock_summary(fetcher, day)
        if isinstance(result, StaleData):
            handle.mark_stale(result.reason)
            return RunOutcome(
                day=day,
                status="STALE",
                ohlcv_rows=0,
                flow_rows=0,
                missing=(),
                reason=result.reason,
            )

        records = rows_for_tickers(summary_records(result.data), tickers)

        ohlcv_rows: list[dict[str, object]] = []
        flow_rows: list[dict[str, object]] = []
        missing: list[str] = []
        for ticker in tickers:
            normalized = ticker.strip().upper()
            record = records.get(normalized)
            if record is None:
                missing.append(normalized)
                continue
            ohlcv_row = to_ohlcv_row(record, ts=day, as_of=as_of)
            if ohlcv_row is None:
                missing.append(normalized)
                continue
            ohlcv_rows.append(ohlcv_row)
            flow_row = to_flow_row(record, ts=day, as_of=as_of)
            if flow_row is not None:
                flow_rows.append(flow_row)

        written_ohlcv = db.upsert_many(
            conn,
            table="ohlcv",
            columns=list(OHLCV_COLUMNS),
            conflict_key=("ticker", "ts"),
            rows=ohlcv_rows,
        )
        written_flow = db.upsert_many(
            conn,
            table="flow",
            columns=list(FLOW_COLUMNS),
            conflict_key=("ticker", "ts"),
            rows=flow_rows,
        )

        status: RunStatus = "PARTIAL" if missing else "OK"
        handle.status = status
        handle.rows_written = written_ohlcv + written_flow
        handle.detail = {"missing": missing} if missing else None

        return RunOutcome(
            day=day,
            status=status,
            ohlcv_rows=written_ohlcv,
            flow_rows=written_flow,
            missing=tuple(missing),
            reason=None,
        )


def backfill(
    conn: psycopg.Connection[Any],
    fetcher: Fetcher,
    *,
    start: dt.date,
    end: dt.date,
    tickers: Sequence[str],
    as_of: dt.date,
    sleep: Callable[[float], None] | None = None,
    force: bool = False,
) -> list[RunOutcome]:
    """Walk dates from `end` backwards to `start` inclusive, calling run_for_date and pacing
    between FETCHED dates only -- a SKIPPED date costs no request and no sleep. Ctrl-C safe:
    each date's run_log row commits before the next date begins (run_log.run's own
    start_run/finish_run boundary), so re-running with the same range resumes correctly."""
    dates: list[dt.date] = []
    current = end
    while current >= start:
        dates.append(current)
        current -= dt.timedelta(days=1)

    resolved_sleep = sleep if sleep is not None else SLEEP
    outcomes: list[RunOutcome] = []
    last_index = len(dates) - 1
    for index, day in enumerate(dates):
        outcome = run_for_date(conn, fetcher, day, tickers=tickers, as_of=as_of, force=force)
        outcomes.append(outcome)
        if outcome.status != "SKIPPED" and index < last_index:
            pace(sleep=resolved_sleep)
    return outcomes


def _default_fetcher_factory(settings: Settings) -> Fetcher:
    return CurlCffiFetcher(base_url=settings.base_url)


# Module-level seams the test suite monkeypatches -- no network access and no real wall-clock
# sleep offline. Callers read these through the module attribute, never a bound local, so a
# monkeypatch after import still takes effect (matches scripts/spike_idx_access.py).
FETCHER_FACTORY: Callable[[Settings], Fetcher] = _default_fetcher_factory
SLEEP: Callable[[float], None] = time.sleep


class _DryRunCursor:
    def __enter__(self) -> _DryRunCursor:
        return self

    def __exit__(self, *exc_info: object) -> None:
        return None

    def executemany(self, sql: str, params_seq: Sequence[Mapping[str, object]]) -> None:
        return None


class _DryRunResult:
    def fetchone(self) -> None:
        return None


class _DryRunConnection:
    """In-memory stand-in used only by `main --dry-run`. Never persists, never requires a
    real DSN: `already_done` always sees no row (so a dry run never skips), and every upsert
    executes against a cursor that discards its rows. Lets --dry-run exercise the full
    fetch/transform pipeline without a live Postgres or a configured .env."""

    def cursor(self) -> _DryRunCursor:
        return _DryRunCursor()

    def execute(self, sql: str, params: Mapping[str, object] | None = None) -> _DryRunResult:
        return _DryRunResult()


def _parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="ohlcv_flow.py",
        description=(
            "DATA-01/02/03: resumable, idempotent OHLCV + turnover/frequency + foreign-flow "
            "backfill against IDX GetStockSummary, one call per trading date."
        ),
    )
    parser.add_argument(
        "--start", type=str, default=None, help="YYYY-MM-DD, default: --end minus 5 years"
    )
    parser.add_argument("--end", type=str, default=None, help="YYYY-MM-DD, default: today")
    parser.add_argument(
        "--force", action="store_true", help="re-fetch and re-upsert even if already OK"
    )
    parser.add_argument(
        "--tickers",
        type=str,
        default=None,
        help="comma-separated ticker codes, default: universe/tracked.yml",
    )
    parser.add_argument(
        "--dsn", type=str, default=None, help="Postgres DSN, default: IDX_POSTGRES_DSN"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="offline: use the injected fetcher factory and an in-memory connection, "
        "no real DB or .env required",
    )
    return parser.parse_args(argv)


def _tally(outcomes: Sequence[RunOutcome]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for outcome in outcomes:
        counts[outcome.status] = counts.get(outcome.status, 0) + 1
    return counts


def _print_outcomes(outcomes: Sequence[RunOutcome]) -> None:
    for outcome in outcomes:
        print(
            f"{outcome.day.isoformat()} {outcome.status} "
            f"ohlcv={outcome.ohlcv_rows} flow={outcome.flow_rows} missing={list(outcome.missing)}"
        )
    print(f"TALLY: {_tally(outcomes)}")


def main(argv: list[str]) -> int:
    args = _parse_args(argv[1:])

    end = dt.date.fromisoformat(args.end) if args.end else dt.date.today()
    start = dt.date.fromisoformat(args.start) if args.start else end - dt.timedelta(days=5 * 365)

    tickers: tuple[str, ...]
    if args.tickers:
        tickers = tuple(t.strip().upper() for t in args.tickers.split(","))
    else:
        tickers = load_tracked_universe().codes()

    if args.dry_run:
        settings = Settings(egress_label="dry-run")
        fetcher = FETCHER_FACTORY(settings)
        conn = cast("psycopg.Connection[Any]", _DryRunConnection())
        outcomes = backfill(
            conn,
            fetcher,
            start=start,
            end=end,
            tickers=tickers,
            as_of=end,
            sleep=SLEEP,
            force=args.force,
        )
        _print_outcomes(outcomes)
        return 0

    settings = load_settings()
    fetcher = FETCHER_FACTORY(settings)
    with db.connect(args.dsn) as conn:
        outcomes = backfill(
            conn,
            fetcher,
            start=start,
            end=end,
            tickers=tickers,
            as_of=end,
            sleep=SLEEP,
            force=args.force,
        )
    _print_outcomes(outcomes)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
