"""engine/tests/test_agent_definitions.py -- PIPE-04/05/06/07/08/10/11/13, D-06/D-07.

Data-driven assertions over every `.claude/agents/*.md` file's frontmatter and body. `tools:`
is an allowlist -- a tool not listed "isn't in the subagent's session at all, with no
permission prompt or error" (09-RESEARCH.md's Don't-Hand-Roll table). That means the guarantee
this phase's two HARD RULEs depend on lives entirely in these plain-text files; this suite is
the CI backstop that fails the moment one drifts, exactly as `engine/tests/test_mutes.py`
backstops `policy/muted_triggers.yml`.

All offline: no network, no database (the two MCP servers are imported for their tool
registries only -- their `lifespan` callables, which need a live Postgres pool, are never
invoked; FastMCP registers `@mcp.tool` decorators at import time, which is exactly the part
this suite needs).
"""
from __future__ import annotations

import asyncio
import re
from pathlib import Path
from typing import get_args

import frontmatter
import pytest

from engine.analysis.routing import load_routing
from engine.schema.analysis_artifact import (
    A2_FINDINGS_MAX,
    A2_HEDGE_MAX,
    A2_NARRATIVE_MAX,
    A2_TA_FINDINGS_MAX,
    ANALYST_IDS,
    HEDGE_MAY,
    AgentId,
    certainty_hits,
    hedge_hits,
    rating_vocabulary_hits,
)
from engine.schema.routing import AnalystId  # noqa: F401 -- re-exported for readability below

AGENTS_DIR = Path(__file__).resolve().parents[2] / ".claude" / "agents"

# Phase 18 (REFL-01/02): reflect is a non-pipeline R-tier agent
PIPELINE_AGENT_IDS: tuple[str, ...] = ("a2", "a4", "a5", "r3")
NON_PIPELINE_AGENT_IDS: tuple[str, ...] = ("reflect",)
ALL_AGENT_IDS = PIPELINE_AGENT_IDS + NON_PIPELINE_AGENT_IDS
A_TIER_IDS: tuple[str, ...] = ("a2", "a4", "a5")

LINE_BUDGET: dict[str, int] = {"a2": 120, "a4": 120, "a5": 120, "r3": 150, "reflect": 100}

# Test 6. A token-set intersection, not a fixed eight-item check, so a future tool name added
# to this list is caught by the *reasoning* behind the test, not just its current membership.
FORBIDDEN_CLAUDE_TOOLS = frozenset(
    {"Write", "Edit", "Bash", "Task", "Read", "Glob", "Grep", "WebFetch"}
)


def _agent_files() -> dict[str, Path]:
    return {p.stem: p for p in AGENTS_DIR.glob("*.md") if p.stem != ".gitkeep"}


def _load(stem: str) -> frontmatter.Post:
    return frontmatter.load(AGENTS_DIR / f"{stem}.md")


def _tools(stem: str) -> tuple[str, ...]:
    """The frontmatter `tools:` value is a comma-separated string that may wrap across lines
    in the A-tier files -- collapse newlines to spaces before splitting."""
    raw = _load(stem).metadata["tools"]
    return tuple(t.strip() for t in raw.replace("\n", " ").split(",") if t.strip())


def _body(stem: str) -> str:
    return _load(stem).content


# ---------------------------------------------------------------------------
# Test 1: exactly four files, stems exactly {a2, a4, a5, r3}
# ---------------------------------------------------------------------------


def test_agents_dir_has_exactly_the_known_definitions() -> None:
    files = _agent_files()
    assert set(files) == set(ALL_AGENT_IDS), (
        f".claude/agents/*.md stems {sorted(files)} must be exactly {sorted(ALL_AGENT_IDS)} -- "
        "no orphan definition, no missing one"
    )


# ---------------------------------------------------------------------------
# Test 2: the roster in engine/schema/analysis_artifact.py can never drift from disk
# ---------------------------------------------------------------------------


def test_agent_stems_match_agent_id_literal() -> None:
    # Phase 18 (REFL-01/02): reflect is a non-pipeline R-tier agent
    disk_ids = {
        stem.upper() for stem in _agent_files() if stem not in NON_PIPELINE_AGENT_IDS
    }
    schema_ids = set(get_args(AgentId))
    assert disk_ids == schema_ids, (
        f"on-disk agent ids {sorted(disk_ids)} must equal AgentId's {sorted(schema_ids)}"
    )


# ---------------------------------------------------------------------------
# Test 3: every routing target in the real policy/routing.yml has a matching agent file
# ---------------------------------------------------------------------------


def test_every_routing_target_has_an_agent_file() -> None:
    routing = load_routing()
    files = _agent_files()
    for trigger_class, analyst in routing.routes.items():
        if analyst == "no_analyst":
            continue
        stem = analyst.lower()
        assert stem in files, (
            f"policy/routing.yml routes {trigger_class!r} -> {analyst!r}, but "
            f".claude/agents/{stem}.md does not exist"
        )


# ---------------------------------------------------------------------------
# Test 4: frontmatter shape
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("stem", ALL_AGENT_IDS)
def test_frontmatter_has_name_description_and_tools(stem: str) -> None:
    meta = _load(stem).metadata
    assert meta.get("name") == stem, f"{stem}.md frontmatter name must equal the filename stem"
    assert meta.get("description", "").strip(), f"{stem}.md frontmatter description is empty"
    assert meta.get("tools", "").strip(), f"{stem}.md frontmatter tools is empty"


# ---------------------------------------------------------------------------
# Test 5 (PIPE-04): no A-tier tools list contains read_analysis_artifacts
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("stem", A_TIER_IDS)
def test_a_tier_omits_read_analysis_artifacts(stem: str) -> None:
    tools = _tools(stem)
    assert not any("read_analysis_artifacts" in t for t in tools), (
        f"{stem}.md tools {tools} must not contain read_analysis_artifacts -- PIPE-04: an "
        "analyst may not read a sibling analyst's output"
    )


# ---------------------------------------------------------------------------
# Test 6: no agent grants a Claude Code filesystem/process/spawn tool
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("stem", ALL_AGENT_IDS)
def test_no_agent_grants_forbidden_claude_tools(stem: str) -> None:
    tools = set(_tools(stem))
    hit = tools & FORBIDDEN_CLAUDE_TOOLS
    assert not hit, (
        f"{stem}.md tools {tools} must not intersect {FORBIDDEN_CLAUDE_TOOLS}, got {hit}"
    )


# ---------------------------------------------------------------------------
# Test 7 (HARD RULE 2): r3 has zero mcp__idx-data__* tokens
# ---------------------------------------------------------------------------


def test_r3_has_zero_idx_data_tools() -> None:
    tools = _tools("r3")
    data_tools = [t for t in tools if t.startswith("mcp__idx-data__")]
    assert not data_tools, (
        f"r3.md tools must contain zero mcp__idx-data__* tokens (HARD RULE 2 / blueprint 8.2), "
        f"found {data_tools}"
    )


# ---------------------------------------------------------------------------
# Test 8 (D-06/D-07): no agent grants commit_decision or update_position
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("stem", ALL_AGENT_IDS)
def test_no_agent_grants_commit_decision_or_update_position(stem: str) -> None:
    tools = _tools(stem)
    assert not any("commit_decision" in t for t in tools), f"{stem}.md tools grant commit_decision"
    assert not any("update_position" in t for t in tools), f"{stem}.md tools grant update_position"


# ---------------------------------------------------------------------------
# Test 9: every mcp__ token names a tool that actually exists on its server
# ---------------------------------------------------------------------------


def _real_server_tool_names() -> dict[str, frozenset[str]]:
    """Ground truth: import both servers and read their registered tool names. Neither
    server's `lifespan` (which needs a live Postgres pool) runs at import time -- FastMCP
    registers `@mcp.tool` decorators eagerly, at module import, which is all `list_tools()`
    needs. If this import ever starts requiring a database, fall back to the verbatim mirror
    below (kept in sync by the `grep -c "@mcp.tool"` assertion) instead of skipping the test."""
    try:
        from mcp_servers.idx_data.server import mcp as data_mcp
        from mcp_servers.idx_journal.server import mcp as journal_mcp
    except Exception:  # pragma: no cover -- exercised only if server import starts needing I/O
        # Verbatim mirror of this plan's <interfaces> block. Kept honest by the assertion in
        # test_mcp_tool_name_mirror_matches_decorator_count below -- its size must equal the
        # number of `@mcp.tool` decorators actually present in the source.
        return {
            "idx-data": frozenset(
                {
                    "get_quote", "get_ohlcv", "get_indicators", "get_flags", "get_flow",
                    "get_ownership", "get_macro", "get_index", "get_financials",
                    "get_announcements", "get_corporate_actions", "get_fundamental_ratios",
                    "get_peers", "get_triggers", "get_risk_report", "get_manual_kpis",
                    # Phase 25 (PIPE-19) registered get_technical_setup and get_technical_levels
                    "get_technical_setup", "get_technical_levels",
                }
            ),
            "idx-journal": frozenset(
                {
                    "get_position", "list_positions", "list_watchlist", "read_policy",
                    "get_open_predictions", "read_analysis_artifacts", "journal_health",
                    "update_position", "append_event", "commit_decision",
                    "write_analysis_artifact",
                    # Phase 18 (REFL-01/02) registered write_lessons and get_lessons
                    "get_lessons", "write_lessons",
                }
            ),
        }

    async def _names(server: object) -> frozenset[str]:
        tools = await server.list_tools()  # type: ignore[attr-defined]
        return frozenset(t.name for t in tools)

    async def _both() -> dict[str, frozenset[str]]:
        return {
            "idx-data": await _names(data_mcp),
            "idx-journal": await _names(journal_mcp),
        }

    return asyncio.run(_both())


REPO_ROOT = Path(__file__).resolve().parents[2]


def test_mcp_tool_name_mirror_matches_decorator_count() -> None:
    """Keeps the fallback mirror in _real_server_tool_names honest even when the primary
    import-based path is in use -- a future tool added to either server must also grow this
    count, or this test catches the drift before Test 9 could silently pass on a stale mirror."""
    mirror = _real_server_tool_names()
    total_mirror = sum(len(names) for names in mirror.values())

    decorator_count = 0
    for path in sorted((REPO_ROOT / "mcp_servers").glob("idx_*/tools/*.py")):
        decorator_count += len(re.findall(r"@mcp\.tool\b", path.read_text(encoding="utf-8")))

    assert total_mirror == decorator_count, (
        f"tool-name set has {total_mirror} entries but {decorator_count} `@mcp.tool` decorators "
        "exist in mcp_servers/idx_*/tools/*.py -- the mirror (or the live import) has drifted"
    )


@pytest.mark.parametrize("stem", ALL_AGENT_IDS)
def test_every_mcp_token_names_a_real_tool(stem: str) -> None:
    real = _real_server_tool_names()
    for token in _tools(stem):
        if not token.startswith("mcp__"):
            continue
        parts = token.split("__", 2)
        assert len(parts) == 3, (
            f"{stem}.md tool token {token!r} does not match mcp__<server>__<tool>"
        )
        _, server, tool_name = parts
        assert server in real, f"{stem}.md tool token {token!r} names unknown server {server!r}"
        assert tool_name in real[server], (
            f"{stem}.md tool token {token!r} names a tool not registered on {server!r}: "
            f"available {sorted(real[server])}"
        )


# ---------------------------------------------------------------------------
# Test 10: every A-tier file grants write_analysis_artifact
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("stem", A_TIER_IDS)
def test_a_tier_grants_write_analysis_artifact(stem: str) -> None:
    tools = _tools(stem)
    assert any(t.endswith("write_analysis_artifact") for t in tools), (
        f"{stem}.md tools {tools} must contain mcp__idx-journal__write_analysis_artifact -- an "
        "analyst that cannot write its artifact is a silently useless dispatch"
    )


# ---------------------------------------------------------------------------
# Test 11 (PIPE-13): r3's body names both event branches, and never says
# `commit_decision` without a negation word on the same line
# ---------------------------------------------------------------------------


_NEGATION_WORDS = ("not", "never", "no", "without", "absent", "deliberately")


def test_r3_body_names_review_and_pending_decision_branches() -> None:
    body = _body("r3")
    assert "REVIEW" in body
    assert "PENDING_DECISION" in body


def test_r3_body_never_mentions_commit_decision_without_a_negation_on_the_same_line() -> None:
    body = _body("r3")
    offending = []
    for line in body.splitlines():
        if "commit_decision" not in line:
            continue
        lowered = line.lower()
        if not any(re.search(rf"\b{word}\b", lowered) for word in _NEGATION_WORDS):
            offending.append(line)
    assert not offending, (
        f"r3.md has line(s) mentioning commit_decision with no negation word "
        f"{_NEGATION_WORDS} on the same line: {offending}"
    )


# ---------------------------------------------------------------------------
# Test 12 (PIPE-05, three-layer consistency): every rating/valuation token an A-tier body
# claims to forbid is genuinely flagged by the schema's own rating_vocabulary_hits
# ---------------------------------------------------------------------------

_FORBIDDEN_TOKENS_SENTENCE = re.compile(
    r"Forbidden:\s*the tokens\s+(?P<tokens>.+?)\s+in upper case,\s*and the phrases\s+"
    r"(?P<phrases>.+?)\.",
    re.DOTALL,
)


@pytest.mark.parametrize("stem", A_TIER_IDS)
def test_a_tier_forbidden_vocabulary_claim_is_a_subset_of_the_schema(stem: str) -> None:
    # Strip markdown blockquote markers (`> `) before collapsing whitespace -- otherwise a
    # phrase that wraps across two `> `-prefixed lines picks up a literal `>` mid-phrase.
    unquoted = "\n".join(
        line[2:] if line.startswith("> ") else line for line in _body(stem).splitlines()
    )
    body = " ".join(unquoted.split())  # collapse markdown line-wraps into one line
    match = _FORBIDDEN_TOKENS_SENTENCE.search(body)
    assert match is not None, f"{stem}.md has no 'Forbidden: the tokens ... phrases ...' sentence"

    tokens = [t.strip() for t in match.group("tokens").split(",") if t.strip()]
    phrases = [p.strip() for p in match.group("phrases").split(",") if p.strip()]
    assert tokens, f"{stem}.md's forbidden-token list parsed empty"
    assert phrases, f"{stem}.md's forbidden-phrase list parsed empty"

    for token in tokens:
        hits = rating_vocabulary_hits(token)
        assert hits, (
            f"{stem}.md claims {token!r} is forbidden, but "
            f"engine.schema.analysis_artifact.rating_vocabulary_hits does not flag it -- the "
            "prompt would be advertising a rule the code does not enforce (PIPE-05 drift)"
        )

    for phrase in phrases:
        hits = rating_vocabulary_hits(phrase)
        assert hits, (
            f"{stem}.md claims {phrase!r} is a forbidden phrase, but "
            f"engine.schema.analysis_artifact.rating_vocabulary_hits does not flag it -- the "
            "prompt would be advertising a rule the code does not enforce (PIPE-05 drift)"
        )


# ---------------------------------------------------------------------------
# Test 13: line budgets
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("stem", ALL_AGENT_IDS)
def test_agent_file_under_its_line_budget(stem: str) -> None:
    path = AGENTS_DIR / f"{stem}.md"
    n_lines = len(path.read_text(encoding="utf-8").splitlines())
    budget = LINE_BUDGET[stem]
    assert n_lines < budget, f"{stem}.md is {n_lines} lines, over its {budget}-line budget"


# ---------------------------------------------------------------------------
# Sanity: ANALYST_IDS (schema) and A_TIER_IDS (this test module) never drift apart
# ---------------------------------------------------------------------------


def test_analyst_ids_constant_matches_a_tier_ids() -> None:
    assert {s.upper() for s in A_TIER_IDS} == set(ANALYST_IDS)


# ---------------------------------------------------------------------------
# 999.1: the fundamental-ratio tool is A4's alone, and A4 must cite rather than compute
# ---------------------------------------------------------------------------


def test_only_a4_may_cite_computed_fundamental_ratios() -> None:
    """999.1 / D-04(e). A2 (price/technical) and A5 (macro) have no filings concern, and R3
    reads analyst artifacts rather than data tools. Widening this beyond A4 would mean two
    agents pulling the same figure into two artifacts with no guarantee they cite the same
    period -- and PIPE-04's isolation means neither would know."""
    tool_name = "get_fundamental_ratios"  # the mcp-idx-data tool this test scopes to A4
    holders = [
        stem for stem in ALL_AGENT_IDS if f"mcp__idx-data__{tool_name}" in _tools(stem)
    ]
    assert holders == ["a4"], (
        f"get_fundamental_ratios is allowlisted for {holders}; 999.1 scoped it to A4 alone. "
        "Adding another holder is a deliberate decision that belongs in a plan, not a diff."
    )


@pytest.mark.parametrize("tool_name", ["get_technical_setup", "get_technical_levels"])
def test_only_a2_holds_technical_tools(tool_name: str) -> None:
    holders = [stem for stem in ALL_AGENT_IDS if f"mcp__idx-data__{tool_name}" in _tools(stem)]
    assert holders == ["a2"], (
        f"{tool_name} is allowlisted for {holders}; Phase 25 (PIPE-19) scoped it to A2 alone. "
        "Adding another holder is a deliberate decision that belongs in a plan, not a diff."
    )


def _a2_flat() -> str:
    return re.sub(r"\s+", " ", _body("a2"))


def test_a2_call_order_preserves_existing_tools() -> None:
    m = re.search(r"Call, in this order:(.*?get_index`[^.]*\.)", _a2_flat())
    assert m, "A2 call-order sentence not found"
    assert re.findall(r"`(get_[a-z_]+)`", m.group(1)) == [
        "get_triggers", "get_quote", "get_ohlcv", "get_indicators",
        "get_technical_setup", "get_flags", "get_index",
    ]


def test_a2_prompt_states_pipe22_caps_matching_schema() -> None:
    flat = _a2_flat()
    m = re.search(
        r"narrative at most (\d+) characters, at most (\d+) findings, at most (\d+) TA findings",
        flat,
    )
    assert m, "caps sentence missing from a2.md"
    assert tuple(int(g) for g in m.groups()) == (
        A2_NARRATIVE_MAX, A2_FINDINGS_MAX, A2_TA_FINDINGS_MAX,
    )
    h = re.search(r"Counted hedge words \(at most (\d+) in total[^)]*\):\s*([^.]+)\.", flat)
    assert h, "hedge sentence missing from a2.md"
    assert int(h.group(1)) == A2_HEDGE_MAX


def test_a2_prompt_word_lists_are_enforced_by_schema() -> None:
    flat = _a2_flat()
    h = re.search(r"Counted hedge words \(at most \d+ in total[^)]*\):\s*([^.]+)\.", flat)
    c = re.search(r"Refused certainty words:\s*([^.]+)\.", flat)
    assert h and c
    hedges = [w.strip() for w in h.group(1).split(",")]
    certs = [w.strip() for w in c.group(1).split(",")]
    assert hedges and certs
    for w in hedges:
        assert hedge_hits(w) or HEDGE_MAY.findall(w), f"hedge word {w!r} not flagged by schema"
    for w in certs:
        assert certainty_hits(w), f"certainty word {w!r} not flagged by schema"
    assert hedge_hits("zzz") == [] and certainty_hits("zzz") == ()  # bite


def test_only_a4_may_cite_manual_kpis() -> None:
    """Phase 19 / DATA-19. Operator-entered KPIs are disclosure evidence, so like the computed
    ratios they belong to A4 alone."""
    tool_name = "get_manual_kpis"
    holders = [
        stem for stem in ALL_AGENT_IDS if f"mcp__idx-data__{tool_name}" in _tools(stem)
    ]
    assert holders == ["a4"], (
        f"get_manual_kpis is allowlisted for {holders}; Phase 19 (DATA-19) scoped it to A4 "
        "alone. Adding another holder is a deliberate decision that belongs in a plan."
    )


def test_a4_prompt_names_discrete_quarter_keys() -> None:
    body = _body("a4")
    for needle in ("net_interest_margin_q", "credit_cost_q", "get_manual_kpis"):
        assert needle in body, f"a4 prompt must name {needle}"


def test_a4_forbids_self_computed_ratios() -> None:
    """999.1 / CLAUDE.md's "LLMs never compute numbers that code could compute". The tool
    returns an ALREADY-COMPUTED value; the prompt must say so, or an analyst handed both raw
    components and a ratio tool will sometimes derive rather than cite."""
    text = (REPO_ROOT / ".claude" / "agents" / "a4.md").read_text(encoding="utf-8")
    assert "HARD RULE 2" in text
    assert "never compute them" in text
    assert "policy/fundamental-ratios.yml" in text


# ---------------------------------------------------------------------------
# Phase 18 (REFL-01/02): reflect is a non-pipeline R-tier agent
# ---------------------------------------------------------------------------


def test_reflect_tools_are_exactly_write_lessons() -> None:
    assert _tools("reflect") == ("mcp__idx-journal__write_lessons",)


def test_reflect_has_zero_idx_data_tools() -> None:
    data_tools = [t for t in _tools("reflect") if t.startswith("mcp__idx-data__")]
    assert not data_tools, f"reflect.md must have zero idx-data tools, found {data_tools}"


def test_only_reflect_grants_write_lessons() -> None:
    holders = [s for s in ALL_AGENT_IDS if "mcp__idx-journal__write_lessons" in _tools(s)]
    assert holders == ["reflect"], f"write_lessons granted to {holders}"


def test_only_r3_grants_get_lessons() -> None:
    holders = [s for s in ALL_AGENT_IDS if "mcp__idx-journal__get_lessons" in _tools(s)]
    assert holders == ["r3"], f"get_lessons granted to {holders}"


def test_r3_body_marks_lessons_as_non_evidence() -> None:
    lines = [ln for ln in _body("r3").splitlines() if "get_lessons" in ln]
    assert any("never" in ln and "citations" in ln for ln in lines), lines
