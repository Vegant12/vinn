"""Tests for engine/etl/idx_sources.py -- shared GetStockSummary / GetSecuritiesStock access.

All offline. Uses the real captured fixture engine/tests/fixtures/idx_stock_summary_sample.json
plus a RecordingFetcher double -- no network access.
"""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

from engine.etl.idx_sources import (
    SECURITIES_STOCK_PATH,
    SECURITIES_STOCK_REFERER,
    STOCK_SUMMARY_REFERER,
    fetch_securities_stock,
    fetch_stock_summary,
    rows_for_tickers,
    summary_records,
)
from engine.ingest.result import FetchResult, Ok, StaleData, TextFetchResult

FIXTURE = Path(__file__).parent / "fixtures" / "idx_stock_summary_sample.json"


class RecordingFetcher:
    def __init__(self, result: FetchResult) -> None:
        self.result = result
        self.calls: list[tuple[str, str]] = []

    def fetch_json(self, path: str, *, referer_page: str) -> FetchResult:
        self.calls.append((path, referer_page))
        return self.result

    def fetch_text(self, path: str, *, referer_page: str) -> TextFetchResult:
        raise AssertionError("not used")


def test_fetch_stock_summary_builds_correct_query() -> None:
    fetcher = RecordingFetcher(Ok(data={}))

    fetch_stock_summary(fetcher, dt.date(2026, 8, 13))

    assert len(fetcher.calls) == 1
    path, referer = fetcher.calls[0]
    assert path.endswith("?length=-1&start=0&date=20260813")
    assert referer == STOCK_SUMMARY_REFERER


def test_summary_records_over_real_fixture() -> None:
    payload = json.loads(FIXTURE.read_text(encoding="utf-8"))

    records = summary_records(payload)

    assert records
    first = records[0]
    for key in (
        "StockCode",
        "Close",
        "Value",
        "Frequency",
        "ForeignBuy",
        "ForeignSell",
        "ListedShares",
        "Remarks",
    ):
        assert key in first


def test_summary_records_degrades_on_unexpected_shapes() -> None:
    assert summary_records({}) == []
    assert summary_records([]) == []
    assert summary_records(None) == []


def test_rows_for_tickers_filters_normalizes_and_omits_missing() -> None:
    records = [
        {"StockCode": " bbca ", "Close": 8050.0},
        {"StockCode": "BBRI", "Close": 2880.0},
        {"StockCode": "GOTO", "Close": 100.0},
    ]

    result = rows_for_tickers(records, ["BBCA", "PANI"])

    assert set(result) == {"BBCA"}
    assert result["BBCA"]["Close"] == 8050.0
    assert "PANI" not in result
    assert "GOTO" not in result


def test_stale_data_propagates_out_of_fetch_stock_summary() -> None:
    fetcher = RecordingFetcher(StaleData(feed="x", reason="non_json_response", retriable=False))

    result = fetch_stock_summary(fetcher, dt.date(2026, 8, 13))

    assert isinstance(result, StaleData)
    assert result.retriable is False


def test_fetch_securities_stock_uses_correct_referer() -> None:
    fetcher = RecordingFetcher(Ok(data={}))

    fetch_securities_stock(fetcher)

    assert len(fetcher.calls) == 1
    path, referer = fetcher.calls[0]
    assert referer == SECURITIES_STOCK_REFERER
    assert path.startswith(SECURITIES_STOCK_PATH)
