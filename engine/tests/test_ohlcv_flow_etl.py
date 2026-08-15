"""Tests for engine/etl/ohlcv_flow.py -- DATA-01/02/03/16/17.

All offline. Uses the real captured fixture engine/tests/fixtures/idx_stock_summary_sample.json
(20 records: AADI, AALI, ABBA, ... -- not the tracked-universe tickers, but real IDX payload
shape) plus ScriptedFetcher/FakeLogConn doubles -- no network, no real Postgres, no real sleep.
"""
from __future__ import annotations

import datetime as dt
import json
from decimal import Decimal
from pathlib import Path
from typing import cast

import pytest

from engine.etl import db as etl_db
from engine.etl import ohlcv_flow
from engine.ingest.result import FetchResult, Ok, StaleData, TextFetchResult

FIXTURE = Path(__file__).parent / "fixtures" / "idx_stock_summary_sample.json"


def _fixture_payload() -> dict[str, object]:
    return cast("dict[str, object]", json.loads(FIXTURE.read_text(encoding="utf-8")))


# ---------------------------------------------------------------------------
# Task 1: pure record-to-row transforms
# ---------------------------------------------------------------------------


def test_to_ohlcv_row_maps_every_column() -> None:
    record = {
        "StockCode": " bbca ",
        "OpenPrice": 8000.0,
        "High": 8100.0,
        "Low": 7900.0,
        "Close": 8050.0,
        "Previous": 8025.0,
        "Volume": 1500000.0,
        "Value": 12075000000.0,
        "Frequency": 321.0,
        "ListedShares": 24000000000.0,
    }

    row = ohlcv_flow.to_ohlcv_row(record, ts=dt.date(2026, 8, 4), as_of=dt.date(2026, 8, 5))

    assert row == {
        "ticker": "BBCA",
        "ts": dt.date(2026, 8, 4),
        "open": Decimal("8000.0"),
        "high": Decimal("8100.0"),
        "low": Decimal("7900.0"),
        "close": Decimal("8050.0"),
        "prev_close": Decimal("8025.0"),
        "volume": 1500000,
        "value": 12075000000,
        "frequency": 321,
        "listed_shares": 24000000000,
        "source": "IDX_GETSTOCKSUMMARY",
        "as_of": dt.date(2026, 8, 5),
    }
    assert set(row) == set(ohlcv_flow.OHLCV_COLUMNS)


def test_to_ohlcv_row_value_and_frequency_are_copied_not_derived() -> None:
    """DATA-02: value/frequency come from Value/Frequency, not from price times shares."""
    record = {
        "StockCode": "BBCA",
        "OpenPrice": 8000,
        "High": 8100,
        "Low": 7900,
        "Close": 8050,
        "Previous": 8000,
        "Volume": 100,
        "Value": 999999999,  # deliberately not price times volume (which would be 805000)
        "Frequency": 42,
    }

    row = ohlcv_flow.to_ohlcv_row(record, ts=dt.date(2026, 8, 4), as_of=dt.date(2026, 8, 4))

    assert row is not None
    assert row["value"] == 999999999
    assert row["frequency"] == 42


def test_to_ohlcv_row_never_includes_adj_factor() -> None:
    record = {
        "StockCode": "BBCA",
        "OpenPrice": 8000,
        "High": 8100,
        "Low": 7900,
        "Close": 8050,
        "Previous": 8000,
        "Volume": 100,
        "Value": 1000,
        "Frequency": 10,
    }

    row = ohlcv_flow.to_ohlcv_row(record, ts=dt.date(2026, 8, 4), as_of=dt.date(2026, 8, 4))

    assert row is not None
    assert "adj_factor" not in row


@pytest.mark.parametrize("close_value", [0, 0.0, None])
def test_to_ohlcv_row_zero_or_none_close_is_a_gap(close_value: object) -> None:
    record = {
        "StockCode": "BBCA",
        "OpenPrice": 8000,
        "High": 8100,
        "Low": 7900,
        "Close": close_value,
        "Previous": 8000,
        "Volume": 100,
        "Value": 1000,
    }

    assert (
        ohlcv_flow.to_ohlcv_row(record, ts=dt.date(2026, 8, 4), as_of=dt.date(2026, 8, 4)) is None
    )


def test_to_ohlcv_row_missing_frequency_key_is_none_not_zero() -> None:
    record = {
        "StockCode": "BBCA",
        "OpenPrice": 8000,
        "High": 8100,
        "Low": 7900,
        "Close": 8050,
        "Previous": 8000,
        "Volume": 100,
        "Value": 1000,
        # Frequency deliberately absent
    }

    row = ohlcv_flow.to_ohlcv_row(record, ts=dt.date(2026, 8, 4), as_of=dt.date(2026, 8, 4))

    assert row is not None
    assert row["frequency"] is None


def test_to_ohlcv_row_parses_thousands_separators() -> None:
    record = {
        "StockCode": "BBCA",
        "OpenPrice": "8,050",
        "High": "8,100",
        "Low": "8,000",
        "Close": "8,050",
        "Previous": "8,000",
        "Volume": "1,234",
        "Value": "10,000,000",
        "Frequency": "1,234",
        "ListedShares": "24,000,000,000",
    }

    row = ohlcv_flow.to_ohlcv_row(record, ts=dt.date(2026, 8, 4), as_of=dt.date(2026, 8, 4))

    assert row is not None
    assert row["volume"] == 1234
    assert row["value"] == 10000000
    assert row["frequency"] == 1234
    assert row["listed_shares"] == 24000000000


@pytest.mark.parametrize(
    "record",
    [
        {},
        {"StockCode": 123},
        {"StockCode": "BBCA", "Close": "not-a-number"},
        {"StockCode": "BBCA", "Close": None},
        {"StockCode": "", "Close": 100},
    ],
)
def test_to_ohlcv_row_never_raises_on_malformed_input(record: dict[str, object]) -> None:
    result = ohlcv_flow.to_ohlcv_row(record, ts=dt.date(2026, 8, 4), as_of=dt.date(2026, 8, 4))
    assert result is None


def test_to_flow_row_maps_foreign_buy_sell_only() -> None:
    record = {"StockCode": "BBCA", "ForeignBuy": 1000, "ForeignSell": 500}

    row = ohlcv_flow.to_flow_row(record, ts=dt.date(2026, 8, 4), as_of=dt.date(2026, 8, 4))

    assert row is not None
    assert row["foreign_buy"] == 1000
    assert row["foreign_sell"] == 500
    assert "foreign_net" not in row
    assert set(row) == set(ohlcv_flow.FLOW_COLUMNS)


def test_to_flow_row_never_raises_on_malformed_input() -> None:
    assert ohlcv_flow.to_flow_row({}, ts=dt.date(2026, 8, 4), as_of=dt.date(2026, 8, 4)) is None
    assert (
        ohlcv_flow.to_flow_row(
            {"StockCode": None}, ts=dt.date(2026, 8, 4), as_of=dt.date(2026, 8, 4)
        )
        is None
    )


def test_to_ohlcv_row_over_real_fixture_never_raises() -> None:
    payload = _fixture_payload()
    records = payload["data"]
    assert isinstance(records, list) and records

    rows = [
        ohlcv_flow.to_ohlcv_row(record, ts=dt.date(2026, 8, 4), as_of=dt.date(2026, 8, 4))
        for record in records
    ]

    produced = [row for row in rows if row is not None]
    assert produced

    for record, row in zip(records, rows, strict=True):
        source_value = record.get("Value")
        has_value = source_value not in (None, "")
        if has_value and row is not None:
            assert row["value"] is not None


# ---------------------------------------------------------------------------
# Task 2: run_for_date, backfill, and the CLI
# ---------------------------------------------------------------------------


class ScriptedFetcher:
    def __init__(self, result: FetchResult) -> None:
        self.result = result
        self.calls: list[tuple[str, str]] = []

    def fetch_json(self, path: str, *, referer_page: str) -> FetchResult:
        self.calls.append((path, referer_page))
        return self.result

    def fetch_text(self, path: str, *, referer_page: str) -> TextFetchResult:
        raise AssertionError("not used")


class _FakeFetchOne:
    def __init__(self, found: bool) -> None:
        self._found = found

    def fetchone(self) -> tuple[int] | None:
        return (1,) if self._found else None


class FakeLogConn:
    """conn double satisfying run_log.run()'s conn.execute(...).fetchone() calls, tracking
    etl_run_log state in memory keyed by (source, run_key). No real Postgres involved."""

    def __init__(self) -> None:
        self.log: dict[tuple[str, str], str] = {}

    def execute(self, sql: str, params: dict[str, object] | None = None) -> _FakeFetchOne:
        params = params or {}
        if sql.startswith("SELECT 1 FROM etl_run_log"):
            key = (str(params["source"]), str(params["run_key"]))
            status = self.log.get(key)
            return _FakeFetchOne(status == "OK")
        if sql.startswith("INSERT INTO etl_run_log"):
            key = (str(params["source"]), str(params["run_key"]))
            self.log[key] = "FAILED"
            return _FakeFetchOne(False)
        if sql.startswith("UPDATE etl_run_log"):
            key = (str(params["source"]), str(params["run_key"]))
            self.log[key] = str(params["status"])
            return _FakeFetchOne(False)
        raise AssertionError(f"unexpected SQL: {sql}")


def _recording_upsert(
    calls: list[tuple[str, tuple[str, ...], list[dict[str, object]]]],
) -> object:
    def _fake(
        conn: object,
        *,
        table: str,
        columns: list[str],
        conflict_key: tuple[str, ...],
        update_columns: list[str] | None = None,
        rows: list[dict[str, object]],
    ) -> int:
        calls.append((table, conflict_key, list(rows)))
        return len(rows)

    return _fake


def test_run_for_date_skips_when_already_done_and_fetches_nothing() -> None:
    conn = FakeLogConn()
    conn.log[(ohlcv_flow.ETL_SOURCE, "2026-08-04")] = "OK"
    fetcher = ScriptedFetcher(Ok(data=_fixture_payload()))

    outcome = ohlcv_flow.run_for_date(
        conn,  # type: ignore[arg-type]
        fetcher,
        dt.date(2026, 8, 4),
        tickers=["AADI"],
        as_of=dt.date(2026, 8, 4),
    )

    assert outcome.status == "SKIPPED"
    assert fetcher.calls == []


def test_run_for_date_records_stale_without_raising_or_upserting(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    conn = FakeLogConn()
    calls: list[tuple[str, tuple[str, ...], list[dict[str, object]]]] = []
    monkeypatch.setattr(etl_db, "upsert_many", _recording_upsert(calls))
    # retriable=False (a genuine block, e.g. non-JSON response) so fetch_with_retry's tenacity
    # wrapper returns on the first attempt -- no real wall-clock retry sleeps in this test.
    fetcher = ScriptedFetcher(
        StaleData(feed="stock_summary", reason="non_json_response", retriable=False)
    )

    outcome = ohlcv_flow.run_for_date(
        conn,  # type: ignore[arg-type]
        fetcher,
        dt.date(2026, 8, 4),
        tickers=["AADI"],
        as_of=dt.date(2026, 8, 4),
    )

    assert outcome.status == "STALE"
    assert outcome.reason == "non_json_response"
    assert calls == []
    assert conn.log[(ohlcv_flow.ETL_SOURCE, "2026-08-04")] == "STALE"


def test_run_for_date_upserts_ohlcv_and_flow_for_present_tickers(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    conn = FakeLogConn()
    calls: list[tuple[str, tuple[str, ...], list[dict[str, object]]]] = []
    monkeypatch.setattr(etl_db, "upsert_many", _recording_upsert(calls))
    fetcher = ScriptedFetcher(Ok(data=_fixture_payload()))

    outcome = ohlcv_flow.run_for_date(
        conn,  # type: ignore[arg-type]
        fetcher,
        dt.date(2026, 8, 4),
        tickers=["AADI", "AALI"],
        as_of=dt.date(2026, 8, 4),
    )

    assert outcome.status == "OK"
    assert outcome.missing == ()
    assert len(calls) == 2
    ohlcv_call, flow_call = calls
    assert ohlcv_call[0] == "ohlcv"
    assert ohlcv_call[1] == ("ticker", "ts")
    assert {row["ticker"] for row in ohlcv_call[2]} == {"AADI", "AALI"}
    assert flow_call[0] == "flow"
    assert flow_call[1] == ("ticker", "ts")
    assert {row["ticker"] for row in flow_call[2]} == {"AADI", "AALI"}


def test_run_for_date_partial_when_a_tracked_ticker_is_absent(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    conn = FakeLogConn()
    calls: list[tuple[str, tuple[str, ...], list[dict[str, object]]]] = []
    monkeypatch.setattr(etl_db, "upsert_many", _recording_upsert(calls))
    fetcher = ScriptedFetcher(Ok(data=_fixture_payload()))

    outcome = ohlcv_flow.run_for_date(
        conn,  # type: ignore[arg-type]
        fetcher,
        dt.date(2026, 8, 4),
        tickers=["AADI", "ZZZZ"],
        as_of=dt.date(2026, 8, 4),
    )

    assert outcome.status == "PARTIAL"
    assert outcome.missing == ("ZZZZ",)


def test_backfill_walks_descending_and_paces_only_fetched_dates(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    conn = FakeLogConn()
    # The middle date is already OK -- run_for_date will SKIP it, no fetch, no pace.
    conn.log[(ohlcv_flow.ETL_SOURCE, "2026-08-04")] = "OK"
    calls: list[tuple[str, tuple[str, ...], list[dict[str, object]]]] = []
    monkeypatch.setattr(etl_db, "upsert_many", _recording_upsert(calls))
    fetcher = ScriptedFetcher(Ok(data=_fixture_payload()))
    sleep_calls: list[float] = []

    outcomes = ohlcv_flow.backfill(
        conn,  # type: ignore[arg-type]
        fetcher,
        start=dt.date(2026, 8, 3),
        end=dt.date(2026, 8, 5),
        tickers=["AADI"],
        as_of=dt.date(2026, 8, 5),
        sleep=sleep_calls.append,
    )

    assert [outcome.day for outcome in outcomes] == [
        dt.date(2026, 8, 5),
        dt.date(2026, 8, 4),
        dt.date(2026, 8, 3),
    ]
    assert outcomes[1].status == "SKIPPED"
    # Paced once: after the first fetched date (08-05). Not after the skipped middle date,
    # and not after the last date (08-03) since there is nothing further to fetch.
    assert len(sleep_calls) == 1


def test_main_dry_run_exits_zero(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        ohlcv_flow,
        "FETCHER_FACTORY",
        lambda settings: ScriptedFetcher(Ok(data=_fixture_payload())),
    )
    monkeypatch.setattr(ohlcv_flow, "SLEEP", lambda seconds: None)

    exit_code = ohlcv_flow.main(
        [
            "ohlcv_flow.py",
            "--start",
            "2026-08-04",
            "--end",
            "2026-08-05",
            "--dry-run",
            "--tickers",
            "AADI,AALI",
        ]
    )

    assert exit_code == 0


def test_main_help_lists_expected_flags(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc_info:
        ohlcv_flow.main(["ohlcv_flow.py", "--help"])

    assert exc_info.value.code == 0
    out = capsys.readouterr().out
    for flag in ("--start", "--end", "--force", "--tickers"):
        assert flag in out
