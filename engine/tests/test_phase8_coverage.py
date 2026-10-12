"""engine/tests/test_phase8_coverage.py -- requirement-to-artifact coverage assertions for
Phase 8 (DSVC-01..05, JRNL-01..07, INT-01/02).

Mirrors test_phase6_coverage.py's/test_phase5_coverage.py's role -- a single file asserting the
phase's own durable guarantees hold against what was actually shipped -- but NOT their
skip-if-absent style: every assertion here is checkable from the tree/tool-surface as it exists
right now (no dependency on a prior run having happened), so none of these tests are entitled to
skip. Tool-listing/model/file-content assertions need no Postgres and no `Client`/lifespan touch
(mirrors engine/tests/test_idx_data_no_general_query.py's documented reasoning for calling
`mcp.list_tools()` directly rather than `fastmcp.Client(mcp)`), so only genuinely Postgres-
touching tests would be marked `integration` -- this file has none, by design: the tool
surfaces, model fields, `.mcp.json`, RUNBOOK.md and pyproject.toml are all git-tracked, static
artifacts.
"""
from __future__ import annotations

import ast
import json
import re
from pathlib import Path
from typing import Any

import anyio

from mcp_servers.idx_data.server import mcp as idx_data_mcp
from mcp_servers.idx_journal.server import mcp as idx_journal_mcp
from mcp_servers.idx_journal.tools.writes import CommitDecisionParams, UpdatePositionPatch

REPO_ROOT = Path(__file__).resolve().parents[2]
MCP_SERVERS_ROOT = REPO_ROOT / "mcp_servers"

IDX_DATA_TOOLS = {
    "get_announcements", "get_corporate_actions", "get_financials", "get_flags", "get_flow",
    "get_fundamental_ratios", "get_index", "get_indicators", "get_macro", "get_ohlcv",
    "get_manual_kpis", "get_ownership", "get_peers", "get_quote", "get_risk_report",
    "get_triggers", "get_technical_setup", "get_technical_levels",
}
IDX_JOURNAL_TOOLS = {
    "append_event", "commit_decision", "get_open_predictions", "get_position", "journal_health",
    "list_positions", "list_watchlist", "read_analysis_artifacts", "read_policy",
    "update_position", "write_analysis_artifact",
    # Phase 18 (REFL-01/02) registered write_lessons and get_lessons
    "get_lessons", "write_lessons",
}


def _list_tools(server: Any) -> list[Any]:
    return list(anyio.run(server.list_tools))


# ---------------------------------------------------------------------------
# DSVC-01/DSVC-03/JRNL-01 -- the exact, pinned tool surface of each server.
# ---------------------------------------------------------------------------


def test_idx_data_exposes_exactly_the_documented_eighteen_tools() -> None:
    # Renamed from ..._sixteen_tools when Phase 25 registered get_technical_setup/levels.
    # Renamed from ..._fifteen_tools when Phase 19 (DATA-19) registered get_manual_kpis.
    # Renamed from test_idx_data_exposes_exactly_the_documented_fourteen_tools when plan
    # 999.1-06 registered get_fundamental_ratios.
    names = {tool.name for tool in _list_tools(idx_data_mcp)}
    assert names == IDX_DATA_TOOLS
    assert len(IDX_DATA_TOOLS) == 18


def test_idx_journal_exposes_exactly_the_documented_thirteen_tools() -> None:
    # Renamed from test_idx_journal_exposes_exactly_the_documented_ten_tools when plan 09-08
    # registered an eleventh tool (write_analysis_artifact) on this same server -- unavoidable,
    # correct consequence of that plan's job (PIPE-17/PIPE-18), not a regression here.
    names = {tool.name for tool in _list_tools(idx_journal_mcp)}
    assert names == IDX_JOURNAL_TOOLS
    assert len(IDX_JOURNAL_TOOLS) == 13


# ---------------------------------------------------------------------------
# DSVC-02 -- every idx-data tool's outputSchema carries as_of, source and data.
# ---------------------------------------------------------------------------


def test_every_idx_data_tool_output_schema_carries_the_envelope_keys() -> None:
    for tool in _list_tools(idx_data_mcp):
        schema = tool.output_schema
        assert schema is not None, f"{tool.name} has no output_schema"
        assert set(schema["properties"]) >= {"as_of", "source", "data"}, (
            f"{tool.name}'s output_schema is missing an Envelope key"
        )


# ---------------------------------------------------------------------------
# JRNL-05/D-13 -- rating/conviction live ONLY on commit_decision's params.
# ---------------------------------------------------------------------------


def test_rating_lives_only_on_commit_decision() -> None:
    assert "rating" not in UpdatePositionPatch.model_fields
    assert "conviction" not in UpdatePositionPatch.model_fields
    assert "rating" in CommitDecisionParams.model_fields
    assert "conviction" in CommitDecisionParams.model_fields


# ---------------------------------------------------------------------------
# DSVC-05/D-05 -- .mcp.json declares both servers over stdio.
# ---------------------------------------------------------------------------


def test_mcp_json_declares_both_servers_as_stdio() -> None:
    config = json.loads((REPO_ROOT / ".mcp.json").read_text(encoding="utf-8"))
    servers = config["mcpServers"]
    assert set(servers) == {"idx-data", "idx-journal"}
    for name, entry in servers.items():
        assert entry["type"] == "stdio", f"{name} is not declared as stdio"


# ---------------------------------------------------------------------------
# D-03 -- every writer of the journal reaches the lock through engine/journal/cas.py.
# ---------------------------------------------------------------------------


def test_cas_module_exports_the_lock_and_cas_primitives() -> None:
    import engine.journal.cas as cas_module

    assert hasattr(cas_module, "journal_lock")
    assert hasattr(cas_module, "cas_check")
    assert hasattr(cas_module, "write_with_cas")


def test_every_journal_writer_imports_the_lock_from_cas_py() -> None:
    """daily_engine.py, record_override.py (Phase 15) and writes.py (16-10) reach the lock through
    engine.journal.backend, which itself imports journal_lock from cas.py -- proof the caller goes
    through this one module, never a second lock implementation."""
    callers = [
        REPO_ROOT / "scripts" / "daily_engine.py",
        REPO_ROOT / "scripts" / "record_override.py",
        MCP_SERVERS_ROOT / "idx_journal" / "tools" / "writes.py",
    ]
    for path in callers:
        text = path.read_text(encoding="utf-8")
        if path.name in {"daily_engine.py", "record_override.py", "writes.py"}:
            assert "from engine.journal.backend import" in text, (
                f"{path} does not reach the lock through engine.journal.backend"
            )
            continue
        assert "from engine.journal.cas import" in text, (
            f"{path} does not import engine.journal.cas"
        )
        assert "journal_lock" in text or "write_with_cas" in text, (
            f"{path} does not reach the lock through engine.journal.cas"
        )


def test_daily_engine_has_no_unlocked_git_commit() -> None:
    """JRNL-02 / JRNL-09: since Phase 15 all three write sites (_write_graded, _commit_brief,
    _persist_run_log) commit through JournalBackend -- no raw `git commit` and no lock block of
    daily_engine's own remain. A fourth raw commit path added later still fails here."""
    text = (REPO_ROOT / "scripts" / "daily_engine.py").read_text(encoding="utf-8")
    assert text.count('"commit", "-m"') == 0
    assert text.count("with journal_lock(") == 0
    assert text.count("backend.commit(") == 3
    assert "FileLock(" not in text


# ---------------------------------------------------------------------------
# RUNBOOK.md -- the MCP Services section and the Phase 8 known-limits register.
# ---------------------------------------------------------------------------


def _runbook_text() -> str:
    return (REPO_ROOT / "RUNBOOK.md").read_text(encoding="utf-8")


def _mcp_services_section() -> str:
    text = _runbook_text()
    heading = "## MCP Services (idx-data, idx-journal)"
    assert heading in text
    start = text.index(heading)
    rest = text[start + len(heading) :]
    next_heading = re.search(r"\n## [^#]", rest)
    end = start + len(heading) + (next_heading.start() if next_heading else len(rest))
    return text[start:end]


def test_runbook_has_the_mcp_services_heading() -> None:
    assert "## MCP Services (idx-data, idx-journal)" in _runbook_text()


def test_runbook_names_the_three_refusal_messages() -> None:
    section = _mcp_services_section()
    assert "CASConflict" in section
    assert ".git/idx-journal.lock" in section
    assert "the commit was rolled back and nothing landed" in section


def test_runbook_has_phase16_section() -> None:
    text = _runbook_text()
    heading = "## Phase 16 — idx-journal on Cloud Run"
    assert text.count(heading) == 1
    start = text.index(heading)
    rest = text[start + len(heading) :]
    next_heading = re.search(r"\n## [^#]", rest)
    end = start + len(heading) + (next_heading.start() if next_heading else len(rest))
    section = text[start:end]
    for needle in (
        "SC #4",
        "mcp_oauth_kv_journal",
        "ingress idx-journal internal",
        "vinn-idx-journal-github-token",
    ):
        assert needle in section, f"Phase 16 RUNBOOK section missing {needle!r}"
    assert "github_pat_" not in text and "ghp_" not in text


def test_writes_module_has_no_local_only_machinery() -> None:
    """16-11: every journal write goes through JournalBackend.commit; no path constant, no
    subprocess, no lock, no push path survives in writes.py."""
    text = (MCP_SERVERS_ROOT / "idx_journal" / "tools" / "writes.py").read_text(encoding="utf-8")
    for forbidden in (
        "REPO_ROOT",
        "subprocess",
        "journal_lock",
        "_push_tolerantly",
        "_safe_path",
        "write_with_cas",
        "read_cas_token",
        "write_thesis_file",
        "append_prediction(",
    ):
        assert forbidden not in text, f"writes.py still contains {forbidden!r}"


def test_runbook_blueprint_deviations_table_has_all_eight_rows() -> None:
    section = _mcp_services_section()
    for needle in (
        "mcp_servers/",
        "get_triggers",
        "materiality",
        "screen(filters)",
        "commit_decision",
        "update_position",
        "get_index",
        "GraphQL",
    ):
        assert needle in section, f"blueprint-deviations table missing a row about {needle!r}"


def test_runbook_known_limits_names_every_deferred_item() -> None:
    section = _mcp_services_section()
    for needle in (
        "write_analysis_artifact",
        "get_calibration",
        "get_peers",
        "get_flow",
        "Spike 3",
        "D-06",
        "_persist_run_log",
        "ops(OPS-02)",
    ):
        assert needle in section, f"known-limits register missing {needle!r}"


def test_runbook_documents_the_commit_decision_residual_write_window() -> None:
    section = _mcp_services_section()
    assert "apply_write" in section
    for cause in ("disk full", "permissions", "gpg"):
        assert cause in section, f"residual write window missing failure cause {cause!r}"
    assert "git status" in section
    assert "git checkout --" in section
    assert "daily_engine.py" in section


# ---------------------------------------------------------------------------
# T-08-16 -- no file under mcp_servers/ contains a real print(), ever again.
# ---------------------------------------------------------------------------


def test_no_file_under_mcp_servers_contains_print() -> None:
    offenders: list[str] = []
    for path in sorted(MCP_SERVERS_ROOT.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id == "print"
            ):
                offenders.append(f"{path}:{node.lineno}")
    assert offenders == [], f"print() call(s) found under mcp_servers/: {offenders}"


# ---------------------------------------------------------------------------
# pyproject.toml -- fastmcp and filelock are runtime dependencies, not dev-only.
# ---------------------------------------------------------------------------


def test_pyproject_lists_fastmcp_and_filelock_as_runtime_deps() -> None:
    text = (REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8")
    deps_start = text.index("dependencies = [")
    deps_end = text.index("]", deps_start)
    deps_block = text[deps_start:deps_end]
    assert "fastmcp" in deps_block
    assert "filelock" in deps_block
