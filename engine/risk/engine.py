"""engine/risk/engine.py -- RISK-01..06 orchestrator. Turns a date into a complete,
persisted `risk_verdicts` row set: `build_book` assembles the current committed book from
git (`positions/*.md`) plus the database (`indicators`, `ticker_flags`, and -- through
`engine.risk.correlation` -- `ohlcv`), `evaluate_date` runs every check over that book, and
`write_date` makes the result durable.

Mirrors `engine/etl/ticker_flags.py::run_for_date`'s "read several independent sources,
evaluate pure logic per subject, upsert one row per subject, always write something" shape
(05-PATTERNS.md). Unlike the trigger engine (plan 05-06), there is no `trigger_runs`-
equivalent header table: RISK-06 makes PASS itself a written row, so there is no quiet-day
concept to record separately.
"""
from __future__ import annotations

import argparse
import datetime as dt
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import psycopg
from psycopg.types.json import Jsonb

from engine.compute.adjust import AdjustmentError
from engine.etl import calendar, db
from engine.journal.frontmatter_io import read_thesis_file
from engine.risk import limits
from engine.risk.book import BookSnapshot, FlagsSnapshot, TickerRisk
from engine.risk.checks import run_checks
from engine.risk.correlation import correlated_clusters
from engine.risk.grandfather import load_grandfathered
from engine.risk.portfolio import PortfolioValue, load_portfolio_value
from engine.schema.grandfathered import GrandfatheredFile
from engine.schema.position import PositionAdapter, PositionHolding
from engine.schema.risk_verdict import CHECK_IDS, RISK_VERDICT_COLUMNS, RiskVerdictRow

# STATE-04/TRIG-05 precedent (engine/checks/validate_positions.py::DEFAULT_GLOB): the risk
# engine reads positions/*.md directly from a git checkout, never through the journal
# service (TRIG-05's "no journal service present" requirement applies equally here -- a
# risk verdict that could not be computed without a running MCP server would defeat the
# blueprint's Availability constraint the day that server is down).
DEFAULT_HOLDINGS_GLOB = "positions/*.md"


def load_holdings(glob: str = DEFAULT_HOLDINGS_GLOB) -> list[PositionHolding]:
    """Every `status: HOLDING` position under `glob`, sorted by path. A SOLD position is
    read and discarded here (not an error) -- policy/IPS.md's "## Scope": a SOLD position
    contributes nothing to any concentration, sector or top-5 computation.

    `glob` may be relative (resolved against the current working directory, the normal
    case) or absolute (a test pointing at a `tmp_path` fixture repo, mirroring
    05-PATTERNS.md's `test_triggers_git_only.py` "glob rooted at scratch_repo" idiom) --
    CPython 3.13's `Path.glob` rejects an absolute pattern outright (`NotImplementedError:
    Non-relative patterns are unsupported`), so an absolute `glob` is split into its parent
    directory and its final relative component before globbing.
    """
    pattern = Path(glob)
    paths = sorted(pattern.parent.glob(pattern.name)) if pattern.is_absolute() else sorted(
        Path().glob(glob)
    )

    holdings: list[PositionHolding] = []
    for path in paths:
        post = read_thesis_file(path)
        position = PositionAdapter.validate_python(dict(post.metadata))
        if isinstance(position, PositionHolding):
            holdings.append(position)
    return holdings


def _fetch_adtv(
    conn: psycopg.Connection[Any], *, ticker: str, day: dt.date
) -> tuple[int | None, str | None]:
    """adtv20_idr/adtv20_source from the `indicators` table for `day` -- NEVER from
    `position.adtv20_idr` (05-RESEARCH Pitfall 2: that frontmatter field is permanently
    null in v1 with no write path). A missing row yields (None, None), which
    engine.risk.checks.check_liquidity fails closed on."""
    row = conn.execute(
        "SELECT adtv20_idr, adtv20_source FROM indicators "
        "WHERE ticker = %(ticker)s AND ts = %(day)s",
        {"ticker": ticker, "day": day},
    ).fetchone()
    if row is None:
        return None, None
    adtv20_idr, adtv20_source = row
    return (int(adtv20_idr) if adtv20_idr is not None else None, adtv20_source)


def _fetch_flags(
    conn: psycopg.Connection[Any], *, ticker: str, day: dt.date
) -> FlagsSnapshot | None:
    """The ticker_flags row for `day`, or None -- a missing row means no ticker_flags row
    exists for this date, which engine.risk.checks.check_ticker_flag fails closed on per
    RISK-03."""
    row = conn.execute(
        "SELECT ts, uma, suspended, special_notation, full_call_auction, listing_board, "
        "auto_rejection_regime, limit_hit FROM ticker_flags "
        "WHERE ticker = %(ticker)s AND ts = %(day)s",
        {"ticker": ticker, "day": day},
    ).fetchone()
    if row is None:
        return None
    ts, uma, suspended, special_notation, full_call_auction, listing_board, _regime, limit_hit = (
        row
    )
    return FlagsSnapshot(
        ts=ts,
        uma=bool(uma),
        suspended=bool(suspended),
        special_notation=tuple(special_notation or ()),
        full_call_auction=bool(full_call_auction),
        listing_board=listing_board,
        limit_hit=limit_hit,
    )


def build_book(
    conn: psycopg.Connection[Any],
    *,
    day: dt.date,
    holdings: Sequence[PositionHolding] | None = None,
    portfolio: PortfolioValue | None = None,
    grandfathered: GrandfatheredFile | None = None,
    as_of: dt.date | None = None,
    measure_correlation: bool = True,
) -> BookSnapshot:
    """Assemble the current committed book for `day`: HOLDING positions from git, portfolio
    size and grandfather policy from their operator-maintained files, per-ticker adtv20 and
    flags from the database, and (when measured) correlated clusters over the adjusted price
    series.

    `clusters` is `correlated_clusters(...)` when `measure_correlation` and there are at
    least `limits.CORRELATION_MIN_CLUSTER` holdings; `()` when there are fewer (measured,
    and a cluster is arithmetically impossible with fewer than 3 positions); `None` when
    `measure_correlation` is False. An `AdjustmentError` from the correlation query (a NULL
    adj_factor somewhere in the window) also resolves to `None` -- an unadjustable series
    means the correlation was NOT measured, so `run_checks` correctly omits the
    `correlated_cluster` row rather than claiming a PASS (T-05-41).
    """
    resolved_holdings = list(holdings) if holdings is not None else load_holdings()
    resolved_portfolio = portfolio if portfolio is not None else load_portfolio_value()
    resolved_grandfathered = (
        grandfathered if grandfathered is not None else load_grandfathered()
    )
    resolved_as_of = as_of if as_of is not None else day

    tickers: list[TickerRisk] = []
    for position in resolved_holdings:
        adtv20_idr, adtv20_source = _fetch_adtv(conn, ticker=position.ticker, day=day)
        flags = _fetch_flags(conn, ticker=position.ticker, day=day)
        tickers.append(
            TickerRisk(
                position=position,
                adtv20_idr=adtv20_idr,
                adtv20_source=adtv20_source,
                flags=flags,
            )
        )

    clusters: tuple[tuple[str, ...], ...] | None
    if not measure_correlation:
        clusters = None
    elif len(resolved_holdings) < limits.CORRELATION_MIN_CLUSTER:
        clusters = ()
    else:
        try:
            clusters = correlated_clusters(
                conn,
                tickers=[position.ticker for position in resolved_holdings],
                day=day,
            )
        except AdjustmentError:
            clusters = None

    return BookSnapshot(
        day=day,
        as_of=resolved_as_of,
        portfolio=resolved_portfolio,
        tickers=tuple(tickers),
        grandfathered=resolved_grandfathered,
        clusters=clusters,
    )


def evaluate_date(
    conn: psycopg.Connection[Any],
    *,
    day: dt.date,
    holdings: Sequence[PositionHolding] | None = None,
    portfolio: PortfolioValue | None = None,
    grandfathered: GrandfatheredFile | None = None,
    as_of: dt.date | None = None,
    measure_correlation: bool = True,
) -> tuple[RiskVerdictRow, ...]:
    """Raises ValueError naming the date when calendar.is_trading_day(conn, day) is False."""
    if not calendar.is_trading_day(conn, day):
        raise ValueError(f"{day.isoformat()} is not a trading day")
    book = build_book(
        conn,
        day=day,
        holdings=holdings,
        portfolio=portfolio,
        grandfathered=grandfathered,
        as_of=as_of,
        measure_correlation=measure_correlation,
    )
    return run_checks(book)


def write_date(
    conn: psycopg.Connection[Any],
    *,
    day: dt.date,
    holdings: Sequence[PositionHolding] | None = None,
    portfolio: PortfolioValue | None = None,
    grandfathered: GrandfatheredFile | None = None,
    as_of: dt.date | None = None,
    measure_correlation: bool = True,
) -> tuple[RiskVerdictRow, ...]:
    """Evaluate `day`, then delete every existing `risk_verdicts` row for `day` whose
    `(check_id, subject)` pair is absent from this run's output, then upsert this run's rows
    -- so after this call, `risk_verdicts` for `day` holds EXACTLY this run's output, no
    more and no fewer (OPS-03; T-05-43's rerun-after-sale invariant).

    The DELETE is a single parameterized statement keyed on the composite (check_id,
    subject) pair via `unnest` over two parallel bound arrays, NOT independent `check_id =
    ANY(...) AND subject = ANY(...)` predicates -- the latter would incorrectly spare a
    stale row whose check_id and subject each individually appear somewhere in this run's
    output but never together (e.g. a stale `(liquidity, 'BBCA')` row when this run produced
    `(liquidity, 'BBRI')` and `(ticker_flag, 'BBCA')` separately).

    The DELETE is also scoped to `CHECK_IDS`, so rows for a check id retired from the live
    set are retained history (D-05) and are never deleted by a rerun."""
    rows = evaluate_date(
        conn,
        day=day,
        holdings=holdings,
        portfolio=portfolio,
        grandfathered=grandfathered,
        as_of=as_of,
        measure_correlation=measure_correlation,
    )

    keep_check_ids = [row.check_id for row in rows]
    keep_subjects = [row.subject for row in rows]
    conn.execute(
        "DELETE FROM risk_verdicts WHERE ts = %(day)s "
        "AND check_id = ANY(%(live)s::text[]) AND NOT EXISTS ("
        "SELECT 1 FROM unnest(%(keep_check_ids)s::text[], %(keep_subjects)s::text[]) "
        "AS keep(check_id, subject) "
        "WHERE keep.check_id = risk_verdicts.check_id "
        "AND keep.subject = risk_verdicts.subject"
        ")",
        {
            "day": day,
            "live": list(CHECK_IDS),
            "keep_check_ids": keep_check_ids,
            "keep_subjects": keep_subjects,
        },
    )

    payload_rows: list[dict[str, object]] = []
    for row in rows:
        payload = row.model_dump()
        # psycopg does not adapt a bare Python dict to a JSONB placeholder -- Jsonb(...)
        # is the same explicit-wrap idiom engine/etl/run_log.py's `detail` column uses.
        payload["evidence"] = Jsonb(payload["evidence"])
        payload_rows.append(payload)

    db.upsert_many(
        conn,
        table="risk_verdicts",
        columns=list(RISK_VERDICT_COLUMNS),
        conflict_key=("ts", "check_id", "subject"),
        rows=payload_rows,
    )
    return rows


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def _parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python -m engine.risk.engine",
        description="RISK-01..06: evaluate the current committed book against "
        "policy/IPS.md's limits and persist a complete risk_verdicts row set.",
    )
    parser.add_argument("--date", type=str, default=None, help="YYYY-MM-DD, a single date")
    parser.add_argument(
        "--start", type=str, default=None, help="YYYY-MM-DD, start of a date range"
    )
    parser.add_argument("--end", type=str, default=None, help="YYYY-MM-DD, end of a date range")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="evaluate and print a per-date pass/warn/block summary, writing nothing",
    )
    parser.add_argument(
        "--dsn", type=str, default=None, help="Postgres DSN, default: IDX_POSTGRES_DSN"
    )
    return parser.parse_args(argv)


def _summarize(day: dt.date, rows: Sequence[RiskVerdictRow]) -> str:
    n_pass = sum(1 for r in rows if r.verdict == "PASS")
    n_warn = sum(1 for r in rows if r.verdict == "WARN")
    n_block = sum(1 for r in rows if r.verdict == "BLOCK")
    return f"{day.isoformat()} rows={len(rows)} pass={n_pass} warn={n_warn} block={n_block}"


def main(argv: list[str]) -> int:
    """One line per evaluated date: `{date} rows={n} pass={n} warn={n} block={n}`. Returns 1
    if any date raised, after attempting every other date -- one bad date must not silently
    abort the rest of the run."""
    args = _parse_args(argv[1:])

    if args.date:
        dates = [dt.date.fromisoformat(args.date)]
    elif args.start and args.end:
        start = dt.date.fromisoformat(args.start)
        end = dt.date.fromisoformat(args.end)
        with db.connect(args.dsn) as conn:
            dates = calendar.trading_days_between(conn, start, end)
    else:
        print("one of --date or --start/--end is required")
        return 1

    had_error = False
    with db.connect(args.dsn) as conn:
        for day in dates:
            try:
                rows = (
                    evaluate_date(conn, day=day) if args.dry_run else write_date(conn, day=day)
                )
                print(_summarize(day, rows))
            except Exception as exc:  # noqa: BLE001 -- one bad date must not abort the rest
                print(f"{day.isoformat()}: ERROR {exc}")
                had_error = True

    return 1 if had_error else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
