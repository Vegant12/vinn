"""DATA-04/08/12/15 tests for engine/ingest/httpx_fetch.py.

FakeClient/RaisingClient stand in for httpx.Client, mirroring test_idx_fetch.py's
FakeSession/RaisingSession. No network access. No real sleeps -- every retry/pace test
injects a fake `sleep`.
"""
from __future__ import annotations

import dataclasses
import random
from collections.abc import Mapping

from engine.ingest.httpx_fetch import (
    BROWSER_UA,
    HTTPX_PACE_MAX_SECONDS,
    HTTPX_PACE_MIN_SECONDS,
    BytesOk,
    HttpxFetcher,
    default_httpx_retrying,
    pace_httpx,
)
from engine.ingest.idx_fetch import MAX_ATTEMPTS, Fetcher, fetch_with_retry
from engine.ingest.result import REASON_RETRIES_EXHAUSTED, Ok, StaleData, TextOk

BASE_URL = "https://www.bi.go.id"


@dataclasses.dataclass
class FakeResponse:
    status_code: int = 200
    headers: Mapping[str, str] = dataclasses.field(
        default_factory=lambda: {"content-type": "application/json"}
    )
    text: str = "{}"
    content: bytes = b"{}"


@dataclasses.dataclass
class _Call:
    url: str
    headers: dict[str, str]


class FakeClient:
    def __init__(self, responses: list[FakeResponse]) -> None:
        self.calls: list[_Call] = []
        self._responses = list(responses)

    def get(
        self, url: str, *, headers: dict[str, str] | None = None, timeout: int = 0
    ) -> FakeResponse:
        self.calls.append(_Call(url=url, headers=headers or {}))
        return self._responses.pop(0) if self._responses else FakeResponse()


class RaisingClient:
    """A client whose .get() always raises -- exercises the try/except HTTP-error path."""

    def __init__(self, exc: Exception) -> None:
        self._exc = exc
        self.calls = 0

    def get(
        self, url: str, *, headers: dict[str, str] | None = None, timeout: int = 0
    ) -> FakeResponse:
        self.calls += 1
        raise self._exc


def _fetcher(responses: list[FakeResponse]) -> tuple[HttpxFetcher, FakeClient]:
    fake = FakeClient(responses)
    return HttpxFetcher(base_url=BASE_URL, client_factory=lambda: fake), fake


class ScriptedFetcher:
    """Mirrors test_idx_fetch.py's ScriptedFetcher -- feeds fetch_with_retry a scripted
    sequence of FetchResult values without touching the network."""

    def __init__(self, results: list[Ok | StaleData]) -> None:
        self.results = list(results)
        self.calls = 0

    def fetch_json(self, path: str, *, referer_page: str) -> Ok | StaleData:
        self.calls += 1
        return self.results[min(self.calls - 1, len(self.results) - 1)]

    def fetch_text(self, path: str, *, referer_page: str) -> TextOk | StaleData:
        raise AssertionError("not used")


# ---------------------------------------------------------------------------
# (1) 200 JSON returns Ok
# ---------------------------------------------------------------------------


def test_fetch_json_returns_ok_with_parsed_data() -> None:
    fetcher, _ = _fetcher([FakeResponse(text='{"a": 1}')])
    result = fetcher.fetch_json("/x", referer_page="")

    assert isinstance(result, Ok)
    assert result.data == {"a": 1}


# ---------------------------------------------------------------------------
# (2) every request carries the BROWSER_UA header
# ---------------------------------------------------------------------------


def test_every_request_carries_browser_ua() -> None:
    fetcher, fake = _fetcher([FakeResponse(text="{}")])
    fetcher.fetch_json("/x", referer_page="")

    assert fake.calls[0].headers["User-Agent"] == BROWSER_UA


# ---------------------------------------------------------------------------
# (3) a raised transport exception degrades to StaleData, never propagates
# ---------------------------------------------------------------------------


def test_transport_exception_degrades_to_stale_data() -> None:
    raising = RaisingClient(TimeoutError("boom"))
    fetcher = HttpxFetcher(base_url=BASE_URL, client_factory=lambda: raising)

    result = fetcher.fetch_json("/x", referer_page="")

    assert isinstance(result, StaleData)
    assert result.retriable is True
    assert "TimeoutError" in result.reason


# ---------------------------------------------------------------------------
# (4) a 503 returns StaleData(retriable=True)
# ---------------------------------------------------------------------------


def test_503_is_retriable() -> None:
    fetcher, _ = _fetcher([FakeResponse(status_code=503, text="")])
    result = fetcher.fetch_json("/x", referer_page="")

    assert isinstance(result, StaleData)
    assert result.retriable is True


# ---------------------------------------------------------------------------
# (5) a 404 returns StaleData(retriable=False)
# ---------------------------------------------------------------------------


def test_404_is_not_retriable() -> None:
    fetcher, _ = _fetcher([FakeResponse(status_code=404, text="")])
    result = fetcher.fetch_json("/x", referer_page="")

    assert isinstance(result, StaleData)
    assert result.retriable is False


# ---------------------------------------------------------------------------
# (6) fetch_bytes refuses an oversized body
# ---------------------------------------------------------------------------


def test_fetch_bytes_ok_under_cap() -> None:
    fetcher, _ = _fetcher([FakeResponse(content=b"small payload")])
    result = fetcher.fetch_bytes("/file.zip", referer_page="", max_bytes=1024)

    assert isinstance(result, BytesOk)
    assert result.payload == b"small payload"


def test_fetch_bytes_refuses_oversized_content_length_header() -> None:
    fetcher, _ = _fetcher(
        [
            FakeResponse(
                headers={"content-type": "application/zip", "content-length": "999999999"},
                content=b"irrelevant",
            )
        ]
    )
    result = fetcher.fetch_bytes("/file.zip", referer_page="", max_bytes=1024)

    assert isinstance(result, StaleData)
    assert result.reason == "oversized_response"
    assert result.retriable is False


def test_fetch_bytes_refuses_oversized_actual_payload() -> None:
    fetcher, _ = _fetcher([FakeResponse(content=b"x" * 2048)])
    result = fetcher.fetch_bytes("/file.zip", referer_page="", max_bytes=1024)

    assert isinstance(result, StaleData)
    assert result.reason == "oversized_response"
    assert result.retriable is False


# ---------------------------------------------------------------------------
# (7) HttpxFetcher satisfies the Fetcher protocol
# ---------------------------------------------------------------------------


def test_httpx_fetcher_satisfies_fetcher_protocol() -> None:
    fake = FakeClient([])
    fetcher = HttpxFetcher(base_url=BASE_URL, client_factory=lambda: fake)
    assert isinstance(fetcher, Fetcher)


def test_construction_with_no_client_factory_issues_no_request() -> None:
    # Exercises the default httpx.Client() construction path without a network call.
    fetcher = HttpxFetcher(base_url="https://x.invalid")
    assert isinstance(fetcher, Fetcher)


# ---------------------------------------------------------------------------
# (8) retries are bounded
# ---------------------------------------------------------------------------


def test_retries_bounded_to_max_attempts() -> None:
    fetcher = ScriptedFetcher([StaleData(feed="f", reason="http_error", retriable=True)])
    retrying = default_httpx_retrying("my-feed", sleep=lambda _s: None)

    result = fetch_with_retry(fetcher, "/x", referer_page="", retrying=retrying)

    assert isinstance(result, StaleData)
    assert result.feed == "my-feed"
    assert result.reason == REASON_RETRIES_EXHAUSTED
    assert result.retriable is False
    assert fetcher.calls == MAX_ATTEMPTS


def test_pace_httpx_sleeps_once_within_bounds() -> None:
    sleeps: list[float] = []
    delay = pace_httpx(sleep=sleeps.append, rng=random.Random(0))

    assert len(sleeps) == 1
    assert HTTPX_PACE_MIN_SECONDS <= sleeps[0] <= HTTPX_PACE_MAX_SECONDS
    assert delay == sleeps[0]


def test_fetch_text_routes_through_classify_text_response() -> None:
    fetcher, _ = _fetcher(
        [
            FakeResponse(
                status_code=200,
                headers={"content-type": "text/html; charset=utf-8"},
                text="<html>no challenge here</html>",
            )
        ]
    )
    result = fetcher.fetch_text("/page.html", referer_page="")
    assert isinstance(result, TextOk)
    assert result.text == "<html>no challenge here</html>"


def test_referer_header_set_when_referer_page_given() -> None:
    fetcher, fake = _fetcher([FakeResponse(text="{}")])
    fetcher.fetch_json("/x", referer_page="/some/page")

    assert fake.calls[0].headers["Referer"] == f"{BASE_URL}/some/page"
