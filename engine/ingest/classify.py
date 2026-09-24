"""engine/ingest/classify.py -- ACCESS-03. Classify every response BEFORE json.loads.

See CLAUDE.md 3.6.
"""
from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Protocol

from engine.ingest.result import (
    REASON_CHALLENGE,
    REASON_HTTP_ERROR,
    REASON_MALFORMED_JSON,
    REASON_NON_JSON,
    FetchResult,
    Ok,
    StaleData,
    TextFetchResult,
    TextOk,
)

CHALLENGE_MARKER = "Just a moment"   # ACCESS-03: Cloudflare JS challenge, distinct from a block
JSON_CONTENT_TYPE = "application/json"
RETRIABLE_STATUS = frozenset({429, 500, 502, 503, 504})


class HasHeadersAndText(Protocol):
    status_code: int
    headers: Mapping[str, str]
    text: str


def classify_response(resp: HasHeadersAndText, *, feed: str) -> FetchResult:
    # ACCESS-03 / CLAUDE.md 3.1: a Cloudflare JS challenge is a distinct condition from a
    # generic HTTP error "and should trigger a longer backoff" -- regardless of what status
    # code it happens to be served with. Live-reproduced 2026-09-24: idx.co.id serves this
    # exact challenge page with a 403, not the 200 a status-code-first check would assume.
    # This check MUST run before the status_code branch below, or every real challenge is
    # misfiled as a permanent, non-retriable http_error and never gets retried.
    if CHALLENGE_MARKER in resp.text:
        return StaleData(feed=feed, reason=REASON_CHALLENGE, retriable=True)

    if resp.status_code >= 400:
        return StaleData(
            feed=feed,
            reason=REASON_HTTP_ERROR,
            retriable=resp.status_code in RETRIABLE_STATUS,
        )

    content_type = resp.headers.get("content-type", "")
    if JSON_CONTENT_TYPE not in content_type:
        return StaleData(feed=feed, reason=REASON_NON_JSON, retriable=False)

    try:
        return Ok(data=json.loads(resp.text))
    except json.JSONDecodeError as exc:
        # Should be unreachable given the content-type check above; if it fires, the
        # content-type header itself was misleading -- treat as non-retriable and
        # surface loudly rather than silently retrying forever.
        return StaleData(feed=feed, reason=f"{REASON_MALFORMED_JSON}: {exc}", retriable=False)


def classify_text_response(resp: HasHeadersAndText, *, feed: str) -> TextFetchResult:
    # The notasi khusus page (/id/perusahaan-tercatat/notasi-khusus, needed by Spike 2 in
    # plan 02-06) is HTML behind the same Cloudflare gate -- 02-RESEARCH.md Pitfall 2.
    # Same ordering fix as classify_response above, same reason: a challenge can arrive with
    # any status code and must be detected before the status_code branch runs.
    if CHALLENGE_MARKER in resp.text:
        return StaleData(feed=feed, reason=REASON_CHALLENGE, retriable=True)

    if resp.status_code >= 400:
        return StaleData(
            feed=feed,
            reason=REASON_HTTP_ERROR,
            retriable=resp.status_code in RETRIABLE_STATUS,
        )

    return TextOk(text=resp.text)
