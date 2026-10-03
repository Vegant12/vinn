"""engine/tests/test_lessons_write.py -- write_lessons CAS tool (REFL-01, D-03, D-09, R-02)."""
from __future__ import annotations

import datetime as dt
import shutil
from collections.abc import Generator
from pathlib import Path

import anyio
import pytest
from fastmcp import Client
from fastmcp.exceptions import ToolError

from engine.config import get_settings
from engine.etl.announcements import JAKARTA_TZ
from engine.journal.cas import git, read_cas_token
from engine.ledger.store import graded_count, parse_predictions
from engine.reflection.render import LESSONS_REL_PATH, parse_lessons, render_lessons
from engine.schema.lesson import Lesson
from mcp_servers.idx_journal import backends as backends_module
from mcp_servers.idx_journal.server import mcp

REAL = Path(__file__).resolve().parents[2]
FIXTURE = Path(__file__).parent / "fixtures" / "position_valid.md"
POS = "positions/BBCA.md"


@pytest.fixture(autouse=True)
def _stub_settings_env(monkeypatch: pytest.MonkeyPatch) -> Generator[None]:
    monkeypatch.setenv("IDX_EGRESS_LABEL", "test")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def _commit(repo: Path, msg: str) -> str:
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", msg)
    return git(repo, "rev-parse", "HEAD").strip()


@pytest.fixture
def lessons_repo(
    scratch_repo: Path, scratch_remote: Path, monkeypatch: pytest.MonkeyPatch
) -> Generator[tuple[Path, list[str]]]:
    (scratch_repo / "policy").mkdir()
    (scratch_repo / "ledger").mkdir()
    (scratch_repo / "positions").mkdir()
    (scratch_repo / "policy/IPS.md").write_text(
        "---\nmin_lesson_occurrences: 3\n---\n# IPS\n", encoding="utf-8"
    )
    shutil.copy(REAL / "policy/lessons_banned_terms.yml", scratch_repo / "policy")
    shutil.copy(REAL / "ledger/predictions.jsonl", scratch_repo / "ledger")
    (scratch_repo / "ledger/overrides.jsonl").write_text("", encoding="utf-8")
    (scratch_repo / LESSONS_REL_PATH).write_bytes(
        render_lessons([], graded_predictions=0, evidence_through=None)
    )
    (scratch_repo / POS).write_bytes(FIXTURE.read_bytes())
    s1 = _commit(scratch_repo, "seed")
    (scratch_repo / POS).write_bytes(FIXTURE.read_bytes() + b"\nedit\n")
    s2 = _commit(scratch_repo, "edit")
    git(scratch_repo, "remote", "add", "origin", str(scratch_remote))
    git(scratch_repo, "push", "-q", "origin", "main")
    monkeypatch.setattr(backends_module, "REPO_ROOT", scratch_repo)
    yield scratch_repo, [s1, s2]


def _tokens(repo: Path) -> tuple[str, str]:
    return read_cas_token(repo, LESSONS_REL_PATH)


def _cite(sha: str) -> dict[str, object]:
    return {"type": "thesis_diff", "sha": sha, "path": POS, "date": "2026-10-01"}


def _lesson(
    shas: list[str], *, status: str = "unpromoted", observation: str | None = None
) -> dict[str, object]:
    d: dict[str, object] = {
        "schema_version": 1,
        "id": "L-pending_decision_unresolved-1",
        "kind": "pending_decision_unresolved",
        "status": status,
        "observation": observation or "Pending decisions stayed unresolved after review.",
        "citations": [_cite(s) for s in shas],
        "instance_count": len(shas),
        "first_seen": "2026-10-01",
        "last_seen": "2026-10-01",
    }
    if status == "active":
        d["hypothesis"] = "Resolving decisions at review time may prevent open items."
    return d


def call_write(
    repo: Path,
    lessons: list[dict[str, object]],
    *,
    evidence_through: str | None = "2026-10-01",
    tokens: tuple[str, str] | None = None,
) -> dict[str, object]:
    head, blob = tokens or _tokens(repo)

    async def _run() -> dict[str, object]:
        async with Client(mcp) as client:
            result = await client.call_tool(
                "write_lessons",
                {
                    "lessons": lessons,
                    "evidence_through": evidence_through,
                    "expected_head": head,
                    "expected_blob": blob,
                },
            )
            return dict(result.structured_content or {})

    return anyio.run(_run)


def test_happy_path_commits_with_code_banner(lessons_repo: tuple[Path, list[str]]) -> None:
    repo, shas = lessons_repo
    out = call_write(repo, [_lesson(shas)])
    data = out["data"]
    assert isinstance(data, dict)
    assert data["committed"] is True and data["pushed"] is True
    assert data["new_cas_head"] == git(repo, "rev-parse", "HEAD").strip()
    parsed = parse_lessons((repo / LESSONS_REL_PATH).read_text(encoding="utf-8"))
    ledger = parse_predictions(
        (repo / "ledger/predictions.jsonl").read_text(encoding="utf-8"), source="x"
    )
    assert parsed.graded_predictions == graded_count(ledger)
    assert len(parsed.lessons) == 1
    subject = git(repo, "log", "-1", "--format=%s").strip()
    assert subject.startswith("policy(REFL-01): lessons.md")


def test_active_below_floor_refused(lessons_repo: tuple[Path, list[str]]) -> None:
    repo, shas = lessons_repo
    with pytest.raises(ToolError, match="REFL-06"):
        call_write(repo, [_lesson(shas, status="active")])


def test_unverifiable_citation_refused(lessons_repo: tuple[Path, list[str]]) -> None:
    repo, shas = lessons_repo
    with pytest.raises(ToolError, match="unverifiable|unresolved"):
        call_write(repo, [_lesson([shas[0], "0" * 40])])


def test_stale_head_is_cas_conflict(lessons_repo: tuple[Path, list[str]]) -> None:
    repo, shas = lessons_repo
    stale = _tokens(repo)
    (repo / "notes.txt").write_text("x", encoding="utf-8")
    _commit(repo, "move head")
    git(repo, "push", "-q", "origin", "main")
    with pytest.raises(ToolError, match="CASConflict"):
        call_write(repo, [_lesson(shas)], tokens=stale)


def test_omitting_existing_lesson_refused(lessons_repo: tuple[Path, list[str]]) -> None:
    repo, shas = lessons_repo
    call_write(repo, [_lesson(shas)])
    with pytest.raises(ToolError, match="D-09"):
        call_write(repo, [])


def test_banned_term_refused(lessons_repo: tuple[Path, list[str]]) -> None:
    repo, shas = lessons_repo
    with pytest.raises(ToolError, match="hit_rate"):
        call_write(
            repo, [_lesson(shas, observation="The hit rate of these decisions looks poor.")]
        )


def test_dirty_local_edit_refused(lessons_repo: tuple[Path, list[str]]) -> None:
    repo, shas = lessons_repo
    tokens = _tokens(repo)
    with (repo / LESSONS_REL_PATH).open("a", encoding="utf-8") as fh:
        fh.write("\nlocal edit\n")
    with pytest.raises(ToolError, match="uncommitted local edits"):
        call_write(repo, [_lesson(shas)], tokens=tokens)


def test_identical_second_write_is_no_change(lessons_repo: tuple[Path, list[str]]) -> None:
    repo, shas = lessons_repo
    call_write(repo, [_lesson(shas)])
    out = call_write(repo, [_lesson(shas)])
    data = out["data"]
    assert isinstance(data, dict)
    assert data["committed"] is False
    assert str(data["note"]).startswith("no_change")


def test_future_evidence_through_refused(lessons_repo: tuple[Path, list[str]]) -> None:
    repo, shas = lessons_repo
    tomorrow = (dt.datetime.now(JAKARTA_TZ).date() + dt.timedelta(days=1)).isoformat()
    with pytest.raises(ToolError, match="future"):
        call_write(repo, [_lesson(shas)], evidence_through=tomorrow)


def test_lesson_type_roundtrip() -> None:
    assert Lesson.model_validate(_lesson(["a" * 40]))
