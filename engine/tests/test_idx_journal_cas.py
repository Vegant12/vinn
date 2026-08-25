"""Tests for engine/journal/cas.py -- JRNL-02 / JRNL-03 (Task 1) and D-03 (Task 2).

Every test in this file runs against a real scratch git repo (the `scratch_repo` fixture from
conftest.py) -- there is no mocking of git or the filesystem, because this module's entire job
is proving properties about a real git working tree under a real OS advisory lock.
"""
from __future__ import annotations

import threading
from collections.abc import Generator
from pathlib import Path

import filelock
import pytest

from engine.config import get_settings
from engine.journal.cas import (
    CASConflict,
    JournalLockUnavailable,
    cas_check,
    git,
    journal_lock,
    lock_path_for,
    pre_edit_blob_sha,
    read_cas_token,
    write_with_cas,
)

POSITION_REL_PATH = "positions/BBCA.md"


@pytest.fixture(autouse=True)
def _stub_settings_env(monkeypatch: pytest.MonkeyPatch) -> Generator[None]:
    """journal_lock/write_with_cas fall back to get_settings() for unset timeout/max_attempts
    (Settings.journal_lock_timeout_seconds / journal_cas_max_attempts). This repo has no
    committed .env (OPS-08/D-06), so this stubs the one REQUIRED field so get_settings()
    resolves in this test process without touching a real .env or its file-mode gate."""
    monkeypatch.setenv("IDX_EGRESS_LABEL", "test")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def _seed(repo: Path) -> None:
    (repo / "positions").mkdir(parents=True, exist_ok=True)
    (repo / POSITION_REL_PATH).write_text("thesis: v1\n", encoding="utf-8", newline="\n")
    (repo / "README.md").write_text("unrelated\n", encoding="utf-8", newline="\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "seed BBCA.md and README.md")


def _commit_change(repo: Path, rel_path: str, content: str, message: str) -> None:
    (repo / rel_path).write_text(content, encoding="utf-8", newline="\n")
    git(repo, "add", rel_path)
    git(repo, "commit", "-qm", message)


# ---------------------------------------------------------------------------
# Task 1: read_cas_token / cas_check / pre_edit_blob_sha
# ---------------------------------------------------------------------------


def test_head_race(scratch_repo: Path) -> None:
    _seed(scratch_repo)
    expected_head, expected_blob = read_cas_token(scratch_repo, POSITION_REL_PATH)

    _commit_change(
        scratch_repo, POSITION_REL_PATH, "thesis: v2\n", "concurrent writer updates BBCA.md"
    )

    with pytest.raises(CASConflict, match="HEAD moved"):
        cas_check(scratch_repo, POSITION_REL_PATH, expected_head, expected_blob)


def test_blob_race(scratch_repo: Path) -> None:
    _seed(scratch_repo)
    expected_head, expected_blob = read_cas_token(scratch_repo, POSITION_REL_PATH)

    _commit_change(
        scratch_repo, POSITION_REL_PATH, "thesis: v2\n", "concurrent writer updates BBCA.md"
    )
    _, new_blob = read_cas_token(scratch_repo, POSITION_REL_PATH)

    assert new_blob != expected_blob
    with pytest.raises(CASConflict):
        cas_check(scratch_repo, POSITION_REL_PATH, expected_head, expected_blob)


def test_unrelated_commit_moves_head_not_blob(scratch_repo: Path) -> None:
    _seed(scratch_repo)
    expected_head, expected_blob = read_cas_token(scratch_repo, POSITION_REL_PATH)

    _commit_change(scratch_repo, "README.md", "changed\n", "unrelated README-only commit")

    new_head, new_blob = read_cas_token(scratch_repo, POSITION_REL_PATH)
    assert new_head != expected_head
    assert new_blob == expected_blob

    # Conservative: HEAD moved at all is reported as a conflict, even though this file's own
    # blob did not change.
    with pytest.raises(CASConflict, match="HEAD moved"):
        cas_check(scratch_repo, POSITION_REL_PATH, expected_head, expected_blob)


def test_hash_object_matches_head_blob(scratch_repo: Path) -> None:
    _seed(scratch_repo)
    hash_object_sha = git(scratch_repo, "hash-object", POSITION_REL_PATH).strip().lower()
    assert hash_object_sha == pre_edit_blob_sha(scratch_repo, POSITION_REL_PATH)


def test_pre_edit_blob_survives_working_tree_edit(scratch_repo: Path) -> None:
    _seed(scratch_repo)
    committed_blob = pre_edit_blob_sha(scratch_repo, POSITION_REL_PATH)

    # Edit the working file WITHOUT committing -- pre_edit_blob_sha reads HEAD, not the
    # working tree (Pitfall 1), so it must still report the committed blob.
    (scratch_repo / POSITION_REL_PATH).write_text(
        "thesis: uncommitted edit\n", encoding="utf-8", newline="\n"
    )

    assert pre_edit_blob_sha(scratch_repo, POSITION_REL_PATH) == committed_blob


def test_missing_path_is_a_conflict(scratch_repo: Path) -> None:
    _seed(scratch_repo)
    with pytest.raises(CASConflict, match="positions/ZZZZ.md"):
        read_cas_token(scratch_repo, "positions/ZZZZ.md")


# ---------------------------------------------------------------------------
# Task 2: journal_lock / write_with_cas
# ---------------------------------------------------------------------------


def test_lock_is_os_advisory_not_soft(scratch_repo: Path) -> None:
    lock = filelock.FileLock(str(lock_path_for(scratch_repo)))
    assert isinstance(lock, filelock.UnixFileLock), (
        "filelock resolved to SoftFileLock, not UnixFileLock -- a SoftFileLock is a "
        "lockfile-existence check that does NOT self-release when a writer crashes, which "
        "defeats T-08-04's stale-lock mitigation"
    )


def test_lock_timeout_raises_journal_lock_unavailable(scratch_repo: Path) -> None:
    with (
        journal_lock(scratch_repo, timeout=5.0),
        pytest.raises(JournalLockUnavailable),
        journal_lock(scratch_repo, timeout=0.05),
    ):
        pass  # pragma: no cover -- must not be reached


def test_write_with_cas_commits(scratch_repo: Path) -> None:
    _seed(scratch_repo)
    before_count = int(git(scratch_repo, "rev-list", "--count", "HEAD").strip())
    expected_head, expected_blob = read_cas_token(scratch_repo, POSITION_REL_PATH)

    def apply_write() -> None:
        (scratch_repo / POSITION_REL_PATH).write_text(
            "thesis: v2\n", encoding="utf-8", newline="\n"
        )

    sha = write_with_cas(
        scratch_repo,
        [POSITION_REL_PATH],
        cas_path=POSITION_REL_PATH,
        expected_head=expected_head,
        expected_blob=expected_blob,
        apply_write=apply_write,
        commit_subject="thesis: bump BBCA to v2",
        max_attempts=3,
    )

    assert sha is not None
    after_count = int(git(scratch_repo, "rev-list", "--count", "HEAD").strip())
    assert after_count == before_count + 1
    assert git(scratch_repo, "rev-parse", "--short", "HEAD").strip() == sha


def test_write_with_cas_noop_makes_no_commit(scratch_repo: Path) -> None:
    _seed(scratch_repo)
    before_count = int(git(scratch_repo, "rev-list", "--count", "HEAD").strip())
    expected_head, expected_blob = read_cas_token(scratch_repo, POSITION_REL_PATH)

    def apply_write() -> None:
        pass  # changes nothing

    sha = write_with_cas(
        scratch_repo,
        [POSITION_REL_PATH],
        cas_path=POSITION_REL_PATH,
        expected_head=expected_head,
        expected_blob=expected_blob,
        apply_write=apply_write,
        commit_subject="thesis: no-op",
        max_attempts=3,
    )

    assert sha is None
    after_count = int(git(scratch_repo, "rev-list", "--count", "HEAD").strip())
    assert after_count == before_count


def test_write_with_cas_retries_then_succeeds(scratch_repo: Path) -> None:
    _seed(scratch_repo)
    stale_head, stale_blob = read_cas_token(scratch_repo, POSITION_REL_PATH)

    # A concurrent commit lands BEFORE write_with_cas ever runs, making the caller's tokens
    # stale on the very first attempt.
    _commit_change(
        scratch_repo, POSITION_REL_PATH, "thesis: v2 from someone else\n", "concurrent writer"
    )

    retry_calls: list[tuple[str, str]] = []

    def on_retry(new_head: str, new_blob: str) -> None:
        retry_calls.append((new_head, new_blob))

    def apply_write() -> None:
        (scratch_repo / POSITION_REL_PATH).write_text(
            "thesis: v3 rebuilt after retry\n", encoding="utf-8", newline="\n"
        )

    sha = write_with_cas(
        scratch_repo,
        [POSITION_REL_PATH],
        cas_path=POSITION_REL_PATH,
        expected_head=stale_head,
        expected_blob=stale_blob,
        apply_write=apply_write,
        commit_subject="thesis: v3 after retry",
        max_attempts=3,
        on_retry=on_retry,
    )

    assert sha is not None
    assert len(retry_calls) == 1
    content = (scratch_repo / POSITION_REL_PATH).read_text(encoding="utf-8")
    assert content == "thesis: v3 rebuilt after retry\n"


def test_write_with_cas_exhausts_and_raises(scratch_repo: Path) -> None:
    _seed(scratch_repo)
    stale_head, stale_blob = read_cas_token(scratch_repo, POSITION_REL_PATH)

    _commit_change(
        scratch_repo, POSITION_REL_PATH, "thesis: v2 from someone else\n", "concurrent writer"
    )

    def apply_write() -> None:
        (scratch_repo / POSITION_REL_PATH).write_text(
            "thesis: v3 should never land\n", encoding="utf-8", newline="\n"
        )

    with pytest.raises(CASConflict):
        write_with_cas(
            scratch_repo,
            [POSITION_REL_PATH],
            cas_path=POSITION_REL_PATH,
            expected_head=stale_head,
            expected_blob=stale_blob,
            apply_write=apply_write,
            commit_subject="thesis: v3 should never land",
            max_attempts=1,
        )


def test_two_writers_one_commit(scratch_repo: Path) -> None:
    _seed(scratch_repo)
    before_count = int(git(scratch_repo, "rev-list", "--count", "HEAD").strip())
    shared_head, shared_blob = read_cas_token(scratch_repo, POSITION_REL_PATH)

    barrier = threading.Barrier(2)
    results: dict[str, str | BaseException | None] = {}

    def make_writer(name: str, line: str) -> None:
        def apply_write() -> None:
            (scratch_repo / POSITION_REL_PATH).write_text(
                line, encoding="utf-8", newline="\n"
            )

        try:
            barrier.wait()  # release both threads together -- makes the lock race real
            sha = write_with_cas(
                scratch_repo,
                [POSITION_REL_PATH],
                cas_path=POSITION_REL_PATH,
                expected_head=shared_head,
                expected_blob=shared_blob,
                apply_write=apply_write,
                commit_subject=f"thesis: writer {name}",
                max_attempts=1,
            )
            results[name] = sha
        except CASConflict as exc:
            results[name] = exc

    t1 = threading.Thread(target=make_writer, args=("A", "thesis: writer A\n"))
    t2 = threading.Thread(target=make_writer, args=("B", "thesis: writer B\n"))
    t1.start()
    t2.start()
    t1.join()
    t2.join()

    shas = [v for v in results.values() if isinstance(v, str)]
    conflicts = [v for v in results.values() if isinstance(v, CASConflict)]
    assert len(shas) == 1, f"expected exactly one winner, got {results}"
    assert len(conflicts) == 1, f"expected exactly one CASConflict, got {results}"

    after_count = int(git(scratch_repo, "rev-list", "--count", "HEAD").strip())
    assert after_count == before_count + 1

    winner_name = next(name for name, v in results.items() if isinstance(v, str))
    winner_line = "thesis: writer A\n" if winner_name == "A" else "thesis: writer B\n"
    content = (scratch_repo / POSITION_REL_PATH).read_text(encoding="utf-8")
    assert content == winner_line
