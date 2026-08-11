"""engine/tests/test_access_contract.py -- ACCESS-01..06 + OPS-08 phase contract.

Each test here binds one Phase 2 requirement to one assertion, so a later refactor that quietly
deletes the Playwright stub, drops the retry bound, or ships a value in .env.example fails CI
rather than passing silently. This is deliberately duplicative of the per-module test files:
those test behaviour, this tests that the requirement is still met at all.
"""
from __future__ import annotations

import dataclasses
import importlib.util
import re
import subprocess
from collections.abc import Mapping
from pathlib import Path

from tenacity import stop_after_attempt, stop_after_delay, wait_exponential, wait_random
from tenacity.stop import stop_any
from tenacity.wait import wait_combine

from engine.config import DEFAULT_ENV_FILE, Settings
from engine.ingest.classify import classify_response
from engine.ingest.idx_fetch import (
    BACKOFF_MAX_SECONDS,
    MAX_ATTEMPTS,
    MAX_TOTAL_SECONDS,
    PACE_MAX_SECONDS,
    PACE_MIN_SECONDS,
    CurlCffiFetcher,
    Fetcher,
    PlaywrightFetcher,
    default_retrying,
    fetch_with_retry,
)
from engine.ingest.result import REASON_RETRIES_EXHAUSTED, FetchResult, StaleData, TextFetchResult

REPO_ROOT = Path(__file__).resolve().parents[2]
IDX_FETCH_SOURCE = REPO_ROOT / "engine" / "ingest" / "idx_fetch.py"
MANUAL_DISCLOSURE_SCRIPT = REPO_ROOT / "scripts" / "manual_disclosure_entry.py"
MANUAL_DISCLOSURE_LEDGER = REPO_ROOT / "ledger" / "manual_disclosures.jsonl"
ENV_EXAMPLE = REPO_ROOT / DEFAULT_ENV_FILE.with_suffix(".example")


# ---------------------------------------------------------------------------
# ACCESS-01 -- warmed session, matching Referer, before the first data request
# ---------------------------------------------------------------------------


@dataclasses.dataclass
class _FakeResponse:
    status_code: int = 200
    headers: Mapping[str, str] = dataclasses.field(
        default_factory=lambda: {"content-type": "application/json"}
    )
    text: str = "{}"


@dataclasses.dataclass
class _Call:
    url: str
    headers: dict[str, str]


class _FakeSession:
    def __init__(self, responses: list[_FakeResponse]) -> None:
        self.calls: list[_Call] = []
        self._responses = list(responses)

    def get(
        self, url: str, *, headers: dict[str, str] | None = None, timeout: int = 0
    ) -> _FakeResponse:
        self.calls.append(_Call(url=url, headers=headers or {}))
        return self._responses.pop(0) if self._responses else _FakeResponse()


def test_access_01_warm_up_precedes_data_request_with_expected_headers() -> None:
    fake = _FakeSession([_FakeResponse(text="{}"), _FakeResponse(text='{"ok": true}')])
    fetcher = CurlCffiFetcher(session_factory=lambda: fake)

    result = fetcher.fetch_json("/primary/X", referer_page="/en/page")

    # Exactly two calls, in order: the warm-up GET, then the data GET.
    assert len(fake.calls) == 2
    assert fake.calls[0].url == "https://www.idx.co.id/en/page"
    assert fake.calls[1].url == "https://www.idx.co.id/primary/X"

    data_headers = fake.calls[1].headers
    assert data_headers["Referer"] == "https://www.idx.co.id/en/page"
    assert data_headers["X-Requested-With"] == "XMLHttpRequest"
    assert data_headers["Accept"] == "application/json, text/plain, */*"
    assert result is not None


# ---------------------------------------------------------------------------
# ACCESS-02 -- jittered wait floored at PACE_MIN_SECONDS, bounded by both an
# attempt cap and a wall-clock cap
# ---------------------------------------------------------------------------


def test_access_02_retry_wait_is_jittered_with_a_pace_floor() -> None:
    retrying = default_retrying("feed", sleep=lambda _s: None)

    wait_combined = retrying.wait
    assert isinstance(wait_combined, wait_combine)
    wait_funcs = wait_combined.wait_funcs
    assert len(wait_funcs) == 2
    jitter, backoff = wait_funcs
    assert isinstance(jitter, wait_random)
    assert isinstance(backoff, wait_exponential)
    assert jitter.wait_random_min == PACE_MIN_SECONDS
    assert jitter.wait_random_max == PACE_MAX_SECONDS


def test_access_02_retry_stop_has_attempt_and_delay_bounds() -> None:
    retrying = default_retrying("feed", sleep=lambda _s: None)

    stop_combined = retrying.stop
    assert isinstance(stop_combined, stop_any)
    stops = stop_combined.stops
    assert len(stops) == 2
    kinds = {type(s) for s in stops}
    assert kinds == {stop_after_attempt, stop_after_delay}

    found_attempt_bound = False
    found_delay_bound = False
    for stop_leg in stops:
        if isinstance(stop_leg, stop_after_attempt):
            assert stop_leg.max_attempt_number == MAX_ATTEMPTS
            found_attempt_bound = True
        elif isinstance(stop_leg, stop_after_delay):
            assert stop_leg.max_delay == MAX_TOTAL_SECONDS
            found_delay_bound = True
    assert found_attempt_bound and found_delay_bound
    assert BACKOFF_MAX_SECONDS > 0  # the exponential leg is genuinely bounded, not unbounded


# ---------------------------------------------------------------------------
# ACCESS-03 -- a challenge/HTML body never reaches json.loads unguarded
# ---------------------------------------------------------------------------


def test_access_03_challenge_page_never_parsed() -> None:
    resp = _FakeResponse(
        status_code=200,
        headers={"content-type": "text/html; charset=utf-8"},
        text="<html><title>Just a moment...</title></html>",
    )
    # Must not raise json.JSONDecodeError -- this is the canonical symptom this
    # requirement exists to prevent (CLAUDE.md 3.6).
    result: FetchResult = classify_response(resp, feed="TradingSummary/GetStockSummary")
    assert isinstance(result, StaleData)


# ---------------------------------------------------------------------------
# ACCESS-04 -- exhausted retries degrade to StaleData(REASON_RETRIES_EXHAUSTED),
# never raise
# ---------------------------------------------------------------------------


class _AlwaysRetriableFetcher:
    def __init__(self) -> None:
        self.calls = 0

    def fetch_json(self, path: str, *, referer_page: str) -> FetchResult:
        self.calls += 1
        return StaleData(feed="f", reason="cloudflare_challenge", retriable=True)

    def fetch_text(self, path: str, *, referer_page: str) -> TextFetchResult:
        raise AssertionError("not used")


def test_access_04_exhausted_retries_degrade_without_raising() -> None:
    fetcher = _AlwaysRetriableFetcher()
    retrying = default_retrying("my-feed", sleep=lambda _s: None)

    result = fetch_with_retry(fetcher, "/primary/X", referer_page="/en/page", retrying=retrying)

    assert isinstance(result, StaleData)
    assert result.reason == REASON_RETRIES_EXHAUSTED
    assert result.retriable is False


# ---------------------------------------------------------------------------
# ACCESS-05 -- Playwright stub is wired but refuses, and idx_fetch.py imports
# nothing from playwright
# ---------------------------------------------------------------------------


def test_access_05_playwright_stub_exists_and_satisfies_fetcher_protocol() -> None:
    assert isinstance(PlaywrightFetcher(), Fetcher)


def test_access_05_playwright_stub_still_refuses() -> None:
    try:
        PlaywrightFetcher().fetch_json("/x", referer_page="/y")
    except NotImplementedError:
        pass
    else:
        raise AssertionError("PlaywrightFetcher.fetch_json must still refuse")

    try:
        PlaywrightFetcher().fetch_text("/x", referer_page="/y")
    except NotImplementedError:
        pass
    else:
        raise AssertionError("PlaywrightFetcher.fetch_text must still refuse")


def test_access_05_idx_fetch_module_imports_no_playwright() -> None:
    source = IDX_FETCH_SOURCE.read_text(encoding="utf-8")
    # Anchored to the start of a (possibly indented) line, not a bare substring search --
    # the PlaywrightFetcher docstring itself deliberately says "Do not import playwright
    # here", which a naive `"import playwright" not in source` check would misfire on.
    assert re.search(r"^\s*import playwright\b", source, re.M) is None
    assert re.search(r"^\s*from playwright\b", source, re.M) is None


# ---------------------------------------------------------------------------
# ACCESS-06 -- the manual-entry path exists and is still callable end to end
# ---------------------------------------------------------------------------


def test_access_06_manual_disclosure_script_exposes_required_functions() -> None:
    assert MANUAL_DISCLOSURE_SCRIPT.is_file()
    # scripts/ is intentionally not a package (no __init__.py) -- load by file location,
    # matching engine/tests/test_manual_disclosure_entry.py's pattern.
    spec = importlib.util.spec_from_file_location(
        "manual_disclosure_entry_contract_check", MANUAL_DISCLOSURE_SCRIPT
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    assert callable(module.prompt_entry)
    assert callable(module.append_entry)
    assert callable(module.commit_entry)


def test_access_06_manual_disclosure_ledger_exists() -> None:
    assert MANUAL_DISCLOSURE_LEDGER.is_file()


# ---------------------------------------------------------------------------
# OPS-08 -- secrets stay outside the repository
# ---------------------------------------------------------------------------


def test_ops_08_settings_uses_idx_prefix_and_forbids_extra_keys() -> None:
    assert Settings.model_config.get("env_prefix") == "IDX_"
    assert Settings.model_config.get("extra") == "forbid"


def test_ops_08_dotenv_is_ignored_but_example_is_tracked() -> None:
    ignored = subprocess.run(
        ["git", "check-ignore", "-q", ".env"], cwd=REPO_ROOT, check=False
    )
    assert ignored.returncode == 0, ".env must remain git-ignored"

    example_ignored = subprocess.run(
        ["git", "check-ignore", "-q", ".env.example"], cwd=REPO_ROOT, check=False
    )
    assert example_ignored.returncode == 1, ".env.example must NOT be git-ignored"


def test_ops_08_env_example_ships_no_assigned_values() -> None:
    assert ENV_EXAMPLE.is_file()
    text = ENV_EXAMPLE.read_text(encoding="utf-8")
    assert re.search(r"^IDX_[A-Z_]+=.+$", text, re.M) is None
