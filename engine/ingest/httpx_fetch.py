"""engine/ingest/httpx_fetch.py -- DATA-04/08/12/15. The fetch path for www.bi.go.id,
web.ksei.co.id, and IDX's index-data endpoints (GetIndexChart / DigitalStatistic/GetApiData).

None of these three hosts are behind Cloudflare bot management. bi.go.id RST-drops
connections carrying library-default User-Agent strings (python-requests/..., a bare
Mozilla/5.0, curl/...) -- confirmed empirically in 03-RESEARCH.md Pitfall 4 by testing
multiple UA strings live: a full browser UA and even an EMPTY UA both succeeded, only the
library-default strings were blocked. This is a UA heuristic, not TLS fingerprinting, so
the module deliberately uses a plain HTTP client rather than a TLS-impersonating one --
reaching for the heavier tool here would encode a threat model that does not apply to
these hosts and would obscure the real, narrower difference in access profile.

If IDX's index endpoints ever start challenging under sustained backfill-scale load
(03-RESEARCH.md Assumption A3 -- only lightly tested so far), swap in
engine.ingest.idx_fetch's TLS-impersonating fetcher for that specific base URL. Same
domain, same Fetcher protocol, no redesign required.

Reuses engine.ingest.classify / engine.ingest.result unchanged -- the same Ok/StaleData
vocabulary and the same "never raise past this boundary" discipline that
engine/ingest/idx_fetch.py established for IDX traffic.
"""
from __future__ import annotations

import random
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

from tenacity import (
    RetryCallState,
    Retrying,
    retry_if_result,
    stop_after_attempt,
    stop_after_delay,
    wait_exponential,
    wait_random,
)

from engine.ingest.classify import (
    RETRIABLE_STATUS,
    HasHeadersAndText,
    classify_response,
    classify_text_response,
)
from engine.ingest.idx_fetch import (
    BACKOFF_MAX_SECONDS,
    MAX_ATTEMPTS,
    MAX_TOTAL_SECONDS,
)
from engine.ingest.result import (
    REASON_HTTP_ERROR,
    REASON_RETRIES_EXHAUSTED,
    FetchResult,
    StaleData,
    TextFetchResult,
)

# 03-RESEARCH.md Pitfall 4: a realistic browser UA is required for bi.go.id; harmless,
# and set defensively, for web.ksei.co.id and the IDX index endpoints too.
BROWSER_UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/128.0 Safari/537.36"
)

# 03-RESEARCH.md: no evidence BI/KSEI need IDX's 2-5s pacing floor (idx_fetch.py's
# PACE_MIN_SECONDS/PACE_MAX_SECONDS), but issuing unbounded request rates against
# someone else's free public service is still not acceptable -- T-03-13.
HTTPX_PACE_MIN_SECONDS = 0.5
HTTPX_PACE_MAX_SECONDS = 1.5

DEFAULT_MAX_BYTES = 25 * 1024 * 1024  # 25 MiB -- generous cap above any observed KSEI/XBRL zip


@dataclass(frozen=True)
class BytesOk:
    """fetch_bytes' success value. Defined locally rather than added to
    engine/ingest/result.py, which is Phase 2 frozen surface -- this module owns its own
    binary-payload result type."""

    payload: bytes


class _ClientLike(Protocol):
    """Structural shape this module needs from an HTTP client -- satisfied by
    httpx.Client and by the test suite's FakeClient/RaisingClient doubles, mirroring
    engine/ingest/idx_fetch.py's _SessionLike."""

    def get(
        self, url: str, *, headers: dict[str, str] | None = None, timeout: int = 0
    ) -> HasHeadersAndText: ...


class HttpxFetcher:
    """Fetcher-protocol-satisfying adapter for non-Cloudflare sources. No session
    warm-up and no per-page Referer caching -- BI/KSEI/IDX-index need neither (unlike
    engine/ingest/idx_fetch.py's CurlCffiFetcher, which warms a page to acquire a
    Cloudflare cookie before the data request)."""

    def __init__(
        self,
        *,
        base_url: str,
        client_factory: Callable[[], _ClientLike] | None = None,
        timeout: int = 30,
    ) -> None:
        self._base = base_url
        self._timeout = timeout
        if client_factory is not None:
            self._client: _ClientLike = client_factory()
        else:
            import httpx

            # httpx.Client.get's signature is broader than _ClientLike's (extra optional
            # kwargs), which mypy treats as structurally incompatible even though every
            # call this module makes is accepted at runtime -- same rationale as the
            # matching type: ignore in engine/ingest/idx_fetch.py.
            self._client = httpx.Client(timeout=timeout)  # type: ignore[assignment]

    def _url(self, path: str) -> str:
        if path.startswith("http://") or path.startswith("https://"):
            return path
        return self._base + path

    def _headers(self, referer_page: str) -> dict[str, str]:
        headers = {"User-Agent": BROWSER_UA, "Accept": "*/*"}
        if referer_page:
            headers["Referer"] = self._url(referer_page)
        return headers

    def _get(self, path: str, *, referer_page: str) -> HasHeadersAndText | StaleData:
        try:
            return self._client.get(
                self._url(path),
                headers=self._headers(referer_page),
                timeout=self._timeout,
            )
        except Exception as exc:
            # A socket timeout, DNS failure, or connection reset (Pitfall 4's UA-block
            # failure mode) is a degraded feed, not a crash -- same discipline as
            # idx_fetch.CurlCffiFetcher._get.
            return StaleData(
                feed=path,
                reason=f"{REASON_HTTP_ERROR}: {type(exc).__name__}",
                retriable=True,
            )

    def fetch_json(self, path: str, *, referer_page: str) -> FetchResult:
        resp = self._get(path, referer_page=referer_page)
        if isinstance(resp, StaleData):
            return resp
        return classify_response(resp, feed=path)

    def fetch_text(self, path: str, *, referer_page: str) -> TextFetchResult:
        resp = self._get(path, referer_page=referer_page)
        if isinstance(resp, StaleData):
            return resp
        return classify_text_response(resp, feed=path)

    def fetch_bytes(
        self,
        path: str,
        *,
        referer_page: str,
        max_bytes: int = DEFAULT_MAX_BYTES,
    ) -> BytesOk | StaleData:
        """For the KSEI ownership ZIP (and, defensively, any other binary payload this
        module is later asked to fetch). T-03-09: an unbounded download from an external
        host is a zip-bomb/DoS vector, so this refuses anything over max_bytes -- checked
        against a declared Content-Length header BEFORE touching the body when present,
        and against the actual decoded payload size regardless (a server can omit or lie
        about Content-Length)."""
        resp = self._get(path, referer_page=referer_page)
        if isinstance(resp, StaleData):
            return resp
        if resp.status_code >= 400:
            return StaleData(
                feed=path,
                reason=REASON_HTTP_ERROR,
                retriable=resp.status_code in RETRIABLE_STATUS,
            )

        content_length = resp.headers.get("content-length") or resp.headers.get(
            "Content-Length"
        )
        if content_length is not None:
            try:
                declared = int(content_length)
            except ValueError:
                declared = None
            if declared is not None and declared > max_bytes:
                return StaleData(feed=path, reason="oversized_response", retriable=False)

        payload: bytes | None = getattr(resp, "content", None)
        if payload is None:
            payload = resp.text.encode("utf-8")
        if len(payload) > max_bytes:
            return StaleData(feed=path, reason="oversized_response", retriable=False)
        return BytesOk(payload=payload)


def pace_httpx(
    *,
    sleep: Callable[[float], None] = time.sleep,
    rng: random.Random | None = None,
) -> float:
    """T-03-13: pace BI/KSEI/IDX-index requests between HTTPX_PACE_MIN_SECONDS and
    HTTPX_PACE_MAX_SECONDS with jitter -- mirrors engine.ingest.idx_fetch.pace()'s shape
    at a source-appropriate (much lower) floor. Call this BETWEEN distinct requests in a
    loop; the retry wait below covers retries only."""
    delay = (rng or random).uniform(HTTPX_PACE_MIN_SECONDS, HTTPX_PACE_MAX_SECONDS)
    sleep(delay)
    return delay


def _should_retry(result: FetchResult) -> bool:
    return isinstance(result, StaleData) and result.retriable


def _exhausted(feed: str) -> Callable[[RetryCallState], FetchResult]:
    def _callback(_state: RetryCallState) -> FetchResult:
        return StaleData(feed=feed, reason=REASON_RETRIES_EXHAUSTED, retriable=False)

    return _callback


def default_httpx_retrying(feed: str, *, sleep: Callable[[float], None] | None = None) -> Retrying:
    """Mirrors engine.ingest.idx_fetch.default_retrying: same retry_if_result on
    StaleData.retriable, same bounded stop (MAX_ATTEMPTS attempts OR MAX_TOTAL_SECONDS
    wall clock -- reused from idx_fetch.py rather than redefined, since "bounded retry"
    is a project-wide convention, not an IDX-specific one), same exhausted-retries
    callback shape."""
    return Retrying(
        retry=retry_if_result(_should_retry),
        wait=wait_random(min=HTTPX_PACE_MIN_SECONDS, max=HTTPX_PACE_MAX_SECONDS)
        + wait_exponential(multiplier=1, min=0, max=BACKOFF_MAX_SECONDS),
        stop=stop_after_attempt(MAX_ATTEMPTS) | stop_after_delay(MAX_TOTAL_SECONDS),
        retry_error_callback=_exhausted(feed),
        sleep=sleep if sleep is not None else time.sleep,
        reraise=False,
    )
