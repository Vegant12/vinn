"""scripts/backfill_phase3.py -- Phase 3 close-out. DATA-01/DATA-16/DATA-17.

The one command that turns eight independent ETL modules into a data plane: runs every
Phase 3 source in dependency order, survives a dead feed, and reports coverage against the
trading-day oracle (never a weekday calculation -- DATA-08).

Usage:
    uv run python scripts/backfill_phase3.py [--start YYYY-MM-DD] [--end YYYY-MM-DD]
        [--tickers BBCA,BBRI,...] [--only STAGE ...] [--skip STAGE ...]
        [--dry-run] [--coverage-only] [--dsn DSN] [--log PATH]

    --start/--end   default to a 5-year window ending today (the backfill scale this phase
                    targets). Interpreted per-stage: as day bounds for daily jobs, month
                    bounds for monthly jobs, year bounds for filing-year jobs.
    --only STAGE    run only this stage (repeatable). Other stages are not attempted at all
                    (not even logged) -- resumability across invocations comes from each
                    module's own etl_run_log gate, not from running every stage every time.
    --skip STAGE    skip this stage (repeatable).
    --dry-run       print the plan and a paced-request estimate per stage. Issues no network
                    request and requires no .env / live database.
    --coverage-only print the coverage report against the live database and exit -- runs no
                    stage.

Resumability: every stage's own module gates on (source, run_key) in etl_run_log
(engine/etl/run_log.py) -- rerunning this script after an interruption or a partial prior run
re-issues no request for work already marked OK. This script's own JSONL log
(.planning/phases/03-market-data-ingestion/backfill-log.jsonl) is the human-readable
narrative of stage-level attempts, flushed per line so Ctrl-C mid-stage leaves a readable
record; it is not itself the resumability mechanism.

A stage that raises is recorded FAILED and the orchestrator CONTINUES to every stage that does
not (transitively) depend on it, then exits non-zero. A stage whose declared dependency FAILED
*within this invocation* is skipped with reason 'dependency_incomplete' -- a dependency that
simply was not selected this run (via --only) is assumed already satisfied by a prior run and
does not block anything (T-03-70).
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
import time
from collections.abc import Callable, Sequence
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
DEFAULT_LOG = Path(".planning/phases/03-market-data-ingestion/backfill-log.jsonl")


@dataclass(frozen=True)
class Stage:
    """One ETL source. `needs` are the OTHER stage names that must have completed OK/PARTIAL
    in THIS invocation before this stage runs -- a dependency not selected this run (e.g. via
    --only) is assumed already satisfied by an earlier invocation and never blocks anything."""

    name: str
    needs: tuple[str, ...] = ()


# Declared in an order that already satisfies every `needs` edge below -- ihsg first (the
# trading-day oracle everything else's date walk should respect, even though nothing has a
# hard `needs` on it), ticker_flags/corporate_actions after announcements, reconcile last
# (it compares what ohlcv_flow loaded).
STAGES: tuple[Stage, ...] = (
    Stage("ihsg", needs=()),
    Stage("ohlcv_flow", needs=()),
    Stage("announcements", needs=()),
    Stage("ticker_flags", needs=("announcements",)),
    Stage("ownership", needs=()),
    Stage("macro", needs=()),
    Stage("financials", needs=()),
    Stage("corporate_actions", needs=("announcements",)),
    Stage("reconcile", needs=("ohlcv_flow",)),
)
STAGE_NAMES: tuple[str, ...] = tuple(stage.name for stage in STAGES)


@dataclass
class StageContext:
    """Everything a per-stage runner needs. `conn`/`settings` are unused by `estimate_requests`
    (the --dry-run path), so a --dry-run StageContext can carry placeholder values for both."""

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
# Per-stage runners -- each invokes its module's backfill()/run_*() with the right arguments.
# Kept in a name-keyed dict (STAGE_RUNNERS), not inline on Stage, so tests can monkeypatch a
# single entry with a fake without touching the frozen STAGES tuple.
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


def _stage_ownership(ctx: StageContext) -> list[Any]:
    from engine.etl import ownership

    fetcher = ownership.FETCHER_FACTORY(ctx.settings)
    return ownership.backfill(
        ctx.conn,
        fetcher,
        start_year_month=f"{ctx.start.year:04d}-{ctx.start.month:02d}",
        end_year_month=f"{ctx.end.year:04d}-{ctx.end.month:02d}",
        tickers=ctx.tickers,
        as_of=ctx.as_of,
        raw_dir=ctx.raw_dir,
        sleep=ctx.sleep,
    )


def _stage_macro(ctx: StageContext) -> list[Any]:
    from engine.etl import macro
    from engine.ingest.httpx_fetch import HttpxFetcher

    fetcher = HttpxFetcher(base_url=macro.BI_BASE_URL)
    usdidr_outcome = macro.run_usdidr(
        ctx.conn, fetcher, start=ctx.start, end=ctx.end, as_of=ctx.as_of
    )
    bi_rate_outcome = macro.run_bi_rate(ctx.conn, fetcher, as_of=ctx.as_of)
    return [usdidr_outcome, bi_rate_outcome]


def _stage_financials(ctx: StageContext) -> list[Any]:
    from engine.etl import financials

    fetcher = financials.FETCHER_FACTORY(ctx.settings)
    years = list(range(ctx.start.year, ctx.end.year + 1))
    return financials.backfill(
        ctx.conn,
        fetcher,
        tickers=ctx.tickers,
        years=years,
        periodes=financials.PERIODES,
        as_of=ctx.as_of,
        raw_dir=ctx.raw_dir,
        sleep=ctx.sleep,
    )


def _stage_corporate_actions(ctx: StageContext) -> list[Any]:
    from engine.etl import corporate_actions

    fetcher = corporate_actions.FETCHER_FACTORY(ctx.settings)
    return corporate_actions.backfill(
        ctx.conn,
        fetcher,
        tickers=ctx.tickers,
        start=ctx.start,
        end=ctx.end,
        as_of=ctx.as_of,
        raw_dir=ctx.raw_dir,
        sleep=ctx.sleep,
    )


def _stage_reconcile(ctx: StageContext) -> list[Any]:
    from engine.etl import reconcile

    return reconcile.backfill(
        ctx.conn,
        tickers=ctx.tickers,
        start=ctx.start,
        end=ctx.end,
        sleep=ctx.sleep,
    )


STAGE_RUNNERS: dict[str, Callable[[StageContext], list[Any]]] = {
    "ihsg": _stage_ihsg,
    "ohlcv_flow": _stage_ohlcv_flow,
    "announcements": _stage_announcements,
    "ticker_flags": _stage_ticker_flags,
    "ownership": _stage_ownership,
    "macro": _stage_macro,
    "financials": _stage_financials,
    "corporate_actions": _stage_corporate_actions,
    "reconcile": _stage_reconcile,
}


# ---------------------------------------------------------------------------------------
# --dry-run estimation. Deliberately conservative (assumes nothing is already loaded) --
# the true remaining request count also depends on etl_run_log state, which --dry-run never
# connects to a database to see.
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
    """Rough per-stage request-count estimate for --dry-run's wall-clock line."""
    if stage_name == "ihsg":
        return _months_between(ctx.start, ctx.end)
    if stage_name in ("ohlcv_flow", "ticker_flags"):
        return _weekdays(ctx.start, ctx.end)
    if stage_name == "announcements":
        span_days = (ctx.end - ctx.start).days + 1
        return max(1, -(-span_days // 30))  # ceil(span_days / 30)
    if stage_name == "ownership":
        return _months_between(ctx.start, ctx.end)
    if stage_name == "macro":
        return 2  # usdidr (1 call) + bi_rate (a handful of paged posts, treated as 1 unit)
    if stage_name == "financials":
        years = max(1, ctx.end.year - ctx.start.year + 1)
        return len(ctx.tickers) * years * 4  # audit + tw1 + tw2 + tw3
    if stage_name in ("corporate_actions", "reconcile"):
        return len(ctx.tickers)
    return 0


# Stages paced by engine.ingest.httpx_fetch.pace_httpx() (0.5-1.5s) rather than
# engine.ingest.idx_fetch.pace() (2-5s) -- ihsg/ownership/macro/announcements all fetch
# through HttpxFetcher-backed or BI-hosted paths (see each module's `_default_fetcher_factory`).
_HTTPX_PACED_STAGES = frozenset({"ihsg", "ownership", "macro", "announcements"})


def estimate_minutes(stage_name: str, requests: int) -> float:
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
# Outcome normalization -- every ETL module's own RunOutcome dataclass is shaped differently
# (different field names for the row count: rows_written / rows / ohlcv_rows+flow_rows /
# compared), but every one carries `.status`. This is the seam that lets one orchestrator
# summarize all nine without a shared base class across modules that predate this plan.
# ---------------------------------------------------------------------------------------


def _rows_of(outcome: object) -> int:
    if hasattr(outcome, "rows_written"):
        return int(outcome.rows_written)  # type: ignore[attr-defined]
    if hasattr(outcome, "ohlcv_rows") and hasattr(outcome, "flow_rows"):
        return int(outcome.ohlcv_rows) + int(outcome.flow_rows)  # type: ignore[attr-defined]
    if hasattr(outcome, "rows"):
        return int(outcome.rows)  # type: ignore[attr-defined]
    if hasattr(outcome, "compared"):
        return int(outcome.compared)  # type: ignore[attr-defined]
    return 0


def _summarize(outcomes: Sequence[object]) -> tuple[str, int]:
    """Collapse a stage's list of per-call outcomes into one stage-level status + row total.
    A stage that raised never reaches here (run_stage's try/except records FAILED directly
    without calling this). OK only when every individual outcome is OK/SKIPPED; any
    STALE/PARTIAL degrades the stage to PARTIAL rather than being silently reported OK
    (T-03-71 -- claiming a loaded plane that is not loaded)."""
    if not outcomes:
        return "OK", 0
    total_rows = sum(_rows_of(outcome) for outcome in outcomes)
    statuses = {getattr(outcome, "status", "UNKNOWN") for outcome in outcomes}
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

    runner = STAGE_RUNNERS[stage.name]
    t0 = time.monotonic()
    try:
        results = runner(ctx)
    except Exception as exc:  # noqa: BLE001 -- one dead feed must not kill the other eight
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
    """Run `stages` in the given order (assumed already topologically valid -- STAGES is),
    appending one flushed JSONL line per attempt to `log_path`. Ctrl-C safe: each stage's
    line is written and flushed before the next stage begins."""
    completed: dict[str, str] = {}
    outcomes: list[StageOutcome] = []
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("a", encoding="utf-8", newline="\n") as log_fh:
        for stage in stages:
            outcome = run_stage(stage, ctx, completed, log_fh)
            outcomes.append(outcome)
    return outcomes, completed


# ---------------------------------------------------------------------------------------
# coverage_report -- "is it loaded?" answered against the trading_days oracle, never a
# weekday calculation (DATA-08).
# ---------------------------------------------------------------------------------------

_MISSING_DAY_TABLES = ("ohlcv", "flow", "ticker_flags")


def _missing_trading_days(
    conn: psycopg.Connection[Any], *, ticker: str, table: str, start: dt.date, end: dt.date
) -> int:
    """Count trading days in [start, end] with no row for `ticker` in `table`, computed
    against the trading_days VIEW -- never a weekday calculation. `table` is checked against
    a fixed whitelist (never a caller-supplied string reaching SQL text unchecked, matching
    engine/etl/db.py's identifier discipline) before being interpolated."""
    if table not in _MISSING_DAY_TABLES:
        raise ValueError(f"unexpected table for missing-day count: {table!r}")
    row = conn.execute(
        f"SELECT count(*) FROM trading_days td WHERE td.ts BETWEEN %(start)s AND %(end)s "
        f"AND NOT EXISTS "
        f"(SELECT 1 FROM {table} t WHERE t.ticker = %(ticker)s AND t.ts = td.ts)",
        {"start": start, "end": end, "ticker": ticker},
    ).fetchone()
    return int(row[0]) if row else 0


def coverage_report(conn: psycopg.Connection[Any], *, tickers: Sequence[str]) -> list[str]:
    """One line per (source, ticker-or-series): earliest ts, latest ts, row count, and (for
    the three daily per-ticker tables) the count of trading days in that loaded range with NO
    row for that ticker -- the missing-day count, computed against trading_days, is the number
    that actually matters (T-03-71). Also reports etl_run_log status counts and the count of
    announcements below the retention floor (expected: zero, by design -- DATA-14)."""
    lines: list[str] = []

    ihsg_row = conn.execute("SELECT min(ts), max(ts), count(*) FROM trading_days").fetchone()
    if ihsg_row and ihsg_row[2]:
        lines.append(f"ihsg: {ihsg_row[0]}..{ihsg_row[1]} rows={ihsg_row[2]}")
    else:
        lines.append("ihsg: NO ROWS")

    for ticker in tickers:
        ohlcv_row = conn.execute(
            "SELECT min(ts), max(ts), count(*) FROM ohlcv WHERE ticker = %(t)s", {"t": ticker}
        ).fetchone()
        if ohlcv_row and ohlcv_row[2]:
            missing = 0
            if ihsg_row and ihsg_row[2]:
                missing = _missing_trading_days(
                    conn, ticker=ticker, table="ohlcv", start=ohlcv_row[0], end=ohlcv_row[1]
                )
            lines.append(
                f"ohlcv[{ticker}]: {ohlcv_row[0]}..{ohlcv_row[1]} rows={ohlcv_row[2]} "
                f"missing_trading_days={missing}"
            )
        else:
            lines.append(f"ohlcv[{ticker}]: NO ROWS")

        flow_row = conn.execute(
            "SELECT min(ts), max(ts), count(*) FROM flow WHERE ticker = %(t)s", {"t": ticker}
        ).fetchone()
        if flow_row and flow_row[2]:
            lines.append(f"flow[{ticker}]: {flow_row[0]}..{flow_row[1]} rows={flow_row[2]}")
        else:
            lines.append(f"flow[{ticker}]: NO ROWS")

        flags_row = conn.execute(
            "SELECT min(ts), max(ts), count(*) FROM ticker_flags WHERE ticker = %(t)s",
            {"t": ticker},
        ).fetchone()
        if flags_row and flags_row[2]:
            lines.append(
                f"ticker_flags[{ticker}]: {flags_row[0]}..{flags_row[1]} rows={flags_row[2]}"
            )
        else:
            lines.append(f"ticker_flags[{ticker}]: NO ROWS")

        ownership_row = conn.execute(
            "SELECT min(period), max(period), count(*) FROM ownership WHERE ticker = %(t)s",
            {"t": ticker},
        ).fetchone()
        if ownership_row and ownership_row[2]:
            lines.append(
                f"ownership[{ticker}]: {ownership_row[0]}..{ownership_row[1]} "
                f"rows={ownership_row[2]}"
            )
        else:
            lines.append(f"ownership[{ticker}]: NO ROWS")

        financials_count = conn.execute(
            "SELECT count(*) FROM financials WHERE ticker = %(t)s", {"t": ticker}
        ).fetchone()
        lines.append(f"financials[{ticker}]: rows={financials_count[0] if financials_count else 0}")

        ca_count = conn.execute(
            "SELECT count(*) FROM corporate_actions WHERE ticker = %(t)s", {"t": ticker}
        ).fetchone()
        lines.append(f"corporate_actions[{ticker}]: rows={ca_count[0] if ca_count else 0}")

    macro_rows = conn.execute(
        "SELECT series_id, min(ts), max(ts), count(*) FROM macro "
        "GROUP BY series_id ORDER BY series_id"
    ).fetchall()
    if macro_rows:
        for series_id, start, end, count in macro_rows:
            lines.append(f"macro[{series_id}]: {start}..{end} rows={count}")
    else:
        lines.append("macro: NO ROWS")

    ann_total = conn.execute("SELECT count(*) FROM announcements").fetchone()
    ann_below_floor = conn.execute(
        "SELECT count(*) FROM announcements WHERE published_at < %(floor)s",
        {"floor": dt.date(2023, 7, 1)},
    ).fetchone()
    lines.append(
        f"announcements: rows={ann_total[0] if ann_total else 0} "
        f"below_retention_floor={ann_below_floor[0] if ann_below_floor else 0} (expected 0)"
    )

    status_rows = conn.execute(
        "SELECT status, count(*) FROM etl_run_log GROUP BY status ORDER BY status"
    ).fetchall()
    tally = {status: count for status, count in status_rows}
    lines.append(f"etl_run_log: {tally}")

    return lines


# ---------------------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------------------


def _parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="backfill_phase3.py",
        description=(
            "Phase 3 close-out: run every ETL stage in dependency order, resumably, and "
            "report coverage against the trading-day oracle (DATA-01/16/17)."
        ),
    )
    parser.add_argument(
        "--only",
        action="append",
        default=None,
        metavar="STAGE",
        help=f"run only this stage (repeatable). One of: {', '.join(STAGE_NAMES)}",
    )
    parser.add_argument(
        "--skip",
        action="append",
        default=None,
        metavar="STAGE",
        help="skip this stage (repeatable)",
    )
    parser.add_argument(
        "--start", type=str, default=None, help="YYYY-MM-DD, default: --end minus 5 years"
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
        "--dsn", type=str, default=None, help="Postgres DSN, default: IDX_POSTGRES_DSN"
    )
    parser.add_argument(
        "--log", type=Path, default=DEFAULT_LOG, help="JSONL narrative log path"
    )
    return parser.parse_args(argv)


def _resolve_range(args: argparse.Namespace) -> tuple[dt.date, dt.date]:
    end = dt.date.fromisoformat(args.end) if args.end else dt.date.today()
    start = dt.date.fromisoformat(args.start) if args.start else end - dt.timedelta(days=5 * 365)
    return start, end


def _resolve_tickers(args: argparse.Namespace) -> tuple[str, ...]:
    if args.tickers:
        return tuple(t.strip().upper() for t in args.tickers.split(","))
    return load_tracked_universe().codes()


def _selected_stages(args: argparse.Namespace) -> list[Stage]:
    only = set(args.only) if args.only else None
    skip = set(args.skip) if args.skip else set()
    for name in (only or set()) | skip:
        if name not in STAGE_NAMES:
            raise SystemExit(f"unknown stage: {name!r} (known: {', '.join(STAGE_NAMES)})")
    return [
        stage
        for stage in STAGES
        if (only is None or stage.name in only) and stage.name not in skip
    ]


def main(argv: list[str]) -> int:
    args = _parse_args(argv[1:])
    start, end = _resolve_range(args)
    tickers = _resolve_tickers(args)
    stages = _selected_stages(args)

    if args.coverage_only:
        with db.connect(args.dsn) as conn:
            for line in coverage_report(conn, tickers=tickers):
                print(line)
        return 0

    if args.dry_run:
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

    settings = load_settings()
    with db.connect(args.dsn) as conn:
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

        print()
        print("COVERAGE REPORT")
        for line in coverage_report(conn, tickers=tickers):
            print(line)

    return 1 if any(outcome.status == "FAILED" for outcome in outcomes) else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
