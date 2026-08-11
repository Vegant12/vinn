"""engine/tests/test_live_fixtures.py -- Spike 1 fidelity tests (plan 02-05, Task 3).

Proves the classifier (engine/ingest/classify.py) behaves correctly against the REAL bodies
IDX and Cloudflare returned during Spike 1's live 1250-request session -- not just synthetic
fixtures. See .planning/phases/02-idx-access-host-foundation/02-SPIKE-1-RECORD.md for the run
this was captured from.

Uses pytest.mark.skipif, never the expected-failure marker: a fixture that was legitimately never
produced (a clean pass may never see a challenge page) must not read as a failure. Spike 1's run
was a clean 1250/1250 pass with zero challenge outcomes, so the challenge-page fixture was never
captured -- that is expected and correct, not a gap to fabricate.
"""
from __future__ import annotations

import dataclasses
import json
from collections.abc import Mapping
from pathlib import Path

import pytest

from engine.ingest.classify import classify_response
from engine.ingest.result import REASON_CHALLENGE, Ok, StaleData

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"
SUMMARY_FIXTURE = FIXTURES_DIR / "idx_stock_summary_sample.json"
CHALLENGE_FIXTURE = FIXTURES_DIR / "idx_challenge_page.html"


@dataclasses.dataclass
class FakeResponse:
    status_code: int = 200
    headers: Mapping[str, str] = dataclasses.field(default_factory=dict)
    text: str = ""


@pytest.mark.skipif(
    not SUMMARY_FIXTURE.exists(), reason="Spike 1 captured no successful response"
)
def test_real_stock_summary_classifies_ok() -> None:
    resp = FakeResponse(
        status_code=200,
        headers={"content-type": "application/json"},
        text=SUMMARY_FIXTURE.read_text(encoding="utf-8"),
    )
    result = classify_response(resp, feed="stock_summary")
    assert isinstance(result, Ok)
    assert isinstance(result.data, dict)
    data = result.data["data"]
    assert isinstance(data, list)
    assert len(data) > 0


@pytest.mark.skipif(
    not SUMMARY_FIXTURE.exists(), reason="Spike 1 captured no successful response"
)
def test_real_stock_summary_has_the_fields_phase_3_needs() -> None:
    # CLAUDE.md 3.3: these five fields (Value, Frequency, ForeignBuy/Sell, plus Close/Volume/
    # ListedShares/Remarks) are exactly what yfinance cannot provide -- the whole reason IDX is
    # the authority. A silent schema drift here would invalidate DATA-02/DATA-03/DATA-09.
    payload = json.loads(SUMMARY_FIXTURE.read_text(encoding="utf-8"))
    first_record = payload["data"][0]
    required_fields = (
        "Close",
        "Volume",
        "Value",
        "Frequency",
        "ForeignBuy",
        "ForeignSell",
        "ListedShares",
        "Remarks",
    )
    for field in required_fields:
        assert field in first_record, f"missing field: {field}"


@pytest.mark.skipif(
    not CHALLENGE_FIXTURE.exists(),
    reason="Spike 1's session was a clean pass and never produced a challenge page",
)
def test_real_challenge_page_classifies_as_challenge() -> None:
    resp = FakeResponse(
        status_code=200,
        headers={"content-type": "text/html"},
        text=CHALLENGE_FIXTURE.read_text(encoding="utf-8"),
    )
    result = classify_response(resp, feed="stock_summary")
    assert isinstance(result, StaleData)
    assert result.reason == REASON_CHALLENGE
    assert result.retriable is True


@pytest.mark.skipif(
    not CHALLENGE_FIXTURE.exists(),
    reason="Spike 1's session was a clean pass and never produced a challenge page",
)
def test_challenge_fixture_carries_no_cloudflare_tokens() -> None:
    # T-02-24: redact_challenge_body must have masked every one of these token families before
    # the fixture was ever written to disk.
    text = CHALLENGE_FIXTURE.read_text(encoding="utf-8")
    for token_prefix in ("__cf_bm=", "_cfuvid=", "cf_clearance="):
        for line in text.splitlines():
            idx = line.find(token_prefix)
            if idx == -1:
                continue
            after = line[idx + len(token_prefix) :]
            assert after.startswith("REDACTED"), (
                f"unredacted Cloudflare token found: {token_prefix}..."
            )
