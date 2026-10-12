"""engine/tests/test_dispatch.py -- PIPE-01/03/04/15. Behaviors 1-24 for
`engine/analysis/dispatch.py`.

All offline. `subprocess.run` is monkeypatched to a recording fake for every test that would
otherwise spawn a real `claude` process -- no test in this file invokes the real CLI.
"""
from __future__ import annotations

import datetime as dt
import json
import subprocess
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from engine.analysis.budget import BudgetCeilings
from engine.analysis.cli_result import AgentDispatchError
from engine.analysis.cooling_off import CoolingOffVerdict
from engine.analysis.dispatch import (
    A_TIER_MCP_CONFIG,
    R3_MCP_CONFIG,
    AgentDefinitionMissing,
    AgentSpec,
    build_analyst_prompt,
    build_argv,
    build_r3_prompt,
    dispatch,
    load_agent_specs,
    run_agent,
)
from engine.analysis.routing import DispatchPlan, TickerDispatch
from engine.schema.trigger import TriggerRow

REPO_ROOT = Path(__file__).resolve().parents[2]
DAY = dt.date(2026, 8, 20)


def _trigger(
    ticker: str, trigger_id: str, trigger_class: str, *, always_escalates: bool = False
) -> TriggerRow:
    return TriggerRow(
        ticker=ticker,
        ts=DAY,
        trigger_id=trigger_id,  # type: ignore[arg-type]
        trigger_class=trigger_class,  # type: ignore[arg-type]
        always_escalates=always_escalates,
        muted=False,
        evidence={},
        ruleset_ver="v1",
        as_of=DAY,
    )


def _ceilings(*, per_run_tokens: int = 10_000_000, per_agent_usd: float = 1.5) -> BudgetCeilings:
    return BudgetCeilings(
        monthly_tokens=100_000_000,
        per_run_tokens=per_run_tokens,
        per_agent_tokens=210_000,
        per_agent_usd=per_agent_usd,
        as_of=DAY,
    )


def _agent_from_argv(argv: list[str]) -> str:
    return argv[argv.index("--agent") + 1]


def _prompt_from_argv(argv: list[str]) -> str:
    return argv[2]


def _cli_json(
    *,
    tokens: int = 1_000,
    cost: float = 0.01,
    is_error: bool = False,
    permission_denials: list[str] | None = None,
) -> str:
    return json.dumps(
        {
            "is_error": is_error,
            "permission_denials": permission_denials or [],
            "result": "ok",
            "total_cost_usd": cost,
            "usage": {
                "input_tokens": tokens,
                "output_tokens": 0,
                "cache_creation_input_tokens": 0,
                "cache_read_input_tokens": 0,
            },
        }
    )


def _test_specs() -> dict[str, AgentSpec]:
    return {
        "A2": AgentSpec(
            agent_id="A2", mcp_config=A_TIER_MCP_CONFIG,
            allowed_tools="mcp__idx-data__get_quote, mcp__idx-journal__write_analysis_artifact",
            definition_path=Path(".claude/agents/a2.md"),
        ),
        "A4": AgentSpec(
            agent_id="A4", mcp_config=A_TIER_MCP_CONFIG,
            allowed_tools=(
                "mcp__idx-data__get_announcements, mcp__idx-journal__write_analysis_artifact"
            ),
            definition_path=Path(".claude/agents/a4.md"),
        ),
        "A5": AgentSpec(
            agent_id="A5", mcp_config=A_TIER_MCP_CONFIG,
            allowed_tools="mcp__idx-data__get_macro, mcp__idx-journal__write_analysis_artifact",
            definition_path=Path(".claude/agents/a5.md"),
        ),
        "R3": AgentSpec(
            agent_id="R3", mcp_config=R3_MCP_CONFIG,
            allowed_tools=(
                "mcp__idx-journal__read_analysis_artifacts, mcp__idx-journal__get_position, "
                "mcp__idx-journal__write_analysis_artifact, mcp__idx-journal__append_event"
            ),
            definition_path=Path(".claude/agents/r3.md"),
        ),
    }


# ---------------------------------------------------------------------------
# Task 1 -- AgentSpec loading and argv construction
# ---------------------------------------------------------------------------


def test_load_agent_specs_returns_exactly_the_four_real_agents() -> None:
    specs = load_agent_specs(REPO_ROOT)
    assert set(specs) == {"A2", "A4", "A5", "R3"}
    for agent_id, spec in specs.items():
        assert spec.agent_id == agent_id
        assert spec.allowed_tools.strip()


def test_a_tier_specs_point_to_a_tier_config_and_r3_to_r3_config() -> None:
    specs = load_agent_specs(REPO_ROOT)
    for agent_id in ("A2", "A4", "A5"):
        assert specs[agent_id].mcp_config == A_TIER_MCP_CONFIG
    assert specs["R3"].mcp_config == R3_MCP_CONFIG


def test_load_agent_specs_raises_on_missing_definition_file(tmp_path: Path) -> None:
    agents_dir = tmp_path / ".claude" / "agents"
    agents_dir.mkdir(parents=True)
    for stem in ("a2", "a4", "a5"):  # r3.md deliberately absent
        (agents_dir / f"{stem}.md").write_text(
            f"---\nname: {stem}\ndescription: x\ntools: mcp__idx-data__get_quote\n---\nbody\n",
            encoding="utf-8",
        )
    with pytest.raises(AgentDefinitionMissing, match="R3"):
        load_agent_specs(tmp_path)


def test_load_agent_specs_raises_on_empty_tools(tmp_path: Path) -> None:
    agents_dir = tmp_path / ".claude" / "agents"
    agents_dir.mkdir(parents=True)
    for stem in ("a2", "a4", "a5", "r3"):
        tools_line = "tools: \n" if stem == "a2" else "tools: mcp__idx-data__get_quote\n"
        (agents_dir / f"{stem}.md").write_text(
            f"---\nname: {stem}\ndescription: x\n{tools_line}---\nbody\n",
            encoding="utf-8",
        )
    with pytest.raises(AgentDispatchError, match="A2"):
        load_agent_specs(tmp_path)


def test_build_argv_exact_sequence_no_bare() -> None:
    spec = _test_specs()["R3"]
    argv = build_argv(spec, prompt="x", max_budget_usd=1.5)
    assert argv == [
        "claude", "-p", "x",
        "--agent", "r3",
        "--mcp-config", str(R3_MCP_CONFIG),
        "--strict-mcp-config",
        "--allowedTools", spec.allowed_tools,
        "--permission-mode", "dontAsk",
        "--output-format", "json",
        "--max-budget-usd", "1.5",
    ]
    assert "--bare" not in argv


def test_build_argv_includes_expected_flags() -> None:
    spec = _test_specs()["A2"]
    argv = build_argv(spec, prompt="x", max_budget_usd=1.5)
    assert "--strict-mcp-config" in argv
    assert "dontAsk" in argv
    assert "--output-format" in argv and "json" in argv
    assert "--agent" in argv and "a2" in argv
    assert "--max-budget-usd" in argv and "1.5" in argv


def test_allowed_tools_equals_agent_file_value_normalised() -> None:
    import frontmatter

    specs = load_agent_specs(REPO_ROOT)
    for stem in ("a2", "a4", "a5", "r3"):
        raw = frontmatter.load(REPO_ROOT / ".claude" / "agents" / f"{stem}.md").metadata["tools"]
        expected = ", ".join(t.strip() for t in raw.replace("\n", " ").split(",") if t.strip())
        assert specs[stem.upper()].allowed_tools == expected


def test_r3_argv_excludes_data_plane_a_tier_excludes_read_analysis_artifacts() -> None:
    specs = _test_specs()
    r3_argv = build_argv(specs["R3"], prompt="x", max_budget_usd=1.5)
    r3_tools = r3_argv[r3_argv.index("--allowedTools") + 1]
    assert "idx-data" not in r3_tools
    assert "commit_decision" not in r3_tools

    for agent_id in ("A2", "A4", "A5"):
        argv = build_argv(specs[agent_id], prompt="x", max_budget_usd=1.5)
        tools = argv[argv.index("--allowedTools") + 1]
        assert "read_analysis_artifacts" not in tools


def test_build_analyst_prompt_names_ticker_date_and_triggers_only() -> None:
    triggers = [
        _trigger("BBCA", "T_MOVE", "Price"),
        _trigger("BBCA", "T_VOLUME", "Volume"),
    ]
    prompt = build_analyst_prompt(ticker="BBCA", day=DAY, triggers=triggers)
    assert "BBCA" in prompt
    assert DAY.isoformat() in prompt
    assert "T_MOVE" in prompt
    assert "T_VOLUME" in prompt
    for forbidden in ("a2.md", "a4.md", "a5.md", "analysis/", "read_analysis_artifacts"):
        assert forbidden not in prompt


def test_build_r3_prompt_suppressed_and_not_suppressed() -> None:
    verdict_suppressed = CoolingOffVerdict(
        ticker="BBCA", last_reviewed=DAY - dt.timedelta(days=3),
        trading_days_since_review=3, always_escalating=False,
        suppressed=True, reason="reviewed 3 trading day(s) ago",
    )
    suppressed_prompt = build_r3_prompt(
        ticker="BBCA", day=DAY, analysts_run=("A2", "A4"), cooling_off=verdict_suppressed
    )
    assert "3 trading day(s) ago" in suppressed_prompt
    assert "PIPE-14" in suppressed_prompt
    assert "recommend no action" in suppressed_prompt

    not_suppressed_prompt = build_r3_prompt(
        ticker="BBCA", day=DAY, analysts_run=("A2", "A4"), cooling_off=None
    )
    assert "PIPE-14" in not_suppressed_prompt
    assert "does not apply" in not_suppressed_prompt


def test_build_r3_prompt_embeds_no_analyst_findings() -> None:
    prompt = build_r3_prompt(ticker="BBCA", day=DAY, analysts_run=("A2",), cooling_off=None)
    assert "Finding" not in prompt
    assert "read_analysis_artifacts" in prompt  # instructed to fetch, not given the content


# ---------------------------------------------------------------------------
# Task 2 -- run_agent and the whole-plan dispatcher
# ---------------------------------------------------------------------------


def test_run_agent_success_returns_agent_result_and_records_argv(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    recorded: list[list[str]] = []

    def fake(argv: list[str], **kwargs: Any) -> SimpleNamespace:
        recorded.append(argv)
        return SimpleNamespace(stdout=_cli_json(tokens=5_000, cost=0.05), stderr="", returncode=0)

    monkeypatch.setattr("engine.analysis.dispatch.subprocess.run", fake)
    spec = _test_specs()["A2"]
    result = run_agent(spec, prompt="hello", repo_root=tmp_path, max_budget_usd=1.5)
    assert result.agent_id == "A2"
    assert result.tokens == 5_000
    assert result.cost_usd == 0.05
    assert len(recorded) == 1
    assert recorded[0][0] == "claude"


def test_run_agent_timeout_raises_agent_dispatch_error(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    def fake(argv: list[str], **kwargs: Any) -> SimpleNamespace:
        raise subprocess.TimeoutExpired(cmd=argv, timeout=kwargs.get("timeout", 900))

    monkeypatch.setattr("engine.analysis.dispatch.subprocess.run", fake)
    spec = _test_specs()["A2"]
    with pytest.raises(AgentDispatchError, match="A2"):
        run_agent(spec, prompt="hello", repo_root=tmp_path, max_budget_usd=1.5)


def test_run_agent_file_not_found_raises_agent_dispatch_error(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    def fake(argv: list[str], **kwargs: Any) -> SimpleNamespace:
        raise FileNotFoundError("no such file: claude")

    monkeypatch.setattr("engine.analysis.dispatch.subprocess.run", fake)
    spec = _test_specs()["A2"]
    with pytest.raises(AgentDispatchError, match="claude CLI not found"):
        run_agent(spec, prompt="hello", repo_root=tmp_path, max_budget_usd=1.5)


def test_run_agent_passes_cwd_repo_root(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    captured_kwargs: dict[str, Any] = {}

    def fake(argv: list[str], **kwargs: Any) -> SimpleNamespace:
        captured_kwargs.update(kwargs)
        return SimpleNamespace(stdout=_cli_json(), stderr="", returncode=0)

    monkeypatch.setattr("engine.analysis.dispatch.subprocess.run", fake)
    spec = _test_specs()["A2"]
    run_agent(spec, prompt="hello", repo_root=tmp_path, max_budget_usd=1.5)
    assert captured_kwargs["cwd"] == tmp_path
    assert captured_kwargs["capture_output"] is True
    assert captured_kwargs["text"] is True


def _fake_recording(
    monkeypatch: pytest.MonkeyPatch,
    *,
    tokens_per_call: int = 1_000,
    responder: Any = None,
) -> list[list[str]]:
    recorded: list[list[str]] = []

    def fake(argv: list[str], **kwargs: Any) -> SimpleNamespace:
        recorded.append(argv)
        stdout = responder(argv) if responder is not None else _cli_json(tokens=tokens_per_call)
        return SimpleNamespace(stdout=stdout, stderr="", returncode=0)

    monkeypatch.setattr("engine.analysis.dispatch.subprocess.run", fake)
    return recorded


def test_dispatch_empty_plan_spawns_nothing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    recorded = _fake_recording(monkeypatch)
    plan = DispatchPlan(day=DAY, tickers=())
    outcome = dispatch(
        plan, repo_root=tmp_path, ceilings=_ceilings(), specs=_test_specs(),
        triggers_by_ticker={},
    )
    assert recorded == []
    assert outcome.total_tokens == 0
    assert outcome.calls == ()
    assert outcome.aborted is False


def test_dispatch_ticker_with_no_analysts_spawns_nothing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    recorded = _fake_recording(monkeypatch)
    td = TickerDispatch(
        ticker="BBCA", analysts=(), escalated=False,
        routed_classes=("Hygiene",), always_escalating=False,
        reason="all fired classes (Hygiene) route to no_analyst",
    )
    plan = DispatchPlan(day=DAY, tickers=(td,))
    outcome = dispatch(
        plan, repo_root=tmp_path, ceilings=_ceilings(), specs=_test_specs(),
        triggers_by_ticker={"BBCA": ()},
    )
    assert recorded == []
    assert outcome.calls == ()


def test_dispatch_escalated_ticker_spawns_nothing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    recorded = _fake_recording(monkeypatch)
    td = TickerDispatch(
        ticker="BBCA", analysts=(), escalated=True,
        routed_classes=("Price", "Volume", "Technical"), always_escalating=False,
        reason="3 distinct analysts exceed the PIPE-03 cap of 2",
    )
    plan = DispatchPlan(day=DAY, tickers=(td,))
    outcome = dispatch(
        plan, repo_root=tmp_path, ceilings=_ceilings(), specs=_test_specs(),
        triggers_by_ticker={"BBCA": ()},
    )
    assert recorded == []
    assert outcome.escalated == ("BBCA",)
    assert any("BBCA" in e for e in outcome.errors)


def test_dispatch_two_analysts_produce_three_calls_in_order(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    recorded = _fake_recording(monkeypatch, tokens_per_call=1_000)
    td = TickerDispatch(
        ticker="BBCA", analysts=("A2", "A4"), escalated=False,
        routed_classes=("Price", "Corporate"), always_escalating=False,
        reason="routed classes: Corporate, Price",
    )
    plan = DispatchPlan(day=DAY, tickers=(td,))
    outcome = dispatch(
        plan, repo_root=tmp_path, ceilings=_ceilings(), specs=_test_specs(),
        triggers_by_ticker={"BBCA": (_trigger("BBCA", "T_MOVE", "Price"),)},
    )
    assert len(recorded) == 3
    agent_sequence = [_agent_from_argv(a) for a in recorded]
    assert agent_sequence == ["a2", "a4", "r3"]
    assert len(outcome.calls) == 3
    assert all(c.ok for c in outcome.calls)


def test_dispatch_r3_not_launched_when_every_analyst_failed(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    def responder(argv: list[str]) -> str:
        return _cli_json(is_error=True)

    recorded = _fake_recording(monkeypatch, responder=responder)
    td = TickerDispatch(
        ticker="BBCA", analysts=("A2", "A4"), escalated=False,
        routed_classes=("Price", "Corporate"), always_escalating=False,
        reason="routed classes: Corporate, Price",
    )
    plan = DispatchPlan(day=DAY, tickers=(td,))
    outcome = dispatch(
        plan, repo_root=tmp_path, ceilings=_ceilings(), specs=_test_specs(),
        triggers_by_ticker={"BBCA": ()},
    )
    assert len(recorded) == 2  # both analysts attempted, no R3
    agent_sequence = [_agent_from_argv(a) for a in recorded]
    assert "r3" not in agent_sequence
    assert any("no analyst produced an artifact" in e for e in outcome.errors)


def test_dispatch_r3_launched_with_only_succeeded_ids(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    def responder(argv: list[str]) -> str:
        agent = _agent_from_argv(argv)
        if agent == "a4":
            return _cli_json(is_error=True)
        return _cli_json(tokens=1_000)

    recorded = _fake_recording(monkeypatch, responder=responder)
    td = TickerDispatch(
        ticker="BBCA", analysts=("A2", "A4"), escalated=False,
        routed_classes=("Price", "Corporate"), always_escalating=False,
        reason="routed classes: Corporate, Price",
    )
    plan = DispatchPlan(day=DAY, tickers=(td,))
    outcome = dispatch(
        plan, repo_root=tmp_path, ceilings=_ceilings(), specs=_test_specs(),
        triggers_by_ticker={"BBCA": ()},
    )
    agent_sequence = [_agent_from_argv(a) for a in recorded]
    assert agent_sequence == ["a2", "a4", "r3"]
    r3_argv = recorded[2]
    r3_prompt = _prompt_from_argv(r3_argv)
    assert "A2" in r3_prompt
    assert "A4" not in r3_prompt
    assert any(c.agent_id == "A4" and not c.ok for c in outcome.calls)
    assert any(c.agent_id == "R3" and c.ok for c in outcome.calls)


def test_dispatch_stops_at_per_run_ceiling(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    recorded = _fake_recording(monkeypatch, tokens_per_call=100_000)
    td = TickerDispatch(
        ticker="BBCA", analysts=("A2", "A4"), escalated=False,
        routed_classes=("Price", "Corporate"), always_escalating=False,
        reason="routed classes: Corporate, Price",
    )
    plan = DispatchPlan(day=DAY, tickers=(td,))
    outcome = dispatch(
        plan, repo_root=tmp_path, ceilings=_ceilings(per_run_tokens=150_000),
        specs=_test_specs(), triggers_by_ticker={"BBCA": ()},
    )
    assert len(recorded) == 2  # two analysts, no R3
    assert outcome.aborted is True
    assert any("BudgetExceeded" in e or "ceiling" in e for e in outcome.errors)


def test_dispatch_per_ticker_isolation_on_permission_denied(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    def responder(argv: list[str]) -> str:
        prompt = _prompt_from_argv(argv)
        if "BBCA" in prompt and _agent_from_argv(argv) == "a2":
            return _cli_json(permission_denials=["mcp__idx-data__get_quote"])
        return _cli_json(tokens=1_000)

    _fake_recording(monkeypatch, responder=responder)
    td_bbca = TickerDispatch(
        ticker="BBCA", analysts=("A2",), escalated=False,
        routed_classes=("Price",), always_escalating=False, reason="routed classes: Price",
    )
    td_bbri = TickerDispatch(
        ticker="BBRI", analysts=("A2",), escalated=False,
        routed_classes=("Price",), always_escalating=False, reason="routed classes: Price",
    )
    plan = DispatchPlan(day=DAY, tickers=(td_bbca, td_bbri))
    outcome = dispatch(
        plan, repo_root=tmp_path, ceilings=_ceilings(), specs=_test_specs(),
        triggers_by_ticker={"BBCA": (), "BBRI": ()},
    )
    tickers_called = {c.ticker for c in outcome.calls}
    assert "BBCA" in tickers_called
    assert "BBRI" in tickers_called
    bbri_calls = [c for c in outcome.calls if c.ticker == "BBRI"]
    assert any(c.ok for c in bbri_calls)  # BBRI still dispatched despite BBCA's failure
    assert any(not c.ok for c in outcome.calls if c.ticker == "BBCA")


def test_dispatch_outcome_totals_sum_correctly(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _fake_recording(monkeypatch, tokens_per_call=1_000)
    td = TickerDispatch(
        ticker="BBCA", analysts=("A2", "A4"), escalated=False,
        routed_classes=("Price", "Corporate"), always_escalating=False,
        reason="routed classes: Corporate, Price",
    )
    plan = DispatchPlan(day=DAY, tickers=(td,))
    outcome = dispatch(
        plan, repo_root=tmp_path, ceilings=_ceilings(), specs=_test_specs(),
        triggers_by_ticker={"BBCA": ()},
    )
    assert outcome.total_tokens == sum(c.tokens for c in outcome.calls)
    assert outcome.total_cost_usd == pytest.approx(sum(c.cost_usd for c in outcome.calls))
    assert outcome.total_tokens == 3_000  # A2 + A4 + R3


def test_dispatch_every_subprocess_call_is_distinct(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    recorded = _fake_recording(monkeypatch, tokens_per_call=500)
    td_bbca = TickerDispatch(
        ticker="BBCA", analysts=("A2", "A4"), escalated=False,
        routed_classes=("Price", "Corporate"), always_escalating=False,
        reason="routed classes: Corporate, Price",
    )
    td_bbri = TickerDispatch(
        ticker="BBRI", analysts=("A5",), escalated=False,
        routed_classes=("Macro",), always_escalating=False, reason="routed classes: Macro",
    )
    plan = DispatchPlan(day=DAY, tickers=(td_bbca, td_bbri))
    outcome = dispatch(
        plan, repo_root=tmp_path, ceilings=_ceilings(), specs=_test_specs(),
        triggers_by_ticker={"BBCA": (), "BBRI": ()},
    )
    # 2 analysts + R3 for BBCA, 1 analyst + R3 for BBRI = 5 total subprocess calls.
    assert len(recorded) == 5
    assert len({id(a) for a in recorded}) == 5
    assert len(outcome.calls) == 5


# ---------------------------------------------------------------------------
# Phase 25 / PIPE-20 -- post_analyst_check hook (D-25-05)
# ---------------------------------------------------------------------------


def _td(analysts: tuple[str, ...]) -> TickerDispatch:
    return TickerDispatch(
        ticker="BBCA", analysts=analysts, escalated=False,
        routed_classes=("Price",), always_escalating=False, reason="routed classes: Price",
    )


def test_post_analyst_check_problem_marks_a2_not_ok_and_excludes_from_r3(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    recorded = _fake_recording(monkeypatch)
    seen: list[tuple[str, str, dt.date]] = []

    def check(ticker: str, agent_id: str, day: dt.date) -> tuple[str, ...]:
        seen.append((ticker, agent_id, day))
        return ("PIPE-20 MISMATCH: x",) if agent_id == "A2" else ()

    outcome = dispatch(
        DispatchPlan(day=DAY, tickers=(_td(("A2", "A4")),)), repo_root=tmp_path,
        ceilings=_ceilings(), specs=_test_specs(), triggers_by_ticker={"BBCA": ()},
        post_analyst_check=check,
    )
    a2 = next(c for c in outcome.calls if c.agent_id == "A2")
    assert not a2.ok and a2.error is not None and "PIPE-20 MISMATCH" in a2.error
    assert "BBCA/A2: PIPE-20 MISMATCH: x" in outcome.errors
    assert outcome.total_tokens == 3_000
    r3_prompt = _prompt_from_argv(recorded[2])
    assert "A4" in r3_prompt and "A2" not in r3_prompt
    assert seen == [("BBCA", "A2", DAY), ("BBCA", "A4", DAY)]


def test_post_analyst_check_sole_analyst_failure_skips_r3(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    recorded = _fake_recording(monkeypatch)
    outcome = dispatch(
        DispatchPlan(day=DAY, tickers=(_td(("A2",)),)), repo_root=tmp_path,
        ceilings=_ceilings(), specs=_test_specs(), triggers_by_ticker={"BBCA": ()},
        post_analyst_check=lambda t, a, d: ("PIPE-20 MISMATCH: x",),
    )
    assert len(recorded) == 1
    assert any("no analyst produced an artifact; R3 not dispatched" in e for e in outcome.errors)


def test_post_analyst_check_exception_fails_closed(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _fake_recording(monkeypatch)

    def check(ticker: str, agent_id: str, day: dt.date) -> tuple[str, ...]:
        raise RuntimeError("db down")

    outcome = dispatch(
        DispatchPlan(day=DAY, tickers=(_td(("A2",)),)), repo_root=tmp_path,
        ceilings=_ceilings(), specs=_test_specs(), triggers_by_ticker={"BBCA": ()},
        post_analyst_check=check,
    )
    a2 = outcome.calls[0]
    assert not a2.ok and a2.error is not None
    assert "PIPE-20 check could not run: RuntimeError: db down" in a2.error


def test_post_analyst_check_empty_result_is_identical_to_no_check(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    recorded = _fake_recording(monkeypatch)
    outcome = dispatch(
        DispatchPlan(day=DAY, tickers=(_td(("A2",)),)), repo_root=tmp_path,
        ceilings=_ceilings(), specs=_test_specs(), triggers_by_ticker={"BBCA": ()},
        post_analyst_check=lambda t, a, d: (),
    )
    assert all(c.ok for c in outcome.calls)
    assert "A2" in _prompt_from_argv(recorded[1])


def test_post_analyst_check_not_called_for_failed_analyst(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _fake_recording(monkeypatch, responder=lambda argv: _cli_json(is_error=True))
    calls: list[str] = []

    def check(ticker: str, agent_id: str, day: dt.date) -> tuple[str, ...]:
        calls.append(agent_id)
        return ()

    dispatch(
        DispatchPlan(day=DAY, tickers=(_td(("A2",)),)), repo_root=tmp_path,
        ceilings=_ceilings(), specs=_test_specs(), triggers_by_ticker={"BBCA": ()},
        post_analyst_check=check,
    )
    assert calls == []


# ---------------------------------------------------------------------------
# Phase 25 gap WR-01 -- verified agent_ids filter and post_synthesis_check
# ---------------------------------------------------------------------------


def test_build_r3_prompt_names_verified_agent_ids() -> None:
    both = build_r3_prompt(ticker="BBCA", day=DAY, analysts_run=("A2", "A4"), cooling_off=None)
    assert 'agent_ids=["a2", "a4"]' in both
    only_a4 = build_r3_prompt(ticker="BBCA", day=DAY, analysts_run=("A4",), cooling_off=None)
    assert 'agent_ids=["a4"]' in only_a4
    assert "a2" not in only_a4 and "A2" not in only_a4
    assert "read_analysis_artifacts" in only_a4
    assert "Finding" not in only_a4


def test_r3_prompt_filters_out_analyst_that_failed_check(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    recorded = _fake_recording(monkeypatch)
    dispatch(
        DispatchPlan(day=DAY, tickers=(_td(("A2", "A4")),)), repo_root=tmp_path,
        ceilings=_ceilings(), specs=_test_specs(), triggers_by_ticker={"BBCA": ()},
        post_analyst_check=lambda t, a, d: ("PIPE-20 MISMATCH: x",) if a == "A2" else (),
    )
    r3_prompt = _prompt_from_argv(recorded[2])
    assert 'agent_ids=["a4"]' in r3_prompt
    assert "a2" not in r3_prompt


def test_post_synthesis_check_problem_marks_r3_not_ok(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _fake_recording(monkeypatch)
    msg = "PIPE-20 R3 cited excluded analyst(s) ['A2']: x"
    outcome = dispatch(
        DispatchPlan(day=DAY, tickers=(_td(("A2", "A4")),)), repo_root=tmp_path,
        ceilings=_ceilings(), specs=_test_specs(), triggers_by_ticker={"BBCA": ()},
        post_synthesis_check=lambda t, d, c: (msg,),
    )
    r3 = next(c for c in outcome.calls if c.agent_id == "R3")
    assert not r3.ok and r3.error is not None and "PIPE-20 R3 cited excluded" in r3.error
    assert f"BBCA/R3: {msg}" in outcome.errors
    assert outcome.total_tokens == 3_000


def test_post_synthesis_check_receives_citable_ids(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _fake_recording(monkeypatch)
    seen: list[tuple[str, dt.date, tuple[str, ...]]] = []

    def audit(ticker: str, day: dt.date, citable: tuple[str, ...]) -> tuple[str, ...]:
        seen.append((ticker, day, citable))
        return ()

    outcome = dispatch(
        DispatchPlan(day=DAY, tickers=(_td(("A2", "A4")),)), repo_root=tmp_path,
        ceilings=_ceilings(), specs=_test_specs(), triggers_by_ticker={"BBCA": ()},
        post_analyst_check=lambda t, a, d: ("PIPE-20 MISMATCH: x",) if a == "A2" else (),
        post_synthesis_check=audit,
    )
    assert seen == [("BBCA", DAY, ("A4",))]
    assert next(c for c in outcome.calls if c.agent_id == "R3").ok


def test_post_synthesis_check_exception_fails_closed(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _fake_recording(monkeypatch)

    def audit(ticker: str, day: dt.date, citable: tuple[str, ...]) -> tuple[str, ...]:
        raise RuntimeError("git down")

    outcome = dispatch(
        DispatchPlan(day=DAY, tickers=(_td(("A4",)),)), repo_root=tmp_path,
        ceilings=_ceilings(), specs=_test_specs(), triggers_by_ticker={"BBCA": ()},
        post_synthesis_check=audit,
    )
    r3 = next(c for c in outcome.calls if c.agent_id == "R3")
    assert not r3.ok and r3.error is not None
    assert "PIPE-20 R3 citation audit could not run: RuntimeError: git down" in r3.error


def test_post_synthesis_check_not_called_when_r3_not_dispatched(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _fake_recording(monkeypatch)
    seen: list[str] = []

    def audit(ticker: str, day: dt.date, citable: tuple[str, ...]) -> tuple[str, ...]:
        seen.append(ticker)
        return ()

    dispatch(
        DispatchPlan(day=DAY, tickers=(_td(("A2",)),)), repo_root=tmp_path,
        ceilings=_ceilings(), specs=_test_specs(), triggers_by_ticker={"BBCA": ()},
        post_analyst_check=lambda t, a, d: ("PIPE-20 MISMATCH: x",),
        post_synthesis_check=audit,
    )
    assert seen == []
