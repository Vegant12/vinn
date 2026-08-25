"""engine/journal/cas.py -- JRNL-02 / JRNL-03. The compare-and-swap primitive idx-journal
writes behind.

This design has no production prior art (ROADMAP Phase 8 notes: "it is being invented"), so
its two load-bearing facts were verified empirically before this module was written:
  * `git hash-object <clean working file>` == `git rev-parse HEAD:<path>`, byte-identical --
    which is why the pre-edit blob sha (D-12) can be captured without committing anything.
  * filelock resolves to UnixFileLock -> fcntl.flock(2), an OS advisory lock that the kernel
    releases when the holding process dies, including under SIGKILL.

PITFALL 1 (ordering): capture the CAS tokens at READ time, from HEAD -- never from
`git hash-object` on a half-edited working file. Once a caller has started building patched
content, `hash-object` describes the caller's own pending edit, not the state it must not
clobber, and the check becomes either always-conflicting or never-conflicting.

PITFALL 2 (locking order): acquire the lock FIRST, then re-run the CAS check INSIDE it,
immediately before `git commit`. Check-then-lock leaves a window in which another writer can
still land a conflicting commit -- exactly the TOCTOU race this module exists to close.
"""
from __future__ import annotations

import subprocess
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path

from filelock import FileLock, Timeout

from engine.config import get_settings


class CASConflict(RuntimeError):
    """A concurrent writer moved HEAD or the target blob. The caller must re-read and retry."""


class JournalLockUnavailable(RuntimeError):
    """The write lock could not be acquired within the configured timeout."""


def git(repo: Path, *args: str) -> str:
    """Run `git *args` in `repo`, return stripped stdout. check=True -- a git failure is loud."""
    return subprocess.run(
        ["git", *args], cwd=repo, check=True, capture_output=True, text=True
    ).stdout.strip()


def lock_path_for(repo: Path) -> Path:
    """`<repo>/.git/idx-journal.lock` -- one lock per working tree (D-02).

    Under .git/ deliberately: it is untrackable by construction (no .gitignore entry needed)
    and it is colocated with the repository it protects, so a second clone gets its own lock.
    """
    return repo / ".git" / "idx-journal.lock"


def read_cas_token(repo: Path, rel_path: str) -> tuple[str, str]:
    """Snapshot (head_sha, blob_sha) the caller must present unchanged at write time.
    Raises CASConflict if `rel_path` does not exist at HEAD."""
    head = git(repo, "rev-parse", "HEAD").lower()
    try:
        blob = git(repo, "rev-parse", f"HEAD:{rel_path}").lower()
    except subprocess.CalledProcessError as exc:
        raise CASConflict(f"{rel_path} does not exist at HEAD {head}") from exc
    return head, blob


def pre_edit_blob_sha(repo: Path, rel_path: str) -> str:
    """D-12: the blob sha of `rel_path` AS IT STANDS AT HEAD, read before any write."""
    try:
        return git(repo, "rev-parse", f"HEAD:{rel_path}").lower()
    except subprocess.CalledProcessError as exc:
        head = git(repo, "rev-parse", "HEAD").lower()
        raise CASConflict(f"{rel_path} does not exist at HEAD {head}") from exc


def cas_check(repo: Path, rel_path: str, expected_head: str, expected_blob: str) -> None:
    """Raise CASConflict if HEAD or the file's blob has moved. MUST be called inside the lock."""
    expected_head = expected_head.lower()
    expected_blob = expected_blob.lower()

    current_head = git(repo, "rev-parse", "HEAD").lower()
    if current_head != expected_head:
        raise CASConflict(f"HEAD moved: expected {expected_head}, now {current_head}")

    try:
        current_blob = git(repo, "rev-parse", f"HEAD:{rel_path}").lower()
    except subprocess.CalledProcessError as exc:
        raise CASConflict(f"{rel_path} does not exist at HEAD {current_head}") from exc

    if current_blob != expected_blob:
        raise CASConflict(f"{rel_path} changed: expected {expected_blob}, now {current_blob}")


@contextmanager
def journal_lock(
    repo: Path, *, timeout: float | None = None
) -> Iterator[FileLock]:
    """The advisory lock every writer of this working tree must hold while committing (D-03).

    Backed by filelock.UnixFileLock -> fcntl.flock(2): the kernel releases it when the holding
    process dies, so a crashed writer cannot leave a lock that blocks every future writer.
    Verified during 08 planning, including under SIGKILL.

    `timeout` defaults to Settings.journal_lock_timeout_seconds. A timeout raises
    JournalLockUnavailable rather than filelock.Timeout so callers have one exception
    vocabulary for "the journal refused this write".
    """
    resolved_timeout = (
        timeout if timeout is not None else get_settings().journal_lock_timeout_seconds
    )
    lock = FileLock(str(lock_path_for(repo)), timeout=resolved_timeout)
    try:
        lock.acquire()
    except Timeout as exc:
        raise JournalLockUnavailable(
            f"could not acquire {lock.lock_file} within {resolved_timeout}s"
        ) from exc
    try:
        yield lock
    finally:
        lock.release()


def write_with_cas(
    repo: Path,
    rel_paths: Sequence[str],
    *,
    cas_path: str,
    expected_head: str,
    expected_blob: str,
    apply_write: Callable[[], None],
    commit_subject: str,
    commit_body: str | None = None,
    max_attempts: int | None = None,
    on_retry: Callable[[str, str], None] | None = None,
) -> str | None:
    """Serialise, verify, write, stage and commit -- or refuse loudly.

    `rel_paths` are every path to stage (commit_decision stages both positions/<T>.md and
    ledger/predictions.jsonl in ONE commit -- that is what makes JRNL-04 atomic).
    `cas_path` is the single path the CAS tokens describe.
    Returns the new short commit sha, or None when the staged diff was empty (no-op write).

    `on_retry(new_head, new_blob)` is called after a CAS conflict when a retry is still
    available, so the caller can rebuild its patch against the new state before apply_write
    runs again. Callers that cannot safely rebuild must pass max_attempts=1.
    """
    resolved_max_attempts = (
        max_attempts if max_attempts is not None else get_settings().journal_cas_max_attempts
    )
    head, blob = expected_head, expected_blob

    for attempt in range(resolved_max_attempts):
        try:
            with journal_lock(repo):
                cas_check(repo, cas_path, head, blob)
                apply_write()
                git(repo, "add", *rel_paths)

                diff_check = subprocess.run(
                    ["git", "diff", "--cached", "--quiet"], cwd=repo, capture_output=True
                )
                if diff_check.returncode == 0:
                    return None  # nothing staged -- no-op write, no commit

                commit_args = ["commit", "-m", commit_subject]
                if commit_body is not None:
                    commit_args += ["-m", commit_body]
                git(repo, *commit_args)
                return git(repo, "rev-parse", "--short", "HEAD")
        except CASConflict:
            if attempt == resolved_max_attempts - 1:
                raise
            head, blob = read_cas_token(repo, cas_path)
            if on_retry is not None:
                on_retry(head, blob)
            continue

    # Unreachable: the loop above always returns or raises on its final iteration.
    raise CASConflict(f"exhausted {resolved_max_attempts} attempts writing {cas_path}")
