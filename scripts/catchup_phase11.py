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
import json
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

import psycopg

from engine.config import Settings, load_settings
from engine.etl import db
from engine.ingest.httpx_fetch import HTTPX_PACE_MAX_SECONDS, HTTPX_PACE_MIN_SECONDS
from engine.ingest.idx_fetch import PACE_MAX_SECONDS, PACE_MIN_SECONDS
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
# CATCHUP_STAGES -- D-01 names exactly four ETL sources plus D-03's two compute steps.
# Narrower than scripts/backfill_phase3.py's nine stages, deliberately.
# ---------------------------------------------------------------------------------------

CATCHUP_STAGES: tuple[Stage, ...] = (
    # ihsg first: it IS the trading-day oracle. calendar.is_trading_day raises
    # CalendarRangeError past index_daily's max, and engine/compute/indicators.py counts its
    # rolling windows from trading_days (IND-06) -- so a stale oracle silently corrupts every
    # window in the affected span, not just the recent ones.
    Stage("ihsg", needs=()),
    Stage("ohlcv_flow", needs=()),
    Stage("ticker_flags", needs=()),
    Stage("announcements", needs=()),
    # adjust after ohlcv_flow: every bar ohlcv_flow just inserted has adj_factor NULL.
    Stage("adjust", needs=("ohlcv_flow",)),
    # indicators LAST: compute_indicators reads adjusted_bars(), which RAISES
    # AdjustmentError on a NULL adj_factor, and trading_days_between() from the oracle.
    Stage("indicators", needs=("ihsg", "ohlcv_flow", "adjust")),
)

# Not here, deliberately:
#   reconcile          -- a DATA-18 cross-check, not a source of record; nothing downstream
#                         reads it, and re-running two years of yfinance windows buys nothing
#   corporate_actions  -- outside D-01's named set. adjust reads corporate_actions, so if the
#                         CA table itself is stale the adjustment will be stale too; that is a
#                         known limit recorded in RUNBOOK, not silently expanded scope here
#   ownership / macro / financials -- Phase 3 stages, not part of this gap

CATCHUP_STAGE_NAMES: tuple[str, ...] = tuple(stage.name for stage in CATCHUP_STAGES)


# ---------------------------------------------------------------------------------------
# Per-stage runners -- each invokes its module's backfill()/write_*() with the right
# arguments. Kept in a name-keyed dict (CATCHUP_STAGE_RUNNERS), not inline on Stage, so
# tests can monkeypatch a single entry with a fake without touching the frozen tuple.
# ---------------------------------------------------------------------------------------


def _stage_ihsg(ctx: StageContext) -> list[Any]:
    from engine.etl import ihsg

    fetcher = ihsg.FETCHER_FACTORY(ctx.settings)
    return ihsg.backfill(
        ctx.conn,
        fetcher,
        start_year_month=(ctx.start.year, ctx.start.month),
        end_year_month=(ctx.end.year, ctx.end.month),
        as_of=ctx.as_of,
        sleep=ctx.sleep,
    )


def _stage_ohlcv_flow(ctx: StageContext) -> list[Any]:
    from engine.etl import ohlcv_flow

    fetcher = ohlcv_flow.FETCHER_FACTORY(ctx.settings)
    return ohlcv_flow.backfill(
        ctx.conn,
        fetcher,
        start=ctx.start,
        end=ctx.end,
        tickers=ctx.tickers,
        as_of=ctx.as_of,
        sleep=ctx.sleep,
    )


def _stage_announcements(ctx: StageContext) -> list[Any]:
    from engine.etl import announcements

    fetcher = announcements.FETCHER_FACTORY(ctx.settings)
    return announcements.backfill(
        ctx.conn,
        fetcher,
        start=ctx.start,
        end=ctx.end,
        tickers=ctx.tickers,
        as_of=ctx.as_of,
        sleep=ctx.sleep,
    )


def _stage_ticker_flags(ctx: StageContext) -> list[Any]:
    from engine.etl import ticker_flags

    fetcher = ticker_flags.FETCHER_FACTORY(ctx.settings)
    return ticker_flags.backfill(
        ctx.conn,
        fetcher,
        start=ctx.start,
        end=ctx.end,
        tickers=ctx.tickers,
        as_of=ctx.as_of,
        sleep=ctx.sleep,
    )


def _stage_adjust(ctx: StageContext) -> list[Any]:
    """DATA-06/DATA-07. write_adj_factors has NO date range -- it recomputes every ohlcv row
    of a ticker -- so this stage covers the whole history regardless of --start/--end, which
    is exactly what D-03 asks for. One bad ticker must not abort the rest (mirrors
    engine/compute/adjust.py::main's own per-ticker loop)."""
    from engine.compute import adjust

    results: list[Any] = []
    for ticker in ctx.tickers:
        try:
            written = adjust.write_adj_factors(ctx.conn, ticker=ticker)
            results.append({"ticker": ticker, "status": "OK", "rows_written": written})
        except Exception as exc:  # noqa: BLE001 -- one bad ticker must not abort the rest
            results.append(
                {
                    "ticker": ticker,
                    "status": "FAILED",
                    "rows_written": 0,
                    "reason": f"{type(exc).__name__}: {exc}",
                }
            )
    return results


def _stage_indicators(ctx: StageContext) -> list[Any]:
    """IND-01/03/06, D-03. Recomputes over the ticker's FULL ohlcv range clamped to the
    calendar oracle's loaded range -- deliberately wider than [ctx.start, ctx.end].

    A stale oracle does not only leave recent rows missing: engine/compute/indicators.py
    counts its rolling windows from trading_days, so every row whose 52-week or 200-day
    window overlapped the gap was computed against a wrong trading-day list. Recomputing
    only the gap span would leave those wrong. This mirrors what
    `python -m engine.compute.indicators` does with no --start/--end (its private
    _resolve_range), reimplemented here rather than imported -- D-04 forbids refactoring
    the compute modules' CLI surfaces for this phase.
    """
    from engine.compute import indicators
    from engine.etl import calendar

    oracle_start, oracle_end = calendar.loaded_range(ctx.conn)
    results: list[Any] = []
    for ticker in ctx.tickers:
        row = ctx.conn.execute(
            "SELECT min(ts), max(ts) FROM ohlcv WHERE ticker = %(ticker)s",
            {"ticker": ticker},
        ).fetchone()
        if row is None or row[0] is None:
            results.append({"ticker": ticker, "status": "SKIPPED", "reason": "no ohlcv rows"})
            continue
        start = max(row[0], oracle_start)
        end = min(row[1], oracle_end)
        try:
            written = indicators.write_indicators(ctx.conn, ticker=ticker, start=start, end=end)
            results.append(
                {
                    "ticker": ticker,
                    "status": "OK",
                    "rows_written": written,
                    "start": start.isoformat(),
                    "end": end.isoformat(),
                }
            )
        except Exception as exc:  # noqa: BLE001 -- one bad ticker must not abort the rest
            results.append(
                {
                    "ticker": ticker,
                    "status": "FAILED",
                    "rows_written": 0,
                    "reason": f"{type(exc).__name__}: {exc}",
                }
            )
    return results


CATCHUP_STAGE_RUNNERS: dict[str, Callable[[StageContext], list[Any]]] = {
    "ihsg": _stage_ihsg,
    "ohlcv_flow": _stage_ohlcv_flow,
    "ticker_flags": _stage_ticker_flags,
    "announcements": _stage_announcements,
    "adjust": _stage_adjust,
    "indicators": _stage_indicators,
}


# ---------------------------------------------------------------------------------------
# --dry-run estimation. Deliberately conservative (assumes nothing is already loaded) --
# the true remaining request count also depends on etl_run_log state, which --dry-run never
# connects to a database to see. adjust/indicators are local compute -- zero network
# requests, zero estimated wall-clock.
# ---------------------------------------------------------------------------------------


def _weekdays(start: dt.date, end: dt.date) -> int:
    count = 0
    day = start
    while day <= end:
        if day.weekday() < 5:
            count += 1
        day += dt.timedelta(days=1)
    return count


def _months_between(start: dt.date, end: dt.date) -> int:
    return max(1, (end.year - start.year) * 12 + (end.month - start.month) + 1)


def estimate_requests(stage_name: str, ctx: StageContext) -> int:
    """Rough per-stage request-count estimate for --dry-run's wall-clock line. `adjust` and
    `indicators` are local compute over already-loaded rows -- zero network requests."""
    if stage_name == "ihsg":
        return _months_between(ctx.start, ctx.end)
    if stage_name in ("ohlcv_flow", "ticker_flags"):
        return _weekdays(ctx.start, ctx.end)
    if stage_name == "announcements":
        span_days = (ctx.end - ctx.start).days + 1
        return max(1, -(-span_days // 30))  # ceil(span_days / 30)
    if stage_name in ("adjust", "indicators"):
        return 0
    return 0


# Stages paced by engine.ingest.httpx_fetch.pace_httpx() (0.5-1.5s) rather than
# engine.ingest.idx_fetch.pace() (2-5s) -- ihsg/announcements fetch through HttpxFetcher-
# backed paths (see each module's `_default_fetcher_factory`).
_HTTPX_PACED_STAGES = frozenset({"ihsg", "announcements"})


def estimate_minutes(stage_name: str, requests: int) -> float:
    if requests <= 0:
        return 0.0
    if stage_name in _HTTPX_PACED_STAGES:
        avg_seconds = (HTTPX_PACE_MIN_SECONDS + HTTPX_PACE_MAX_SECONDS) / 2
    else:
        avg_seconds = (PACE_MIN_SECONDS + PACE_MAX_SECONDS) / 2
    return requests * avg_seconds / 60


def _print_plan(stages: Sequence[Stage], ctx: StageContext) -> float:
    print(
        f"PLAN: {len(stages)} stage(s), range {ctx.start.isoformat()}..{ctx.end.isoformat()}, "
        f"tickers={list(ctx.tickers)}"
    )
    total_minutes = 0.0
    for stage in stages:
        requests = estimate_requests(stage.name, ctx)
        minutes = estimate_minutes(stage.name, requests)
        total_minutes += minutes
        print(
            f"{stage.name}: needs={list(stage.needs)} est_requests={requests} "
            f"est_wall_clock_minutes~={minutes:.1f}"
        )
    print(f"TOTAL est_wall_clock_minutes~={total_minutes:.1f}")
    return total_minutes


# ---------------------------------------------------------------------------------------
# Outcome normalization -- every module's own RunOutcome-shaped dataclass/dict carries a
# `.status`/`["status"]`, but the row-count field name differs. This seam lets one
# orchestrator summarize all six without a shared base class.
# ---------------------------------------------------------------------------------------


def _rows_of(outcome: object) -> int:
    if isinstance(outcome, Mapping):
        return int(outcome.get("rows_written", 0))
    if hasattr(outcome, "rows_written"):
        return int(outcome.rows_written)  # type: ignore[attr-defined]
    if hasattr(outcome, "ohlcv_rows") and hasattr(outcome, "flow_rows"):
        return int(outcome.ohlcv_rows) + int(outcome.flow_rows)  # type: ignore[attr-defined]
    if hasattr(outcome, "rows"):
        return int(outcome.rows)  # type: ignore[attr-defined]
    return 0


def _status_of(outcome: object) -> str:
    if isinstance(outcome, Mapping):
        return str(outcome.get("status", "UNKNOWN"))
    return str(getattr(outcome, "status", "UNKNOWN"))


def _summarize(outcomes: Sequence[object]) -> tuple[str, int]:
    """Collapse a stage's list of per-call outcomes into one stage-level status + row total.
    A stage that raised never reaches here (run_stage's try/except records FAILED directly
    without calling this). OK only when every individual outcome is OK/SKIPPED; any
    STALE/PARTIAL/FAILED degrades the stage to PARTIAL rather than being silently reported
    OK."""
    if not outcomes:
        return "OK", 0
    total_rows = sum(_rows_of(outcome) for outcome in outcomes)
    statuses = {_status_of(outcome) for outcome in outcomes}
    if statuses <= {"OK", "SKIPPED"}:
        return "OK", total_rows
    return "PARTIAL", total_rows


def _log_outcome(log_fh: Any, outcome: StageOutcome) -> None:
    row = {
        "ts": dt.datetime.now(dt.UTC).isoformat(),
        "stage": outcome.name,
        "status": outcome.status,
        "rows_written": outcome.rows_written,
        "reason": outcome.reason,
        "elapsed_s": round(outcome.elapsed_s, 3),
    }
    log_fh.write(json.dumps(row) + "\n")
    log_fh.flush()
    print(f"{outcome.name}: {outcome.status} rows={outcome.rows_written} reason={outcome.reason}")


def run_stage(
    stage: Stage,
    ctx: StageContext,
    completed: dict[str, str],
    log_fh: Any,
) -> StageOutcome:
    """Run one stage, honouring its declared `needs` against stages ALREADY PROCESSED this
    invocation (`completed`). A dependency absent from `completed` (never selected this run)
    does not block -- it is assumed satisfied by a prior invocation (T-03-70)."""
    for need in stage.needs:
        need_status = completed.get(need)
        if need_status is not None and need_status not in ("OK", "PARTIAL"):
            outcome = StageOutcome(
                name=stage.name, status="SKIPPED", reason="dependency_incomplete"
            )
            _log_outcome(log_fh, outcome)
            completed[stage.name] = outcome.status
            return outcome

    runner = CATCHUP_STAGE_RUNNERS[stage.name]
    t0 = time.monotonic()
    try:
        results = runner(ctx)
    except Exception as exc:  # noqa: BLE001 -- one dead stage must not kill the other five
        elapsed = time.monotonic() - t0
        outcome = StageOutcome(
            name=stage.name,
            status="FAILED",
            reason=f"{type(exc).__name__}: {exc}",
            elapsed_s=elapsed,
        )
        _log_outcome(log_fh, outcome)
        completed[stage.name] = outcome.status
        return outcome

    elapsed = time.monotonic() - t0
    status, rows = _summarize(results)
    outcome = StageOutcome(name=stage.name, status=status, rows_written=rows, elapsed_s=elapsed)
    _log_outcome(log_fh, outcome)
    completed[stage.name] = outcome.status
    return outcome


def run_all(
    stages: Sequence[Stage], ctx: StageContext, log_path: Path
) -> tuple[list[StageOutcome], dict[str, str]]:
    """Run `stages` in the given order (assumed already topologically valid --
    CATCHUP_STAGES is), appending one flushed JSONL line per attempt to `log_path`. Ctrl-C
    safe: each stage's line is written and flushed before the next stage begins."""
    completed: dict[str, str] = {}
    outcomes: list[StageOutcome] = []
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("a", encoding="utf-8", newline="\n") as log_fh:
        for stage in stages:
            outcome = run_stage(stage, ctx, completed, log_fh)
            outcomes.append(outcome)
    return outcomes, completed


# ---------------------------------------------------------------------------------------
# CLI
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
        help=f"run only this stage (repeatable). One of: {', '.join(CATCHUP_STAGE_NAMES)}",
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


def _resolve_tickers(args: argparse.Namespace) -> tuple[str, ...]:
    if args.tickers:
        return tuple(t.strip().upper() for t in args.tickers.split(","))
    return load_tracked_universe().codes()


def _selected_stages(args: argparse.Namespace) -> list[Stage]:
    only = set(args.only) if args.only else None
    skip = set(args.skip) if args.skip else set()
    for name in (only or set()) | skip:
        if name not in CATCHUP_STAGE_NAMES:
            raise SystemExit(
                f"unknown stage: {name!r} (known: {', '.join(CATCHUP_STAGE_NAMES)})"
            )
    return [
        stage
        for stage in CATCHUP_STAGES
        if (only is None or stage.name in only) and stage.name not in skip
    ]


def main(argv: list[str]) -> int:
    args = _parse_args(argv[1:])

    if args.coverage_only:
        tickers = _resolve_tickers(args)
        with db.connect(args.dsn) as conn:
            measured = measure_coverage(conn, tickers=tickers, today=dt.date.today())
        print(render_coverage(measured))
        return 0

    tickers = _resolve_tickers(args)
    stages = _selected_stages(args)

    if args.dry_run and args.start and args.end:
        # Both bounds given explicitly: no measurement needed, so this path issues no
        # request and opens no database connection at all.
        start = dt.date.fromisoformat(args.start)
        end = dt.date.fromisoformat(args.end)
        print(
            f"RESOLVED CATCH-UP RANGE: {start.isoformat()}..{end.isoformat()} "
            "(from --start/--end, no measurement needed)"
        )
        settings = Settings(egress_label="dry-run")
        ctx = StageContext(
            conn=cast("psycopg.Connection[Any]", None),
            settings=settings,
            start=start,
            end=end,
            tickers=tickers,
            as_of=end,
            raw_dir=settings.raw_data_dir,
            sleep=lambda _seconds: None,
        )
        _print_plan(stages, ctx)
        return 0

    # Every other path needs the database: either to resolve start/end from measurement,
    # to run the selected stages, or both.
    settings = Settings(egress_label="dry-run") if args.dry_run else load_settings()
    with db.connect(args.dsn) as conn:
        if args.start and args.end:
            start = dt.date.fromisoformat(args.start)
            end = dt.date.fromisoformat(args.end)
            print(
                f"RESOLVED CATCH-UP RANGE: {start.isoformat()}..{end.isoformat()} "
                "(from --start/--end)"
            )
        else:
            today = dt.date.today()
            measured = measure_coverage(conn, tickers=tickers, today=today)
            if "resolved_error" in measured:
                print(f"RESOLVED CATCH-UP RANGE: ERROR -- {measured['resolved_error']}")
                return 1
            start = (
                dt.date.fromisoformat(args.start)
                if args.start
                else cast("dt.date", measured["resolved_start"])
            )
            end = (
                dt.date.fromisoformat(args.end)
                if args.end
                else cast("dt.date", measured["resolved_end"])
            )
            trading_days = cast("Mapping[str, object]", measured["trading_days"])
            print(
                f"RESOLVED CATCH-UP RANGE: {start.isoformat()}..{end.isoformat()} "
                f"(start = oracle_max {trading_days['max']}; "
                f"first_missing_ohlcv = {measured['first_missing_ohlcv']})"
            )

        if args.dry_run:
            ctx = StageContext(
                conn=conn,
                settings=settings,
                start=start,
                end=end,
                tickers=tickers,
                as_of=end,
                raw_dir=settings.raw_data_dir,
                sleep=lambda _seconds: None,
            )
            _print_plan(stages, ctx)
            return 0

        ctx = StageContext(
            conn=conn,
            settings=settings,
            start=start,
            end=end,
            tickers=tickers,
            as_of=end,
            raw_dir=settings.raw_data_dir,
            sleep=time.sleep,
        )
        _print_plan(stages, ctx)
        outcomes, _completed = run_all(stages, ctx, args.log)

        tally: dict[str, int] = {}
        for outcome in outcomes:
            tally[outcome.status] = tally.get(outcome.status, 0) + 1
        print(f"STAGE TALLY: {tally}")

    print(
        "NEXT: re-run with --coverage-only to confirm the gap is closed, then hand over to "
        "the daily job"
    )
    return 1 if any(outcome.status == "FAILED" for outcome in outcomes) else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
