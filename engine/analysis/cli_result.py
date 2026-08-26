"""engine/analysis/cli_result.py -- D-09, 09-RESEARCH.md Pitfall 3.

Typed parse of the headless `claude -p --output-format json` CLI result. `permission_denials`
is the ground-truth field to assert on, not exit code alone (Pitfall 3) -- a spawned process can
exit 0 while a tool call it needed was silently denied.

This module contains no process-spawning call -- it parses a string, so it is testable with
zero CLI invocations. Dispatch (the process invocation that produces this stdout) lives in
plan 09-11.
"""
from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass


class AgentDispatchError(RuntimeError):
    """The headless CLI produced a result this pipeline cannot trust: unparseable stdout, a
    missing usage block, or `is_error: true`. The caller must record the failure and must not
    treat the run as having produced analysis."""


class AgentBudgetExhausted(AgentDispatchError):
    """`--max-budget-usd` aborted the invocation mid-turn (`terminal_reason: budget_exhausted`).
    Per 09-RESEARCH.md Pitfall 1 this most often means MCP schema-loading overhead consumed the
    ceiling before real work started -- raise the per-agent ceiling or narrow --mcp-config,
    do not retry unchanged."""


class AgentPermissionDenied(AgentDispatchError):
    """The session tried a tool outside its --allowedTools. This is a HARD RULE breach signal
    (blueprint 8.2), not a transient error: the agent attempted something its tier may not do."""


@dataclass(frozen=True)
class AgentResult:
    agent_id: str
    tokens: int
    cost_usd: float
    result_text: str
    raw: Mapping[str, object]


def parse_cli_result(agent_id: str, stdout: str) -> AgentResult:
    """Parse one headless CLI `--output-format json` result into a typed `AgentResult`, raising
    a named `AgentDispatchError` subclass on every documented failure shape instead of letting a
    `json.JSONDecodeError`/`KeyError` escape to the caller."""
    try:
        payload = json.loads(stdout)
    except json.JSONDecodeError as exc:
        raise AgentDispatchError(
            f"{agent_id}: headless CLI stdout was not JSON ({exc}); "
            f"first 200 chars: {stdout[:200]!r}"
        ) from exc

    if not isinstance(payload, dict):
        raise AgentDispatchError(
            f"{agent_id}: headless CLI stdout parsed to {type(payload).__name__}, not a JSON "
            f"object; first 200 chars: {stdout[:200]!r}"
        )

    if (
        payload.get("terminal_reason") == "budget_exhausted"
        or payload.get("subtype") == "error_max_budget_usd"
    ):
        raise AgentBudgetExhausted(
            f"{agent_id}: --max-budget-usd exhausted mid-turn at "
            f"${payload.get('total_cost_usd')}; stop_reason={payload.get('stop_reason')!r}"
        )

    denials = payload.get("permission_denials") or []
    if denials:
        raise AgentPermissionDenied(f"{agent_id}: tool permission denied: {denials}")

    if payload.get("is_error"):
        raise AgentDispatchError(
            f"{agent_id}: CLI reported is_error=true (subtype={payload.get('subtype')!r}): "
            f"{str(payload.get('result'))[:300]}"
        )

    usage = payload.get("usage")
    if not isinstance(usage, dict):
        raise AgentDispatchError(
            f"{agent_id}: CLI result has no 'usage' block; cannot account tokens (D-09)"
        )

    tokens = sum(
        int(usage.get(k, 0) or 0)
        for k in (
            "input_tokens",
            "output_tokens",
            "cache_creation_input_tokens",
            "cache_read_input_tokens",
        )
    )
    cost = float(payload.get("total_cost_usd") or 0.0)

    return AgentResult(
        agent_id=agent_id,
        tokens=tokens,
        cost_usd=cost,
        result_text=str(payload.get("result") or ""),
        raw=payload,
    )
