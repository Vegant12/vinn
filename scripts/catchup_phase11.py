"""scripts/catchup_phase11.py -- Phase 11 D-01/D-02/D-03. The one-time historical catch-up.

Closes the gap between what the database actually holds and today, so the newly-scheduled
daily top-up (scripts/daily_engine.py --ingest, plan 11-01) has something to top UP.

Why this is a separate script and not logic inside the daily orchestrator (D-02): closing an
18-month hole is ~1,250 paced IDX requests, one to two hours of wall clock, and very likely
to be interrupted. The daily job runs unattended at 17:15 WIB and must stay small and fast;
it must never self-detect staleness and launch a multi-hour backfill nobody is watching.

Why --top-up cannot do this (D-01): engine/etl/ihsg.py's VALID_CHART_PERIODS caps the
trailing chart window at "1Y". A gap longer than a year is unreachable from the top-up path
at any period, which is why this script uses the month-range and date-range backfill entry
points instead.

Why the compute stages recompute the WHOLE range (D-03): every historical date the gap
touches needs a correct high_52w/low_52w/adj_factor, not just the most recent ones. A stale
calendar oracle miscounts the trading-day windows for every row in the affected span
(IND-06), and a NULL adj_factor makes engine/compute/adjust.py::adjusted_bars raise rather
than silently defaulting to 1.0.

Resumability: this script owns none of it. Every ETL stage gates on (source, run_key) in
etl_run_log via engine/etl/run_log.py, whose already_done() returns True only for status
'OK' -- so a PARTIAL/FAILED/STALE run_key is retried on the next invocation and a completed
one is a zero-cost no-op. Ctrl-C and re-run is the supported recovery. This script's own
JSONL log is the human-readable narrative of stage attempts, flushed per line; it is not
the resumability mechanism.

Usage:
    uv run python scripts/catchup_phase11.py --coverage-only
    uv run python scripts/catchup_phase11.py --dry-run
    uv run python scripts/catchup_phase11.py
    uv run python scripts/catchup_phase11.py --only ohlcv_flow --only indicators
"""
from __future__ import annotations

import argparse
import datetime as dt
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

import psycopg

from engine.config import Settings
from engine.etl import db
from engine.schema.tracked_universe import load_tracked_universe

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_LOG = Path(".planning/phases/11-schedule-data-compute-pipeline/catchup-log.jsonl")


@dataclass(frozen=True)
class Stage:
    """One catch-up stage. `needs` are the OTHER stage names that must have completed
    OK/PARTIAL in THIS invocation before this stage runs -- a dependency not selected this
    run (e.g. via --only) is assumed already satisfied by an earlier invocation and never
    blocks anything."""

    name: str
    needs: tuple[str, ...] = ()


@dataclass
class StageContext:
    """Everything a per-stage runner needs. `conn`/`settings` are unused by the --dry-run
    path, so a --dry-run StageContext can carry placeholder values for both."""

    conn: psycopg.Connection[Any]
    settings: Settings
    start: dt.date
    end: dt.date
    tickers: tuple[str, ...]
    as_of: dt.date
    raw_dir: Path
    sleep: Callable[[float], None]


@dataclass
class StageOutcome:
    name: str
    status: str  # 'OK' | 'PARTIAL' | 'FAILED' | 'SKIPPED'
    rows_written: int = 0
    reason: str | None = None
    elapsed_s: float = 0.0


# ---------------------------------------------------------------------------------------
# resolve_gap_range -- a pure function, no database.
# ---------------------------------------------------------------------------------------


def resolve_gap_range(
    *,
    oracle_max: dt.date | None,
    first_missing_ohlcv: dt.date | None,
    today: dt.date,
) -> tuple[dt.date, dt.date]:
    """The [start, end] the catch-up must cover, derived from measurement -- never from a
    remembered number. The '18+ months' figure in the integration-checker finding is a
    symptom report, not an input.

    start is the EARLIER of:
      - oracle_max: the last trading day index_daily knows about. Everything after it is
        invisible to calendar.is_trading_day, which is what made the staleness silent.
      - first_missing_ohlcv: the first oracle trading day with no ohlcv row for any tracked
        ticker. Catches an INTERIOR hole -- the case where a single daily run has already
        pulled the oracle up to today while two years of bars are still missing underneath.
    end is always `today`.

    Raises ValueError when both inputs are None: an empty database is a first backfill
    (scripts/backfill_phase3.py), not a catch-up, and silently treating it as a 5-year
    range here would hide that distinction.
    """
    if oracle_max is None and first_missing_ohlcv is None:
        raise ValueError(
            "the database is empty -- oracle_max and first_missing_ohlcv are both None. "
            "This is a first backfill, not a catch-up: use scripts/backfill_phase3.py instead."
        )
    start = min(x for x in (oracle_max, first_missing_ohlcv) if x is not None)
    start = min(start, today)
    return start, today


# ---------------------------------------------------------------------------------------
# measure_coverage / render_coverage -- the coverage report and its plain-text rendering.
# ---------------------------------------------------------------------------------------


def measure_coverage(
    conn: psycopg.Connection[Any], *, tickers: Sequence[str], today: dt.date
) -> dict[str, object]:
    """Run the read-only coverage SQL against the live database and resolve the catch-up
    range from it. Catches resolve_gap_range's ValueError into `resolved_error` rather than
    raising, so --coverage-only still prints a full report against an empty database."""
    trading_days_row = conn.execute(
        "SELECT min(ts), max(ts), count(*) FROM trading_days"
    ).fetchone()
    trading_days = {
        "min": trading_days_row[0] if trading_days_row else None,
        "max": trading_days_row[1] if trading_days_row else None,
        "count": trading_days_row[2] if trading_days_row else 0,
    }

    ohlcv_row = conn.execute("SELECT min(ts), max(ts), count(*) FROM ohlcv").fetchone()
    ohlcv = {
        "min": ohlcv_row[0] if ohlcv_row else None,
        "max": ohlcv_row[1] if ohlcv_row else None,
        "count": ohlcv_row[2] if ohlcv_row else 0,
    }

    ohlcv_adj_null_row = conn.execute(
        "SELECT count(*) FROM ohlcv WHERE adj_factor IS NULL"
    ).fetchone()
    ohlcv_adj_factor_null = int(ohlcv_adj_null_row[0]) if ohlcv_adj_null_row else 0

    indicators_row = conn.execute(
        "SELECT min(ts), max(ts), count(*) FROM indicators"
    ).fetchone()
    indicators = {
        "min": indicators_row[0] if indicators_row else None,
        "max": indicators_row[1] if indicators_row else None,
        "count": indicators_row[2] if indicators_row else 0,
    }

    indicators_52w_null_row = conn.execute(
        "SELECT count(*) FROM indicators WHERE high_52w IS NULL OR low_52w IS NULL"
    ).fetchone()
    indicators_52w_null = int(indicators_52w_null_row[0]) if indicators_52w_null_row else 0

    per_ticker: list[dict[str, object]] = []
    if tickers:
        per_ticker_rows = conn.execute(
            "SELECT ticker, min(ts), max(ts), count(*), "
            "count(*) FILTER (WHERE adj_factor IS NULL) "
            "FROM ohlcv WHERE ticker = ANY(%(tickers)s) GROUP BY ticker ORDER BY ticker",
            {"tickers": list(tickers)},
        ).fetchall()
        for ticker, ts_min, ts_max, count, adj_null in per_ticker_rows:
            per_ticker.append(
                {
                    "ticker": ticker,
                    "min": ts_min,
                    "max": ts_max,
                    "count": count,
                    "adj_factor_null": adj_null,
                }
            )

    first_missing_row = None
    if tickers:
        first_missing_row = conn.execute(
            "SELECT min(td.ts) FROM trading_days td "
            "WHERE NOT EXISTS "
            "(SELECT 1 FROM ohlcv o WHERE o.ticker = ANY(%(tickers)s) AND o.ts = td.ts)",
            {"tickers": list(tickers)},
        ).fetchone()
    first_missing_ohlcv = (
        first_missing_row[0] if first_missing_row and first_missing_row[0] is not None else None
    )

    measured: dict[str, object] = {
        "trading_days": trading_days,
        "ohlcv": ohlcv,
        "ohlcv_adj_factor_null": ohlcv_adj_factor_null,
        "indicators": indicators,
        "indicators_52w_null": indicators_52w_null,
        "per_ticker": per_ticker,
        "first_missing_ohlcv": first_missing_ohlcv,
    }

    try:
        resolved_start, resolved_end = resolve_gap_range(
            oracle_max=cast("dt.date | None", trading_days["max"]),
            first_missing_ohlcv=first_missing_ohlcv,
            today=today,
        )
        measured["resolved_start"] = resolved_start
        measured["resolved_end"] = resolved_end
    except ValueError as exc:
        measured["resolved_error"] = str(exc)

    return measured


def render_coverage(measured: Mapping[str, object]) -> str:
    """A pure function producing the plain-text coverage report. MUST contain the exact line
    prefixes below so the operator procedure and the acceptance criteria can grep them."""
    lines: list[str] = []

    trading_days = cast("Mapping[str, object]", measured["trading_days"])
    lines.append(
        f"trading_days: {trading_days['min']}..{trading_days['max']} "
        f"count={trading_days['count']}"
    )

    ohlcv = cast("Mapping[str, object]", measured["ohlcv"])
    lines.append(f"ohlcv: {ohlcv['min']}..{ohlcv['max']} count={ohlcv['count']}")

    lines.append(f"ohlcv adj_factor NULL: {measured['ohlcv_adj_factor_null']}")

    indicators = cast("Mapping[str, object]", measured["indicators"])
    lines.append(
        f"indicators: {indicators['min']}..{indicators['max']} count={indicators['count']}"
    )

    lines.append(f"indicators high_52w/low_52w NULL: {measured['indicators_52w_null']}")

    lines.append("per-ticker:")
    per_ticker = cast("Sequence[Mapping[str, object]]", measured["per_ticker"])
    for row in per_ticker:
        lines.append(
            f"  {row['ticker']}: {row['min']}..{row['max']} count={row['count']} "
            f"adj_factor_null={row['adj_factor_null']}"
        )

    lines.append(
        f"first oracle trading day with no ohlcv row: {measured['first_missing_ohlcv']}"
    )

    if "resolved_error" in measured:
        lines.append(f"RESOLVED CATCH-UP RANGE: ERROR -- {measured['resolved_error']}")
    else:
        oracle_max = trading_days["max"]
        first_missing = measured["first_missing_ohlcv"]
        lines.append(
            f"RESOLVED CATCH-UP RANGE: {measured['resolved_start']}..{measured['resolved_end']}"
        )
        lines.append(
            f"  (start = oracle_max {oracle_max}; first_missing_ohlcv = {first_missing})"
        )

    return "\n".join(lines)


# ---------------------------------------------------------------------------------------
# CLI skeleton -- Task 2 fills in the stage-running part of main().
# ---------------------------------------------------------------------------------------


def _parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="catchup_phase11.py",
        description=(
            "Phase 11 D-01/D-02/D-03: the one-time historical catch-up that closes the "
            "gap between the database and today, measured rather than assumed."
        ),
    )
    parser.add_argument(
        "--only",
        action="append",
        default=None,
        metavar="STAGE",
        help="run only this stage (repeatable)",
    )
    parser.add_argument(
        "--skip",
        action="append",
        default=None,
        metavar="STAGE",
        help="skip this stage (repeatable)",
    )
    parser.add_argument(
        "--start", type=str, default=None, help="YYYY-MM-DD, default: resolved from measurement"
    )
    parser.add_argument("--end", type=str, default=None, help="YYYY-MM-DD, default: today")
    parser.add_argument(
        "--tickers",
        type=str,
        default=None,
        help="comma-separated ticker codes, default: universe/tracked.yml",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="print the plan and a paced-request estimate per stage; issue nothing",
    )
    parser.add_argument(
        "--coverage-only",
        action="store_true",
        help="print the coverage report against the live database; run no stage",
    )
    parser.add_argument(
        "--force", action="store_true", help="re-run run_keys already recorded OK"
    )
    parser.add_argument(
        "--dsn", type=str, default=None, help="Postgres DSN, default: IDX_POSTGRES_DSN"
    )
    parser.add_argument(
        "--log", type=Path, default=DEFAULT_LOG, help="JSONL narrative log path"
    )
    return parser.parse_args(argv)


def main(argv: list[str]) -> int:
    args = _parse_args(argv[1:])

    if args.coverage_only:
        tickers: tuple[str, ...]
        if args.tickers:
            tickers = tuple(t.strip().upper() for t in args.tickers.split(","))
        else:
            tickers = load_tracked_universe().codes()
        with db.connect(args.dsn) as conn:
            measured = measure_coverage(conn, tickers=tickers, today=dt.date.today())
        print(render_coverage(measured))
        return 0

    # Task 2 fills in the --dry-run and real-run paths.
    raise NotImplementedError("Task 2 implements the run path")


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
