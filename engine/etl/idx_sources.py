"""engine/etl/idx_sources.py -- shared GetStockSummary / GetSecuritiesStock access.

The single place two wave-3 jobs (03-05 ohlcv_flow, 03-07 ticker_flags) get IDX list data
from, so the same trading day is fetched once and interpreted twice -- not duplicated per job.
Reuses engine.ingest.idx_fetch unchanged (Fetcher protocol, fetch_with_retry, paced/bounded
retry): no new HTTP client is introduced for IDX (CLAUDE.md -- curl_cffi is load-bearing here,
plain requests/httpx get 403 on every idx.co.id path).
"""
from __future__ import annotations

import datetime as dt
import time
from collections.abc import Callable, Mapping, Sequence

from engine.config import Settings
from engine.ingest.idx_fetch import STOCK_SUMMARY_PATH as STOCK_SUMMARY_PATH
from engine.ingest.idx_fetch import STOCK_SUMMARY_REFERER as STOCK_SUMMARY_REFERER
from engine.ingest.idx_fetch import CurlCffiFetcher, Fetcher, fetch_with_retry
from engine.ingest.result import FetchResult

SECURITIES_STOCK_PATH = "/primary/StockData/GetSecuritiesStock"
SECURITIES_STOCK_REFERER = "/en/market-data/stocks-data/stock-list"


def fetch_stock_summary(fetcher: Fetcher, day: dt.date) -> FetchResult:
    """GET {STOCK_SUMMARY_PATH}?length=-1&start=0&date=YYYYMMDD via fetch_with_retry, feed name
    'stock_summary:{day.isoformat()}'. Returns Ok(payload) or StaleData -- never raises."""
    path = f"{STOCK_SUMMARY_PATH}?length=-1&start=0&date={day:%Y%m%d}"
    feed = f"stock_summary:{day.isoformat()}"
    return fetch_with_retry(fetcher, path, referer_page=STOCK_SUMMARY_REFERER, feed=feed)


def fetch_securities_stock(fetcher: Fetcher) -> FetchResult:
    """GET {SECURITIES_STOCK_PATH}?start=0&length=2000&language=en-us. Used for ListingBoard
    (DATA-09/10 via flags_from_listing_board) and ListedShares."""
    path = f"{SECURITIES_STOCK_PATH}?start=0&length=2000&language=en-us"
    return fetch_with_retry(
        fetcher, path, referer_page=SECURITIES_STOCK_REFERER, feed="securities_stock"
    )


def summary_records(payload: object) -> list[dict[str, object]]:
    """Unwrap the {'data': [...]} envelope defensively: a payload that is not a mapping, or has
    no 'data' list, returns [] rather than raising -- the caller then records STALE, per
    ACCESS-04."""
    if not isinstance(payload, Mapping):
        return []
    data = payload.get("data")
    if not isinstance(data, list):
        return []
    return [record for record in data if isinstance(record, dict)]


def rows_for_tickers(
    records: Sequence[Mapping[str, object]], tickers: Sequence[str]
) -> dict[str, dict[str, object]]:
    """Index by StockCode (stripped, uppercased) and return only the tracked tickers. A tracked
    ticker absent from the response is simply missing from the dict -- callers must treat a
    missing ticker as a gap to record, never as a zero."""
    tracked = {ticker.strip().upper() for ticker in tickers}
    result: dict[str, dict[str, object]] = {}
    for record in records:
        code = record.get("StockCode")
        if not isinstance(code, str):
            continue
        normalized = code.strip().upper()
        if normalized in tracked:
            result[normalized] = dict(record)
    return result


def _default_fetcher_factory(settings: Settings) -> Fetcher:
    return CurlCffiFetcher(base_url=settings.base_url)


# Module-level seams the test suite monkeypatches -- no network access and no real wall-clock
# sleep offline. Callers read these through the module attribute, never a bound local, so a
# monkeypatch after import still takes effect.
FETCHER_FACTORY: Callable[[Settings], Fetcher] = _default_fetcher_factory
SLEEP: Callable[[float], None] = time.sleep
