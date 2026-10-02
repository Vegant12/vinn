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
from collections.abc import Callable, Mapping, Sequence
from decimal import Decimal
from pathlib import Path
from typing import Any

import psycopg

from engine.analysis.pending import PendingDecision, load_open_pending_decisions
from engine.brief.contracts import (
    BriefInputs,
    CorporateActionEntry,
    MarketContext,
    MaturedPredictionView,
)
from engine.brief.gaps import classify_gaps, merge
from engine.etl import calendar
from engine.ledger import store
from engine.ledger.grading import GradingOutcome
from engine.schema.risk_verdict import (
    CHECK_IDS,
    RISK_VERDICT_COLUMNS,
    RiskVerdictRow,
    RiskVerdictRowAdapter,
)
from engine.schema.tracked_universe import load_tracked_universe
from engine.schema.trigger import (
    TRIGGER_COLUMNS,
    TRIGGER_RUN_COLUMNS,
    TriggerRow,
    TriggerRowAdapter,
    TriggerRunRow,
    TriggerRunRowAdapter,
)
from engine.triggers.context import RuleResult
from engine.triggers.thresholds import CA_LOOKAHEAD_TRADING_DAYS

__all__ = [
    "CA_LOOKAHEAD_TRADING_DAYS",
    "load_brief_inputs",
    "load_market_context",
    "load_triggers",
    "load_risk_verdicts",
    "load_corporate_actions",
    "load_stale_feeds",
]

# The three etl_run_log statuses that make a run's feed a data gap for this date. An OK run is
# excluded -- it fed the date normally.
DEGRADED_RUN_STATUSES: tuple[str, ...] = ("STALE", "FAILED", "PARTIAL")

USDIDR_SERIES = "USDIDR_SELL"
COMPOSITE_INDEX_CODE = "COMPOSITE"

# engine/brief/load.py -> engine/brief -> engine -> repo root, the same parents[2] convention
# engine/etl/db.py's SCHEMA_PATH uses for locating repo-root-relative files.
REPO_ROOT = Path(__file__).resolve().parents[2]

LOOKAHEAD_LABEL = f"next {CA_LOOKAHEAD_TRADING_DAYS} trading days"


def _match_exact_day(run_key: str, day: dt.date) -> bool:
    """ohlcv_flow / ticker_flags shape: run_key == day.isoformat(). Also the fallback matcher
    for any source not present in _SOURCE_MATCHERS, preserving pre-fix behavior for those."""
    try:
        return dt.date.fromisoformat(run_key) == day
    except ValueError:
        return False


def _match_month(run_key: str, day: dt.date) -> bool:
    """ownership shape: run_key == 'YYYY-MM', matches every day in that calendar month."""
    try:
        year_str, month_str = run_key.split("-", 1)
        return int(year_str) == day.year and int(month_str) == day.month
    except (ValueError, IndexError):
        return False


def _match_ihsg(run_key: str, day: dt.date) -> bool:
    """ihsg writes two shapes: 'YYYY-MM' (backfill, run_for_month) and 'chart:YYYY-MM-DD'
    (daily top_up)."""
    if run_key.startswith("chart:"):
        return _match_exact_day(run_key[len("chart:") :], day)
    return _match_month(run_key, day)


def _range_contains(range_key: str, day: dt.date) -> bool:
    """Shared '<start>..<end>' inclusive range parser used by macro (usdidr), announcements and
    the date-suffix of corporate_actions' 'TICKER:<start>..<end>'. Fails closed on any malformed
    range instead of raising."""
    try:
        start_str, end_str = range_key.split("..", 1)
        start = dt.date.fromisoformat(start_str)
        end = dt.date.fromisoformat(end_str)
        return start <= day <= end
    except ValueError:
        return False


def _match_macro(run_key: str, day: dt.date) -> bool:
    """macro writes two shapes: 'bi_rate:YYYY-MM-DD' (exact day) and
    'usdidr:<start>..<end>' (inclusive range)."""
    if run_key.startswith("bi_rate:"):
        return _match_exact_day(run_key[len("bi_rate:") :], day)
    if run_key.startswith("usdidr:"):
        return _range_contains(run_key[len("usdidr:") :], day)
    return False


def _match_date_range(run_key: str, day: dt.date) -> bool:
    """announcements shape: '<start>..<end>' inclusive range, no prefix."""
    return _range_contains(run_key, day)


def _match_ticker_date_range(run_key: str, day: dt.date) -> bool:
    """corporate_actions shape: 'TICKER:<start>..<end>'. The ticker itself is irrelevant to
    whether this source is degraded for `day` -- any ticker's bad run makes the source stale."""
    try:
        _ticker, range_part = run_key.split(":", 1)
    except ValueError:
        return False
    return _range_contains(range_part, day)


def _match_financials(run_key: str, day: dt.date) -> bool:
    """financials shape: 'TICKER:YEAR:PERIODE' -- no date component, so match is by calendar
    year only."""
    parts = run_key.split(":")
    if len(parts) != 3:
        return False
    _ticker, year_str, _periode = parts
    try:
        return int(year_str) == day.year
    except ValueError:
        return False


_SOURCE_MATCHERS: dict[str, Callable[[str, dt.date], bool]] = {
    "ohlcv_flow": _match_exact_day,
    "ticker_flags": _match_exact_day,
    "ihsg": _match_ihsg,
    "ownership": _match_month,
    "macro": _match_macro,
    "announcements": _match_date_range,
    "corporate_actions": _match_ticker_date_range,
    "financials": _match_financials,
}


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
    An OK run (or no run at all) is not included.

    Every real ETL source writes its own run_key shape (see _SOURCE_MATCHERS above) -- only
    ohlcv_flow and ticker_flags happen to use a plain day.isoformat() equality. A single
    `run_key = day.isoformat()` predicate in SQL therefore made the other six sources' bad runs
    invisible. Filtering now happens in Python: every bad-status (source, run_key) row is fetched
    unconditionally, then each source's own matcher decides whether that row's run_key actually
    covers `day`. A source with no matcher registered falls back to _match_exact_day, preserving
    prior behavior for anything not in the mapping -- so this is a strict widening of detection,
    never a narrowing."""
    rows = conn.execute(
        "SELECT DISTINCT source, run_key FROM etl_run_log WHERE status = ANY(%(bad)s::text[])",
        {"bad": list(DEGRADED_RUN_STATUSES)},
    ).fetchall()
    stale: set[str] = set()
    for source, run_key in rows:
        matcher = _SOURCE_MATCHERS.get(source, _match_exact_day)
        if matcher(run_key, day):
            stale.add(source)
    return frozenset(stale)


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


def _rows_as(
    conn: psycopg.Connection[Any],
    *,
    table: str,
    columns: tuple[str, ...],
    adapter: Any,
    where: str,
    params: dict[str, Any],
) -> tuple[Any, ...]:
    """One round trip, column list built from the schema tuple, each row zipped back onto those
    columns and validated. `table` and `columns` are module-internal constants only -- never
    caller-supplied -- and every VALUE stays a bound parameter."""
    column_list = ", ".join(columns)
    query = "SELECT " + column_list + " FROM " + table + " WHERE " + where
    return tuple(
        adapter.validate_python(dict(zip(columns, row, strict=True)))
        for row in conn.execute(query, params).fetchall()
    )


def load_triggers(conn: psycopg.Connection[Any], *, day: dt.date) -> tuple[TriggerRow, ...]:
    return _rows_as(
        conn,
        table="triggers",
        columns=TRIGGER_COLUMNS,
        adapter=TriggerRowAdapter,
        where="ts = %(day)s ORDER BY ticker, trigger_id",
        params={"day": day},
    )


def load_trigger_run(conn: psycopg.Connection[Any], *, day: dt.date) -> TriggerRunRow | None:
    rows = _rows_as(
        conn,
        table="trigger_runs",
        columns=TRIGGER_RUN_COLUMNS,
        adapter=TriggerRunRowAdapter,
        where="ts = %(day)s",
        params={"day": day},
    )
    return rows[0] if rows else None


def load_risk_verdicts(
    conn: psycopg.Connection[Any], *, day: dt.date
) -> tuple[RiskVerdictRow, ...]:
    """Load the day's risk verdicts, restricted to the live check-id set.

    Rows for check ids retired from the live set (17-03: single_position, sector,
    top5_concentration) stay in the table as history (D-05) and are filtered here because
    `RiskVerdictRow.check_id` only admits live ids. The list is a bound parameter, never
    interpolated."""
    return _rows_as(
        conn,
        table="risk_verdicts",
        columns=RISK_VERDICT_COLUMNS,
        adapter=RiskVerdictRowAdapter,
        where="ts = %(day)s AND check_id = ANY(%(live)s::text[]) ORDER BY check_id, subject",
        params={"day": day, "live": list(CHECK_IDS)},
    )


def build_matured_views(outcome: GradingOutcome) -> tuple[MaturedPredictionView, ...]:
    """GradingOutcome -> the renderer's view type. Skipped predictions are INCLUDED with
    graded=False and their skip_reason verbatim -- a matured prediction that could not be priced
    must be visible in the brief, not silently absent (BRIEF-07)."""
    views: list[MaturedPredictionView] = []
    for g in outcome.graded:
        views.append(
            MaturedPredictionView(
                ticker=g.prediction.ticker,
                made_at=g.prediction.made_at,
                matures_at=g.prediction.matures_at,
                rating=g.prediction.rating,
                conviction=g.prediction.conviction,
                ref_price=g.prediction.ref_price,
                graded=True,
                outcome_px=g.outcome_px,
                raw_return=g.result.raw_return,
                bench_return=g.result.bench_return,
                alpha=g.result.alpha,
                hit=g.result.hit,
                skip_reason=None,
            )
        )
    for s in outcome.skipped:
        views.append(
            MaturedPredictionView(
                ticker=s.prediction.ticker,
                made_at=s.prediction.made_at,
                matures_at=s.prediction.matures_at,
                rating=s.prediction.rating,
                conviction=s.prediction.conviction,
                ref_price=s.prediction.ref_price,
                graded=False,
                outcome_px=None,
                raw_return=None,
                bench_return=None,
                alpha=None,
                hit=None,
                skip_reason=s.reason,
            )
        )
    return tuple(sorted(views, key=lambda v: (v.matures_at, v.ticker)))


def load_brief_inputs(
    conn: psycopg.Connection[Any],
    *,
    day: dt.date,
    generated_at: dt.datetime,
    grading: GradingOutcome | None = None,
    rule_results: Mapping[str, Sequence[RuleResult]] | None = None,
    tickers: Sequence[str] | None = None,
    repo_root: Path = REPO_ROOT,
) -> BriefInputs:
    """Assembles the single BriefInputs the renderer consumes for `day`. Raises ValueError
    naming the date when `day` is not a trading day, matching
    engine/risk/engine.py::evaluate_date's existing contract."""
    if not calendar.is_trading_day(conn, day):
        raise ValueError(f"{day.isoformat()} is not a trading day")

    stale = load_stale_feeds(conn, day=day)
    triggers = load_triggers(conn, day=day)
    run = load_trigger_run(conn, day=day)
    risk = load_risk_verdicts(conn, day=day)
    market = load_market_context(conn, day=day, tickers=tickers)
    corporate_actions = load_corporate_actions(conn, day=day, tickers=tickers)

    if rule_results:
        gap_reports = [
            classify_gaps(ticker=ticker, results=results, stale_feeds=stale)
            for ticker, results in rule_results.items()
        ]
    else:
        # No rule_results means this brief is being regenerated for a past date without
        # re-evaluating the rules. An empty results sequence can only ever produce feed-level
        # DEGRADED gaps -- classify_gaps' blocking pass requires a FIRED result, so a
        # regenerated historical brief can never fabricate a BRIEF-09 refusal it did not
        # originally have.
        gap_reports = [classify_gaps(ticker="BOOK", results=(), stale_feeds=stale)]
    gaps = merge(gap_reports)

    predictions = store.read_predictions()
    graded_total = store.graded_count(predictions)
    uncalibrated_threshold = store.load_conviction_scale().uncalibrated_until_graded

    matured = build_matured_views(grading) if grading is not None else ()
    tickers_evaluated = run.tickers_evaluated if run is not None else 0

    # D-08 / PIPE-12: deliberately NOT wrapped in a try/except -- an unreadable positions
    # directory must surface as an exception (the caller's step("load_brief_inputs", ...)
    # already records it), never as a silently empty tuple. An empty tuple here would render
    # as "nothing pending", which would be a lie about a thesis this feature exists to preserve.
    pending_decisions: tuple[PendingDecision, ...] = load_open_pending_decisions(
        repo_root=repo_root
    )

    return BriefInputs(
        day=day,
        generated_at=generated_at,
        market=market,
        triggers=triggers,
        run=run,
        risk=risk,
        corporate_actions=corporate_actions,
        matured=matured,
        gaps=gaps,
        graded_total=graded_total,
        uncalibrated_threshold=uncalibrated_threshold,
        tickers_evaluated=tickers_evaluated,
        lookahead_label=LOOKAHEAD_LABEL,
        pending_decisions=pending_decisions,
    )
