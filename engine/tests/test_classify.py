"""ACCESS-03/ACCESS-04 tests: response classification never reaches json.loads on a
Cloudflare challenge page, and every degraded outcome is a named, typed StaleData reason.

No network access. FakeResponse is a plain stub satisfying HasHeadersAndText.
"""
from __future__ import annotations

import dataclasses
import json
from collections.abc import Mapping

import pytest

from engine.ingest.classify import (
    CHALLENGE_MARKER,
    classify_response,
    classify_text_response,
)
from engine.ingest.result import (
    REASON_CHALLENGE,
    REASON_HTTP_ERROR,
    REASON_MALFORMED_JSON,
    REASON_NON_JSON,
    Ok,
    StaleData,
    TextOk,
)


@dataclasses.dataclass
class FakeResponse:
    status_code: int = 200
    headers: Mapping[str, str] = dataclasses.field(
        default_factory=lambda: {"content-type": "application/json"}
    )
    text: str = "{}"


FEED = "TradingSummary/GetStockSummary"


def test_valid_json_returns_ok() -> None:
    resp = FakeResponse(text='{"a": 1}')
    result = classify_response(resp, feed=FEED)
    assert isinstance(result, Ok)
    assert result.data == {"a": 1}


def test_challenge_page_classified_not_parsed() -> None:
    # Body would raise json.JSONDecodeError if ever parsed -- proves classify_response
    # returns a typed StaleData rather than catching an exception from json.loads.
    resp = FakeResponse(
        status_code=200,
        headers={"content-type": "text/html; charset=utf-8"},
        text="<html><title>Just a moment...</title></html>",
    )
    result = classify_response(resp, feed=FEED)
    assert isinstance(result, StaleData)
    assert result.reason == REASON_CHALLENGE
    assert result.retriable is True
    assert result.feed == FEED


def test_challenge_page_served_with_403_is_still_a_challenge() -> None:
    # Live-reproduced 2026-09-24 against idx.co.id/primary/helper/GetIndexChart: Cloudflare
    # serves this exact challenge page with a 403, not the 200 the classifier's original branch
    # order assumed. Before the fix this fell into the status_code>=400 branch and was
    # misclassified as REASON_HTTP_ERROR/retriable=False, silently defeating the retry/backoff
    # path this exists for (ihsg-topup-skips-refetch reopened session).
    resp = FakeResponse(
        status_code=403,
        headers={"content-type": "text/html; charset=UTF-8"},
        text="<!DOCTYPE html><html><head><title>Just a moment...</title></head></html>",
    )
    result = classify_response(resp, feed=FEED)
    assert isinstance(result, StaleData)
    assert result.reason == REASON_CHALLENGE
    assert result.retriable is True
    assert result.feed == FEED


def test_non_json_html_without_marker_is_non_retriable() -> None:
    resp = FakeResponse(
        status_code=200,
        headers={"content-type": "text/html; charset=utf-8"},
        text="<html><body>some other page</body></html>",
    )
    result = classify_response(resp, feed=FEED)
    assert isinstance(result, StaleData)
    assert result.reason == REASON_NON_JSON
    assert result.retriable is False
    assert result.feed == FEED


def test_403_is_http_error_non_retriable_regardless_of_content_type() -> None:
    resp = FakeResponse(
        status_code=403,
        headers={"content-type": "application/json"},
        text='{"a": 1}',
    )
    result = classify_response(resp, feed=FEED)
    assert isinstance(result, StaleData)
    assert result.reason == REASON_HTTP_ERROR
    assert result.retriable is False
    assert result.feed == FEED


def test_503_is_http_error_retriable() -> None:
    resp = FakeResponse(status_code=503, text="Service Unavailable")
    result = classify_response(resp, feed=FEED)
    assert isinstance(result, StaleData)
    assert result.reason == REASON_HTTP_ERROR
    assert result.retriable is True
    assert result.feed == FEED


def test_malformed_json_despite_json_header_does_not_raise() -> None:
    resp = FakeResponse(
        status_code=200,
        headers={"content-type": "application/json"},
        text="{not valid json",
    )
    result = classify_response(resp, feed=FEED)
    assert isinstance(result, StaleData)
    assert result.reason.startswith(REASON_MALFORMED_JSON)
    assert result.retriable is False
    assert result.feed == FEED


def test_every_staledata_carries_feed_verbatim() -> None:
    resp = FakeResponse(status_code=500, text="boom")
    result = classify_response(resp, feed="some/other/feed")
    assert isinstance(result, StaleData)
    assert result.feed == "some/other/feed"


def test_classify_text_response_ok() -> None:
    resp = FakeResponse(
        status_code=200,
        headers={"content-type": "text/html; charset=utf-8"},
        text="<html><body>notasi khusus table</body></html>",
    )
    result = classify_text_response(resp, feed="notasi-khusus")
    assert isinstance(result, TextOk)
    assert result.text == resp.text


def test_classify_text_response_challenge() -> None:
    resp = FakeResponse(
        status_code=200,
        headers={"content-type": "text/html; charset=utf-8"},
        text="<html><title>Just a moment...</title></html>",
    )
    result = classify_text_response(resp, feed="notasi-khusus")
    assert isinstance(result, StaleData)
    assert result.reason == REASON_CHALLENGE
    assert result.retriable is True
    assert result.feed == "notasi-khusus"


def test_classify_text_response_challenge_served_with_403() -> None:
    resp = FakeResponse(
        status_code=403,
        headers={"content-type": "text/html; charset=UTF-8"},
        text="<html><title>Just a moment...</title></html>",
    )
    result = classify_text_response(resp, feed="notasi-khusus")
    assert isinstance(result, StaleData)
    assert result.reason == REASON_CHALLENGE
    assert result.retriable is True
    assert result.feed == "notasi-khusus"


def test_classify_text_response_http_error() -> None:
    resp = FakeResponse(status_code=403, text="blocked")
    result = classify_text_response(resp, feed="notasi-khusus")
    assert isinstance(result, StaleData)
    assert result.reason == REASON_HTTP_ERROR
    assert result.retriable is False
    assert result.feed == "notasi-khusus"


def test_ok_is_frozen() -> None:
    result = Ok(data={"a": 1})
    with pytest.raises(dataclasses.FrozenInstanceError):
        result.data = {"b": 2}  # type: ignore[misc]


def test_textok_is_frozen() -> None:
    result = TextOk(text="hello")
    with pytest.raises(dataclasses.FrozenInstanceError):
        result.text = "goodbye"  # type: ignore[misc]


def test_staledata_is_frozen() -> None:
    result = StaleData(feed=FEED, reason=REASON_CHALLENGE, retriable=True)
    with pytest.raises(dataclasses.FrozenInstanceError):
        result.reason = REASON_NON_JSON  # type: ignore[misc]


def test_challenge_marker_constant_matches_stack_md() -> None:
    assert CHALLENGE_MARKER == "Just a moment"


def test_json_loads_never_reached_for_challenge_body() -> None:
    # Belt-and-suspenders on the canonical STACK.md 3.6 symptom: confirm the exact body
    # used in test_challenge_page_classified_not_parsed really would raise if json.loads
    # were called on it directly, so that test's pass is meaningful.
    body = "<html><title>Just a moment...</title></html>"
    with pytest.raises(json.JSONDecodeError):
        json.loads(body)
