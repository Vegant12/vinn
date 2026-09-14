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
