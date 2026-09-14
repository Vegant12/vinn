"""engine/tests/test_spike_graphql_cas.py -- network-free unit tests for
scripts/spike_graphql_cas.py.

Phase 13 GraphQL CAS spike (JRNL-10, JRNL-13). These tests exercise only pure helpers --
redaction, idempotency-token extraction, mutation-variable construction, outcome
classification, GraphQL error classification and verdict logic. No network calls, no `gh`
CLI invocations, no live GitHub traffic. Deliberately NOT marked `integration` and NEVER
wired into pytest as a live-network gate -- the spike scenarios themselves are manual-only,
per 13-VALIDATION.md.
"""
from __future__ import annotations

import base64
import importlib.util
import sys
from pathlib import Path
from typing import Any

import httpx

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "spike_graphql_cas.py"
_spec = importlib.util.spec_from_file_location("spike_graphql_cas", SCRIPT)
assert _spec and _spec.loader
# Typed Any: scripts/ is deliberately not a package (matches test_backfill_phase3.py's own
# convention), so this module's attributes are not statically known to mypy.
sgc: Any = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = sgc
_spec.loader.exec_module(sgc)


# ---------------------------------------------------------------------------
# Task 1: redact / extract_idem_token / build_mutation_variables
# ---------------------------------------------------------------------------


def test_redact_basic_string() -> None:
    assert sgc.redact("Bearer ghp_ABC123", "ghp_ABC123") == "Bearer ***REDACTED***"


def test_redact_nested_structure() -> None:
    secret = "ghp_ABC123"
    row = {"headers": {"Authorization": f"Bearer {secret}"}, "items": [secret, "safe"]}
    redacted = sgc.redact(row, secret)
    assert secret not in str(redacted)


def test_redact_tuple() -> None:
    secret = "ghp_ABC123"
    assert secret not in str(sgc.redact((secret, "safe"), secret))


def test_redact_non_str_scalar_passthrough() -> None:
    assert sgc.redact(42, "ghp_ABC123") == 42
    assert sgc.redact(None, "ghp_ABC123") is None


def test_redact_empty_secret_is_noop() -> None:
    value = {"a": "ghp_ABC123"}
    assert sgc.redact(value, "") == value


def test_extract_idem_token_present() -> None:
    assert sgc.extract_idem_token("spike: baseline write [idem:3f9c-aa]") == "3f9c-aa"


def test_extract_idem_token_absent() -> None:
    assert sgc.extract_idem_token("spike: no token here") is None


def test_build_mutation_variables() -> None:
    variables = sgc.build_mutation_variables(
        repo="o/r",
        branch="main",
        path="spike.txt",
        contents=b"x",
        headline="h",
        expected_head="abc",
    )
    additions = variables["input"]["fileChanges"]["additions"]
    assert additions[0]["contents"] == base64.b64encode(b"x").decode()
    assert additions[0]["path"] == "spike.txt"
    assert variables["input"]["expectedHeadOid"] == "abc"
    assert variables["input"]["branch"]["repositoryNameWithOwner"] == "o/r"
    assert variables["input"]["branch"]["branchName"] == "main"
    assert variables["input"]["message"]["headline"] == "h"


# ---------------------------------------------------------------------------
# Task 2: classify_outcome / resolve_ambiguous
# ---------------------------------------------------------------------------


def test_classify_outcome_timeout_is_ambiguous() -> None:
    exc = httpx.ReadTimeout("timed out")
    assert sgc.classify_outcome(exc, None) == "ambiguous"


def test_classify_outcome_transport_error_is_ambiguous() -> None:
    exc = httpx.ConnectError("connection reset")
    assert sgc.classify_outcome(exc, None) == "ambiguous"


def test_classify_outcome_committed() -> None:
    request = httpx.Request("POST", "https://api.github.com/graphql")
    response = httpx.Response(
        200,
        json={"data": {"createCommitOnBranch": {"commit": {"oid": "abc123", "url": "u"}}}},
        request=request,
    )
    assert sgc.classify_outcome(None, response) == "committed"


def test_classify_outcome_rate_limited_status() -> None:
    request = httpx.Request("POST", "https://api.github.com/graphql")
    response = httpx.Response(429, json={"message": "rate limited"}, request=request)
    assert sgc.classify_outcome(None, response) == "rate_limited"


def test_classify_outcome_rate_limited_body_text() -> None:
    request = httpx.Request("POST", "https://api.github.com/graphql")
    response = httpx.Response(
        200,
        json={"errors": [{"message": "You have exceeded a secondary rate limit"}]},
        request=request,
    )
    assert sgc.classify_outcome(None, response) == "rate_limited"


def test_classify_outcome_http_error_fallback() -> None:
    request = httpx.Request("POST", "https://api.github.com/graphql")
    response = httpx.Response(500, text="server error", request=request)
    assert sgc.classify_outcome(None, response) == "http_error"


def test_resolve_ambiguous_counts_zero() -> None:
    assert sgc.resolve_ambiguous([{"oid": "a", "message": "no token here"}], "abc-123") == 0


def test_resolve_ambiguous_counts_one() -> None:
    nodes = [
        {"oid": "a", "message": "spike: write [idem:abc-123]"},
        {"oid": "b", "message": "unrelated"},
    ]
    assert sgc.resolve_ambiguous(nodes, "abc-123") == 1


def test_resolve_ambiguous_counts_two_is_duplicate() -> None:
    nodes = [
        {"oid": "a", "message": "spike: write [idem:abc-123]"},
        {"oid": "b", "message": "spike: retry [idem:abc-123]"},
    ]
    assert sgc.resolve_ambiguous(nodes, "abc-123") == 2


# ---------------------------------------------------------------------------
# Task 3: classify_graphql_error / verdict
# ---------------------------------------------------------------------------


def test_classify_graphql_error_stale_head() -> None:
    errors = [
        {"type": "STALE_DATA", "message": "expectedHeadOid ... is not the current head"}
    ]
    assert sgc.classify_graphql_error(errors) == "stale_head"


def test_classify_graphql_error_stale_head_ref_message() -> None:
    errors = [{"message": "Ref cannot be updated: expected 'abc' but got 'def'"}]
    assert sgc.classify_graphql_error(errors) == "stale_head"


def test_classify_graphql_error_rate_limited() -> None:
    errors = [
        {"type": "RATE_LIMITED", "message": "You have exceeded a secondary rate limit"}
    ]
    assert sgc.classify_graphql_error(errors) == "rate_limited"


def test_classify_graphql_error_other() -> None:
    errors = [{"type": "FORBIDDEN", "message": "Resource not accessible"}]
    assert sgc.classify_graphql_error(errors) == "other"


def test_classify_graphql_error_rate_limit_checked_before_stale_head() -> None:
    # A rate-limit body that happens to echo OID-shaped text must not be misread as a
    # conflict (13-RESEARCH.md Pitfall 5).
    errors = [
        {
            "type": "RATE_LIMITED",
            "message": "secondary rate limit hit while checking expectedHeadOid",
        }
    ]
    assert sgc.classify_graphql_error(errors) == "rate_limited"


def test_verdict_all_pass() -> None:
    assert (
        sgc.verdict({"baseline": "pass", "lost-response": "pass", "two-writer-race": "pass"})
        == "PASS"
    )


def test_verdict_inconclusive_is_fail() -> None:
    assert (
        sgc.verdict(
            {"baseline": "pass", "lost-response": "inconclusive", "two-writer-race": "pass"}
        )
        == "FAIL"
    )


def test_verdict_missing_key_is_fail() -> None:
    assert sgc.verdict({"baseline": "pass", "lost-response": "pass"}) == "FAIL"


def test_verdict_any_fail_is_fail() -> None:
    assert (
        sgc.verdict({"baseline": "pass", "lost-response": "fail", "two-writer-race": "pass"})
        == "FAIL"
    )
