"""engine/ingest/classify.py -- ACCESS-03. Classify every response BEFORE json.loads. See CLAUDE.md 3.6."""
from __future__ import annotations

from collections.abc import Mapping
from typing import Protocol

from engine.ingest.result import FetchResult, TextFetchResult

CHALLENGE_MARKER = "Just a moment"   # ACCESS-03: Cloudflare JS challenge, distinct from a block
JSON_CONTENT_TYPE = "application/json"
RETRIABLE_STATUS = frozenset({429, 500, 502, 503, 504})


class HasHeadersAndText(Protocol):
    status_code: int
    headers: Mapping[str, str]
    text: str


def classify_response(resp: HasHeadersAndText, *, feed: str) -> FetchResult:
    raise NotImplementedError("RED phase stub -- ACCESS-03 not yet implemented")


def classify_text_response(resp: HasHeadersAndText, *, feed: str) -> TextFetchResult:
    # The notasi khusus page (/id/perusahaan-tercatat/notasi-khusus, needed by Spike 2 in
    # plan 02-06) is HTML behind the same Cloudflare gate -- 02-RESEARCH.md Pitfall 2.
    raise NotImplementedError("RED phase stub -- ACCESS-03 not yet implemented")
