"""resolve_citation and lesson validators (D-05, D-09)."""
from __future__ import annotations

import datetime as dt
import subprocess
from pathlib import Path
from typing import Any
from uuid import UUID

from engine.journal.backend import LocalCloneBackend
from engine.reflection.loaders import BANNED_TERMS_PATH, load_banned_terms
from engine.reflection.validate import (
    CitationStatus,
    check_lessons_file,
    check_lessons_update,
    resolve_citation,
    text_violations,
)
from engine.schema.lesson import (
    ArtifactCitation,
    Lesson,
    OverrideCitation,
    ThesisDiffCitation,
)
from engine.schema.override import OverrideEntry
from engine.tests.conftest import git
from engine.tests.lesson_factory import HYP, make_lesson

REPO_ROOT = Path(__file__).resolve().parents[2]
BANNED = load_banned_terms(REPO_ROOT / BANNED_TERMS_PATH)
OV = UUID("11111111-1111-4111-8111-111111111111")


class FakeBackend:
    def __init__(self, files: dict[str, bytes]) -> None:
        self.files = files

    def head(self) -> str:
        return "f" * 40

    def read_file(self, path: str, *, at: str) -> bytes | None:
        return self.files.get(path)


def _td(sha: str, path: str = "positions/BBCA.md") -> ThesisDiffCitation:
    return ThesisDiffCitation(type="thesis_diff", sha=sha, path=path, date=dt.date(2026, 8, 26))


def _resolve(c: Any, backend: Any = None, overrides: Any = ()) -> CitationStatus:
    return resolve_citation(
        c, backend=backend or FakeBackend({}), head="f" * 40, overrides=overrides
    )


def _commit_date(repo: Path, sha: str) -> dt.date:
    ci = git(repo, "show", "-s", "--format=%cI", sha).strip()
    return dt.datetime.fromisoformat(ci).astimezone(dt.timezone(dt.timedelta(hours=7))).date()


def _td_at(repo: Path, sha: str, path: str = "positions/BBCA.md", date: dt.date | None = None):  # type: ignore[no-untyped-def]
    return ThesisDiffCitation(
        type="thesis_diff", sha=sha, path=path, date=date or _commit_date(repo, sha)
    )


def _pos_repo(repo: Path) -> tuple[str, str]:
    """Returns (sha that added BBCA.md, sha of a later commit that did not touch it)."""
    (repo / "positions").mkdir()
    (repo / "positions" / "BBCA.md").write_text("x\n", encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "pos")
    add = git(repo, "rev-parse", "HEAD").strip()
    (repo / "other.txt").write_text("y\n", encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "other")
    return add, git(repo, "rev-parse", "HEAD").strip()


def test_thesis_diff_real_repo(scratch_repo: Path) -> None:
    sha, head = _pos_repo(scratch_repo)
    first = git(scratch_repo, "rev-parse", "HEAD~2").strip()
    be = LocalCloneBackend(scratch_repo)

    def res(c: Any) -> CitationStatus:
        return resolve_citation(c, backend=be, head=head, overrides=())

    assert res(_td_at(scratch_repo, sha)) == "resolved"
    assert res(_td_at(scratch_repo, first)) == "unresolved"
    assert res(_td("0" * 40)) == "unverifiable"


def test_thesis_diff_rejects_commit_that_did_not_touch_path(scratch_repo: Path) -> None:
    _, head = _pos_repo(scratch_repo)  # head commit only added other.txt; BBCA.md exists at it
    be = LocalCloneBackend(scratch_repo)
    c = _td_at(scratch_repo, head)
    assert resolve_citation(c, backend=be, head=head, overrides=()) == "unresolved"


def test_thesis_diff_rejects_wrong_date(scratch_repo: Path) -> None:
    sha, head = _pos_repo(scratch_repo)
    be = LocalCloneBackend(scratch_repo)
    c = _td_at(scratch_repo, sha, date=_commit_date(scratch_repo, sha) - dt.timedelta(days=1))
    assert resolve_citation(c, backend=be, head=head, overrides=()) == "unresolved"


def test_thesis_diff_rejects_non_ancestor_of_head(scratch_repo: Path) -> None:
    sha, head = _pos_repo(scratch_repo)
    be = LocalCloneBackend(scratch_repo)
    # head moved back to before the cited commit: sha is not an ancestor of it
    old_head = git(scratch_repo, "rev-parse", "HEAD~2").strip()
    c = _td_at(scratch_repo, sha)
    assert resolve_citation(c, backend=be, head=old_head, overrides=()) == "unresolved"
    assert resolve_citation(c, backend=be, head=head, overrides=()) == "resolved"


def test_override_needs_id_and_date() -> None:
    row = OverrideEntry.model_construct(id=OV, ts=dt.date(2026, 9, 1))
    ok = OverrideCitation(type="override", id=OV, date=dt.date(2026, 9, 1))
    bad_date = OverrideCitation(type="override", id=OV, date=dt.date(2026, 9, 2))
    assert _resolve(ok, overrides=[row]) == "resolved"
    assert _resolve(bad_date, overrides=[row]) == "unresolved"
    assert _resolve(ok) == "unresolved"


def test_artifact_exists_at_head() -> None:
    p = "analysis/BBCA/2026-09-01/r3.md"
    c = ArtifactCitation(type="artifact", path=p, date=dt.date(2026, 9, 1))
    assert _resolve(c, FakeBackend({p: b"x"})) == "resolved"
    assert _resolve(c, FakeBackend({})) == "unresolved"


def test_text_violations() -> None:
    bad = make_lesson(
        status="active", hypothesis="Our hit rate suggests a BUY on these names, every time."
    )
    out = text_violations(bad, banned=BANNED)
    assert any("hypothesis: banned term class" in v for v in out)
    assert any("hypothesis: rating vocabulary" in v for v in out)
    assert all("L-pending_decision_unresolved-1" in v for v in out)
    assert text_violations(make_lesson(), banned=BANNED) == []


def _ok(_c: Any) -> CitationStatus:
    return "resolved"


def _file(ls: list[Lesson], floor: int = 3, resolve: Any = _ok) -> list[str]:
    return check_lessons_file(ls, floor=floor, banned=BANNED, resolve=resolve)


def test_clean_file() -> None:
    assert _file([make_lesson()]) == []


def test_duplicate_ids() -> None:
    assert any("duplicate id" in v for v in _file([make_lesson(), make_lesson()]))


def test_two_non_superseded_same_kind() -> None:
    other = make_lesson(id="L-pending_decision_unresolved-2")
    assert any("at most one" in v for v in _file([make_lesson(), other]))
    sup = make_lesson(id="L-pending_decision_unresolved-2", status="superseded",
                      superseded_reason="retired")
    assert not any("at most one" in v for v in _file([make_lesson(), sup]))


def test_floor_flagged() -> None:
    assert any("REFL-06" in v for v in _file([make_lesson(status="active", hypothesis=HYP)]))


def test_citation_status_named() -> None:
    out = _file([make_lesson()], resolve=lambda c: "unverifiable")
    assert len(out) == 2 and all("unverifiable" in v for v in out)
    out = _file([make_lesson()], resolve=lambda c: "unresolved")
    assert all("unresolved" in v for v in out)


def test_update_refuses_deletion() -> None:
    out = check_lessons_update([make_lesson()], [], floor=3, banned=BANNED, resolve=_ok)
    assert any("D-09: lessons are superseded, never deleted" in v for v in out)


def test_update_refuses_superseded_edit() -> None:
    old = make_lesson(status="superseded", superseded_reason="retired")
    new = make_lesson(status="superseded", superseded_reason="retired for another reason")
    out = check_lessons_update([old], [new], floor=3, banned=BANNED, resolve=_ok)
    assert any("D-09: superseded entries are immutable" in v for v in out)


def test_update_clean() -> None:
    old = make_lesson()
    assert check_lessons_update([old], [old], floor=3, banned=BANNED, resolve=_ok) == []


def test_subprocess_import_used() -> None:
    assert subprocess.CalledProcessError
