"""engine/etl/reconcile.py -- DATA-18: nightly IDX-vs-independent-source close divergence report.

Compares the IDX-sourced `ohlcv.close` (source='IDX_GETSTOCKSUMMARY') against yfinance's raw
`Close` for the same ticker/date and stores the signed percentage divergence per row in
`price_reconciliation`. This is the settled answer to 03-RESEARCH's Open Question 1: the
comparison is raw `Close` versus raw `Close`, NEVER yfinance's `Adj Close`. yfinance's IDX
corporate-action (HMETD/rights-issue) adjustment is confirmed broken -- CLAUDE.md 3.3 documents
BBRI.JK's `Close`/`Adj Close` sitting flat at 1.4057 straight through its September 2021
rights-issue ex-date -- so importing `Adj Close` into this comparison would never help; it would
manufacture false divergence at every rights-issue ex-date instead of catching a genuine IDX
data problem. `Adj Close` is never read anywhere in this module.

A missing date on either side is a distinguishable coverage gap (`gap='alt_missing'` when IDX
has a bar and yfinance does not, `gap='idx_missing'` when yfinance has a bar and IDX does not --
the more alarming direction, since IDX is this project's primary source), never silent
agreement (DATA-18 / T-03-67). A breach (|divergence_pct| over threshold) is REPORTED, not
raised -- this module's job is to make drift visible as a number, not to fail the pipeline
(T-03-64). Every value that reaches SQL goes through `db.upsert_many`'s bound parameters
(T-03-66); ticker values originate from `universe/tracked.yml`, already pattern-validated.
"""
from __future__ import annotations

import argparse
import datetime as dt
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Decimal
from typing import Any, cast

import psycopg

from engine.etl import db, run_log
from engine.etl.run_log import RunStatus
from engine.ingest.idx_fetch import pace
from engine.schema.tracked_universe import load_tracked_universe

ETL_SOURCE = "reconcile"  # etl_run_log.source
ALT_SOURCE = "YFINANCE"  # price_reconciliation.alt_source
DEFAULT_THRESHOLD_PCT = Decimal("0.5")  # CLAUDE.md 3.3's data-integrity alert level
_DIVERGENCE_QUANT = Decimal("0.000001")  # price_reconciliation.divergence_pct is NUMERIC(12,6)

RECONCILIATION_COLUMNS = (
    "ticker",
    "ts",
    "alt_source",
    "idx_close",
    "alt_close",
    "divergence_pct",
)


@dataclass(frozen=True)
class ComparisonRow:
    ticker: str
    ts: dt.date
    idx_close: Decimal | None
    alt_close: Decimal | None
    divergence_pct: Decimal | None
    gap: str | None  # None | 'alt_missing' | 'idx_missing'


def divergence_pct(idx_close: Decimal | None, alt_close: Decimal | None) -> Decimal | None:
    """Signed percentage divergence of `alt_close` from `idx_close` -- positive when
    alt > idx. `idx_close` of 0 (or either side missing) makes the ratio undefined: returns
    None rather than a false zero divergence. Quantized to 6 decimal places, matching the
    `price_reconciliation.divergence_pct NUMERIC(12,6)` column, with ROUND_HALF_EVEN. Decimal
    throughout -- a float never appears in this module."""
    if idx_close is None or alt_close is None or idx_close == 0:
        return None
    ratio = ((alt_close - idx_close) / idx_close) * Decimal(100)
    return ratio.quantize(_DIVERGENCE_QUANT, rounding=ROUND_HALF_EVEN)


def compare(
    idx_rows: Mapping[dt.date, Decimal],
    alt_rows: Mapping[dt.date, Decimal],
    *,
    ticker: str,
) -> list[ComparisonRow]:
    """One `ComparisonRow` per date present in EITHER source, sorted by date. A date in both
    sources gets a populated `divergence_pct` and `gap=None`. A date only in `idx_rows`
    (IDX has a bar, yfinance does not) is `gap='alt_missing'`. A date only in `alt_rows`
    (yfinance has a bar, IDX does not) is `gap='idx_missing'` -- the more alarming direction,
    since IDX is the primary source this project trusts, kept distinguishable per T-03-67."""
    all_dates = sorted(set(idx_rows) | set(alt_rows))
    rows: list[ComparisonRow] = []
    for date in all_dates:
        idx_close = idx_rows.get(date)
        alt_close = alt_rows.get(date)
        if idx_close is not None and alt_close is not None:
            rows.append(
                ComparisonRow(
                    ticker=ticker,
                    ts=date,
                    idx_close=idx_close,
                    alt_close=alt_close,
                    divergence_pct=divergence_pct(idx_close, alt_close),
                    gap=None,
                )
            )
        elif idx_close is not None:
            rows.append(
                ComparisonRow(
                    ticker=ticker,
                    ts=date,
                    idx_close=idx_close,
                    alt_close=None,
                    divergence_pct=None,
                    gap="alt_missing",
                )
            )
        else:
            rows.append(
                ComparisonRow(
                    ticker=ticker,
                    ts=date,
                    idx_close=None,
                    alt_close=alt_close,
                    divergence_pct=None,
                    gap="idx_missing",
                )
            )
    return rows


def _report_line(row: ComparisonRow) -> str:
    if row.gap is not None:
        return f"{row.ticker} {row.ts.isoformat()} GAP({row.gap})"
    return (
        f"{row.ticker} {row.ts.isoformat()} idx={row.idx_close} alt={row.alt_close} "
        f"divergence={row.divergence_pct}%"
    )


def report_lines(
    rows: Sequence[ComparisonRow], *, threshold: Decimal = DEFAULT_THRESHOLD_PCT
) -> list[str]:
    """Lines only for rows whose absolute divergence exceeds `threshold`, or which carry a
    gap -- a quiet day (everything agrees within threshold, no gaps) returns an empty list,
    costing nothing to read. Breach rows are sorted by absolute divergence descending; gap
    rows (no numeric divergence to rank by) sort ahead of every breach, since a one-sided
    coverage failure is a worse signal than a small numeric drift."""
    flagged = [
        row
        for row in rows
        if row.gap is not None
        or (row.divergence_pct is not None and abs(row.divergence_pct) > threshold)
    ]

    def _sort_key(row: ComparisonRow) -> tuple[int, Decimal]:
        if row.divergence_pct is None:
            return (0, Decimal(0))
        return (1, -abs(row.divergence_pct))

    flagged.sort(key=_sort_key)
    return [_report_line(row) for row in flagged]


def idx_closes(
    conn: psycopg.Connection[Any], *, ticker: str, start: dt.date, end: dt.date
) -> dict[dt.date, Decimal]:
    """Parameterized SELECT of the IDX-sourced close for one ticker over [start, end]. Ticker
    and dates are always bound parameters, never interpolated into SQL text (T-03-66)."""
    result = conn.execute(
        "SELECT ts, close FROM ohlcv WHERE ticker = %(ticker)s AND ts BETWEEN %(start)s "
        "AND %(end)s",
        {"ticker": ticker, "start": start, "end": end},
    )
    rows = result.fetchall()
    return {row[0]: Decimal(str(row[1])) for row in rows}


def _default_yf_fetcher(ticker: str, *, start: dt.date, end: dt.date) -> Any:
    import yfinance as yf  # type: ignore[import-untyped]

    return yf.Ticker(f"{ticker}.JK").history(
        start=start.isoformat(), end=end.isoformat(), auto_adjust=False
    )


# Module-level seam the test suite monkeypatches -- no test in this module hits the network.
# Matches the FETCHER_FACTORY/SLEEP convention in engine/etl/ohlcv_flow.py.
YF_FETCHER: Callable[..., Any] = _default_yf_fetcher


def alt_closes(ticker: str, *, start: dt.date, end: dt.date) -> dict[dt.date, Decimal]:
    """`yf.Ticker(f'{ticker}.JK').history(..., auto_adjust=False)['Close']` -- raw Close only.
    `Adj Close` is never read here: `auto_adjust=False` keeps it out of the frame entirely
    (see the module docstring for why). An empty frame (yfinance's silent failure mode,
    CLAUDE.md free-tier table) returns `{}`; the caller (`run_for_window`) is responsible for
    treating that as a coverage failure (`STALE`), never as 'everything matched'."""
    frame = YF_FETCHER(ticker, start=start, end=end)
    if frame is None or bool(frame.empty):
        return {}
    closes: dict[dt.date, Decimal] = {}
    for index, close in zip(frame.index, frame["Close"], strict=True):
        date = index.date() if hasattr(index, "date") else cast("dt.date", index)
        closes[date] = Decimal(str(close))
    return closes


@dataclass(frozen=True)
class RunOutcome:
    ticker: str
    start: dt.date
    end: dt.date
    status: str  # 'OK' | 'PARTIAL' | 'STALE' | 'SKIPPED'
    compared: int
    breaches: int
    gaps: int
    lines: tuple[str, ...]
    reason: str | None = None


def run_for_window(
    conn: psycopg.Connection[Any],
    *,
    ticker: str,
    start: dt.date,
    end: dt.date,
    threshold: Decimal = DEFAULT_THRESHOLD_PCT,
    force: bool = False,
) -> RunOutcome:
    """One ticker, one window. run_key = f'{ticker}:{start.isoformat()}..{end.isoformat()}',
    gated by etl_run_log(source='reconcile').

    - Already OK and not force: zero fetches (no idx_closes SELECT, no yfinance call),
      status='SKIPPED'.
    - An empty yfinance frame for the whole window is a degraded feed, not a per-date gap:
      zero upserts, status='STALE', never raises.
    - Otherwise: every ComparisonRow (agreement, breach, or single-date gap) is upserted into
      price_reconciliation -- DATA-18 asks for divergence to be REPORTED as a number, not for
      the pipeline to stop on a breach. status='OK' only when there is no breach and no gap,
      'PARTIAL' otherwise.
    """
    run_key = f"{ticker}:{start.isoformat()}..{end.isoformat()}"
    with run_log.run(conn, source=ETL_SOURCE, run_key=run_key, skip_if_done=not force) as handle:
        if handle.skipped:
            return RunOutcome(
                ticker=ticker,
                start=start,
                end=end,
                status="SKIPPED",
                compared=0,
                breaches=0,
                gaps=0,
                lines=(),
            )

        idx_rows = idx_closes(conn, ticker=ticker, start=start, end=end)
        alt_rows = alt_closes(ticker, start=start, end=end)

        if not alt_rows:
            handle.mark_stale("empty_alt_frame")
            return RunOutcome(
                ticker=ticker,
                start=start,
                end=end,
                status="STALE",
                compared=0,
                breaches=0,
                gaps=0,
                lines=(),
                reason="empty_alt_frame",
            )

        rows = compare(idx_rows, alt_rows, ticker=ticker)

        reconciliation_rows: list[dict[str, object]] = [
            {
                "ticker": row.ticker,
                "ts": row.ts,
                "alt_source": ALT_SOURCE,
                "idx_close": row.idx_close,
                "alt_close": row.alt_close,
                "divergence_pct": row.divergence_pct,
            }
            for row in rows
        ]
        written = db.upsert_many(
            conn,
            table="price_reconciliation",
            columns=list(RECONCILIATION_COLUMNS),
            conflict_key=("ticker", "ts", "alt_source"),
            rows=reconciliation_rows,
        )

        lines = report_lines(rows, threshold=threshold)
        breaches = sum(
            1
            for row in rows
            if row.gap is None
            and row.divergence_pct is not None
            and abs(row.divergence_pct) > threshold
        )
        gaps = sum(1 for row in rows if row.gap is not None)

        status: RunStatus = "PARTIAL" if (breaches or gaps) else "OK"
        handle.status = status
        handle.rows_written = written
        handle.detail = {"breaches": breaches, "gaps": gaps} if (breaches or gaps) else None

        for line in lines:
            print(line)

        return RunOutcome(
            ticker=ticker,
            start=start,
            end=end,
            status=status,
            compared=len(rows),
            breaches=breaches,
            gaps=gaps,
            lines=tuple(lines),
        )


def backfill(
    conn: psycopg.Connection[Any],
    *,
    tickers: Sequence[str],
    start: dt.date,
    end: dt.date,
    threshold: Decimal = DEFAULT_THRESHOLD_PCT,
    sleep: Callable[[float], None] | None = None,
    force: bool = False,
) -> list[RunOutcome]:
    """One `run_for_window` per tracked ticker, pacing (`idx_fetch.pace`) only between fetched
    (non-SKIPPED) tickers -- T-03-68's bounded, paced per-ticker yfinance calls over the
    windowed range. `force` is a keyword-only addition beyond the plan's literal interface
    sketch (Rule 2), giving the CLI's `--force` flag an actual path to the run_log gate,
    matching the precedent set in engine/etl/ohlcv_flow.py's backfill/run_for_date."""
    resolved_sleep = sleep if sleep is not None else SLEEP
    outcomes: list[RunOutcome] = []
    last_index = len(tickers) - 1
    for index, ticker in enumerate(tickers):
        outcome = run_for_window(
            conn, ticker=ticker, start=start, end=end, threshold=threshold, force=force
        )
        outcomes.append(outcome)
        if outcome.status != "SKIPPED" and index < last_index:
            pace(sleep=resolved_sleep)
    return outcomes


SLEEP: Callable[[float], None] = time.sleep


def _tally(outcomes: Sequence[RunOutcome]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for outcome in outcomes:
        counts[outcome.status] = counts.get(outcome.status, 0) + 1
    return counts


def _parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="reconcile.py",
        description=(
            "DATA-18: compare the IDX-sourced close against yfinance's raw Close (never "
            "Adj Close) and report the divergence as a stored number, per ticker-day."
        ),
    )
    parser.add_argument(
        "--tickers",
        type=str,
        default=None,
        help="comma-separated ticker codes, default: universe/tracked.yml",
    )
    parser.add_argument(
        "--start", type=str, default=None, help="YYYY-MM-DD, default: --end minus 30 days"
    )
    parser.add_argument("--end", type=str, default=None, help="YYYY-MM-DD, default: today")
    parser.add_argument(
        "--threshold",
        type=str,
        default=str(DEFAULT_THRESHOLD_PCT),
        help="percent absolute divergence that flags a breach, default 0.5",
    )
    parser.add_argument(
        "--force", action="store_true", help="re-run and re-upsert even if already OK"
    )
    parser.add_argument(
        "--dsn", type=str, default=None, help="Postgres DSN, default: IDX_POSTGRES_DSN"
    )
    return parser.parse_args(argv)


def main(argv: list[str]) -> int:
    args = _parse_args(argv[1:])

    end = dt.date.fromisoformat(args.end) if args.end else dt.date.today()
    start = dt.date.fromisoformat(args.start) if args.start else end - dt.timedelta(days=30)
    threshold = Decimal(args.threshold)

    tickers: tuple[str, ...]
    if args.tickers:
        tickers = tuple(t.strip().upper() for t in args.tickers.split(","))
    else:
        tickers = load_tracked_universe().codes()

    with db.connect(args.dsn) as conn:
        outcomes = backfill(
            conn, tickers=tickers, start=start, end=end, threshold=threshold, force=args.force
        )

    for outcome in outcomes:
        print(
            f"{outcome.ticker} {outcome.status} compared={outcome.compared} "
            f"breaches={outcome.breaches} gaps={outcome.gaps}"
        )
    tally = _tally(outcomes)
    total_compared = sum(outcome.compared for outcome in outcomes)
    total_breaches = sum(outcome.breaches for outcome in outcomes)
    total_gaps = sum(outcome.gaps for outcome in outcomes)
    print(f"TALLY: {tally}")
    print(
        f"reconciliation: {total_compared} compared, {total_breaches} breaches over "
        f"{threshold}%, {total_gaps} gaps"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
