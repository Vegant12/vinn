"""engine/ingest/idx_fetch.py -- ACCESS-01/02/04/05. The only way this system talks to idx.co.id.

Wraps the verified curl_cffi recipe in CLAUDE.md section 3.1: TLS-fingerprint impersonation,
a warmed session, and a Referer matching the page a browser would have been on. Plain
requests/httpx get 403 on every idx.co.id path -- impersonation is load-bearing, not a
preference. Every response is classified (ACCESS-03) before parsing and a failure is returned
as StaleData (ACCESS-04), never raised past this boundary.
"""
from __future__ import annotations

import random
import time
from collections.abc import Callable, Mapping
from typing import Protocol, runtime_checkable

from tenacity import (
    RetryCallState,
    Retrying,
    retry_if_result,
    stop_after_attempt,
    stop_after_delay,
    wait_exponential,
    wait_random,
)

from engine.ingest.classify import HasHeadersAndText, classify_response, classify_text_response
from engine.ingest.result import (
    REASON_HTTP_ERROR,
    REASON_RETRIES_EXHAUSTED,
    FetchResult,
    StaleData,
    TextFetchResult,
)

IDX_BASE_URL = "https://www.idx.co.id"
STOCK_SUMMARY_PATH = "/primary/TradingSummary/GetStockSummary"
STOCK_SUMMARY_REFERER = "/en/market-data/trading-summary/stock-summary"  # ACCESS-01
NOTASI_KHUSUS_PATH = "/id/perusahaan-tercatat/notasi-khusus"

WARM_UP_TIMEOUT = 40  # ACCESS-01: CLAUDE.md 3.1 recipe
REQUEST_TIMEOUT = 60  # ACCESS-01

PACE_MIN_SECONDS = 2.0  # ACCESS-02: CLAUDE.md 3.1 "1 request per 2-5 seconds with jitter"
PACE_MAX_SECONDS = 5.0  # ACCESS-02
BACKOFF_MAX_SECONDS = 30.0  # ACCESS-02: bounded exponential growth on top of the pacing floor
MAX_ATTEMPTS = 5  # ACCESS-02: bounded -- attempt cap
MAX_TOTAL_SECONDS = 120.0  # ACCESS-02: bounded -- wall-clock cap


@runtime_checkable
class Fetcher(Protocol):
    def fetch_json(self, path: str, *, referer_page: str) -> FetchResult: ...
    def fetch_text(self, path: str, *, referer_page: str) -> TextFetchResult: ...


class _SessionLike(Protocol):
    """Structural shape this module needs from a session -- satisfied by both
    curl_cffi.requests.Session and the test suite's FakeSession/RaisingSession doubles."""

    def get(
        self, url: str, *, headers: dict[str, str] | None = None, timeout: int = 0
    ) -> HasHeadersAndText: ...


class CurlCffiFetcher:
    """Primary implementation. See CLAUDE.md section 3.1 for the verified recipe this wraps."""

    def __init__(
        self,
        *,
        base_url: str = IDX_BASE_URL,
        impersonate: str = "chrome",
        session_factory: Callable[[], _SessionLike] | None = None,
    ) -> None:
        self._base = base_url
        if session_factory is not None:
            self._session: _SessionLike = session_factory()
        else:
            from curl_cffi import requests as curl_requests

            # curl_cffi's stubs type Session.get with a TypedDict **kwargs unpack, which
            # mypy treats as structurally incompatible with _SessionLike's explicit
            # headers/timeout keywords even though both accept the same calls at runtime.
            self._session = curl_requests.Session(impersonate=impersonate)  # type: ignore[assignment]
        self._warmed_pages: set[str] = set()
        # 02-05: Spike 1's paced runner needs the raw response to log the Cloudflare edge
        # (cf-ray) that answered each request and to capture a real challenge-page body as a
        # test fixture. Neither is exposed by FetchResult/StaleData, so the fetcher records the
        # last data-GET response here. None until at least one successful `_get` call.
        self.last_response_headers: Mapping[str, str] | None = None
        self.last_response_text: str | None = None

    def _url(self, path: str) -> str:
        # CLAUDE.md 3.1: the API hands out /Portals/0/StaticData/... paths that 403;
        # strip the prefix.
        if path.startswith("/Portals/0"):
            path = path[len("/Portals/0") :]
        return self._base + path

    def _warm_up(self, page: str) -> None:
        if page in self._warmed_pages:
            return
        self._session.get(self._url(page), timeout=WARM_UP_TIMEOUT)
        self._warmed_pages.add(page)

    def _get(self, path: str, *, referer_page: str) -> HasHeadersAndText | StaleData:
        try:
            # ACCESS-04: warm-up shares the same network path as the data GET, so a
            # socket timeout or DNS failure there is just as much a degraded feed.
            self._warm_up(referer_page)
            resp = self._session.get(
                self._url(path),
                headers={
                    "Referer": self._url(referer_page),
                    "X-Requested-With": "XMLHttpRequest",
                    "Accept": "application/json, text/plain, */*",
                },
                timeout=REQUEST_TIMEOUT,
            )
            # 02-05: recorded for the Spike 1 runner's cf_ray_edge log field and challenge-page
            # fixture capture -- see the comment on the attribute declarations above.
            self.last_response_headers = resp.headers
            self.last_response_text = resp.text
            return resp
        except Exception as exc:
            # ACCESS-04: a socket timeout or DNS failure is a degraded feed, not a crash.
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


class PlaywrightFetcher:  # ACCESS-05, D-05 -- stub only
    """Wired-but-unimplemented fallback rung. Do not import playwright here -- it is an
    optional dependency group (D-05) that is deliberately not installed; this stub must
    import cleanly in an environment where playwright is absent."""

    def fetch_json(self, path: str, *, referer_page: str) -> FetchResult:
        raise NotImplementedError(
            "Playwright fallback is wired but unimplemented per ACCESS-05 / D-05. "
            "Implement only after Spike 1 fails and the fallback ladder (D-04) reaches "
            "this rung: (a) friendlier-ASN VM -> (b) Playwright headless Chromium -> "
            "(c) yfinance-only prices."
        )

    def fetch_text(self, path: str, *, referer_page: str) -> TextFetchResult:
        raise NotImplementedError(
            "Playwright fallback is wired but unimplemented per ACCESS-05 / D-05. "
            "Implement only after Spike 1 fails and the fallback ladder (D-04) reaches "
            "this rung: (a) friendlier-ASN VM -> (b) Playwright headless Chromium -> "
            "(c) yfinance-only prices."
        )


def pace(
    *,
    sleep: Callable[[float], None] = time.sleep,
    rng: random.Random | None = None,
) -> float:
    """ACCESS-02 / CLAUDE.md 3.1: 1 request per 2-5s with jitter. Never burst.

    Call this BETWEEN distinct requests in a loop; the retry wait below covers retries only.
    """
    delay = (rng or random).uniform(PACE_MIN_SECONDS, PACE_MAX_SECONDS)
    sleep(delay)
    return delay


def _should_retry(result: FetchResult) -> bool:
    """Anti-pattern guard: a retriable=False StaleData stops immediately rather than
    burning the retry budget on something that will never succeed."""
    return isinstance(result, StaleData) and result.retriable


def _exhausted(feed: str) -> Callable[[RetryCallState], FetchResult]:
    def _callback(_state: RetryCallState) -> FetchResult:
        # ACCESS-04: exhausted retries are a named degraded state, not a RetryError.
        return StaleData(feed=feed, reason=REASON_RETRIES_EXHAUSTED, retriable=False)

    return _callback


def default_retrying(feed: str, *, sleep: Callable[[float], None] | None = None) -> Retrying:
    return Retrying(
        retry=retry_if_result(_should_retry),
        # ACCESS-02: a jittered pacing floor (2-5s, CLAUDE.md 3.1) PLUS bounded exponential
        # growth. wait_random alone would not back off; wait_exponential alone would be a
        # fixed, fingerprintable schedule.
        wait=wait_random(min=PACE_MIN_SECONDS, max=PACE_MAX_SECONDS)
        + wait_exponential(multiplier=1, min=0, max=BACKOFF_MAX_SECONDS),
        # ACCESS-02 "bounded": both an attempt cap and a wall-clock cap.
        stop=stop_after_attempt(MAX_ATTEMPTS) | stop_after_delay(MAX_TOTAL_SECONDS),
        retry_error_callback=_exhausted(feed),
        sleep=sleep if sleep is not None else time.sleep,
        reraise=False,
    )


def fetch_with_retry(
    fetcher: Fetcher,
    path: str,
    *,
    referer_page: str,
    feed: str | None = None,
    retrying: Retrying | None = None,
) -> FetchResult:
    resolved_feed = feed if feed is not None else path
    runner = retrying if retrying is not None else default_retrying(resolved_feed)
    result: FetchResult = runner(fetcher.fetch_json, path, referer_page=referer_page)
    return result
