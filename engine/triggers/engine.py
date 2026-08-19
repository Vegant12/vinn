"""engine/triggers/engine.py -- TRIG-01..07. Wires the seventeen rules (plan 05-04/05-05) into
a date evaluator: `build_facts` loads one ticker's market facts for one date from Postgres,
`evaluate_date` reads HOLDING positions from git (plan 05-06 Task 1's `load_holdings`, TRIG-05),
calls every rule, and applies mutes AFTER evaluation, and `write_date` persists the result.

This is blueprint §7.4's `LOAD -> EVAL -> RISK -> publish-or-no-op` flow minus the risk half
(which lives in `engine/risk/engine.py`, plan 05-08) and minus any LLM dispatch (Phase 9). It
deliberately does NOT import the ETL package's job-level idempotency log module -- D-07's own
`trigger_runs` header table plays that role for this domain: a date on which nothing fired still
writes a `trigger_runs` row, so "ran and found nothing" is distinguishable from "never ran" with
no dependency on that log.

Mirrors `engine/etl/ticker_flags.py::run_for_date`'s "read several independent sources, evaluate
pure logic per subject, upsert one row per subject, always write something" shape, and
`engine/risk/engine.py::write_date`'s stale-row DELETE-before-upsert discipline (plan 05-08).
"""
from __future__ import annotations

import argparse
import datetime as dt
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

import psycopg
from psycopg.types.json import Jsonb

from engine.compute.adjust import AdjustedBar, AdjustmentError, adjusted_bars
from engine.etl import calendar, db
from engine.etl.announcements import JAKARTA_TZ, RETENTION_FLOOR
from engine.risk.portfolio import PortfolioValue, load_portfolio_value
from engine.schema.indicator import INDICATOR_COLUMNS, IndicatorRowAdapter
from engine.schema.mute import Mute
from engine.schema.position import PositionHolding
from engine.schema.trigger import (
    ALWAYS_ESCALATING,
    TRIGGER_CLASS,
    TRIGGER_COLUMNS,
    TRIGGER_IDS,
    TRIGGER_RUN_COLUMNS,
    TriggerRow,
    TriggerRunRow,
)
from engine.triggers.context import (
    AnnouncementRef,
    CorporateActionRef,
    FilingRef,
    FlagsSnapshot,
    MacroSnapshot,
    RuleResult,
    TickerFacts,
    unevaluable,
)
from engine.triggers.floors import Floors, compute_floors
from engine.triggers.mutes import is_muted, load_mutes
from engine.triggers.positions import load_holdings
from engine.triggers.rules import ALL_RULES
from engine.triggers.thresholds import CA_LOOKAHEAD_TRADING_DAYS, MACRO_FX_WINDOW_DAYS
from engine.triggers.version import TRIGGER_RULESET_VER


@dataclass(frozen=True)
class TriggerRunOutcome:
    day: dt.date
    tickers_evaluated: int
    fired: tuple[TriggerRow, ...]  # includes muted ones, muted=True
    run: TriggerRunRow
    # ticker -> all 17 RuleResults, for the replay report and for tests; never persisted --
    # only FIRED results ever reach a `triggers` row.
    results: Mapping[str, tuple[RuleResult, ...]]


# ---------------------------------------------------------------------------
# build_facts: per-ticker fact loading, one round trip per independent source
# ---------------------------------------------------------------------------


def _resolve_prev_day(
    conn: psycopg.Connection[Any], *, ticker: str, day: dt.date
) -> dt.date | None:
    """The greatest `ohlcv.ts` strictly before `day` for THIS ticker -- per-ticker, never a
    market-wide previous trading day, so a suspended ticker's missing bar does not silently
    borrow another ticker's calendar (05-RESEARCH.md Pitfall 6)."""
    row = conn.execute(
        "SELECT max(ts) FROM ohlcv WHERE ticker = %(ticker)s AND ts < %(day)s",
        {"ticker": ticker, "day": day},
    ).fetchone()
    return row[0] if row is not None and row[0] is not None else None


def _load_indicators(
    conn: psycopg.Connection[Any], *, ticker: str, days: Sequence[dt.date]
) -> dict[dt.date, Any]:
    # Column list built from the schema module's own tuple via plain string concatenation
    # (never an f-string literal) -- INDICATOR_COLUMNS is a fixed, internally-defined constant,
    # never a caller-supplied value, so this is not the SQL-injection surface db.py's docstring
    # warns about; it just keeps this query in sync with engine/schema/indicator.py for free.
    column_list = ", ".join(INDICATOR_COLUMNS)
    query = (
        "SELECT " + column_list + " FROM indicators "
        "WHERE ticker = %(ticker)s AND ts = ANY(%(days)s::date[])"
    )
    rows = conn.execute(query, {"ticker": ticker, "days": list(days)}).fetchall()
    result: dict[dt.date, Any] = {}
    for row in rows:
        data = dict(zip(INDICATOR_COLUMNS, row, strict=True))
        indicator_row = IndicatorRowAdapter.validate_python(data)
        result[indicator_row.ts] = indicator_row
    return result


def _load_flags(
    conn: psycopg.Connection[Any], *, ticker: str, days: Sequence[dt.date]
) -> dict[dt.date, FlagsSnapshot]:
    rows = conn.execute(
        "SELECT ts, uma, suspended, special_notation, full_call_auction, listing_board, "
        "auto_rejection_regime, limit_hit FROM ticker_flags "
        "WHERE ticker = %(ticker)s AND ts = ANY(%(days)s::date[])",
        {"ticker": ticker, "days": list(days)},
    ).fetchall()
    result: dict[dt.date, FlagsSnapshot] = {}
    for row in rows:
        (
            ts, uma, suspended, special_notation, full_call_auction, listing_board,
            regime, limit_hit,
        ) = row
        result[ts] = FlagsSnapshot(
            ts=ts,
            uma=bool(uma),
            suspended=bool(suspended),
            special_notation=tuple(special_notation or ()),
            full_call_auction=bool(full_call_auction),
            listing_board=listing_board,
            limit_hit=limit_hit,
            auto_rejection_regime=regime,
        )
    return result


def _load_announcements(
    conn: psycopg.Connection[Any], *, ticker: str, start: dt.datetime, end: dt.datetime
) -> tuple[AnnouncementRef, ...]:
    rows = conn.execute(
        "SELECT id, published_at, title, category FROM announcements "
        "WHERE ticker = %(ticker)s AND published_at >= %(start)s AND published_at < %(end)s "
        "ORDER BY published_at",
        {"ticker": ticker, "start": start, "end": end},
    ).fetchall()
    return tuple(
        AnnouncementRef(id=row_id, published_at=published_at, title=title, category=category)
        for row_id, published_at, title, category in rows
    )


def _load_filings(
    conn: psycopg.Connection[Any], *, ticker: str, start: dt.datetime, end: dt.datetime
) -> tuple[FilingRef, ...]:
    rows = conn.execute(
        "SELECT period, statement, filed_at FROM financials "
        "WHERE ticker = %(ticker)s AND filed_at >= %(start)s AND filed_at < %(end)s",
        {"ticker": ticker, "start": start, "end": end},
    ).fetchall()
    return tuple(
        FilingRef(period=period, statement=statement, filed_at=filed_at)
        for period, statement, filed_at in rows
    )


def _count_undated_filings(conn: psycopg.Connection[Any], *, ticker: str) -> int:
    row = conn.execute(
        "SELECT count(*) FROM financials WHERE ticker = %(ticker)s AND filed_at IS NULL",
        {"ticker": ticker},
    ).fetchone()
    return int(row[0]) if row is not None else 0


def _upcoming_trading_days(
    conn: psycopg.Connection[Any], *, day: dt.date, n: int
) -> tuple[dt.date, ...]:
    rows = conn.execute(
        "SELECT ts FROM trading_days WHERE ts > %(day)s ORDER BY ts LIMIT %(n)s",
        {"day": day, "n": n},
    ).fetchall()
    return tuple(row[0] for row in rows)


def _load_corporate_actions(
    conn: psycopg.Connection[Any], *, ticker: str, day: dt.date, horizon: dt.date
) -> tuple[CorporateActionRef, ...]:
    rows = conn.execute(
        "SELECT id, action_type, ex_date, cum_date FROM corporate_actions "
        "WHERE ticker = %(ticker)s AND (cum_date = %(day)s "
        "OR ex_date BETWEEN %(day)s AND %(horizon)s)",
        {"ticker": ticker, "day": day, "horizon": horizon},
    ).fetchall()
    return tuple(
        CorporateActionRef(id=row_id, action_type=action_type, ex_date=ex_date, cum_date=cum_date)
        for row_id, action_type, ex_date, cum_date in rows
    )


def _latest_macro_at_or_before(
    conn: psycopg.Connection[Any], *, series_id: str, day: dt.date
) -> tuple[Any, dt.date] | None:
    row = conn.execute(
        "SELECT value, ts FROM macro WHERE series_id = %(series_id)s AND ts <= %(day)s "
        "ORDER BY ts DESC LIMIT 1",
        {"series_id": series_id, "day": day},
    ).fetchone()
    return (row[0], row[1]) if row is not None else None


def _load_macro(conn: psycopg.Connection[Any], *, day: dt.date) -> MacroSnapshot | None:
    bi_rate_row = _latest_macro_at_or_before(conn, series_id="BI_RATE", day=day)
    usdidr_row = _latest_macro_at_or_before(conn, series_id="USDIDR_SELL", day=day)

    if bi_rate_row is None and usdidr_row is None:
        # No macro rows at all for either relevant series as of `day` -- a macro rule with no
        # macro data has not been checked (t_macro's own UNEVALUABLE branch depends on this).
        return None

    bi_rate = bi_rate_row[0] if bi_rate_row is not None else None
    # [Rule 1 fix, plan 05-10] `prev_bi_rate` must be the rate KNOWN AS OF THE PREVIOUS TRADING
    # DAY, not "the observation immediately preceding the current one's own ts"
    # (`_latest_macro_strictly_before(ts=bi_rate_row[1])`, the prior implementation). RDG
    # meetings publish a new BI_RATE row roughly monthly; comparing against the observation
    # two meetings back means `bi_rate != prev_bi_rate` stays TRUE for every trading day across
    # the WHOLE inter-meeting window following any rate change, not just the day the change
    # takes effect -- t_macro's own docstring says this rule fires "on a BI-rate change ... day"
    # (singular), and the TRIG-06 replay showed the old comparison firing T_MACRO's
    # BI_RATE_CHANGE branch on 321 of 327 fires, effectively every trading day for ~1-2 months
    # after each of the six real rate changes in the replay window -- a logic bug, not the
    # rule's intended "did the rate change today" semantics. Comparing to the previous trading
    # day's own `_latest_macro_at_or_before` result fires the condition only on the specific
    # day a newly-published rate first becomes "at or before" today.
    prev_bi_rate = None
    if bi_rate_row is not None:
        prev_trading_day_row = conn.execute(
            "SELECT ts FROM trading_days WHERE ts < %(day)s ORDER BY ts DESC LIMIT 1",
            {"day": day},
        ).fetchone()
        if prev_trading_day_row is not None:
            prev_bi_rate_row = _latest_macro_at_or_before(
                conn, series_id="BI_RATE", day=prev_trading_day_row[0]
            )
            prev_bi_rate = prev_bi_rate_row[0] if prev_bi_rate_row is not None else None
    usdidr = usdidr_row[0] if usdidr_row is not None else None

    usdidr_5d_ago = None
    window_row = conn.execute(
        "SELECT ts FROM trading_days WHERE ts <= %(day)s ORDER BY ts DESC OFFSET %(n)s LIMIT 1",
        {"day": day, "n": MACRO_FX_WINDOW_DAYS},
    ).fetchone()
    if window_row is not None:
        window_macro = _latest_macro_at_or_before(conn, series_id="USDIDR_SELL", day=window_row[0])
        usdidr_5d_ago = window_macro[0] if window_macro is not None else None

    return MacroSnapshot(
        bi_rate=bi_rate, prev_bi_rate=prev_bi_rate, usdidr=usdidr, usdidr_5d_ago=usdidr_5d_ago
    )


def build_facts(
    conn: psycopg.Connection[Any],
    *,
    position: PositionHolding,
    day: dt.date,
    prev_day: dt.date | None,
    floors: Floors | None,
    portfolio: PortfolioValue,
) -> TickerFacts:
    """Loads every field of `TickerFacts` for one ticker on one date. `prev_day` is resolved
    by the caller (`evaluate_date`) PER TICKER via `_resolve_prev_day`, never once for the
    whole date -- a suspended ticker has no bar that day and must not borrow another ticker's
    previous trading day (05-RESEARCH.md Pitfall 6)."""
    ticker = position.ticker

    bar: AdjustedBar | None = None
    prev_bar: AdjustedBar | None = None
    try:
        bars = adjusted_bars(conn, ticker=ticker, start=prev_day or day, end=day)
    except AdjustmentError:
        # A ticker with an unbacked adj_factor degrades to UNEVALUABLE rules via bar/prev_bar
        # staying None, rather than aborting the whole date -- the per-ticker try/except in
        # evaluate_date is the OUTER safety net; this is the inner, expected-shape one.
        bars = []
    for candidate in bars:
        if candidate.ts == day:
            bar = candidate
        elif prev_day is not None and candidate.ts == prev_day:
            prev_bar = candidate

    days = [day] if prev_day is None else [day, prev_day]

    indicators_by_ts = _load_indicators(conn, ticker=ticker, days=days)
    indicators = indicators_by_ts.get(day)
    prev_indicators = indicators_by_ts.get(prev_day) if prev_day is not None else None

    flags_by_ts = _load_flags(conn, ticker=ticker, days=days)
    flags = flags_by_ts.get(day)
    prev_flags = flags_by_ts.get(prev_day) if prev_day is not None else None

    day_start = dt.datetime(day.year, day.month, day.day, tzinfo=JAKARTA_TZ)
    next_day_start = day_start + dt.timedelta(days=1)

    new_announcements = _load_announcements(
        conn, ticker=ticker, start=day_start, end=next_day_start
    )
    new_filings = _load_filings(conn, ticker=ticker, start=day_start, end=next_day_start)
    undated_filings = _count_undated_filings(conn, ticker=ticker)

    upcoming_trading_days = _upcoming_trading_days(
        conn, day=day, n=CA_LOOKAHEAD_TRADING_DAYS
    )
    horizon = upcoming_trading_days[-1] if upcoming_trading_days else day
    corporate_actions = _load_corporate_actions(conn, ticker=ticker, day=day, horizon=horizon)

    macro = _load_macro(conn, day=day)

    return TickerFacts(
        ticker=ticker,
        day=day,
        position=position,
        portfolio=portfolio,
        bar=bar,
        prev_bar=prev_bar,
        indicators=indicators,
        prev_indicators=prev_indicators,
        flags=flags,
        prev_flags=prev_flags,
        floors=floors,
        new_announcements=new_announcements,
        new_filings=new_filings,
        corporate_actions=corporate_actions,
        macro=macro,
        upcoming_trading_days=upcoming_trading_days,
        undated_filings=undated_filings,
        announcements_below_retention=day < RETENTION_FLOOR,
    )


# ---------------------------------------------------------------------------
# evaluate_date / write_date: the orchestrator
# ---------------------------------------------------------------------------


def evaluate_date(
    conn: psycopg.Connection[Any],
    *,
    day: dt.date,
    holdings: Sequence[PositionHolding] | None = None,
    mutes: tuple[Mute, ...] | None = None,
    portfolio: PortfolioValue | None = None,
    floors_by_ticker: Mapping[str, Mapping[dt.date, Floors]] | None = None,
    as_of: dt.date | None = None,
) -> TriggerRunOutcome:
    """Every HOLDING position evaluated against all seventeen rules for `day`. Raises
    `ValueError` naming the date when `day` is not a trading day -- the engine evaluates
    trading dates only; a caller passing a non-trading date is a bug, not a quiet day.

    Defaults: `holdings = load_holdings()` (TRIG-05, git-only), `mutes = load_mutes()`,
    `portfolio = load_portfolio_value()`, `as_of = day`. Every default may be overridden by a
    caller (a test seeding a synthetic book, or plan 05-09's replay driver).
    """
    if not calendar.is_trading_day(conn, day):
        raise ValueError(f"{day.isoformat()} is not a trading day")

    resolved_holdings = list(holdings) if holdings is not None else list(load_holdings())
    resolved_mutes = mutes if mutes is not None else load_mutes()
    resolved_portfolio = portfolio if portfolio is not None else load_portfolio_value()
    resolved_as_of = as_of if as_of is not None else day

    results: dict[str, tuple[RuleResult, ...]] = {}
    trigger_rows: list[TriggerRow] = []
    trigger_count = 0
    muted_count = 0
    unevaluable_count = 0

    for position in resolved_holdings:
        ticker = position.ticker
        try:
            prev_day = _resolve_prev_day(conn, ticker=ticker, day=day)
            if floors_by_ticker is not None:
                floors = floors_by_ticker.get(ticker, {}).get(day)
            else:
                floors = compute_floors(conn, ticker=ticker, as_of=day)

            facts = build_facts(
                conn,
                position=position,
                day=day,
                prev_day=prev_day,
                floors=floors,
                portfolio=resolved_portfolio,
            )
            ticker_results = tuple(ALL_RULES[trigger_id](facts) for trigger_id in TRIGGER_IDS)
        except Exception as exc:  # noqa: BLE001 -- one bad ticker must not abort the date
            ticker_results = tuple(
                unevaluable(trigger_id, f"{type(exc).__name__}: {exc}")
                for trigger_id in TRIGGER_IDS
            )

        results[ticker] = ticker_results

        for result in ticker_results:
            if result.status == "UNEVALUABLE":
                unevaluable_count += 1
                continue
            if result.status != "FIRED":
                # QUIET and NOT_APPLICABLE are both legitimate quiet outcomes -- neither
                # contributes to trigger_count/muted_count/unevaluable_count.
                continue

            # MUTE ORDER IS LOAD-BEARING: mutes are applied AFTER evaluation, never before. A
            # muted trigger still produces a row with muted=True -- "it fired but was
            # suppressed" is different information from "it never evaluated true" (TRIG-07).
            # is_muted cannot return True for an always-escalating id, so the DDL CHECK
            # always_escalating_is_never_muted can never be violated from here.
            muted = is_muted(
                resolved_mutes, ticker=ticker, trigger_id=result.trigger_id, day=day
            )
            if muted:
                muted_count += 1
            else:
                trigger_count += 1

            trigger_rows.append(
                TriggerRow(
                    ticker=ticker,
                    ts=day,
                    trigger_id=result.trigger_id,
                    trigger_class=TRIGGER_CLASS[result.trigger_id],
                    always_escalates=result.trigger_id in ALWAYS_ESCALATING,
                    muted=muted,
                    evidence=dict(result.evidence),
                    ruleset_ver=TRIGGER_RULESET_VER,
                    as_of=resolved_as_of,
                )
            )

    run = TriggerRunRow(
        ts=day,
        tickers_evaluated=len(resolved_holdings),
        trigger_count=trigger_count,
        muted_count=muted_count,
        unevaluable_count=unevaluable_count,
        ruleset_ver=TRIGGER_RULESET_VER,
        as_of=resolved_as_of,
    )

    return TriggerRunOutcome(
        day=day,
        tickers_evaluated=len(resolved_holdings),
        fired=tuple(trigger_rows),
        run=run,
        results=results,
    )


def write_date(
    conn: psycopg.Connection[Any],
    *,
    day: dt.date,
    holdings: Sequence[PositionHolding] | None = None,
    mutes: tuple[Mute, ...] | None = None,
    portfolio: PortfolioValue | None = None,
    floors_by_ticker: Mapping[str, Mapping[dt.date, Floors]] | None = None,
    as_of: dt.date | None = None,
) -> TriggerRunOutcome:
    """Calls `evaluate_date`, then exactly two upsert-many calls and nothing else. The
    `trigger_runs` row is written even when no `triggers` rows exist (D-07) -- an empty `rows`
    sequence returns 0 and skips the round trip, so this ordering is always safe.

    Before the `triggers` upsert, DELETE any stale rows for the date that this run did not
    re-produce -- scoped ONE TICKER AT A TIME so a trigger_id that fired for a different ticker
    today can never spare a stale row for this ticker (the composite key is (ticker, trigger_id),
    mirroring engine/risk/engine.py::write_date's own warning about single-column ANY()
    predicates incorrectly sparing a stale row whose two key parts each match something,
    but never the same something). Without this, a rerun after a threshold change would leave
    the previous run's rows behind and OPS-03's "a rerun produces the same result rather than a
    duplicate" would be false in the subtler direction (stale rows, not duplicate rows).
    """
    outcome = evaluate_date(
        conn,
        day=day,
        holdings=holdings,
        mutes=mutes,
        portfolio=portfolio,
        floors_by_ticker=floors_by_ticker,
        as_of=as_of,
    )

    for ticker, ticker_results in outcome.results.items():
        fired_ids = [
            result.trigger_id for result in ticker_results if result.status == "FIRED"
        ]
        conn.execute(
            "DELETE FROM triggers WHERE ts = %(day)s AND ticker = ANY(%(tickers)s::text[]) "
            "AND NOT (trigger_id = ANY(%(fired)s::text[]))",
            {"day": day, "tickers": [ticker], "fired": fired_ids},
        )

    trigger_payload_rows: list[dict[str, object]] = []
    for row in outcome.fired:
        payload = row.model_dump()
        # psycopg does not adapt a bare Python dict to a JSONB placeholder -- Jsonb(...) is the
        # same explicit-wrap idiom engine/etl/announcements.py's attachments/raw columns use.
        payload["evidence"] = Jsonb(payload["evidence"])
        trigger_payload_rows.append(payload)

    db.upsert_many(
        conn,
        table="triggers",
        columns=list(TRIGGER_COLUMNS),
        conflict_key=("ticker", "ts", "trigger_id"),
        rows=trigger_payload_rows,
    )
    db.upsert_many(
        conn,
        table="trigger_runs",
        columns=list(TRIGGER_RUN_COLUMNS),
        conflict_key=("ts",),
        rows=[outcome.run.model_dump()],
    )

    return outcome


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def _parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python -m engine.triggers.engine",
        description="TRIG-01..07: evaluate every HOLDING position against all seventeen "
        "trigger rules for a date (or a range of trading dates) and persist "
        "trigger_runs/triggers.",
    )
    parser.add_argument("--date", type=str, default=None, help="YYYY-MM-DD, a single date")
    parser.add_argument(
        "--start", type=str, default=None, help="YYYY-MM-DD, start of a date range"
    )
    parser.add_argument("--end", type=str, default=None, help="YYYY-MM-DD, end of a date range")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="evaluate and print a per-date summary, writing nothing",
    )
    parser.add_argument(
        "--dsn", type=str, default=None, help="Postgres DSN, default: IDX_POSTGRES_DSN"
    )
    return parser.parse_args(argv)


def _summarize(day: dt.date, outcome: TriggerRunOutcome) -> str:
    return (
        f"{day.isoformat()} tickers={outcome.tickers_evaluated} "
        f"fired={outcome.run.trigger_count} muted={outcome.run.muted_count} "
        f"unevaluable={outcome.run.unevaluable_count}"
    )


def main(argv: list[str]) -> int:
    """One line per evaluated date:
    `{date} tickers={n} fired={n} muted={n} unevaluable={n}`.

    Returns 1 if any date raised, after attempting every other date -- one bad date must not
    silently abort the rest of the run, mirroring engine/compute/indicators.py::main and
    engine/risk/engine.py::main's own per-item try/except loops.

    The connection is opened once, via the ETL package's db.connect() helper (passing
    `args.dsn`, which falls back to IDX_POSTGRES_DSN when unset), and reused across every date
    in the run -- build_facts/evaluate_date/write_date all receive an already-open `conn`,
    matching every other orchestrator in this repo.
    """
    args = _parse_args(argv[1:])

    if not args.date and not (args.start and args.end):
        print("one of --date or --start/--end is required")
        return 1

    had_error = False
    with db.connect(args.dsn) as conn:
        if args.date:
            dates = [dt.date.fromisoformat(args.date)]
        else:
            start = dt.date.fromisoformat(args.start)
            end = dt.date.fromisoformat(args.end)
            dates = calendar.trading_days_between(conn, start, end)

        for day in dates:
            try:
                outcome = (
                    evaluate_date(conn, day=day) if args.dry_run else write_date(conn, day=day)
                )
                print(_summarize(day, outcome))
            except Exception as exc:  # noqa: BLE001 -- one bad date must not abort the rest
                print(f"{day.isoformat()}: ERROR {exc}")
                had_error = True

    return 1 if had_error else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
