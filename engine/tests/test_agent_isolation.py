"""engine/tests/test_agent_isolation.py -- PIPE-04 as an assertion.

Isolation here has three independent layers, each asserted separately below:

1. **Process boundary** -- every agent is its own `subprocess.run`, so there is no parent
   conversation to leak from and no fork-subagent behaviour to configure defensively.
2. **Tool omission** -- `read_analysis_artifacts` is absent from every A-tier allowlist, so a
   sibling's artifact is not merely denied, it is unreachable.
3. **MCP scoping** -- R3's `--mcp-config` names only `idx-journal`, with `--strict-mcp-config`,
   so `idx-data`'s schemas are never loaded into its session.

Tests 1-7 run offline against a stubbed `subprocess.run` that captures every argv, using the
REAL `.claude/agents/*.md`, the REAL `.claude/mcp-configs/*.json` and the REAL `policy/IPS.md`
so the assertions bind the committed files, not fixtures. Test 8 is the live-CLI proof and is
gated behind both `--run-integration` (conftest.py's marker gate) and an explicit
`IDX_RUN_LLM_TESTS=1` environment variable, because unlike the Postgres integration tests this
one spends real subscription tokens.
"""
from __future__ import annotations

import datetime as dt
import json
import os
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from engine.analysis.budget import load_ceilings
from engine.analysis.dispatch import (
    R3_MCP_CONFIG,
    build_analyst_prompt,
    build_argv,
    dispatch,
    load_agent_specs,
    run_agent,
)
from engine.analysis.routing import DispatchPlan, TickerDispatch

REPO_ROOT = Path(__file__).resolve().parents[2]
DAY = dt.date(2026, 8, 20)


def _cli_json(tokens: int = 100) -> str:
    return json.dumps(
        {
            "is_error": False,
            "permission_denials": [],
            "result": "ok",
            "total_cost_usd": 0.01,
            "usage": {
                "input_tokens": tokens,
                "output_tokens": 0,
                "cache_creation_input_tokens": 0,
                "cache_read_input_tokens": 0,
            },
        }
    )


def _agent_from_argv(argv: list[str]) -> str:
    return argv[argv.index("--agent") + 1]


def _tools_from_argv(argv: list[str]) -> str:
    return argv[argv.index("--allowedTools") + 1]


def _prompt_from_argv(argv: list[str]) -> str:
    return argv[2]


def _real_two_ticker_plan() -> DispatchPlan:
    """Two tickers, real routing shape: BBCA gets A2+A4 (then R3), BBRI gets A5 (then R3) --
    exercises every A-tier agent at least once across the two tickers."""
    td_bbca = TickerDispatch(
        ticker="BBCA", analysts=("A2", "A4"), escalated=False,
        routed_classes=("Price", "Corporate"), always_escalating=False,
        reason="routed classes: Corporate, Price",
    )
    td_bbri = TickerDispatch(
        ticker="BBRI", analysts=("A5",), escalated=False,
        routed_classes=("Macro",), always_escalating=False, reason="routed classes: Macro",
    )
    return DispatchPlan(day=DAY, tickers=(td_bbca, td_bbri))


def _dispatch_real_plan(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> list[list[str]]:
    recorded: list[list[str]] = []

    def fake(argv: list[str], **kwargs: Any) -> SimpleNamespace:
        recorded.append(argv)
        return SimpleNamespace(stdout=_cli_json(), stderr="", returncode=0)

    monkeypatch.setattr("engine.analysis.dispatch.subprocess.run", fake)

    specs = load_agent_specs(REPO_ROOT)
    ceilings = load_ceilings()
    plan = _real_two_ticker_plan()
    dispatch(
        plan, repo_root=REPO_ROOT, ceilings=ceilings, specs=specs,
        triggers_by_ticker={"BBCA": (), "BBRI": ()},
    )
    return recorded


# ---------------------------------------------------------------------------
# Test 1 -- process boundary: every argv distinct, count matches expected agent count
# ---------------------------------------------------------------------------


def test_every_subprocess_call_is_distinct_and_count_matches_expected(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    recorded = _dispatch_real_plan(monkeypatch, tmp_path)
    # BBCA: A2 + A4 + R3 = 3. BBRI: A5 + R3 = 2. Total = 5.
    assert len(recorded) == 5
    assert len({id(argv) for argv in recorded}) == 5
    agent_sequence = [_agent_from_argv(a) for a in recorded]
    assert agent_sequence == ["a2", "a4", "r3", "a5", "r3"]


# ---------------------------------------------------------------------------
# Test 2 -- tool omission: no analyst argv grants read_analysis_artifacts
# ---------------------------------------------------------------------------


def test_no_analyst_argv_grants_read_analysis_artifacts(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    recorded = _dispatch_real_plan(monkeypatch, tmp_path)
    for argv in recorded:
        if _agent_from_argv(argv) == "r3":
            continue
        tools = _tools_from_argv(argv)
        assert "read_analysis_artifacts" not in tools, (
            f"analyst argv grants read_analysis_artifacts: {argv}"
        )


# ---------------------------------------------------------------------------
# Test 3 -- an analyst is never told a peer artifact exists
# ---------------------------------------------------------------------------


def test_no_analyst_prompt_mentions_a_sibling_artifact(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    recorded = _dispatch_real_plan(monkeypatch, tmp_path)
    for argv in recorded:
        if _agent_from_argv(argv) == "r3":
            continue
        prompt = _prompt_from_argv(argv)
        for forbidden in ("analysis/", "a4.md", "a5.md", "sibling"):
            assert forbidden not in prompt, f"analyst prompt leaked {forbidden!r}: {prompt!r}"


# ---------------------------------------------------------------------------
# Test 4 -- MCP scoping: R3 names only r3.json, --strict-mcp-config, zero idx-data tokens
# ---------------------------------------------------------------------------


def test_r3_argv_names_r3_config_and_excludes_idx_data(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    recorded = _dispatch_real_plan(monkeypatch, tmp_path)
    r3_argvs = [a for a in recorded if _agent_from_argv(a) == "r3"]
    assert r3_argvs, "expected at least one R3 invocation"
    for argv in r3_argvs:
        mcp_config = argv[argv.index("--mcp-config") + 1]
        assert mcp_config == str(R3_MCP_CONFIG)
        assert "--strict-mcp-config" in argv
        tools = _tools_from_argv(argv)
        assert "mcp__idx-data__" not in tools


# ---------------------------------------------------------------------------
# Test 5 -- no argv anywhere contains a bare-mode flag, a skip-permissions flag, --add-dir,
# or the root .mcp.json string
# ---------------------------------------------------------------------------


def test_no_argv_contains_forbidden_flags(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    recorded = _dispatch_real_plan(monkeypatch, tmp_path)
    forbidden_flags = ("--bare", "--dangerously-skip-permissions", "--add-dir", ".mcp.json")
    for argv in recorded:
        joined = " ".join(argv)
        for flag in forbidden_flags:
            assert flag not in joined, f"argv contains forbidden {flag!r}: {argv}"


# ---------------------------------------------------------------------------
# Test 6 -- every argv runs unattended: --permission-mode dontAsk
# ---------------------------------------------------------------------------


def test_every_argv_uses_dont_ask_permission_mode(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    recorded = _dispatch_real_plan(monkeypatch, tmp_path)
    for argv in recorded:
        i = argv.index("--permission-mode")
        assert argv[i + 1] == "dontAsk"


# ---------------------------------------------------------------------------
# Test 7 -- --max-budget-usd matches the real policy/IPS.md ceiling
# ---------------------------------------------------------------------------


def test_max_budget_usd_matches_real_ips_ceiling(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    ceilings = load_ceilings()
    recorded = _dispatch_real_plan(monkeypatch, tmp_path)
    for argv in recorded:
        i = argv.index("--max-budget-usd")
        assert argv[i + 1] == str(ceilings.per_agent_usd)


# ---------------------------------------------------------------------------
# Test 8 -- live-CLI proof (gated: --run-integration AND IDX_RUN_LLM_TESTS=1)
# ---------------------------------------------------------------------------


@pytest.mark.integration
def test_live_cli_a2_invocation_returns_clean_result() -> None:
    if os.environ.get("IDX_RUN_LLM_TESTS") != "1":
        pytest.skip(
            "needs --run-integration and IDX_RUN_LLM_TESTS=1 -- this test spends real "
            "subscription tokens"
        )
    specs = load_agent_specs(REPO_ROOT)
    spec = specs["A2"]
    prompt = build_analyst_prompt(ticker="BBCA", day=dt.date.today(), triggers=())
    result = run_agent(spec, prompt=prompt, repo_root=REPO_ROOT, max_budget_usd=1.5)
    assert result.raw["permission_denials"] == []
    assert result.raw["is_error"] is False


# ---------------------------------------------------------------------------
# Phase 18: reflect argv isolation
# ---------------------------------------------------------------------------


def test_reflect_argv_is_isolated() -> None:
    from engine.reflection.agent import load_reflect_spec

    ceiling = load_ceilings().per_agent_usd
    argv = build_argv(load_reflect_spec(REPO_ROOT), prompt="x", max_budget_usd=ceiling)
    joined = " ".join(argv)
    assert argv[argv.index("--agent") + 1] == "reflect"
    assert argv[argv.index("--mcp-config") + 1] == ".claude/mcp-configs/reflect.json"
    assert "--strict-mcp-config" in argv
    assert argv[argv.index("--permission-mode") + 1] == "dontAsk"
    assert argv[argv.index("--max-budget-usd") + 1] == str(ceiling)
    assert "mcp__idx-data__" not in joined
    for flag in ("--bare", "--dangerously-skip-permissions", "--add-dir", ".mcp.json"):
        assert flag not in joined
