"""engine/compute/adjust.py -- DATA-06/DATA-07.

Corporate-action adjustment factors, computed here and stored in ohlcv.adj_factor -- never
copied from a source. yfinance's `Adj Close` is not read anywhere in this project (CLAUDE.md
3.3: it carries no rights-issue adjustment at all, confirmed empirically for BBRI 2021 where
Close/Adj Close is flat at 1.4057 straight through the ex-date); engine/etl/reconcile.py
refuses it for the same reason.

Three invariants:
  1. adj_factor(t) = product of every share-ratio action's per-event factor whose
     ex_date is STRICTLY AFTER t. The current regime is therefore exactly 1.0 by
     construction, not by a stored default.
  2. The factor scales open, high, low and close IDENTICALLY -- a single multiplicative
     factor scales a whole OHLC bar consistently. ATR and Bollinger read the full bar, so
     adjusting close alone would produce nonsense.
  3. `value` (IDX-reported IDR turnover) is NEVER adjusted. It is already cash-
     denominated and invariant under a share-count change (price_adj * volume_adj ==
     price_raw * volume_raw). IND-05 assertion 1 tests exactly this.

DIVIDEND is deliberately NOT adjusted for. DATA-07 names four action types -- rights
issues, splits, reverse splits and bonus shares -- and a total-return series is a
different product from a price series. WARRANT and MERGER carry no ratio semantics this
project has defined and are skipped explicitly: `load_share_actions` (added by the
database-pipeline half of this module) filters to SHARE_RATIO_ACTIONS only, so a
WARRANT/MERGER row is never fetched into this module's arithmetic -- a documented
omission rather than a silent one.
"""
from __future__ import annotations

import argparse
import datetime as dt
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Decimal
from typing import Any

import psycopg

from engine.etl import db
from engine.schema.corporate_action import (
    SHARE_RATIO_ACTIONS,
    CorporateAction,
    CorporateActionAdapter,
)
from engine.schema.tracked_universe import load_tracked_universe

ADJ_FACTOR_QUANT = Decimal("0.00000001")  # ohlcv.adj_factor NUMERIC(18,8)
PRICE_QUANT = Decimal("0.0001")  # ohlcv.open/high/low/close NUMERIC(18,4)


class AdjustmentError(LookupError):
    """An adjustment could not be computed from stored data. Named rather than a bare
    ValueError, mirroring engine/etl/calendar.CalendarRangeError: "we cannot compute this"
    and "the factor is 1.0" are different facts and must not collapse into each other."""


def terp_factor(
    p_cum: Decimal, ratio_old: int, ratio_new: int, subscription_price: Decimal
) -> Decimal:
    """TERP = (P_cum*N + PR*M) / (N + M), the standard theoretical ex-rights price
    (04-RESEARCH Architecture Patterns 1, cross-verified against CRSP's "actual
    cum-rights price / theoretical ex-rights price" methodology).
    N = ratio_old_shares (shares held), M = ratio_new_shares (shares subscribable)."""
    if p_cum <= 0:
        raise AdjustmentError(f"p_cum must be positive; got {p_cum!r}")
    if ratio_old <= 0 or ratio_new <= 0:
        raise AdjustmentError(
            f"ratio sides must be positive; got old={ratio_old!r} new={ratio_new!r}"
        )
    if subscription_price <= 0:
        raise AdjustmentError(f"subscription_price must be positive; got {subscription_price!r}")

    n, m = Decimal(ratio_old), Decimal(ratio_new)
    terp = (p_cum * n + subscription_price * m) / (n + m)
    return (terp / p_cum).quantize(ADJ_FACTOR_QUANT, rounding=ROUND_HALF_EVEN)


def ratio_factor(action_type: str, ratio_old: int, ratio_new: int) -> Decimal:
    """SPLIT / REVERSE_SPLIT: `old` shares BECOME `new` shares, so historical prices scale
    by old/new. 1:5 split -> 0.2 (five times as many shares at a fifth the price);
    10:1 reverse split -> 10 (prices scale UP).

    BONUS: `new` shares are issued IN ADDITION to `old` held, so the post-action holding
    is old+new and the factor is old/(old+new). A 4:1 bonus -> 0.8.
    ASSUMED (04-RESEARCH Assumptions Log A3): that this project's sources record bonus
    ratios additively ("X held entitles Y additional"), the standard convention. No real
    BONUS row exists in corporate_actions as of 2026-08-17 (all share-ratio rows are
    SPLIT or RIGHTS), so this branch is unit-tested only. If a real bonus row ever lands,
    re-verify the source's convention before trusting the adjusted series across it."""
    if action_type not in {"SPLIT", "REVERSE_SPLIT", "BONUS"}:
        raise AdjustmentError(f"ratio_factor does not support action_type={action_type!r}")
    if ratio_old <= 0 or ratio_new <= 0:
        raise AdjustmentError(
            f"ratio sides must be positive; got old={ratio_old!r} new={ratio_new!r}"
        )

    n, m = Decimal(ratio_old), Decimal(ratio_new)
    if action_type == "BONUS":
        return (n / (n + m)).quantize(ADJ_FACTOR_QUANT, rounding=ROUND_HALF_EVEN)
    return (n / m).quantize(ADJ_FACTOR_QUANT, rounding=ROUND_HALF_EVEN)


def event_factor(action: CorporateAction, p_cum: Decimal | None) -> Decimal:
    """Dispatch: RIGHTS needs both `p_cum` and `action.subscription_price` and routes to
    `terp_factor`; the other three SHARE_RATIO_ACTIONS route to `ratio_factor` and ignore
    `p_cum` entirely."""
    if action.ratio_old_shares is None or action.ratio_new_shares is None:
        raise AdjustmentError(
            f"{action.ticker} {action.action_type} ex_date={action.ex_date.isoformat()} "
            "has no share ratio to adjust by"
        )
    if action.action_type == "RIGHTS":
        if p_cum is None or action.subscription_price is None:
            raise AdjustmentError(
                f"{action.ticker} RIGHTS ex_date={action.ex_date.isoformat()} requires both "
                "a cum-date price and a subscription_price to compute TERP"
            )
        return terp_factor(
            p_cum, action.ratio_old_shares, action.ratio_new_shares, action.subscription_price
        )
    return ratio_factor(action.action_type, action.ratio_old_shares, action.ratio_new_shares)


def cumulative_factor(as_of: dt.date, events: Sequence[tuple[dt.date, Decimal]]) -> Decimal:
    """The adjustment factor at date `as_of` is the product of every event's per-event
    factor whose `ex_date` is STRICTLY AFTER `as_of` -- (04-RESEARCH Architecture Patterns
    3, CRSP's CFACPR methodology: "an adjustment base date is chosen as the anchor date...
    all data on this date are unadjusted, while other data are converted based on the split
    events between the base date and the time of that data"). The most recent regime
    (as_of on/after every ex_date) is therefore exactly 1.0 by construction of this
    algorithm, never a stored default. Order of `events` does not matter -- multiplication
    is commutative, and every event is independently gated by its own `ex_date > as_of`
    test rather than by position in the sequence."""
    product = Decimal("1")
    for ex_date, factor in events:
        if ex_date > as_of:
            product *= factor
    return product.quantize(ADJ_FACTOR_QUANT, rounding=ROUND_HALF_EVEN)


# ---------------------------------------------------------------------------
# Database pipeline
# ---------------------------------------------------------------------------


def load_share_actions(conn: psycopg.Connection[Any], *, ticker: str) -> list[CorporateAction]:
    """Every SHARE_RATIO_ACTIONS row for `ticker`, ordered by ex_date. Each fetched row is
    rebuilt through `CorporateActionAdapter.validate_python` so the RIGHTS/subscription_price
    coherence rule is re-checked on the way OUT of the database, not only on the way in -- a
    row the model would reject is not something to silently skip."""
    rows = conn.execute(
        "SELECT ticker, action_type, ex_date, ratio_old_shares, ratio_new_shares, "
        "subscription_price, ratio_confidence, evidence, source, as_of "
        "FROM corporate_actions "
        "WHERE ticker = %(ticker)s AND action_type = ANY(%(types)s) AND ex_date IS NOT NULL "
        "ORDER BY ex_date",
        {"ticker": ticker, "types": sorted(SHARE_RATIO_ACTIONS)},
    ).fetchall()

    actions: list[CorporateAction] = []
    for row in rows:
        (
            row_ticker,
            action_type,
            ex_date,
            ratio_old_shares,
            ratio_new_shares,
            subscription_price,
            ratio_confidence,
            evidence,
            source,
            as_of,
        ) = row
        try:
            action = CorporateActionAdapter.validate_python(
                {
                    "schema_version": 1,
                    "ticker": row_ticker,
                    "action_type": action_type,
                    "ex_date": ex_date,
                    "ratio_old_shares": ratio_old_shares,
                    "ratio_new_shares": ratio_new_shares,
                    "subscription_price": subscription_price,
                    "ratio_confidence": ratio_confidence,
                    "evidence": evidence,
                    "source": source,
                    "as_of": as_of,
                }
            )
        except Exception as exc:
            raise AdjustmentError(
                f"{row_ticker} {action_type} ex_date={ex_date}: stored corporate action "
                f"failed re-validation on the way out of the database: {exc}"
            ) from exc
        actions.append(action)
    return actions


def cum_close_before(
    conn: psycopg.Connection[Any], *, ticker: str, ex_date: dt.date
) -> tuple[dt.date, Decimal]:
    """The last price bar strictly before the ex-date FOR THIS TICKER. Deliberately NOT
    engine/etl/calendar.previous_trading_day: (a) the oracle covers only
    2021-12-01..2026-07-31 while ohlcv reaches back to 2021-08-18, so BBRI's 2021-09-08
    ex-date is outside it and previous_trading_day would raise CalendarRangeError; and
    (b) TERP needs the last bar that actually traded for THIS ticker, which is not the
    same as the last day the market was open (a suspended ticker has no bar). Row
    presence in ohlcv is the right oracle for this one question."""
    row = conn.execute(
        "SELECT ts, close FROM ohlcv WHERE ticker = %(ticker)s AND ts < %(ex_date)s "
        "ORDER BY ts DESC LIMIT 1",
        {"ticker": ticker, "ex_date": ex_date},
    ).fetchone()
    if row is None:
        raise AdjustmentError(
            f"no ohlcv bar before {ticker} ex-date {ex_date.isoformat()}: the cum-date "
            "price TERP needs is not ingested, so this action cannot be adjusted"
        )
    cum_ts: dt.date = row[0]
    cum_close = Decimal(str(row[1]))
    return cum_ts, cum_close


# Every ohlcv column NOT NULL without a default besides (ticker, ts) themselves. Postgres
# validates NOT NULL on the PROPOSED insert tuple before it ever checks for a conflict --
# an `INSERT ... ON CONFLICT (ticker, ts) DO UPDATE SET adj_factor = ...` that supplies only
# (ticker, ts, adj_factor) raises NotNullViolation even when the row already exists,
# because Postgres builds the candidate row (defaulting every unlisted NOT NULL column to
# NULL) before conflict resolution decides it will take the UPDATE branch instead
# (verified empirically 2026-08-17 against live Postgres 18, both via psycopg and psql).
# `write_adj_factors` therefore carries each row's own current values for these columns
# through to `db.upsert_many` so the candidate tuple is always valid -- `update_columns`
# still restricts what actually changes on conflict to `adj_factor` alone.
_PASSTHROUGH_NOT_NULL_COLUMNS = (
    "open",
    "high",
    "low",
    "close",
    "volume",
    "value",
    "source",
    "as_of",
)


def compute_adj_factors(conn: psycopg.Connection[Any], *, ticker: str) -> list[dict[str, object]]:
    """One dict per ohlcv row for `ticker`, always carrying `ticker`, `ts` and `adj_factor`,
    plus this row's own current values for every other NOT NULL ohlcv column (see
    `_PASSTHROUGH_NOT_NULL_COLUMNS`) so `write_adj_factors` can upsert through
    `db.upsert_many` without tripping a NOT NULL violation on the candidate insert tuple.
    Builds the `events` list once (resolving each RIGHTS action's cum-date price via
    `cum_close_before`), then computes a running product newest-to-oldest -- O(rows +
    events) rather than O(rows * events) from re-multiplying the whole event list per row --
    while `cumulative_factor` stays the reference implementation the running product is
    tested against."""
    actions = load_share_actions(conn, ticker=ticker)

    events: list[tuple[dt.date, Decimal]] = []
    for action in actions:
        p_cum: Decimal | None = None
        if action.action_type == "RIGHTS":
            _, p_cum = cum_close_before(conn, ticker=ticker, ex_date=action.ex_date)
        factor = event_factor(action, p_cum)
        events.append((action.ex_date, factor))

    ohlcv_rows = conn.execute(
        "SELECT ts, open, high, low, close, volume, value, source, as_of FROM ohlcv "
        "WHERE ticker = %(ticker)s ORDER BY ts",
        {"ticker": ticker},
    ).fetchall()

    # Running product, newest-to-oldest: events are already sorted by ex_date ascending
    # (load_share_actions' ORDER BY ex_date), so walking `ohlcv_rows` newest-first and
    # `events` from the end lets each event's factor be folded in exactly once, the first
    # time a `ts` crosses below its `ex_date`.
    sorted_events = sorted(events, key=lambda item: item[0])
    results: list[dict[str, object]] = []
    running_product = Decimal("1")
    event_index = len(sorted_events) - 1
    for row in reversed(ohlcv_rows):
        ts: dt.date = row[0]
        while event_index >= 0 and sorted_events[event_index][0] > ts:
            running_product *= sorted_events[event_index][1]
            event_index -= 1
        result: dict[str, object] = dict(zip(_PASSTHROUGH_NOT_NULL_COLUMNS, row[1:], strict=True))
        result["ticker"] = ticker
        result["ts"] = ts
        result["adj_factor"] = running_product.quantize(ADJ_FACTOR_QUANT, rounding=ROUND_HALF_EVEN)
        results.append(result)
    results.reverse()
    return results


def write_adj_factors(conn: psycopg.Connection[Any], *, ticker: str) -> int:
    """Compute and upsert `adj_factor` for every ohlcv row of `ticker`, through
    `db.upsert_many` only -- never a hand-written INSERT/UPDATE. Idempotent: running twice
    leaves identical values and the same row count, since `ON CONFLICT (ticker, ts) DO
    UPDATE` never inserts a new row for a (ticker, ts) that isn't already present. Each row
    carries its own current NOT-NULL-column values as passthrough (see
    `_PASSTHROUGH_NOT_NULL_COLUMNS`) so the candidate insert tuple never trips a NOT NULL
    violation; `update_columns=("adj_factor",)` still restricts the actual change on
    conflict to `adj_factor` alone."""
    rows = compute_adj_factors(conn, ticker=ticker)
    return db.upsert_many(
        conn,
        table="ohlcv",
        columns=("ticker", "ts", "adj_factor", *_PASSTHROUGH_NOT_NULL_COLUMNS),
        conflict_key=("ticker", "ts"),
        update_columns=("adj_factor",),
        rows=rows,
    )


@dataclass(frozen=True)
class AdjustedBar:
    ts: dt.date
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: int
    value: int  # RAW -- never adjusted, see module docstring invariant 3
    adj_factor: Decimal


def adjusted_bars(
    conn: psycopg.Connection[Any], *, ticker: str, start: dt.date, end: dt.date
) -> list[AdjustedBar]:
    """One `AdjustedBar` per ohlcv row for `ticker` in [start, end]. open/high/low/close are
    scaled by the row's own `adj_factor` and quantized to NUMERIC(18,4); `volume` is
    inversely scaled (more shares existed after a split, so historical volume must scale
    UP to stay share-count-consistent with today's series) and quantized to a whole share
    count; `value` (IDR turnover) passes through untouched -- it is already cash-
    denominated and invariant under a share-count change (invariant 3). Raises
    AdjustmentError if any row in the range has a NULL adj_factor: the backfill has not run
    for this ticker, and silently treating NULL as 1.0 is exactly the "unadjusted row looks
    adjusted" failure infra/schema.sql's own column comment warns about."""
    rows = conn.execute(
        "SELECT ts, open, high, low, close, volume, value, adj_factor FROM ohlcv "
        "WHERE ticker = %(ticker)s AND ts BETWEEN %(start)s AND %(end)s ORDER BY ts",
        {"ticker": ticker, "start": start, "end": end},
    ).fetchall()

    bars: list[AdjustedBar] = []
    for row in rows:
        ts, open_, high, low, close, volume, value, adj_factor = row
        if adj_factor is None:
            raise AdjustmentError(
                f"{ticker} {ts.isoformat()}: adj_factor is NULL -- the backfill has not run "
                "for this ticker; refusing to default a NULL factor to 1.0"
            )
        factor = Decimal(str(adj_factor))
        bars.append(
            AdjustedBar(
                ts=ts,
                open=(Decimal(str(open_)) * factor).quantize(
                    PRICE_QUANT, rounding=ROUND_HALF_EVEN
                ),
                high=(Decimal(str(high)) * factor).quantize(
                    PRICE_QUANT, rounding=ROUND_HALF_EVEN
                ),
                low=(Decimal(str(low)) * factor).quantize(PRICE_QUANT, rounding=ROUND_HALF_EVEN),
                close=(Decimal(str(close)) * factor).quantize(
                    PRICE_QUANT, rounding=ROUND_HALF_EVEN
                ),
                volume=int(
                    (Decimal(volume) / factor).quantize(Decimal("1"), rounding=ROUND_HALF_EVEN)
                ),
                value=int(value),
                adj_factor=factor,
            )
        )
    return bars


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def _parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python -m engine.compute.adjust",
        description="DATA-06/DATA-07: compute and store ohlcv.adj_factor from stored "
        "corporate actions -- TERP for rights issues, share ratio for splits/reverse "
        "splits/bonus shares.",
    )
    parser.add_argument(
        "--tickers",
        type=str,
        default=None,
        help="comma-separated ticker codes, default: universe/tracked.yml",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="compute and print a per-ticker summary of distinct factor values, writing nothing",
    )
    parser.add_argument(
        "--dsn", type=str, default=None, help="Postgres DSN, default: IDX_POSTGRES_DSN"
    )
    return parser.parse_args(argv)


def main(argv: list[str]) -> int:
    """One line per ticker: rows, distinct factor count, earliest ts. Returns 1 if any
    ticker raised AdjustmentError, after processing every other ticker -- one bad ticker
    must not silently abort the rest of the run."""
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
                rows = compute_adj_factors(conn, ticker=ticker)
            except AdjustmentError as exc:
                print(f"{ticker}: ERROR {exc}")
                had_error = True
                continue

            distinct_factors = sorted({row["adj_factor"] for row in rows})  # type: ignore[type-var]
            earliest = rows[0]["ts"] if rows else None
            print(
                f"{ticker}: {len(rows)} rows, {len(distinct_factors)} distinct factor(s), "
                f"earliest={earliest}"
            )

            if not args.dry_run:
                written = write_adj_factors(conn, ticker=ticker)
                print(f"{ticker}: wrote {written} row(s)")

    return 1 if had_error else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
