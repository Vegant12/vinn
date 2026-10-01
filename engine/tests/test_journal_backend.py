"""JRNL-08 -- JournalBackend contract + LocalCloneBackend split-brain behaviour.

The contract tests (C1-C8) are backend-agnostic: they only touch the JournalBackend surface and
read "what landed" from the origin view. Phase 16 adds a "graphql" param to `backend_factory`
against a disposable GitHub repo (Phase 13's 13-CAS-SPIKE-RESULT.md precedent: real remote,
never a mocked client). L1-L12 are LocalCloneBackend-only.

Every "origin contains X" assertion is read from the bare repo itself, never from the backend's
return value -- the same "re-derive from real history" rule the CAS spike used.
"""
from __future__ import annotations

import datetime as dt
import os
import subprocess
from collections.abc import Generator
from pathlib import Path
from typing import Any

import pytest

from engine.config import get_settings
from engine.journal.backend import (
    FileChange,
    JournalDiverged,
    LocalCloneBackend,
    PushRolledBack,
    RollbackRefused,
)
from engine.journal.cas import CASConflict, JournalLockUnavailable, journal_lock
from engine.tests.conftest import git, second_clone, wire_origin

BACKEND_SRC = Path(__file__).resolve().parents[1] / "journal" / "backend.py"


@pytest.fixture(autouse=True)
def _stub_settings_env(monkeypatch: pytest.MonkeyPatch) -> Generator[None]:
    monkeypatch.setenv("IDX_EGRESS_LABEL", "test")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


class _FastLockSettings:
    journal_lock_timeout_seconds = 0.1
    journal_cas_max_attempts = 3


@pytest.fixture(params=["local"])
def backend_factory(request: pytest.FixtureRequest, scratch_repo: Path) -> tuple[Any, Path]:
    """(backend, origin_view): origin_view is the bare repo whose `main` log tests read."""
    assert request.param == "local"
    (scratch_repo / "a.txt").write_bytes(b"v1\n")
    git(scratch_repo, "add", "a.txt")
    git(scratch_repo, "commit", "-qm", "add a.txt")
    bare = wire_origin(scratch_repo)
    return LocalCloneBackend(scratch_repo), bare


@pytest.fixture
def local(backend_factory: tuple[Any, Path]) -> tuple[LocalCloneBackend, Path, Path]:
    backend, bare = backend_factory
    assert isinstance(backend, LocalCloneBackend)
    return backend, backend.repo_root, bare


def _origin_tip(bare: Path) -> str:
    return git(bare, "rev-parse", "main").strip()


def _origin_log(bare: Path) -> list[str]:
    return git(bare, "log", "--format=%H %s", "main").splitlines()


def _head(repo: Path) -> str:
    return git(repo, "rev-parse", "HEAD").strip()


def _count(repo: Path) -> int:
    return len(git(repo, "log", "--format=%H").splitlines())


def _push_from_second(bare: Path, dest: Path, name: str = "other.txt", msg: str = "other") -> str:
    clone = second_clone(bare, dest)
    (clone / name).write_bytes(b"x\n")
    git(clone, "add", name)
    git(clone, "commit", "-qm", msg)
    git(clone, "push", "-q", "origin", "main")
    return git(clone, "rev-parse", "HEAD").strip()


def _install_reject_hook(bare: Path) -> Path:
    hook = bare / "hooks" / "pre-receive"
    hook.write_text("#!/bin/sh\necho rejected-by-test >&2\nexit 1\n", encoding="utf-8")
    hook.chmod(0o755)
    return hook


# --- contract tests (backend-agnostic) ---


def test_c1_read_head_returns_head_and_blob(backend_factory: tuple[Any, Path]) -> None:
    backend, _ = backend_factory
    head, blob = backend.read_head("a.txt")
    assert head == git(backend.repo_root, "rev-parse", "HEAD").strip()
    assert len(head) == 40 and head == head.lower()
    assert blob == git(backend.repo_root, "rev-parse", "HEAD:a.txt").strip()


def test_c2_read_head_absent_path_is_none(backend_factory: tuple[Any, Path]) -> None:
    backend, _ = backend_factory
    head, blob = backend.read_head("missing.txt")
    assert len(head) == 40
    assert blob is None


def test_c3_commit_lands_on_origin(backend_factory: tuple[Any, Path]) -> None:
    backend, bare = backend_factory
    head, _ = backend.read_head("a.txt")
    sha = backend.commit([FileChange("a.txt", b"v2\n")], expected_head=head, message="m")
    assert sha
    assert _origin_tip(bare) == _head(backend.repo_root)
    assert git(backend.repo_root, "show", "HEAD:a.txt") == "v2\n"
    assert any(line.endswith(" m") for line in _origin_log(bare))


def test_c4_identical_bytes_is_noop(backend_factory: tuple[Any, Path]) -> None:
    backend, bare = backend_factory
    head, _ = backend.read_head("a.txt")
    local_before, origin_before = _count(backend.repo_root), len(_origin_log(bare))
    assert backend.commit([FileChange("a.txt", b"v1\n")], expected_head=head, message="m") is None
    assert _count(backend.repo_root) == local_before
    assert len(_origin_log(bare)) == origin_before


def test_c5_stale_expected_head_conflicts(backend_factory: tuple[Any, Path]) -> None:
    backend, _ = backend_factory
    head, _blob = backend.read_head("a.txt")
    git(backend.repo_root, "commit", "-q", "--allow-empty", "-m", "sneaky")
    with pytest.raises(CASConflict):
        backend.commit([FileChange("a.txt", b"v2\n")], expected_head=head, message="m")
    assert (backend.repo_root / "a.txt").read_bytes() == b"v1\n"


def test_c6_delete_via_none_content(backend_factory: tuple[Any, Path]) -> None:
    backend, bare = backend_factory
    head, _ = backend.read_head("a.txt")
    assert backend.commit([FileChange("a.txt", None)], expected_head=head, message="rm")
    assert git(backend.repo_root, "ls-tree", "--name-only", "HEAD").split().count("a.txt") == 0
    assert git(bare, "ls-tree", "--name-only", "main").split().count("a.txt") == 0


def test_c7_read_file_exact_bytes_or_none(backend_factory: tuple[Any, Path]) -> None:
    backend, _ = backend_factory
    head, _blob = backend.read_head("a.txt")
    assert backend.read_file("a.txt", at=head) == b"v1\n"
    assert backend.read_file("missing.txt", at=head) is None


@pytest.mark.parametrize("bad", ["/abs/path.txt", "../escape.txt", "a/../../b.txt", ".git/config"])
def test_c8_bad_paths_rejected_before_lock(
    backend_factory: tuple[Any, Path], bad: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    backend, _ = backend_factory
    head, _blob = backend.read_head("a.txt")
    monkeypatch.setattr("engine.journal.cas.get_settings", lambda: _FastLockSettings())
    # lock is held: only a pre-lock ValueError (not JournalLockUnavailable) is acceptable
    with journal_lock(backend.repo_root, timeout=5.0), pytest.raises(ValueError):
        backend.commit([FileChange(bad, b"x")], expected_head=head, message="m")


# --- LocalCloneBackend-specific ---


def test_l1_read_head_fast_forwards(
    local: tuple[LocalCloneBackend, Path, Path], tmp_path: Path
) -> None:
    backend, repo, bare = local
    new = _push_from_second(bare, tmp_path / "c2")
    head, _ = backend.read_head("a.txt")
    assert head == new
    assert _head(repo) == new


def test_l2_origin_moved_between_read_and_commit(
    local: tuple[LocalCloneBackend, Path, Path], tmp_path: Path
) -> None:
    backend, repo, bare = local
    head, _ = backend.read_head("a.txt")
    _push_from_second(bare, tmp_path / "c2")
    before = _count(repo)
    with pytest.raises(CASConflict, match="origin/main moved"):
        backend.commit([FileChange("a.txt", b"v2\n")], expected_head=head, message="m")
    assert _count(repo) == before
    assert _head(repo) == head


def test_l3_local_ahead_is_allowed(local: tuple[LocalCloneBackend, Path, Path]) -> None:
    backend, repo, bare = local
    (repo / "pre.txt").write_bytes(b"p\n")
    git(repo, "add", "pre.txt")
    git(repo, "commit", "-qm", "local-only")
    head, _ = backend.read_head("a.txt")
    assert backend.commit([FileChange("a.txt", b"v2\n")], expected_head=head, message="new")
    log = _origin_log(bare)
    assert any(line.endswith(" local-only") for line in log)
    assert any(line.endswith(" new") for line in log)


def test_l4_divergence_raises(
    local: tuple[LocalCloneBackend, Path, Path], tmp_path: Path
) -> None:
    backend, repo, bare = local
    (repo / "pre.txt").write_bytes(b"p\n")
    git(repo, "add", "pre.txt")
    git(repo, "commit", "-qm", "local-only")
    _push_from_second(bare, tmp_path / "c2")
    with pytest.raises(JournalDiverged, match="diverged"):
        backend.read_head("a.txt")


def test_l5_push_failure_rolls_back_mixed(local: tuple[LocalCloneBackend, Path, Path]) -> None:
    backend, repo, bare = local
    head, _ = backend.read_head("a.txt")
    tip = _origin_tip(bare)
    _install_reject_hook(bare)
    with pytest.raises(PushRolledBack):
        backend.commit([FileChange("a.txt", b"v2\n")], expected_head=head, message="m")
    assert _head(repo) == head
    subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=repo, check=True)
    assert (repo / "a.txt").read_bytes() == b"v2\n"
    assert _origin_tip(bare) == tip


def test_l6_retry_after_rollback(local: tuple[LocalCloneBackend, Path, Path]) -> None:
    backend, _repo, bare = local
    head, _ = backend.read_head("a.txt")
    hook = _install_reject_hook(bare)
    with pytest.raises(PushRolledBack):
        backend.commit([FileChange("a.txt", b"v2\n")], expected_head=head, message="retry-me")
    hook.unlink()
    head, _ = backend.read_head("a.txt")
    assert backend.commit([FileChange("a.txt", b"v2\n")], expected_head=head, message="retry-me")
    assert sum(1 for line in _origin_log(bare) if line.endswith(" retry-me")) == 1


def test_l7_lost_response_keeps_commit(
    local: tuple[LocalCloneBackend, Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    backend, repo, bare = local
    head, _ = backend.read_head("a.txt")
    real_push = backend._push

    def lost(full_sha: str) -> None:
        real_push(full_sha)
        raise subprocess.CalledProcessError(1, ["git", "push"], stderr="simulated lost response")

    monkeypatch.setattr(backend, "_push", lost)
    sha = backend.commit([FileChange("a.txt", b"v2\n")], expected_head=head, message="kept")
    assert sha
    assert _head(repo) != head
    assert sum(1 for line in _origin_log(bare) if line.endswith(" kept")) == 1


def test_l8_rollback_refused_when_head_moved(
    local: tuple[LocalCloneBackend, Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    backend, repo, _bare = local
    head, _ = backend.read_head("a.txt")

    def racing(full_sha: str) -> None:
        git(repo, "commit", "-q", "--allow-empty", "-m", "on-top")
        raise subprocess.CalledProcessError(1, ["git", "push"], stderr="boom")

    monkeypatch.setattr(backend, "_push", racing)
    with pytest.raises(RollbackRefused):
        backend.commit([FileChange("a.txt", b"v2\n")], expected_head=head, message="m")
    assert git(repo, "log", "-1", "--format=%s").strip() == "on-top"


def test_l9_lock_held_refuses(
    local: tuple[LocalCloneBackend, Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    backend, repo, _bare = local
    head, _ = backend.read_head("a.txt")
    monkeypatch.setattr("engine.journal.cas.get_settings", lambda: _FastLockSettings())
    before = _count(repo)
    with journal_lock(repo, timeout=5.0):
        with pytest.raises(JournalLockUnavailable):
            backend.read_head("a.txt")
        with pytest.raises(JournalLockUnavailable):
            backend.commit([FileChange("a.txt", b"v2\n")], expected_head=head, message="m")
    assert _count(repo) == before


def test_l10_commits_only_its_own_paths(local: tuple[LocalCloneBackend, Path, Path]) -> None:
    backend, repo, _bare = local
    (repo / "other.txt").write_bytes(b"staged\n")
    git(repo, "add", "other.txt")
    head, _ = backend.read_head("a.txt")
    backend.commit([FileChange("a.txt", b"v2\n")], expected_head=head, message="m")
    assert git(repo, "show", "--name-only", "--format=", "HEAD").split() == ["a.txt"]
    assert git(repo, "diff", "--cached", "--name-only").split() == ["other.txt"]


def test_l11_no_network_under_lock_and_no_new_filelock() -> None:
    src = BACKEND_SRC.read_text(encoding="utf-8")
    assert "FileLock(" not in src
    lines = src.splitlines()
    for i, line in enumerate(lines):
        if "with journal_lock(" not in line or line.lstrip().startswith(("#", '"', "`")):
            continue
        indent = len(line) - len(line.lstrip())
        for body in lines[i + 1 :]:
            if body.strip() and len(body) - len(body.lstrip()) <= indent:
                break
            if body.lstrip().startswith("#"):
                continue
            for banned in ('"fetch"', '"push"', "_fetch(", "_push("):
                assert banned not in body, f"{banned} under journal_lock: {body.strip()}"


def test_l12_restore_on_rollback_restores_worktree(
    local: tuple[LocalCloneBackend, Path, Path]
) -> None:
    backend, repo, bare = local
    (repo / "keep.txt").write_bytes(b"k1\n")
    git(repo, "add", "keep.txt")
    git(repo, "commit", "-qm", "add keep")
    git(repo, "push", "-q", "origin", "main")
    head, _ = backend.read_head("a.txt")
    (repo / "keep.txt").write_bytes(b"k2-uncommitted\n")
    _install_reject_hook(bare)
    with pytest.raises(PushRolledBack):
        backend.commit(
            [FileChange("a.txt", b"v2\n"), FileChange("brand-new.txt", b"n\n")],
            expected_head=head,
            message="m",
            restore_on_rollback=True,
        )
    assert _head(repo) == head
    assert (repo / "a.txt").read_bytes() == b"v1\n"
    assert not (repo / "brand-new.txt").exists()
    assert (repo / "keep.txt").read_bytes() == b"k2-uncommitted\n"
    status = git(repo, "status", "--porcelain", "--untracked-files=no").splitlines()
    assert status == [" M keep.txt"]


# --- Phase 16 read contract (R1-R8) ---


def test_r1_head_does_not_fetch(
    local: tuple[LocalCloneBackend, Path, Path], tmp_path: Path
) -> None:
    backend, repo, bare = local
    before = backend.head()
    new = _push_from_second(bare, tmp_path / "c2")
    assert backend.head() == before == _head(repo)
    assert len(before) == 40 and before == before.lower()
    head, _ = backend.read_head("a.txt")  # fetch + ff
    assert head == new
    assert backend.head() == new


def test_r2_reads_ignore_lock(local: tuple[LocalCloneBackend, Path, Path]) -> None:
    backend, repo, _bare = local
    head = backend.head()
    with journal_lock(repo, timeout=0.1):
        assert backend.head() == head
        assert backend.list_dir("nope", at=head) is None
        assert backend.read_file("a.txt", at=head) == b"v1\n"
        assert backend.last_commit_date("a.txt", at=head) is not None


def test_r3_read_files_batch(backend_factory: tuple[Any, Path]) -> None:
    backend, _ = backend_factory
    head = backend.head()
    assert backend.read_files(["a.txt", "missing.txt"], at=head) == {
        "a.txt": b"v1\n",
        "missing.txt": None,
    }


def test_r4_list_dir_blobs_only(backend_factory: tuple[Any, Path]) -> None:
    backend, _ = backend_factory
    repo = backend.repo_root
    (repo / "positions" / "sub").mkdir(parents=True)
    (repo / "positions" / "BBCA.md").write_bytes(b"b\n")
    (repo / "positions" / "AAAA.md").write_bytes(b"a\n")
    (repo / "positions" / "sub" / "x.md").write_bytes(b"x\n")
    git(repo, "add", "positions")
    git(repo, "commit", "-qm", "positions")
    head = backend.head()
    assert backend.list_dir("positions", at=head) == ["AAAA.md", "BBCA.md"]
    assert backend.list_dir("nope", at=head) is None
    assert backend.list_dir("a.txt", at=head) is None  # a file, not a tree


def test_r5_list_dir_committed_only(local: tuple[LocalCloneBackend, Path, Path]) -> None:
    backend, repo, _bare = local
    (repo / "positions").mkdir()
    (repo / "positions" / "OLD.md").write_bytes(b"o\n")
    git(repo, "add", "positions")
    git(repo, "commit", "-qm", "old")
    (repo / "positions" / "NEW.md").write_bytes(b"n\n")  # untracked: invisible (D-10)
    assert backend.list_dir("positions", at=backend.head()) == ["OLD.md"]


def test_r6_last_commit_date_jakarta(backend_factory: tuple[Any, Path]) -> None:
    backend, _ = backend_factory
    repo = backend.repo_root
    (repo / "dated.txt").write_bytes(b"d\n")
    git(repo, "add", "dated.txt")
    env = {**os.environ, "GIT_COMMITTER_DATE": "2026-09-29T20:30:00+00:00"}
    subprocess.run(["git", "commit", "-qm", "dated"], cwd=repo, env=env, check=True)
    head = backend.head()
    assert backend.last_commit_date("dated.txt", at=head) == dt.date(2026, 9, 30)
    assert backend.last_commit_date("never-touched.txt", at=head) is None


@pytest.mark.parametrize("bad", ["../x", "/abs", ".git/config"])
def test_r7_read_paths_validated(backend_factory: tuple[Any, Path], bad: str) -> None:
    backend, _ = backend_factory
    head = backend.head()
    with pytest.raises(ValueError, match="illegal journal path"):
        backend.list_dir(bad, at=head)
    with pytest.raises(ValueError, match="illegal journal path"):
        backend.read_file(bad, at=head)
    with pytest.raises(ValueError, match="illegal journal path"):
        backend.read_files([bad], at=head)
    with pytest.raises(ValueError, match="illegal journal path"):
        backend.last_commit_date(bad, at=head)


def test_r8_last_commit_oid(backend_factory: tuple[Any, Path]) -> None:
    backend, bare = backend_factory
    assert backend.last_commit_oid is None
    head, _ = backend.read_head("a.txt")
    assert backend.commit([FileChange("a.txt", b"v2\n")], expected_head=head, message="m")
    assert backend.last_commit_oid == _origin_tip(bare)
    assert backend.last_commit_oid is not None and len(backend.last_commit_oid) == 40
    head, _ = backend.read_head("a.txt")
    assert backend.commit([FileChange("a.txt", b"v2\n")], expected_head=head, message="m") is None
    assert backend.last_commit_oid is None


def test_l_dirty_paths(local: tuple[LocalCloneBackend, Path, Path]) -> None:
    backend, repo, _bare = local
    (repo / "positions").mkdir()
    (repo / "positions" / "BBCA.md").write_bytes(b"b\n")
    git(repo, "add", "positions")
    git(repo, "commit", "-qm", "pos")
    paths = ["positions/BBCA.md", "a.txt"]
    assert backend.dirty_paths(paths) == []
    (repo / "positions" / "BBCA.md").write_bytes(b"edited\n")
    assert backend.dirty_paths(paths) == ["positions/BBCA.md"]
    git(repo, "add", "positions/BBCA.md")  # staged still counts
    assert backend.dirty_paths(paths) == ["positions/BBCA.md"]
    (repo / "untracked.md").write_bytes(b"u\n")
    assert backend.dirty_paths([*paths, "untracked.md"]) == ["positions/BBCA.md", "untracked.md"]
