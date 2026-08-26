"""Tests for engine/analysis/cli_result.py -- D-09, 09-RESEARCH.md Pitfall 3.

All offline: JSON fixtures are built as inline Python dicts serialised with `json.dumps`. No
subprocess, no CLI invocation.
"""
from __future__ import annotations

import json

import pytest

from engine.analysis.cli_result import (
    AgentBudgetExhausted,
    AgentDispatchError,
    AgentPermissionDenied,
    AgentResult,
    parse_cli_result,
)


def _usage(
    input_tokens: int = 100,
    output_tokens: int = 50,
    cache_creation_input_tokens: int = 10,
    cache_read_input_tokens: int = 5,
) -> dict:
    return {
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "cache_creation_input_tokens": cache_creation_input_tokens,
        "cache_read_input_tokens": cache_read_input_tokens,
    }


def _success_payload(**overrides: object) -> dict:
    payload: dict = {
        "is_error": False,
        "permission_denials": [],
        "total_cost_usd": 0.215,
        "result": "journal_health returned writable=true",
        "usage": _usage(),
        "terminal_reason": None,
        "subtype": "success",
        "stop_reason": "end_turn",
    }
    payload.update(overrides)
    return payload


def test_success_result_sums_all_four_token_fields() -> None:
    payload = _success_payload()
    result = parse_cli_result("a2", json.dumps(payload))
    assert isinstance(result, AgentResult)
    assert result.tokens == 100 + 50 + 10 + 5


def test_cost_usd_read_verbatim_from_total_cost_usd() -> None:
    payload = _success_payload(total_cost_usd=1.2345)
    result = parse_cli_result("a2", json.dumps(payload))
    assert result.cost_usd == 1.2345


def test_budget_exhausted_raises_with_partial_cost_in_message() -> None:
    payload = _success_payload(
        terminal_reason="budget_exhausted",
        total_cost_usd=0.25,
        stop_reason="tool_use",
    )
    with pytest.raises(AgentBudgetExhausted) as exc_info:
        parse_cli_result("a2", json.dumps(payload))
    assert "0.25" in str(exc_info.value)


def test_permission_denied_raises_naming_the_denied_tool() -> None:
    payload = _success_payload(permission_denials=["mcp__idx-data__get_quote"])
    with pytest.raises(AgentPermissionDenied) as exc_info:
        parse_cli_result("r3", json.dumps(payload))
    assert "mcp__idx-data__get_quote" in str(exc_info.value)


def test_is_error_true_raises_dispatch_error() -> None:
    payload = _success_payload(is_error=True, subtype="error_other", result="something broke")
    with pytest.raises(AgentDispatchError) as exc_info:
        parse_cli_result("a4", json.dumps(payload))
    assert "something broke" in str(exc_info.value)


def test_unparseable_stdout_raises_dispatch_error_naming_first_200_chars() -> None:
    stdout = "Just a moment...<html>not json at all</html>"
    with pytest.raises(AgentDispatchError) as exc_info:
        parse_cli_result("a5", stdout)
    assert "Just a moment" in str(exc_info.value)


def test_empty_stdout_raises_dispatch_error() -> None:
    with pytest.raises(AgentDispatchError):
        parse_cli_result("a5", "")


def test_missing_usage_key_raises_dispatch_error_not_keyerror() -> None:
    payload = _success_payload()
    del payload["usage"]
    with pytest.raises(AgentDispatchError) as exc_info:
        parse_cli_result("a2", json.dumps(payload))
    assert "usage" in str(exc_info.value)


def test_exception_hierarchy() -> None:
    assert issubclass(AgentDispatchError, RuntimeError)
    assert issubclass(AgentBudgetExhausted, AgentDispatchError)
    assert issubclass(AgentPermissionDenied, AgentDispatchError)
    assert not issubclass(AgentBudgetExhausted, AgentPermissionDenied)
    assert not issubclass(AgentPermissionDenied, AgentBudgetExhausted)
