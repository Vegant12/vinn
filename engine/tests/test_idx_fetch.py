"""ACCESS-01/02/04/05 tests for engine/ingest/idx_fetch.py.

FakeSession/ScriptedFetcher stand in for curl_cffi.Session and a live Fetcher respectively.
No network access. No real sleeps -- every retry/pace test injects a fake `sleep`.
"""
from __future__ import annotations

import dataclasses
import random
from collections.abc import Mapping
from typing import cast

import pytest
from tenacity import RetryCallState

from engine.ingest.idx_fetch import (
    BACKOFF_MAX_SECONDS,
    MAX_ATTEMPTS,
    PACE_MAX_SECONDS,
    PACE_MIN_SECONDS,
    CurlCffiFetcher,
    Fetcher,
    PlaywrightFetcher,
    default_retrying,
    fetch_with_retry,
    pace,
)
from engine.ingest.result import (
    REASON_CHALLENGE,
    REASON_RETRIES_EXHAUSTED,
    FetchResult,
    Ok,
    StaleData,
    TextFetchResult,
    TextOk,
)

BASE_URL = "https://www.idx.co.id"


@dataclasses.dataclass
class FakeResponse:
    status_code: int = 200
    headers: Mapping[str, str] = dataclasses.field(
        default_factory=lambda: {"content-type": "application/json"}
    )
    text: str = "{}"


@dataclasses.dataclass
class _Call:
    url: str
    headers: dict[str, str]


class FakeSession:
    def __init__(self, responses: list[FakeResponse]) -> None:
        self.calls: list[_Call] = []
        self._responses = list(responses)

    def get(
        self, url: str, *, headers: dict[str, str] | None = None, timeout: int = 0
    ) -> FakeResponse:
        self.calls.append(_Call(url=url, headers=headers or {}))
        return self._responses.pop(0) if self._responses else FakeResponse()


class RaisingSession:
    """A session whose .get() always raises -- exercises the try/except HTTP-error path."""

    def __init__(self, exc: Exception) -> None:
        self._exc = exc
        self.calls = 0

    def get(
        self, url: str, *, headers: dict[str, str] | None = None, timeout: int = 0
    ) -> FakeResponse:
        self.calls += 1
        raise self._exc


# ---------------------------------------------------------------------------
# Task 1: Fetcher protocol, CurlCffiFetcher warm-up, PlaywrightFetcher stub
# ---------------------------------------------------------------------------


def _fetcher(responses: list[FakeResponse]) -> tuple[CurlCffiFetcher, FakeSession]:
    fake = FakeSession(responses)
    return CurlCffiFetcher(session_factory=lambda: fake), fake


def test_construction_issues_no_request() -> None:
    fake = FakeSession([])
    CurlCffiFetcher(session_factory=lambda: fake)
    assert fake.calls == []


def test_warm_up_precedes_fetch() -> None:
    fetcher, fake = _fetcher(
        [FakeResponse(text='{"a": 1}'), FakeResponse(text='{"b": 2}')]
    )
    result = fetcher.fetch_json("/primary/X", referer_page="/en/page")

    assert len(fake.calls) == 2
    assert fake.calls[0].url == f"{BASE_URL}/en/page"
    assert fake.calls[1].url == f"{BASE_URL}/primary/X"
    assert isinstance(result, Ok)
    assert result.data == {"b": 2}


def test_warm_up_cached_per_page() -> None:
    fetcher, fake = _fetcher(
        [
            FakeResponse(text="{}"),
            FakeResponse(text='{"first": 1}'),
            FakeResponse(text='{"second": 2}'),
        ]
    )
    fetcher.fetch_json("/primary/X", referer_page="/en/page")
    fetcher.fetch_json("/primary/Y", referer_page="/en/page")

    assert len(fake.calls) == 3
    assert fake.calls[1].url == f"{BASE_URL}/primary/X"
    assert fake.calls[2].url == f"{BASE_URL}/primary/Y"


def test_different_referer_page_warms_again() -> None:
    fetcher, fake = _fetcher(
        [
            FakeResponse(text="{}"),
            FakeResponse(text='{"first": 1}'),
            FakeResponse(text="{}"),
            FakeResponse(text='{"second": 2}'),
        ]
    )
    fetcher.fetch_json("/primary/X", referer_page="/en/page-one")
    fetcher.fetch_json("/primary/Y", referer_page="/en/page-two")

    assert len(fake.calls) == 4
    assert fake.calls[0].url == f"{BASE_URL}/en/page-one"
    assert fake.calls[2].url == f"{BASE_URL}/en/page-two"


def test_data_request_headers() -> None:
    fetcher, fake = _fetcher([FakeResponse(text="{}"), FakeResponse(text='{"x": 1}')])
    fetcher.fetch_json("/primary/X", referer_page="/en/page")

    data_headers = fake.calls[1].headers
    assert data_headers["Referer"] == f"{BASE_URL}/en/page"
    assert data_headers["X-Requested-With"] == "XMLHttpRequest"
    assert data_headers["Accept"] == "application/json, text/plain, */*"


def test_fetch_json_returns_classifier_result_unmodified() -> None:
    fetcher, _ = _fetcher(
        [
            FakeResponse(text="{}"),
            FakeResponse(
                status_code=200,
                headers={"content-type": "text/html"},
                text="<html><title>Just a moment...</title></html>",
            ),
        ]
    )
    result = fetcher.fetch_json("/primary/X", referer_page="/en/page")
    assert isinstance(result, StaleData)
    assert result.reason == REASON_CHALLENGE
    assert result.retriable is True


def test_fetch_text_routes_through_classify_text_response() -> None:
    fetcher, _ = _fetcher(
        [
            FakeResponse(text="{}"),
            FakeResponse(
                status_code=200,
                headers={"content-type": "text/html; charset=utf-8"},
                text="<html>no challenge here</html>",
            ),
        ]
    )
    result = fetcher.fetch_text("/id/perusahaan-tercatat/notasi-khusus", referer_page="/en/page")
    assert isinstance(result, TextOk)
    assert result.text == "<html>no challenge here</html>"


def test_portals_zero_prefix_stripped() -> None:
    fetcher, fake = _fetcher(
        [FakeResponse(text="{}"), FakeResponse(text='{"ok": true}')]
    )
    fetcher.fetch_json("/Portals/0/StaticData/thing.zip", referer_page="/en/page")

    assert fake.calls[1].url == f"{BASE_URL}/StaticData/thing.zip"


def test_session_exception_degrades_to_stale_data() -> None:
    raising = RaisingSession(TimeoutError("boom"))
    fetcher = CurlCffiFetcher(session_factory=lambda: raising)
    result = fetcher.fetch_json("/primary/X", referer_page="/en/page")

    assert isinstance(result, StaleData)
    assert result.retriable is True
    assert "TimeoutError" in result.reason


def test_playwright_stub_not_implemented() -> None:
    with pytest.raises(NotImplementedError, match="ACCESS-05"):
        PlaywrightFetcher().fetch_json("/x", referer_page="/y")
    with pytest.raises(NotImplementedError, match="D-05"):
        PlaywrightFetcher().fetch_text("/x", referer_page="/y")


def test_playwright_stub_fetch_text_not_implemented() -> None:
    with pytest.raises(NotImplementedError):
        PlaywrightFetcher().fetch_text("/x", referer_page="/y")


def test_playwright_satisfies_fetcher_protocol() -> None:
    assert isinstance(PlaywrightFetcher(), Fetcher)


def test_curl_cffi_fetcher_satisfies_fetcher_protocol() -> None:
    fake = FakeSession([])
    fetcher = CurlCffiFetcher(session_factory=lambda: fake)
    assert isinstance(fetcher, Fetcher)


# ---------------------------------------------------------------------------
# Task 2: paced, jittered, bounded retry
# ---------------------------------------------------------------------------


class ScriptedFetcher:
    def __init__(self, results: list[FetchResult]) -> None:
        self.results = list(results)
        self.calls = 0

    def fetch_json(self, path: str, *, referer_page: str) -> FetchResult:
        self.calls += 1
        return self.results[min(self.calls - 1, len(self.results) - 1)]

    def fetch_text(self, path: str, *, referer_page: str) -> TextFetchResult:
        raise AssertionError("not used")


def test_pace_sleeps_once_within_bounds() -> None:
    sleeps: list[float] = []
    delay = pace(sleep=sleeps.append, rng=random.Random(0))

    assert len(sleeps) == 1
    assert PACE_MIN_SECONDS <= sleeps[0] <= PACE_MAX_SECONDS
    assert delay == sleeps[0]


def test_fetch_with_retry_returns_immediately_on_ok() -> None:
    fetcher = ScriptedFetcher([Ok(data={"a": 1})])
    retrying = default_retrying("feed", sleep=lambda _s: None)

    result = fetch_with_retry(fetcher, "/primary/X", referer_page="/en/page", retrying=retrying)

    assert isinstance(result, Ok)
    assert fetcher.calls == 1


def test_non_retriable_stale_data_stops_immediately() -> None:
    fetcher = ScriptedFetcher([StaleData(feed="f", reason="non_json_response", retriable=False)])
    retrying = default_retrying("feed", sleep=lambda _s: None)

    result = fetch_with_retry(fetcher, "/primary/X", referer_page="/en/page", retrying=retrying)

    assert isinstance(result, StaleData)
    assert result.retriable is False
    assert fetcher.calls == 1


def test_transient_challenge_retried_then_succeeds() -> None:
    fetcher = ScriptedFetcher(
        [
            StaleData(feed="f", reason=REASON_CHALLENGE, retriable=True),
            StaleData(feed="f", reason=REASON_CHALLENGE, retriable=True),
            StaleData(feed="f", reason=REASON_CHALLENGE, retriable=True),
            Ok(data={"ok": True}),
        ]
    )
    retrying = default_retrying("feed", sleep=lambda _s: None)

    result = fetch_with_retry(fetcher, "/primary/X", referer_page="/en/page", retrying=retrying)

    assert isinstance(result, Ok)
    assert fetcher.calls == 4


def test_exhausted_retries_degrade() -> None:
    fetcher = ScriptedFetcher([StaleData(feed="f", reason=REASON_CHALLENGE, retriable=True)])
    retrying = default_retrying("my-feed", sleep=lambda _s: None)

    result = fetch_with_retry(fetcher, "/primary/X", referer_page="/en/page", retrying=retrying)

    assert isinstance(result, StaleData)
    assert result.feed == "my-feed"
    assert result.reason == REASON_RETRIES_EXHAUSTED
    assert result.retriable is False
    assert fetcher.calls == MAX_ATTEMPTS


def test_exhausted_feed_defaults_to_path_when_not_given() -> None:
    fetcher = ScriptedFetcher([StaleData(feed="f", reason=REASON_CHALLENGE, retriable=True)])
    retrying = default_retrying("/primary/X", sleep=lambda _s: None)

    result = fetch_with_retry(
        fetcher, "/primary/X", referer_page="/en/page", feed=None, retrying=retrying
    )

    assert isinstance(result, StaleData)
    assert result.feed == "/primary/X"


class _FakeRetryState:
    """Minimal stand-in for tenacity.RetryCallState -- the wait strategies under test
    (wait_random, wait_exponential) only read `.attempt_number` off the real object."""

    def __init__(self, attempt_number: int) -> None:
        self.attempt_number = attempt_number


def test_retry_bounded() -> None:
    retrying = default_retrying("feed", sleep=lambda _s: None)
    wait = retrying.wait

    for attempt in range(1, 6):
        value = wait(cast(RetryCallState, _FakeRetryState(attempt)))
        assert PACE_MIN_SECONDS <= value <= PACE_MAX_SECONDS + BACKOFF_MAX_SECONDS


def test_retry_wait_is_jittered_not_fixed() -> None:
    retrying_a = default_retrying("feed", sleep=lambda _s: None)
    retrying_b = default_retrying("feed", sleep=lambda _s: None)
    state = cast(RetryCallState, _FakeRetryState(2))

    values_a = {retrying_a.wait(state) for _ in range(20)}
    values_b = {retrying_b.wait(state) for _ in range(20)}

    assert len(values_a) > 1
    assert len(values_b) > 1
