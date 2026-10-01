"""engine/tests/test_write_analysis_artifact.py -- PIPE-05/06/07/08/09/10/12/17/18.

Covers 09-08-PLAN.md's two tasks: the `PENDING_DECISION` EventType value plus
`ArtifactWriteResult` (Task 1), and the `write_analysis_artifact` MCP tool itself (Task 2).
Follows engine/tests/test_idx_journal_writes.py's conventions exactly: a real scratch git repo
(no mocked git, lock, or filesystem), `fastmcp.Client` calls so refusals surface as
`fastmcp.exceptions.ToolError` regardless of which exception type the tool body actually raised,
and `monkeypatch.setattr(backends_module, "REPO_ROOT", ...)` to point the backend at the scratch
repo. Fixture helpers are duplicated locally rather than imported from test_artifact_io.py,
matching that module's own stated convention.
"""
from __future__ import annotations

from collections.abc import Generator
from pathlib import Path
from typing import get_args

import anyio
import pytest
from fastmcp import Client
from fastmcp.exceptions import ToolError
from pydantic import ValidationError

from engine.checks import event_log
from engine.config import get_settings
from engine.journal.cas import git, read_cas_token
from mcp_servers.idx_journal import backends as backends_module
from mcp_servers.idx_journal.server import mcp
from mcp_servers.idx_journal.tools import writes as writes_module
from mcp_servers.idx_journal.tools.writes import ArtifactWriteResult, EventType

REL_PATH = "positions/BBCA.md"
FIXTURE = Path(__file__).parent / "fixtures" / "position_valid.md"


@pytest.fixture(autouse=True)
def _stub_settings_env(monkeypatch: pytest.MonkeyPatch) -> Generator[None]:
    """Same stub as test_idx_journal_writes.py -- this repo has no committed .env, so
    Settings.egress_label (the one REQUIRED field) is stubbed rather than touching a real .env."""
    monkeypatch.setenv("IDX_EGRESS_LABEL", "test")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
def artifact_repo(
    scratch_repo: Path, scratch_remote: Path, monkeypatch: pytest.MonkeyPatch
) -> Generator[Path]:
    """A scratch repo with a `positions/` directory present (assert_journal_writable/JRNL-07
    requires it) and a remote to push against, matching journal_repo's shape in
    test_idx_journal_writes.py."""
    (scratch_repo / "positions").mkdir(parents=True, exist_ok=True)
    git(scratch_repo, "remote", "add", "origin", str(scratch_remote))
    git(scratch_repo, "push", "-q", "origin", "main")
    monkeypatch.setattr(backends_module, "REPO_ROOT", scratch_repo)
    yield scratch_repo


def call_tool(tool_name: str, **kwargs: object) -> dict[str, object]:
    async def _run() -> dict[str, object]:
        async with Client(mcp) as client:
            result = await client.call_tool(tool_name, kwargs)
            return dict(result.structured_content or {})

    return anyio.run(_run)


def _list_tool_names() -> list[str]:
    tools = anyio.run(mcp.list_tools)
    return sorted(t.name for t in tools)


# ---------------------------------------------------------------------------
# Fixture helpers -- deliberately duplicated from test_artifact_io.py (its own stated
# convention), not imported.
# ---------------------------------------------------------------------------


def _finding(**overrides: object) -> dict[str, object]:
    base: dict[str, object] = {
        "label": "close",
        "value": "8,050",
        "as_of": "2026-08-25",
        "source": "postgres:ohlcv",
    }
    base.update(overrides)
    return base


def _gap(**overrides: object) -> dict[str, object]:
    base: dict[str, object] = {"tier": "DEGRADED", "detail": "ownership feed stale"}
    base.update(overrides)
    return base


def _a2(**overrides: object) -> dict[str, object]:
    base: dict[str, object] = {
        "schema_version": 1,
        "ticker": "BBCA",
        "date": "2026-08-25",
        "agent_id": "A2",
        "data_confidence": 4,
        "data_asof": "2026-08-25",
        "sources": ["postgres:ohlcv"],
        "findings": [_finding()],
        "narrative": "Close printed 8,050, up from 7,900 last week.",
        "changes_since_last_run": "Price moved higher.",
        "data_gaps": [_gap()],
    }
    base.update(overrides)
    return base


def _r3(**overrides: object) -> dict[str, object]:
    base: dict[str, object] = {
        "schema_version": 1,
        "ticker": "BBCA",
        "date": "2026-08-25",
        "agent_id": "R3",
        "data_confidence": 4,
        "data_asof": "2026-08-25",
        "sources": ["analysis/BBCA/2026-08-25/a2.md"],
        "findings": [_finding(label="synthesis note", value="n/a")],
        "narrative": "Technical picture intact, no material change this cycle.",
        "changes_since_last_run": "No material change.",
        "data_gaps": [_gap()],
        "thesis_status": "INTACT",
        "disconfirming_evidence": "No disconfirming evidence found this cycle.",
        "citations": [{"agent_id": "A2", "label": "close", "value": "8,050"}],
    }
    base.update(overrides)
    return base


# ---------------------------------------------------------------------------
# Task 1, Test 1: EventType vocabulary
# ---------------------------------------------------------------------------


def test_event_type_vocabulary_is_exactly_eight_values() -> None:
    assert set(get_args(EventType)) == {
        "COVERAGE",
        "DELTA",
        "EARNINGS",
        "DECISION",
        "REVIEW",
        "CORPORATE_ACTION",
        "OVERRIDE",
        "PENDING_DECISION",
    }


# ---------------------------------------------------------------------------
# Task 1, Test 2: append_event accepts PENDING_DECISION
# ---------------------------------------------------------------------------


def test_append_event_accepts_pending_decision(artifact_repo: Path) -> None:
    dest = artifact_repo / REL_PATH
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(FIXTURE.read_bytes())
    git(artifact_repo, "add", "-A")
    git(artifact_repo, "commit", "-qm", "seed BBCA")

    head, blob = read_cas_token(artifact_repo, REL_PATH)
    env = call_tool(
        "append_event",
        ticker="BBCA",
        date="2026-08-25",
        event_type="PENDING_DECISION",
        note="R3 found the thesis WEAKENED; parked for human review.",
        expected_head=head,
        expected_blob=blob,
    )
    data = env["data"]
    assert isinstance(data, dict)
    assert data["committed"] is True
    text = (artifact_repo / REL_PATH).read_text(encoding="utf-8")
    assert "| PENDING_DECISION |" in text


# ---------------------------------------------------------------------------
# Task 1, Test 3: STATE-07 parser is event-type agnostic
# ---------------------------------------------------------------------------


def test_event_log_parser_handles_pending_decision_row_like_review() -> None:
    markdown = (
        "## Event log\n\n"
        "| Date | Type | Note | Report |\n"
        "| --- | --- | --- | --- |\n"
        "| 2026-08-25 | PENDING_DECISION | parked | — |\n"
    )
    rows = event_log.event_rows(markdown)
    assert len(rows) == 1
    assert "PENDING_DECISION" in rows[0]


# ---------------------------------------------------------------------------
# Task 1, Test 4: vocabulary stays closed
# ---------------------------------------------------------------------------


def test_append_event_rejects_unknown_event_type(artifact_repo: Path) -> None:
    dest = artifact_repo / REL_PATH
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(FIXTURE.read_bytes())
    git(artifact_repo, "add", "-A")
    git(artifact_repo, "commit", "-qm", "seed BBCA")

    head, blob = read_cas_token(artifact_repo, REL_PATH)
    with pytest.raises(ToolError):
        call_tool(
            "append_event",
            ticker="BBCA",
            date="2026-08-25",
            event_type="RESOLVED",
            note="x",
            expected_head=head,
            expected_blob=blob,
        )


# ---------------------------------------------------------------------------
# Task 1, Test 5: ArtifactWriteResult shape
# ---------------------------------------------------------------------------


def test_artifact_write_result_forbids_extra_and_has_nine_fields() -> None:
    ArtifactWriteResult(
        ticker="BBCA",
        path="analysis/BBCA/2026-08-25/a2.md",
        agent_id="A2",
        committed=True,
        sha="abc1234",
        pushed=True,
        overwrote=False,
        note=None,
        citations_resolved=0,
    )
    assert set(ArtifactWriteResult.model_fields) == {
        "ticker",
        "path",
        "agent_id",
        "committed",
        "sha",
        "pushed",
        "overwrote",
        "note",
        "citations_resolved",
    }
    with pytest.raises(ValidationError):
        ArtifactWriteResult(
            ticker="BBCA",
            path="analysis/BBCA/2026-08-25/a2.md",
            agent_id="A2",
            committed=True,
            sha="abc1234",
            pushed=True,
            overwrote=False,
            note=None,
            citations_resolved=0,
            extra_field="nope",  # type: ignore[call-arg]
        )


# ---------------------------------------------------------------------------
# Task 2, Test 6: happy path, A2
# ---------------------------------------------------------------------------


def test_write_analysis_artifact_a2_happy_path(artifact_repo: Path) -> None:
    env = call_tool("write_analysis_artifact", artifact=_a2())
    data = env["data"]
    assert isinstance(data, dict)
    assert data["committed"] is True
    assert data["overwrote"] is False
    assert data["citations_resolved"] == 0
    assert data["path"] == "analysis/BBCA/2026-08-25/a2.md"
    assert (artifact_repo / "analysis/BBCA/2026-08-25/a2.md").exists()


# ---------------------------------------------------------------------------
# Task 2, Test 7 (PIPE-18): rerun overwrites
# ---------------------------------------------------------------------------


def test_rerun_overwrites(artifact_repo: Path) -> None:
    call_tool("write_analysis_artifact", artifact=_a2())
    env = call_tool(
        "write_analysis_artifact",
        artifact=_a2(narrative="Close printed 8,050, unchanged from last week."),
    )
    data = env["data"]
    assert isinstance(data, dict)
    assert data["committed"] is True
    assert data["overwrote"] is True
    path = artifact_repo / "analysis/BBCA/2026-08-25/a2.md"
    assert path.exists()
    assert len(list(path.parent.glob("a2*.md"))) == 1


# ---------------------------------------------------------------------------
# Task 2, Test 8: byte-identical rerun is a no-op
# ---------------------------------------------------------------------------


def test_identical_rerun_makes_no_second_commit(artifact_repo: Path) -> None:
    call_tool("write_analysis_artifact", artifact=_a2())
    before_log = git(artifact_repo, "log", "--oneline")
    env = call_tool("write_analysis_artifact", artifact=_a2())
    data = env["data"]
    assert isinstance(data, dict)
    assert data["committed"] is False
    assert data["note"] is not None and "no_change" in data["note"]
    after_log = git(artifact_repo, "log", "--oneline")
    assert before_log == after_log


# ---------------------------------------------------------------------------
# Task 2, Test 9 (PIPE-05): rejects rating/valuation vocabulary
# ---------------------------------------------------------------------------


def test_rejects_rating_vocabulary(artifact_repo: Path) -> None:
    with pytest.raises(ToolError) as excinfo:
        call_tool(
            "write_analysis_artifact",
            artifact=_a2(narrative="The stock looks undervalued at these levels."),
        )
    assert "PIPE-05" in str(excinfo.value)


# ---------------------------------------------------------------------------
# Task 2, Test 10 (PIPE-07): rejects empty data_gaps
# ---------------------------------------------------------------------------


def test_rejects_empty_data_gaps(artifact_repo: Path) -> None:
    with pytest.raises(ToolError) as excinfo:
        call_tool("write_analysis_artifact", artifact=_a2(data_gaps=[]))
    assert "data_gaps" in str(excinfo.value)


# ---------------------------------------------------------------------------
# Task 2, Test 11: requires data_asof
# ---------------------------------------------------------------------------


def test_requires_data_asof(artifact_repo: Path) -> None:
    payload = _a2()
    del payload["data_asof"]
    with pytest.raises(ToolError) as excinfo:
        call_tool("write_analysis_artifact", artifact=payload)
    assert "data_asof" in str(excinfo.value)


# ---------------------------------------------------------------------------
# Task 2, Test 12 (PIPE-10): R3 requires disconfirming evidence
# ---------------------------------------------------------------------------


def test_r3_requires_disconfirming_evidence(artifact_repo: Path) -> None:
    call_tool("write_analysis_artifact", artifact=_a2())
    with pytest.raises(ToolError) as excinfo:
        call_tool(
            "write_analysis_artifact", artifact=_r3(disconfirming_evidence="   ")
        )
    assert "PIPE-10" in str(excinfo.value)


# ---------------------------------------------------------------------------
# Task 2, Test 13 (PIPE-09): citation mismatch refused, matching citation succeeds
# ---------------------------------------------------------------------------


def test_r3_citation_mismatch_refused_and_match_succeeds(artifact_repo: Path) -> None:
    call_tool("write_analysis_artifact", artifact=_a2())

    with pytest.raises(ToolError) as excinfo:
        call_tool(
            "write_analysis_artifact",
            artifact=_r3(citations=[{"agent_id": "A2", "label": "close", "value": "8,150"}]),
        )
    message = str(excinfo.value)
    assert "MISMATCH" in message
    assert "8,150" in message
    assert "8,050" in message

    env = call_tool(
        "write_analysis_artifact",
        artifact=_r3(citations=[{"agent_id": "A2", "label": "close", "value": "8050"}]),
    )
    data = env["data"]
    assert isinstance(data, dict)
    assert data["committed"] is True
    assert data["citations_resolved"] == 1


# ---------------------------------------------------------------------------
# Task 2, Test 14 (PIPE-08): uncited figure refused
# ---------------------------------------------------------------------------


def test_r3_uncited_figure_refused(artifact_repo: Path) -> None:
    call_tool("write_analysis_artifact", artifact=_a2())
    with pytest.raises(ToolError) as excinfo:
        call_tool(
            "write_analysis_artifact",
            artifact=_r3(
                narrative=(
                    "Technical picture intact; revenue guidance was raised to 45123."
                )
            ),
        )
    message = str(excinfo.value)
    assert "PIPE-08" in message
    assert "45123" in message


# ---------------------------------------------------------------------------
# Task 2, Test 15: citing a sibling that does not exist is UNRESOLVED
# ---------------------------------------------------------------------------


def test_r3_citation_to_missing_sibling_is_unresolved(artifact_repo: Path) -> None:
    call_tool("write_analysis_artifact", artifact=_a2())
    with pytest.raises(ToolError) as excinfo:
        call_tool(
            "write_analysis_artifact",
            artifact=_r3(citations=[{"agent_id": "A4", "label": "disclosure", "value": "1"}]),
        )
    assert "UNRESOLVED" in str(excinfo.value)


def test_r3_ignores_uncommitted_working_tree_sibling(artifact_repo: Path) -> None:
    """D-10: siblings are read at HEAD, so an uncommitted a2.md is invisible to R3."""
    sibling = artifact_repo / "analysis/BBCA/2026-08-25/a2.md"
    sibling.parent.mkdir(parents=True, exist_ok=True)
    sibling.write_text("never committed\n", encoding="utf-8")
    with pytest.raises(ToolError) as excinfo:
        call_tool("write_analysis_artifact", artifact=_r3())
    assert "UNRESOLVED" in str(excinfo.value)
    assert "unparseable" not in str(excinfo.value)


def test_commit_headline_carries_idem_token(artifact_repo: Path) -> None:
    import re

    call_tool("write_analysis_artifact", artifact=_a2())
    headline = git(artifact_repo, "log", "-1", "--format=%s").strip()
    assert re.fullmatch(
        r"journal\(PIPE-18\): BBCA A2 analysis 2026-08-25 \[idem:[0-9a-f-]{36}\]", headline
    )


def test_stdio_rerun_refuses_uncommitted_local_edit_of_artifact(artifact_repo: Path) -> None:
    call_tool("write_analysis_artifact", artifact=_a2())
    path = artifact_repo / "analysis/BBCA/2026-08-25/a2.md"
    path.write_text(path.read_text(encoding="utf-8") + "\nlocal edit\n", encoding="utf-8")
    with pytest.raises(ToolError, match="uncommitted local edits"):
        call_tool(
            "write_analysis_artifact",
            artifact=_a2(narrative="Close printed 8,050, unchanged from last week."),
        )


# ---------------------------------------------------------------------------
# Task 2, Test 16 (PIPE-17): unwritable journal refuses before any file is created
# ---------------------------------------------------------------------------


def test_unwritable_journal_refuses_before_write(
    artifact_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from mcp_servers.idx_journal.health import JournalUnavailable

    def _boom(_target: object) -> None:
        raise JournalUnavailable("journal is not writable: simulated for PIPE-17")

    monkeypatch.setattr(writes_module, "assert_journal_writable", _boom)
    with pytest.raises(ToolError):
        call_tool("write_analysis_artifact", artifact=_a2())

    path = artifact_repo / "analysis/BBCA/2026-08-25/a2.md"
    assert not path.exists()


# ---------------------------------------------------------------------------
# Task 2, Test 17: path safety
# ---------------------------------------------------------------------------


def test_ticker_escape_is_impossible_and_validate_repo_path_still_checked(
    artifact_repo: Path,
) -> None:
    with pytest.raises(ToolError):
        call_tool("write_analysis_artifact", artifact=_a2(ticker="../ev"))

    # Defense-in-depth (T-08-02): validate_repo_path independently refuses a traversal path,
    # even though the Ticker pattern should already make one unreachable through the schema.
    from engine.journal.paths import validate_repo_path

    with pytest.raises(ValueError):
        validate_repo_path("../../etc/passwd")


# ---------------------------------------------------------------------------
# Task 2, Test 18: tool registration and read-back through read_analysis_artifacts
# ---------------------------------------------------------------------------


def test_write_analysis_artifact_is_registered_and_readable_back(
    artifact_repo: Path,
) -> None:
    assert "write_analysis_artifact" in _list_tool_names()

    call_tool("write_analysis_artifact", artifact=_a2())

    env = call_tool("read_analysis_artifacts", ticker="BBCA", date="2026-08-25")
    data = env["data"]
    assert isinstance(data, dict)
    assert data["directory_exists"] is True
    artifacts = data["artifacts"]
    assert isinstance(artifacts, list)
    assert len(artifacts) == 1
    assert artifacts[0]["agent_id"] == "a2"
