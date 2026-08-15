"""Live-database assertions that Phase 3's ROADMAP success criteria hold against whatever is
actually loaded. Every test carries the `integration` pytest marker and SKIPS (never fails)
when its table is empty -- this file is harmless before the backfill
(scripts/backfill_phase3.py) and load-bearing after it.

Deliberately NOT the shared conftest.py `pg_conn` fixture: that fixture TRUNCATES its tables
on teardown (correct discipline for the per-module ETL integration tests, which write
throwaway rows and must not leak state between tests) -- reusing it here would destroy the
real, hours-in-the-making backfill data the moment this file's first test finished. `live_conn`
below is read-mostly (idempotently (re)applies infra/schema.sql, truncates nothing) and
resolves the DSN the same way engine/etl/db.py does: `IDX_POSTGRES_DSN` (the database the
backfill actually wrote to) is preferred, falling back to `IDX_POSTGRES_TEST_DSN` only if the
former is unset, so `--run-integration` here asserts against "whatever is actually loaded" per
this plan's own must_haves, not an empty disposable test database.
"""
from __future__ import annotations

import datetime as dt
import os
from collections.abc import Iterator
from typing import Any

import psycopg
import pytest

from engine.etl.db import SCHEMA_PATH
from engine.schema.tracked_universe import load_tracked_universe

RETENTION_FLOOR = dt.date(2023, 7, 1)

# The 9 fact tables that carry `source`/`as_of` per infra/schema.sql (DATA-16). Deliberately
# excludes etl_run_log (job-level bookkeeping, not a fact table) and price_reconciliation
# (has no `as_of` column -- `checked_at` plays that role there, DATA-18).
FACT_TABLES: tuple[str, ...] = (
    "ohlcv",
    "flow",
    "index_daily",
    "ticker_flags",
    "announcements",
    "corporate_actions",
    "financials",
    "ownership",
    "macro",
)

SHARE_RATIO_ACTION_TYPES = ("SPLIT", "REVERSE_SPLIT", "RIGHTS", "BONUS")


@pytest.fixture
def live_conn() -> Iterator[psycopg.Connection[Any]]:
    dsn = os.environ.get("IDX_POSTGRES_DSN") or os.environ.get("IDX_POSTGRES_TEST_DSN")
    if not dsn:
        pytest.skip("IDX_POSTGRES_DSN and IDX_POSTGRES_TEST_DSN both unset")
    with psycopg.connect(dsn, autocommit=True) as conn:
        conn.execute(SCHEMA_PATH.read_text(encoding="utf-8"))
        yield conn


def _tracked_tickers() -> tuple[str, ...]:
    return load_tracked_universe().codes()


def _table_row_count(conn: psycopg.Connection[Any], table: str) -> int:
    if table not in FACT_TABLES:
        raise ValueError(f"unexpected table: {table!r}")
    row = conn.execute(f"SELECT count(*) FROM {table}").fetchone()  # noqa: S608 -- table is whitelisted above
    return int(row[0]) if row else 0


@pytest.mark.integration
def test_ohlcv_covers_every_tracked_ticker(live_conn: psycopg.Connection[Any]) -> None:
    if _table_row_count(live_conn, "ohlcv") == 0:
        pytest.skip("ohlcv is empty -- backfill has not run yet")

    tickers = _tracked_tickers()
    missing_tickers: list[str] = []
    short_spans: list[str] = []
    for ticker in tickers:
        row = live_conn.execute(
            "SELECT min(ts), max(ts), count(*) FROM ohlcv WHERE ticker = %(t)s", {"t": ticker}
        ).fetchone()
        if row is None or row[2] == 0:
            missing_tickers.append(ticker)
            continue
        span_days = (row[1] - row[0]).days
        if span_days < int(4.5 * 365):
            short_spans.append(f"{ticker}: {span_days} days ({row[0]}..{row[1]})")

    assert not missing_tickers, f"tracked tickers with zero ohlcv rows: {missing_tickers}"
    assert not short_spans, f"tracked tickers with under 4.5y of ohlcv span: {short_spans}"


@pytest.mark.integration
def test_turnover_and_frequency_are_present(live_conn: psycopg.Connection[Any]) -> None:
    total = _table_row_count(live_conn, "ohlcv")
    if total == 0:
        pytest.skip("ohlcv is empty -- backfill has not run yet")

    row = live_conn.execute("SELECT count(*) FROM ohlcv WHERE value IS NOT NULL").fetchone()
    non_null = int(row[0]) if row else 0
    pct = 100.0 * non_null / total
    assert pct >= 95.0, (
        f"DATA-02: only {pct:.2f}% of {total} ohlcv rows have a non-null `value` "
        f"(IDX-reported IDR turnover); expected >= 95%"
    )


@pytest.mark.integration
def test_flow_rows_accompany_ohlcv_rows(live_conn: psycopg.Connection[Any]) -> None:
    if _table_row_count(live_conn, "ohlcv") == 0 or _table_row_count(live_conn, "flow") == 0:
        pytest.skip("ohlcv or flow is empty -- backfill has not run yet")

    # Symmetric difference in (ticker, ts) between the two tables, as a count.
    row = live_conn.execute(
        """
        SELECT
            (SELECT count(*) FROM ohlcv o
                WHERE NOT EXISTS (SELECT 1 FROM flow f WHERE f.ticker = o.ticker AND f.ts = o.ts))
            +
            (SELECT count(*) FROM flow f
                WHERE NOT EXISTS (SELECT 1 FROM ohlcv o WHERE o.ticker = f.ticker AND o.ts = f.ts))
        """
    ).fetchone()
    difference = int(row[0]) if row and row[0] is not None else 0
    total_ohlcv = _table_row_count(live_conn, "ohlcv")
    tolerance = max(10, int(0.01 * total_ohlcv))  # DATA-03: allow a small, printed tolerance
    assert difference <= tolerance, (
        f"DATA-03: {difference} (ticker, ts) rows differ between ohlcv and flow "
        f"(tolerance={tolerance}, total_ohlcv={total_ohlcv})"
    )


@pytest.mark.integration
def test_trading_day_oracle_is_populated(live_conn: psycopg.Connection[Any]) -> None:
    if _table_row_count(live_conn, "index_daily") == 0:
        pytest.skip("index_daily is empty -- ihsg backfill has not run yet")

    row = live_conn.execute("SELECT count(*) FROM trading_days").fetchone()
    count = int(row[0]) if row else 0
    assert count > 1000, f"DATA-08: trading_days has only {count} rows, expected > 1000"

    sunday_row = live_conn.execute(
        "SELECT count(*) FROM trading_days WHERE extract(dow FROM ts) = 0"
    ).fetchone()
    sunday_count = int(sunday_row[0]) if sunday_row else 0
    assert sunday_count == 0, (
        f"data-quality check ON the oracle: {sunday_count} Sunday rows found in trading_days "
        f"(trading_days is row-presence, not a weekday calculation -- a Sunday row is a "
        f"source-data defect, not evidence the exchange was open)"
    )


@pytest.mark.integration
def test_every_fact_table_row_has_source_and_as_of(live_conn: psycopg.Connection[Any]) -> None:
    """Parameterized over the 9 fact tables INTERNALLY (a plain loop, not the pytest
    parametrize decorator) so this stays one collected test item -- exactly 8 integration
    test items total in this file is itself an acceptance criterion for this plan."""
    checked_any = False
    violations: list[str] = []
    for table in FACT_TABLES:
        if _table_row_count(live_conn, table) == 0:
            continue
        checked_any = True
        row = live_conn.execute(  # noqa: S608 -- table is drawn from the FACT_TABLES whitelist
            f"SELECT count(*) FROM {table} WHERE source IS NULL OR as_of IS NULL"
        ).fetchone()
        bad = int(row[0]) if row else 0
        if bad:
            violations.append(f"{table}: {bad} rows with NULL source or as_of")

    if not checked_any:
        pytest.skip("every fact table is empty -- backfill has not run yet")
    assert not violations, f"DATA-16: {violations}"


@pytest.mark.integration
def test_no_free_text_ratio_survived(live_conn: psycopg.Connection[Any]) -> None:
    if _table_row_count(live_conn, "corporate_actions") == 0:
        pytest.skip("corporate_actions is empty -- backfill has not run yet")

    placeholders = ", ".join(f"%(t{i})s" for i in range(len(SHARE_RATIO_ACTION_TYPES)))
    params = {f"t{i}": value for i, value in enumerate(SHARE_RATIO_ACTION_TYPES)}
    row = live_conn.execute(
        f"SELECT count(*) FROM corporate_actions "
        f"WHERE action_type IN ({placeholders}) "
        f"AND (ratio_old_shares IS NULL OR ratio_new_shares IS NULL)",
        params,
    ).fetchone()
    bad = int(row[0]) if row else 0
    assert bad == 0, (
        f"DATA-05: {bad} share-ratio corporate_actions rows lack an integer ratio pair "
        f"(schema.sql's ratio_required_for_share_actions CHECK should already forbid this)"
    )


@pytest.mark.integration
def test_special_notation_is_an_array_in_practice(live_conn: psycopg.Connection[Any]) -> None:
    if _table_row_count(live_conn, "ticker_flags") == 0:
        pytest.skip("ticker_flags is empty -- backfill has not run yet")

    type_row = live_conn.execute(
        "SELECT pg_typeof(special_notation)::text FROM ticker_flags LIMIT 1"
    ).fetchone()
    assert type_row is not None
    assert type_row[0] == "text[]", f"DATA-10: expected text[], got {type_row[0]!r}"

    non_empty_row = live_conn.execute(
        "SELECT count(*) FROM ticker_flags WHERE cardinality(special_notation) > 0"
    ).fetchone()
    non_empty = int(non_empty_row[0]) if non_empty_row else 0
    if non_empty == 0:
        pytest.skip(
            "no ticker_flags row currently carries a non-empty special_notation array -- "
            "the array TYPE is confirmed (text[]), but no notation has been observed yet"
        )
    assert non_empty > 0


@pytest.mark.integration
def test_no_announcements_below_retention_floor(live_conn: psycopg.Connection[Any]) -> None:
    if _table_row_count(live_conn, "announcements") == 0:
        pytest.skip("announcements is empty -- backfill has not run yet")

    row = live_conn.execute(
        "SELECT count(*) FROM announcements WHERE published_at < %(floor)s",
        {"floor": RETENTION_FLOOR},
    ).fetchone()
    bad = int(row[0]) if row else 0
    assert bad == 0, (
        f"DATA-14: {bad} announcements rows precede the retention floor "
        f"({RETENTION_FLOOR.isoformat()}) -- the guard in engine/etl/announcements.py's "
        f"run_for_window should have prevented this"
    )
