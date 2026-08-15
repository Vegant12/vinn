"""Tests for engine/etl/ohlcv_flow.py -- DATA-17: rerunning ingestion changes no row counts
and creates no duplicates, proven against a real PostgreSQL instance.

Every test here is marked integration (see the decorator on each test below) and uses the
`pg_conn` fixture (engine/tests/conftest.py, skips without `--run-integration`) plus a
ScriptedFetcher returning the REAL captured `idx_stock_summary_sample.json` payload -- no
network. Tickers are chosen from within that fixture (AADI, AALI -- the 20-record sample does
not include the tracked-universe tickers).
"""
from __future__ import annotations

import copy
import datetime as dt
import json
from pathlib import Path
from typing import Any, cast

import psycopg
import pytest

from engine.etl import ohlcv_flow
from engine.ingest.result import FetchResult, Ok, StaleData, TextFetchResult

FIXTURE = Path(__file__).parent / "fixtures" / "idx_stock_summary_sample.json"


def _fixture_payload() -> dict[str, object]:
    return cast("dict[str, object]", json.loads(FIXTURE.read_text(encoding="utf-8")))


class ScriptedFetcher:
    def __init__(self, result: FetchResult) -> None:
        self.result = result
        self.calls: list[tuple[str, str]] = []

    def fetch_json(self, path: str, *, referer_page: str) -> FetchResult:
        self.calls.append((path, referer_page))
        return self.result

    def fetch_text(self, path: str, *, referer_page: str) -> TextFetchResult:
        raise AssertionError("not used")


@pytest.mark.integration
def test_rerunning_a_loaded_date_changes_no_row_counts(
    pg_conn: psycopg.Connection[Any],
) -> None:
    day = dt.date(2026, 8, 4)
    tickers = ["AADI", "AALI"]
    fetcher = ScriptedFetcher(Ok(data=_fixture_payload()))

    ohlcv_flow.run_for_date(pg_conn, fetcher, day, tickers=tickers, as_of=day, force=True)
    ohlcv_flow.run_for_date(pg_conn, fetcher, day, tickers=tickers, as_of=day, force=True)

    ohlcv_count = pg_conn.execute("SELECT count(*) FROM ohlcv").fetchone()
    flow_count = pg_conn.execute("SELECT count(*) FROM flow").fetchone()
    assert ohlcv_count is not None and ohlcv_count[0] == len(tickers)
    assert flow_count is not None and flow_count[0] == len(tickers)


@pytest.mark.integration
def test_rerun_updates_rather_than_duplicates(pg_conn: psycopg.Connection[Any]) -> None:
    day = dt.date(2026, 8, 4)
    tickers = ["AADI"]

    payload1 = _fixture_payload()
    fetcher1 = ScriptedFetcher(Ok(data=payload1))
    ohlcv_flow.run_for_date(pg_conn, fetcher1, day, tickers=tickers, as_of=day, force=True)

    payload2 = copy.deepcopy(payload1)
    data = payload2["data"]
    assert isinstance(data, list)
    for record in data:
        if record.get("StockCode") == "AADI":
            record["Close"] = 9999.0
    fetcher2 = ScriptedFetcher(Ok(data=payload2))
    ohlcv_flow.run_for_date(pg_conn, fetcher2, day, tickers=tickers, as_of=day, force=True)

    count = pg_conn.execute("SELECT count(*) FROM ohlcv").fetchone()
    assert count is not None and count[0] == 1
    close_row = pg_conn.execute("SELECT close FROM ohlcv WHERE ticker = 'AADI'").fetchone()
    assert close_row is not None and float(close_row[0]) == 9999.0


@pytest.mark.integration
def test_run_log_gate_prevents_a_second_fetch(pg_conn: psycopg.Connection[Any]) -> None:
    day = dt.date(2026, 8, 4)
    tickers = ["AADI"]
    fetcher = ScriptedFetcher(Ok(data=_fixture_payload()))

    first = ohlcv_flow.run_for_date(pg_conn, fetcher, day, tickers=tickers, as_of=day)
    second = ohlcv_flow.run_for_date(pg_conn, fetcher, day, tickers=tickers, as_of=day)

    assert first.status == "OK"
    assert second.status == "SKIPPED"
    assert len(fetcher.calls) == 1


@pytest.mark.integration
def test_every_stored_row_carries_source_and_as_of(pg_conn: psycopg.Connection[Any]) -> None:
    day = dt.date(2026, 8, 4)
    tickers = ["AADI", "AALI"]
    fetcher = ScriptedFetcher(Ok(data=_fixture_payload()))

    ohlcv_flow.run_for_date(pg_conn, fetcher, day, tickers=tickers, as_of=day)

    null_ohlcv = pg_conn.execute(
        "SELECT count(*) FROM ohlcv WHERE source IS NULL OR as_of IS NULL"
    ).fetchone()
    null_flow = pg_conn.execute(
        "SELECT count(*) FROM flow WHERE source IS NULL OR as_of IS NULL"
    ).fetchone()
    sources = pg_conn.execute("SELECT DISTINCT source FROM ohlcv").fetchall()

    assert null_ohlcv is not None and null_ohlcv[0] == 0
    assert null_flow is not None and null_flow[0] == 0
    assert sources == [("IDX_GETSTOCKSUMMARY",)]


@pytest.mark.integration
def test_stale_run_is_retried_not_skipped(pg_conn: psycopg.Connection[Any]) -> None:
    day = dt.date(2026, 8, 4)
    tickers = ["AADI"]
    stale_fetcher = ScriptedFetcher(
        StaleData(feed="stock_summary", reason="non_json_response", retriable=False)
    )

    stale_outcome = ohlcv_flow.run_for_date(pg_conn, stale_fetcher, day, tickers=tickers, as_of=day)
    assert stale_outcome.status == "STALE"

    log_row = pg_conn.execute(
        "SELECT status FROM etl_run_log WHERE source = %(source)s AND run_key = %(run_key)s",
        {"source": ohlcv_flow.ETL_SOURCE, "run_key": day.isoformat()},
    ).fetchone()
    assert log_row is not None and log_row[0] == "STALE"

    good_fetcher = ScriptedFetcher(Ok(data=_fixture_payload()))
    ok_outcome = ohlcv_flow.run_for_date(pg_conn, good_fetcher, day, tickers=tickers, as_of=day)

    assert ok_outcome.status == "OK"
    count = pg_conn.execute("SELECT count(*) FROM ohlcv").fetchone()
    assert count is not None and count[0] == 1
