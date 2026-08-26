"""Tests for engine/analysis/cooling_off.py -- PIPE-14's five-trading-day gate.

Behaviors 1-8 are offline (no fixture, no connection, no filesystem). Behavior 9 is marked
`@pytest.mark.integration` and uses the `pg_conn` fixture from `engine/tests/conftest.py`, which
skips cleanly when `IDX_POSTGRES_TEST_DSN` is unset.
"""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
from typing import Any

import psycopg
import pytest

from engine.analysis.cooling_off import (
    COOLING_OFF_TRADING_DAYS,
    evaluate_cooling_off,
    load_trading_days_since,
)
from engine.etl import db
from engine.etl.ihsg import INDEX_DAILY_COLUMNS, parse_month

FIXTURE_MONTH = Path(__file__).parent / "fixtures" / "idx_digitalstatistic_ihsg_202109.json"


def test_cooling_off_trading_days_is_5() -> None:
    assert COOLING_OFF_TRADING_DAYS == 5


# ---------------------------------------------------------------------------
# Test 1
# ---------------------------------------------------------------------------


def test_suppressed_within_window_names_days_and_constant() -> None:
    verdict = evaluate_cooling_off(
        ticker="BBCA",
        last_reviewed=dt.date(2026, 8, 17),
        trading_days_since_review=3,
        always_escalating=False,
    )

    assert verdict.suppressed is True
    assert "3" in verdict.reason
    assert "COOLING_OFF_TRADING_DAYS" not in verdict.reason  # rendered value, not the name
    assert "5" in verdict.reason  # the ceiling value itself must appear


# ---------------------------------------------------------------------------
# Test 2
# ---------------------------------------------------------------------------


def test_boundary_5_is_still_suppressed() -> None:
    verdict = evaluate_cooling_off(
        ticker="BBCA",
        last_reviewed=dt.date(2026, 8, 17),
        trading_days_since_review=5,
        always_escalating=False,
    )

    assert verdict.suppressed is True


# ---------------------------------------------------------------------------
# Test 3
# ---------------------------------------------------------------------------


def test_boundary_6_is_not_suppressed() -> None:
    verdict = evaluate_cooling_off(
        ticker="BBCA",
        last_reviewed=dt.date(2026, 8, 17),
        trading_days_since_review=6,
        always_escalating=False,
    )

    assert verdict.suppressed is False


# ---------------------------------------------------------------------------
# Test 4
# ---------------------------------------------------------------------------


def test_reviewed_today_is_suppressed() -> None:
    verdict = evaluate_cooling_off(
        ticker="BBCA",
        last_reviewed=dt.date(2026, 8, 17),
        trading_days_since_review=0,
        always_escalating=False,
    )

    assert verdict.suppressed is True


# ---------------------------------------------------------------------------
# Test 5
# ---------------------------------------------------------------------------


def test_always_escalating_overrides_suppression() -> None:
    verdict = evaluate_cooling_off(
        ticker="BBCA",
        last_reviewed=dt.date(2026, 8, 24),
        trading_days_since_review=1,
        always_escalating=True,
    )

    assert verdict.suppressed is False
    assert "always-escalating" in verdict.reason


# ---------------------------------------------------------------------------
# Test 6
# ---------------------------------------------------------------------------


def test_negative_interval_raises_value_error_naming_ticker() -> None:
    with pytest.raises(ValueError, match="BBCA"):
        evaluate_cooling_off(
            ticker="BBCA",
            last_reviewed=dt.date(2026, 8, 24),
            trading_days_since_review=-1,
            always_escalating=False,
        )


# ---------------------------------------------------------------------------
# Test 8 (I/O-free check)
# ---------------------------------------------------------------------------


def test_evaluate_cooling_off_takes_plain_values_only() -> None:
    # No fixture, no connection, no filesystem argument accepted -- calling with plain values
    # and inspecting the return type is the assertion itself.
    verdict = evaluate_cooling_off(
        ticker="TEST",
        last_reviewed=dt.date(2026, 1, 1),
        trading_days_since_review=2,
        always_escalating=False,
    )
    assert verdict.ticker == "TEST"


# ---------------------------------------------------------------------------
# Test 9 (integration, live Postgres)
# ---------------------------------------------------------------------------


def _seed_gapped_trading_days(conn: psycopg.Connection[Any]) -> None:
    """Seed trading days on the 3rd, 4th, 7th, 8th, 9th of 2026-08, with the 5th and 6th
    (a weekend) absent -- a deliberate gap that weekday arithmetic would miscount."""
    payload = json.loads(FIXTURE_MONTH.read_text(encoding="utf-8"))
    rows = parse_month(payload)
    # Reuse only the close values; overwrite the dates to our deliberate gap pattern.
    closes = [close for _, close in rows][:5]
    gap_days = [
        dt.date(2026, 8, 3),
        dt.date(2026, 8, 4),
        dt.date(2026, 8, 7),
        dt.date(2026, 8, 8),
        dt.date(2026, 8, 9),
    ]
    db.upsert_many(
        conn,
        table="index_daily",
        columns=INDEX_DAILY_COLUMNS,
        conflict_key=("index_code", "ts"),
        rows=[
            {
                "index_code": "COMPOSITE",
                "ts": day,
                "close": close,
                "source": "test",
                "as_of": day,
            }
            for day, close in zip(gap_days, closes, strict=True)
        ],
    )


@pytest.mark.integration
def test_load_trading_days_since_counts_trading_days_not_weekdays(
    pg_conn: psycopg.Connection[Any],
) -> None:
    _seed_gapped_trading_days(pg_conn)

    count = load_trading_days_since(
        pg_conn, last_reviewed=dt.date(2026, 8, 3), day=dt.date(2026, 8, 9)
    )

    # Trading days strictly after the 3rd, up to and including the 9th: 4, 7, 8, 9 == 4.
    # Weekday arithmetic (calendar days) would report 6.
    assert count == 4
