"""engine/tests/test_write_analysis_artifact.py -- PIPE-05/06/07/08/09/10/12/17/18.

Covers 09-08-PLAN.md's two tasks: the `PENDING_DECISION` EventType value plus
`ArtifactWriteResult` (Task 1), and the `write_analysis_artifact` MCP tool itself (Task 2).
Follows engine/tests/test_idx_journal_writes.py's conventions exactly: a real scratch git repo
(no mocked git, lock, or filesystem), `fastmcp.Client` calls so refusals surface as
`fastmcp.exceptions.ToolError` regardless of which exception type the tool body actually raised,
and `monkeypatch.setattr(writes_module, "REPO_ROOT", ...)` to point the module at the scratch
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
from mcp_servers.idx_journal.server import mcp
from mcp_servers.idx_journal.tools import reads as reads_module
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
    monkeypatch.setattr(writes_module, "REPO_ROOT", scratch_repo)
    monkeypatch.setattr(reads_module, "REPO_ROOT", scratch_repo)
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
