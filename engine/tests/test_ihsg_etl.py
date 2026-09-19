"""Tests for engine/etl/ihsg.py (DATA-08 write side) and engine/etl/calendar.py (read side).

Task 1/2 tests are offline (ScriptedFetcher double + FakeConn, no network, no real Postgres).
Task 3 (calendar.py) tests are @pytest.mark.integration against the real `pg_conn` fixture,
skipped without --run-integration.
"""

from __future__ import annotations

import base64
import datetime as dt
import json
from collections.abc import Sequence
from decimal import Decimal
from pathlib import Path
from typing import Any, cast

import psycopg
import pytest

from engine.etl import db
from engine.etl.calendar import (
    CalendarRangeError,
    count_trading_days,
    is_trading_day,
    loaded_range,
    previous_trading_day,
    trading_days_between,
)
from engine.etl.ihsg import (
    INDEX_DAILY_COLUMNS,
    SOURCE_CHART,
    SOURCE_MONTH,
    backfill,
    fetch_chart,
    fetch_month,
    month_query,
    parse_chart,
    parse_month,
    run_for_month,
    top_up,
)
from engine.ingest.result import FetchResult, Ok, StaleData, TextFetchResult

FIXTURE_MONTH = Path(__file__).parent / "fixtures" / "idx_digitalstatistic_ihsg_202109.json"
FIXTURE_CHART = Path(__file__).parent / "fixtures" / "idx_index_chart_composite.json"


# ---------------------------------------------------------------------------
# Test doubles
# ---------------------------------------------------------------------------


class ScriptedFetcher:
    """Returns scripted FetchResults in order, one per fetch_json call. Records every call's
    (path, referer_page) for assertion."""

    def __init__(self, results: Sequence[FetchResult]) -> None:
        self._results = list(results)
        self.calls: list[tuple[str, str]] = []

    def fetch_json(self, path: str, *, referer_page: str) -> FetchResult:
        self.calls.append((path, referer_page))
        if not self._results:
            raise AssertionError("ScriptedFetcher: no more scripted results")
        return self._results.pop(0)

    def fetch_text(self, path: str, *, referer_page: str) -> TextFetchResult:
        raise AssertionError("fetch_text not used by engine.etl.ihsg")


class _FakeCursorResult:
    def __init__(self, result: tuple[Any, ...] | None) -> None:
        self._result = result

    def fetchone(self) -> tuple[Any, ...] | None:
        return self._result


class _FakeCursor:
    def __init__(self, recorder: list[tuple[str, list[dict[str, object]]]]) -> None:
        self._recorder = recorder

    def __enter__(self) -> _FakeCursor:
        return self

    def __exit__(self, *exc: object) -> None:
        return None

    def executemany(self, sql: str, rows: Sequence[dict[str, object]]) -> None:
        self._recorder.append((sql, list(rows)))


class FakeConn:
    """Fakes the subset of psycopg.Connection that run_log.run() and db.upsert_many() need."""

    def __init__(self, *, already_done_result: bool = False) -> None:
        self.upserts: list[tuple[str, list[dict[str, object]]]] = []
        self.run_log_calls: list[tuple[str, object]] = []
        self._already_done_result = already_done_result

    def execute(self, sql: str, params: object = None) -> _FakeCursorResult:
        self.run_log_calls.append((sql, params))
        if "SELECT 1 FROM etl_run_log" in sql:
            return _FakeCursorResult((1,) if self._already_done_result else None)
        return _FakeCursorResult(None)

    def cursor(self) -> _FakeCursor:
        return _FakeCursor(self.upserts)


def _fake() -> tuple[psycopg.Connection[Any], FakeConn]:
    conn = FakeConn()
    return cast("psycopg.Connection[Any]", conn), conn


# ---------------------------------------------------------------------------
# Task 1: fetch + parse
# ---------------------------------------------------------------------------


def test_month_query_is_exact_base64_json_with_no_whitespace() -> None:
    encoded = month_query(2021, 9)

    decoded = json.loads(base64.b64decode(encoded))
    assert decoded == {"year": 2021, "month": 9, "quarter": 0, "type": "monthly"}
    # No whitespace in the encoded JSON -- decode the raw bytes and check for a space/newline.
    raw = base64.b64decode(encoded)
    assert b" " not in raw
    assert b"\n" not in raw


def test_fetch_month_calls_digitalstatistic_with_correct_query_and_referer() -> None:
    fetcher = ScriptedFetcher([Ok(data={})])

    fetch_month(fetcher, 2021, 9)

    assert len(fetcher.calls) == 1
    path, referer = fetcher.calls[0]
    assert "DigitalStatistic/GetApiData" in path
    assert "urlName=LINK_DAILY_IDX_INDICES" in path
    assert f"query={month_query(2021, 9)}" in path
    assert referer == "/en/market-data/stock-index"


def test_fetch_chart_calls_getindexchart_with_correct_period_and_referer() -> None:
    fetcher = ScriptedFetcher([Ok(data={})])

    fetch_chart(fetcher, period="1Y")

    assert len(fetcher.calls) == 1
    path, referer = fetcher.calls[0]
    assert "GetIndexChart" in path
    assert "indexCode=COMPOSITE" in path
    assert "period=1Y" in path
    assert referer == "/en/market-data/stock-index"


def test_fetch_chart_raises_valueerror_for_invalid_period_without_fetching() -> None:
    fetcher = ScriptedFetcher([])

    with pytest.raises(ValueError, match="5Y"):
        fetch_chart(fetcher, period="5Y")

    assert fetcher.calls == []


def test_fetch_month_propagates_staledata_without_raising() -> None:
    fetcher = ScriptedFetcher(
        [StaleData(feed="ihsg_month:2021-09", reason="non_json_response", retriable=False)]
    )

    result = fetch_month(fetcher, 2021, 9)

    assert isinstance(result, StaleData)
    assert result.retriable is False


@pytest.mark.skipif(not FIXTURE_MONTH.exists(), reason="real IHSG month fixture not captured")
def test_parse_month_over_real_fixture() -> None:
    payload = json.loads(FIXTURE_MONTH.read_text(encoding="utf-8"))

    rows = parse_month(payload)

    assert rows
    for day, close in rows:
        assert dt.date(2021, 9, 1) <= day <= dt.date(2021, 9, 30)
        assert close > 0


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"data": []},
        {"data": [{"months": None}]},
        None,
        [],
        "not a dict",
    ],
)
def test_parse_month_is_total_never_raises_on_malformed_shapes(payload: object) -> None:
    assert parse_month(payload) == []


def test_parse_month_drops_null_or_zero_close_rows_not_stored_as_zero() -> None:
    payload = {
        "data": [
            {
                "Name": "Composite Index",
                "months": [
                    {"date": "2021-09-01", "close": {"value": 6090.93}},
                    {"date": "2021-09-02", "close": {"value": 0}},
                    {"date": "2021-09-03", "close": None},
                    {"date": "2021-09-04", "close": {"value": None}},
                    {"date": "2021-09-06", "close": {"value": 6126.94}},
                ],
            }
        ]
    }

    rows = parse_month(payload)

    assert [day.isoformat() for day, _ in rows] == ["2021-09-01", "2021-09-06"]
    assert rows[0][1] == Decimal("6090.93")


def test_parse_month_ignores_non_composite_index_entries() -> None:
    """Regression test for a real bug caught by the live-Postgres calendar.py integration
    tests: the real DigitalStatistic payload's `data` list carries one entry PER IDX INDEX
    (Composite, LQ45, every sector index -- 38 in a real single-month response), not one entry
    for the whole request. Flattening every entry's `months` together silently multiplied 22
    real IHSG trading days into 836 phantom rows."""
    payload = {
        "data": [
            {
                "Name": "Composite Index",
                "months": [{"date": "2021-09-01", "close": {"value": 6090.93}}],
            },
            {"Name": "LQ45", "months": [{"date": "2021-09-01", "close": {"value": 900.0}}]},
            {
                "Name": "IDX Sector Energy",
                "months": [{"date": "2021-09-01", "close": {"value": 1200.0}}],
            },
        ]
    }

    rows = parse_month(payload)

    assert rows == [(dt.date(2021, 9, 1), Decimal("6090.93"))]


@pytest.mark.skipif(not FIXTURE_MONTH.exists(), reason="real IHSG month fixture not captured")
def test_parse_month_over_real_fixture_returns_exactly_22_trading_days() -> None:
    """The real September 2021 fixture has exactly 22 trading days for the Composite Index
    alone -- pins the fix for the multi-index flattening bug above against real data."""
    payload = json.loads(FIXTURE_MONTH.read_text(encoding="utf-8"))

    rows = parse_month(payload)

    assert len(rows) == 22


@pytest.mark.skipif(not FIXTURE_CHART.exists(), reason="real IHSG chart fixture not captured")
def test_parse_chart_over_real_fixture() -> None:
    payload = json.loads(FIXTURE_CHART.read_text(encoding="utf-8"))

    rows = parse_chart(payload)

    assert rows
    for day, close in rows:
        assert isinstance(day, dt.date)
        assert close > 0


def test_parse_chart_returns_empty_for_null_chartdata() -> None:
    assert parse_chart({"ChartData": None}) == []
    assert parse_chart({}) == []
    assert parse_chart(None) == []


def test_parse_chart_decodes_epoch_millisecond_dates() -> None:
    payload = {"ChartData": [{"Date": 1755216000000, "XLabel": "8", "Close": 7898.375}]}

    rows = parse_chart(payload)

    assert rows == [(dt.date(2025, 8, 15), Decimal("7898.375"))]


# ---------------------------------------------------------------------------
# Task 2: run_for_month, backfill
# ---------------------------------------------------------------------------


def test_run_for_month_already_ok_skips_without_fetching() -> None:
    conn = cast("psycopg.Connection[Any]", FakeConn(already_done_result=True))
    fetcher = ScriptedFetcher([])

    outcome = run_for_month(conn, fetcher, 2021, 9, as_of=dt.date(2026, 8, 14))

    assert outcome.status == "SKIPPED"
    assert outcome.rows_written == 0
    assert fetcher.calls == []


def test_run_for_month_staledata_yields_stale_with_zero_upserts() -> None:
    conn, fake = _fake()
    fetcher = ScriptedFetcher([StaleData(feed="x", reason="cloudflare_challenge", retriable=False)])

    outcome = run_for_month(conn, fetcher, 2021, 9, as_of=dt.date(2026, 8, 14))

    assert outcome.status == "STALE"
    assert outcome.rows_written == 0
    assert outcome.reason == "cloudflare_challenge"
    assert fake.upserts == []


@pytest.mark.skipif(not FIXTURE_MONTH.exists(), reason="real IHSG month fixture not captured")
def test_run_for_month_success_upserts_index_daily_with_composite_code() -> None:
    conn, fake = _fake()
    payload = json.loads(FIXTURE_MONTH.read_text(encoding="utf-8"))
    fetcher = ScriptedFetcher([Ok(data=payload)])
    expected_rows = parse_month(payload)

    outcome = run_for_month(conn, fetcher, 2021, 9, as_of=dt.date(2026, 8, 14))

    assert outcome.status == "OK"
    assert outcome.rows_written == len(expected_rows)
    assert len(fake.upserts) == 1
    sql, rows = fake.upserts[0]
    assert "index_daily" in sql
    assert "ON CONFLICT (index_code, ts)" in sql
    assert rows
    for row in rows:
        assert row["index_code"] == "COMPOSITE"
        assert row["source"] == SOURCE_MONTH
        assert set(row) == set(INDEX_DAILY_COLUMNS)


def test_run_for_month_zero_rows_parsed_is_partial_not_ok() -> None:
    conn, fake = _fake()
    payload: dict[str, object] = {"data": [{"months": []}]}
    fetcher = ScriptedFetcher([Ok(data=payload)])

    outcome = run_for_month(conn, fetcher, 2021, 9, as_of=dt.date(2026, 8, 14))

    assert outcome.status == "PARTIAL"
    assert outcome.reason == "no_rows_parsed"
    assert outcome.rows_written == 0
    assert fake.upserts == []


@pytest.mark.skipif(not FIXTURE_MONTH.exists(), reason="real IHSG month fixture not captured")
def test_backfill_three_months_issues_three_fetches_and_two_paces() -> None:
    conn, _ = _fake()
    payload = json.loads(FIXTURE_MONTH.read_text(encoding="utf-8"))
    fetcher = ScriptedFetcher([Ok(data=payload), Ok(data=payload), Ok(data=payload)])
    sleeps: list[float] = []

    outcomes = backfill(
        conn,
        fetcher,
        start_year_month=(2021, 9),
        end_year_month=(2021, 11),
        as_of=dt.date(2026, 8, 14),
        sleep=sleeps.append,
    )

    assert len(outcomes) == 3
    assert all(o.status == "OK" for o in outcomes)
    assert len(fetcher.calls) == 3
    assert len(sleeps) == 2


@pytest.mark.skipif(not FIXTURE_CHART.exists(), reason="real IHSG chart fixture not captured")
def test_top_up_success_upserts_index_daily_with_chart_source() -> None:
    conn, fake = _fake()
    payload = json.loads(FIXTURE_CHART.read_text(encoding="utf-8"))
    fetcher = ScriptedFetcher([Ok(data=payload)])
    expected_rows = parse_chart(payload)

    outcome = top_up(conn, fetcher, as_of=dt.date(2026, 8, 14))

    assert outcome.status == "OK"
    assert outcome.rows_written == len(expected_rows)
    assert outcome.run_key == "chart:2026-08-14"
    sql, rows = fake.upserts[0]
    assert "index_daily" in sql
    for row in rows:
        assert row["index_code"] == "COMPOSITE"
        assert row["source"] == SOURCE_CHART


def test_top_up_staledata_yields_stale_with_zero_upserts() -> None:
    conn, fake = _fake()
    fetcher = ScriptedFetcher(
        [StaleData(feed="ihsg_chart:1M", reason="cloudflare_challenge", retriable=False)]
    )

    outcome = top_up(conn, fetcher, as_of=dt.date(2026, 8, 14))

    assert outcome.status == "STALE"
    assert outcome.source == SOURCE_CHART
    assert fake.upserts == []


class _StatefulConn:
    """In-memory etl_run_log + index_daily -- just the SQL run_log.run() and top_up() issue.
    Unlike FakeConn it remembers what earlier calls wrote, which the same-day-refetch bug needs."""

    def __init__(self) -> None:
        self.runs: dict[tuple[str, str], str] = {}
        self.days: set[dt.date] = set()

    def execute(self, sql: str, params: Any = None) -> _FakeCursorResult:
        key = (params["source"], params["run_key"]) if params and "run_key" in params else None
        if "SELECT 1 FROM etl_run_log" in sql:
            return _FakeCursorResult((1,) if self.runs.get(key) == "OK" else None)  # type: ignore[arg-type]
        if "SELECT 1 FROM index_daily" in sql:
            return _FakeCursorResult((1,) if params["day"] in self.days else None)
        if sql.startswith("INSERT INTO etl_run_log"):
            self.runs[key] = "FAILED"  # type: ignore[index]
        elif sql.startswith("UPDATE etl_run_log"):
            self.runs[key] = params["status"]  # type: ignore[index]
        return _FakeCursorResult(None)

    def cursor(self) -> _FakeCursor:
        recorder: list[tuple[str, list[dict[str, object]]]] = []
        outer = self

        class _Cursor(_FakeCursor):
            def executemany(self, sql: str, rows: Sequence[dict[str, object]]) -> None:
                outer.days.update(row["ts"] for row in rows)  # type: ignore[misc]

        return _Cursor(recorder)


def _chart(*days: dt.date) -> Ok:
    def epoch_ms(d: dt.date) -> int:
        return int(dt.datetime(d.year, d.month, d.day, tzinfo=dt.UTC).timestamp() * 1000)

    return Ok(data={"ChartData": [{"Date": epoch_ms(d), "Close": 6400.5} for d in days]})


def test_top_up_refetches_same_day_until_the_as_of_bar_lands() -> None:
    """2026-09-17 regression: an OK top-up made before IDX published the day's bar (the 09:09 WIB
    manual kickstart) must not stop the 20:00/22:00 fires from fetching it once it exists."""
    day = dt.date(2026, 9, 17)
    conn = _StatefulConn()
    typed = cast("psycopg.Connection[Any]", conn)

    early = top_up(typed, ScriptedFetcher([_chart(day - dt.timedelta(days=1))]), as_of=day)
    assert early.status == "OK"
    assert day not in conn.days

    late = top_up(typed, ScriptedFetcher([_chart(day - dt.timedelta(days=1), day)]), as_of=day)
    assert late.status == "OK"  # was SKIPPED, with the bar never fetched
    assert day in conn.days

    # Bar is in: idempotency is intact -- a further fire makes zero fetches.
    done = top_up(typed, ScriptedFetcher([]), as_of=day)
    assert done.status == "SKIPPED"


# ---------------------------------------------------------------------------
# Task 3: calendar.py -- the trading-day oracle (integration, live Postgres)
# ---------------------------------------------------------------------------


def _seed_index_daily(conn: psycopg.Connection[Any]) -> list[dt.date]:
    payload = json.loads(FIXTURE_MONTH.read_text(encoding="utf-8"))
    rows = parse_month(payload)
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
                "source": SOURCE_MONTH,
                "as_of": day,
            }
            for day, close in rows
        ],
    )
    return sorted(day for day, _ in rows)


@pytest.mark.integration
def test_is_trading_day_true_for_a_loaded_date(pg_conn: psycopg.Connection[Any]) -> None:
    dates = _seed_index_daily(pg_conn)

    assert is_trading_day(pg_conn, dates[0]) is True


@pytest.mark.integration
def test_is_trading_day_false_for_a_saturday_inside_the_range(
    pg_conn: psycopg.Connection[Any],
) -> None:
    dates = _seed_index_daily(pg_conn)
    saturday = dt.date(2021, 9, 4)
    assert saturday.strftime("%A") == "Saturday"
    assert dates[0] <= saturday <= dates[-1]
    assert saturday not in dates

    assert is_trading_day(pg_conn, saturday) is False


@pytest.mark.integration
def test_is_trading_day_raises_for_a_date_outside_the_loaded_range(
    pg_conn: psycopg.Connection[Any],
) -> None:
    _seed_index_daily(pg_conn)

    with pytest.raises(CalendarRangeError, match="2019-01-01"):
        is_trading_day(pg_conn, dt.date(2019, 1, 1))


@pytest.mark.integration
def test_loaded_range_raises_when_nothing_is_loaded(pg_conn: psycopg.Connection[Any]) -> None:
    with pytest.raises(CalendarRangeError):
        loaded_range(pg_conn)


@pytest.mark.integration
def test_trading_days_between_returns_ordered_loaded_days(
    pg_conn: psycopg.Connection[Any],
) -> None:
    dates = _seed_index_daily(pg_conn)

    result = trading_days_between(pg_conn, dates[0], dates[-1])

    assert result == dates


@pytest.mark.integration
def test_previous_trading_day_returns_the_prior_loaded_day(
    pg_conn: psycopg.Connection[Any],
) -> None:
    dates = _seed_index_daily(pg_conn)

    assert previous_trading_day(pg_conn, dates[5]) == dates[4]


@pytest.mark.integration
def test_previous_trading_day_raises_when_none_exists_in_range(
    pg_conn: psycopg.Connection[Any],
) -> None:
    dates = _seed_index_daily(pg_conn)

    with pytest.raises(CalendarRangeError):
        previous_trading_day(pg_conn, dates[0])


@pytest.mark.integration
def test_count_trading_days_matches_seeded_count(pg_conn: psycopg.Connection[Any]) -> None:
    dates = _seed_index_daily(pg_conn)

    assert count_trading_days(pg_conn, dates[0], dates[-1]) == len(dates)
