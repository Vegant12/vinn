"""engine/tests/test_lessons_get.py -- get_lessons injection read (REFL-02, D-10, D-11, R-01)."""
from __future__ import annotations

from collections.abc import Generator
from pathlib import Path
from typing import Any

import anyio
import pytest
from fastmcp import Client
from fastmcp.exceptions import ToolError

from engine.config import get_settings
from engine.journal.cas import git
from engine.reflection.render import LESSONS_REL_PATH, banner_sentence, render_lessons
from engine.schema.lesson import Lesson
from mcp_servers.envelope import SRC_POLICY
from mcp_servers.idx_journal import backends as backends_module
from mcp_servers.idx_journal.server import mcp


@pytest.fixture(autouse=True)
def _stub_settings_env(monkeypatch: pytest.MonkeyPatch) -> Generator[None]:
    monkeypatch.setenv("IDX_EGRESS_LABEL", "test")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def _lesson(n: int, kind: str, status: str, count: int) -> Lesson:
    dates = [f"2026-09-{d:02d}" for d in range(1, count + 1)]
    cites: list[dict[str, object]]
    if kind == "thesis_edit_without_invalidator_update":
        cites = [
            {"type": "thesis_diff", "sha": f"{i + n:040x}", "path": "positions/BBCA.md", "date": d}
            for i, d in enumerate(dates)
        ]
    else:
        cites = [
            {"type": "thesis_diff", "sha": f"{i + n + 99:040x}", "path": "positions/BBRI.md",
             "date": d}
            for i, d in enumerate(dates)
        ]
    payload: dict[str, Any] = {
        "schema_version": 1,
        "id": f"L-{kind}-{n}",
        "kind": kind,
        "status": status,
        "observation": f"Observation text for lesson number {n} here.",
        "citations": cites,
        "instance_count": count,
        "first_seen": dates[0],
        "last_seen": dates[-1],
    }
    if status == "active":
        payload["hypothesis"] = f"Hypothesis text for lesson number {n} here."
    if status == "superseded":
        payload["superseded_reason"] = "Retired."
    return Lesson.model_validate(payload)


@pytest.fixture
def repo(
    scratch_repo: Path, scratch_remote: Path, monkeypatch: pytest.MonkeyPatch
) -> Generator[Path]:
    (scratch_repo / "policy").mkdir()
    (scratch_repo / "policy/IPS.md").write_text(
        "---\nmin_lesson_occurrences: 3\n---\n# IPS\n", encoding="utf-8"
    )
    lessons = [
        _lesson(1, "thesis_edit_without_invalidator_update", "active", 3),
        _lesson(2, "pending_decision_unresolved", "unpromoted", 2),
        _lesson(3, "pending_decision_unresolved", "superseded", 3),
    ]
    (scratch_repo / LESSONS_REL_PATH).write_bytes(
        render_lessons(lessons, graded_predictions=7, evidence_through=None)
    )
    git(scratch_repo, "add", "-A")
    git(scratch_repo, "commit", "-qm", "seed")
    git(scratch_repo, "remote", "add", "origin", str(scratch_remote))
    git(scratch_repo, "push", "-q", "origin", "main")
    monkeypatch.setattr(backends_module, "REPO_ROOT", scratch_repo)
    yield scratch_repo


def call_get() -> dict[str, Any]:
    async def _run() -> dict[str, Any]:
        async with Client(mcp) as client:
            result = await client.call_tool("get_lessons", {})
            return dict(result.structured_content or {})

    return anyio.run(_run)


def test_returns_only_active_without_citations(repo: Path) -> None:
    out = call_get()
    lessons = out["data"]["lessons"]
    assert [x["id"] for x in lessons] == ["L-thesis_edit_without_invalidator_update-1"]
    assert set(lessons[0]) == {
        "id", "kind", "observation", "hypothesis", "instance_count", "last_seen"
    }
    assert lessons[0]["instance_count"] == 3


def test_floor_raised_filters_without_omitted(repo: Path) -> None:
    (repo / "policy/IPS.md").write_text(
        "---\nmin_lesson_occurrences: 4\n---\n# IPS\n", encoding="utf-8"
    )
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "raise floor")
    out = call_get()
    assert out["data"]["lessons"] == []
    assert out["data"]["omitted"] == 0


def test_payload_banner_note_and_envelope(repo: Path) -> None:
    out = call_get()
    data = out["data"]
    assert data["banner"] == banner_sentence(7)
    assert data["graded_predictions"] == 7
    assert data["floor"] == 3
    assert "never evidence" in data["note"] and "citations" in data["note"]
    assert out["source"] == SRC_POLICY
    assert out["as_of"] == git(repo, "log", "-1", "--format=%cs", "--", LESSONS_REL_PATH).strip()


def test_malformed_file_raises(repo: Path) -> None:
    (repo / LESSONS_REL_PATH).write_text("# Lessons\n\nno banner\n", encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "break")
    with pytest.raises(ToolError, match="banner"):
        call_get()


def test_journal_registers_both_lesson_tools() -> None:
    names = sorted(t.name for t in anyio.run(mcp.list_tools))
    assert len(names) == 13
    assert "get_lessons" in names and "write_lessons" in names
