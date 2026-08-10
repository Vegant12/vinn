"""engine/ingest/result.py -- ACCESS-04. Typed fetch outcomes; a degraded feed is a value,
not an exception.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Ok:
    data: object                       # parsed JSON payload


@dataclass(frozen=True)
class TextOk:
    text: str                          # raw HTML/text body, ACCESS-03 already applied


@dataclass(frozen=True)
class StaleData:
    feed: str                          # e.g. "TradingSummary/GetStockSummary"
    reason: str                        # one of REASON_* below
    retriable: bool


REASON_CHALLENGE = "cloudflare_challenge"      # ACCESS-03: transient, back off longer
REASON_NON_JSON = "non_json_response"          # ACCESS-03: a genuine block, do not retry
REASON_HTTP_ERROR = "http_error"               # non-2xx before content-type even matters
REASON_MALFORMED_JSON = "malformed_json_despite_header"
REASON_RETRIES_EXHAUSTED = "retries_exhausted"  # ACCESS-04, set by the retry wrapper in 02-03

FetchResult = Ok | StaleData
TextFetchResult = TextOk | StaleData
