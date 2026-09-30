"""engine/journal/backend.py -- JRNL-08 / JRNL-09. The JournalBackend Protocol and its
LocalCloneBackend implementation: the Mac split-brain fix.

The Mac's clone is a *cache* of origin/main, and a cache must re-validate before every write
(ARCHITECTURE.md Split-Brain option 1). Before every commit this backend fetches origin/main and
proves local HEAD is a descendant of it; if origin has moved, it fast-forwards on read or refuses
on write. Origin's ref update on push is the final compare-and-swap -- the same guarantee GraphQL's
`expectedHeadOid` gives Phase 16's GraphQLBackend.

Locking (restating cas.py PITFALL 2): take the lock first, then check INSIDE it, immediately before
`git commit`. Network I/O (fetch, push) never runs while the lock is held -- an interactive
idx-journal call waiting on the lock must not stall behind a slow network. Any origin movement in
the window after the fetch is caught by the push being rejected as non-fast-forward, which lands
in the rollback path.

D-01: a push failure un-lands the commit. The local commit is reset with `git reset --mixed` (never
`--hard`: that would discard every other uncommitted change in the operator's repo) and
PushRolledBack is raised so the caller records the failure and the next run retries from scratch.
mcp_servers/idx_journal/tools/writes.py keeps its push-tolerant contract until Phase 16 (D-02).
"""
from __future__ import annotations

import subprocess
import time
from collections.abc import Sequence
from pathlib import Path, PurePosixPath
from typing import NamedTuple, Protocol

from engine.journal.cas import CASConflict, JournalLockUnavailable, git, journal_lock

__all__ = [
    "CASConflict",
    "FileChange",
    "JournalBackend",
    "JournalDiverged",
    "JournalLockUnavailable",
    "LocalCloneBackend",
    "PushRolledBack",
    "RollbackRefused",
]


class FileChange(NamedTuple):
    path: str  # repo-relative POSIX path
    content: bytes | None  # None = delete


class JournalDiverged(RuntimeError):
    """Local HEAD and origin/<branch> each have commits the other lacks, or a fast-forward was
    refused. Never auto-resolved and never force-pushed (GOV-04) -- operator resolves by hand."""


class PushRolledBack(RuntimeError):
    """D-01: committed locally, push failed, origin does not have the commit, local commit reset
    away. The write is un-landed; the caller records it (step()) and the next run retries."""


class RollbackRefused(RuntimeError):
    """Push failed but HEAD is no longer the commit we made (another writer committed on top in
    the window between lock release and push), so rolling back would destroy their work. Loud,
    manual."""


class JournalBackend(Protocol):
    """What any journal writer programs against, whether bytes land in a local clone or via
    GraphQL (ARCHITECTURE.md Pattern 4).

    Extends Pattern 4's two-method sketch with `read_file`: Phase 16's GraphQLBackend needs a
    content read too, since writers must render bytes from current content. `read_head` returns
    `None` for the blob when `cas_path` is absent at head (new files, e.g. a new day's brief).
    `restore_on_rollback` is a no-op for backends with no working tree (GraphQLBackend).
    """

    def read_head(self, cas_path: str) -> tuple[str, str | None]: ...

    def read_file(self, path: str, *, at: str) -> bytes | None: ...

    def commit(
        self,
        changes: Sequence[FileChange],
        *,
        expected_head: str,
        message: str,
        restore_on_rollback: bool = False,
    ) -> str | None: ...


_REF_LOCK_MARKERS = ("cannot lock ref", ".lock': File exists")


class LocalCloneBackend:
    def __init__(self, repo_root: Path, *, remote: str = "origin", branch: str = "main") -> None:
        self.repo_root = repo_root
        self.remote = remote
        self.branch = branch
        self._remote_ref = f"refs/remotes/{remote}/{branch}"

    # -- helpers --

    @staticmethod
    def _validate_paths(changes: Sequence[FileChange]) -> None:
        if not changes:
            raise ValueError("commit requires at least one FileChange")
        for change in changes:
            p = PurePosixPath(change.path)
            if p.is_absolute() or ".." in p.parts or (p.parts and p.parts[0] == ".git"):
                raise ValueError(f"illegal journal path: {change.path!r}")

    def _is_ancestor(self, a: str, b: str) -> bool:
        cmd = ["git", "merge-base", "--is-ancestor", a, b]
        proc = subprocess.run(cmd, cwd=self.repo_root, capture_output=True, text=True)
        if proc.returncode == 0:
            return True
        if proc.returncode == 1:
            return False
        raise subprocess.CalledProcessError(proc.returncode, cmd, proc.stdout, proc.stderr)

    def _fetch(self) -> None:
        """Always called OUTSIDE the lock. Retries only on same-clone ref-lock contention."""
        attempts = 3
        for attempt in range(attempts):
            try:
                git(self.repo_root, "fetch", "--quiet", self.remote, self.branch)
                return
            except subprocess.CalledProcessError as exc:
                stderr = exc.stderr or ""
                contended = any(m in stderr for m in _REF_LOCK_MARKERS)
                if not contended or attempt == attempts - 1:
                    raise
                time.sleep(0.25)

    def _sync_locked(self) -> str:
        """Caller MUST hold journal_lock. Fetch already happened outside the lock; the ancestry
        check against the fetched ref happens here, inside it."""
        head = git(self.repo_root, "rev-parse", "HEAD").lower()
        remote_head = git(self.repo_root, "rev-parse", self._remote_ref).lower()
        if head == remote_head:
            return head
        if self._is_ancestor(remote_head, head):
            # Local ahead (unpushed commits): the next push is still a fast-forward.
            return head
        if self._is_ancestor(head, remote_head):
            try:
                git(self.repo_root, "merge", "--ff-only", "--quiet", remote_head)
            except subprocess.CalledProcessError as exc:
                raise JournalDiverged(
                    f"fast-forward {head[:7]} -> {self.remote}/{self.branch} {remote_head[:7]} "
                    f"refused (local working-tree changes would be overwritten?): "
                    f"{(exc.stderr or '').strip()}"
                ) from exc
            return git(self.repo_root, "rev-parse", "HEAD").lower()
        raise JournalDiverged(
            f"local HEAD {head[:7]} and {self.remote}/{self.branch} {remote_head[:7]} have "
            f"diverged; refusing to commit -- resolve by hand, never force-push"
        )

    # -- JournalBackend --

    def read_head(self, cas_path: str) -> tuple[str, str | None]:
        self._fetch()
        with journal_lock(self.repo_root):
            head = self._sync_locked()
            try:
                blob: str | None = git(self.repo_root, "rev-parse", f"{head}:{cas_path}").lower()
            except subprocess.CalledProcessError:
                blob = None
        return head, blob

    def read_file(self, path: str, *, at: str) -> bytes | None:
        proc = subprocess.run(
            ["git", "show", f"{at}:{path}"], cwd=self.repo_root, capture_output=True
        )
        if proc.returncode != 0:
            stderr = proc.stderr.decode("utf-8", "replace")
            # Only "path absent at this rev" means None; a bad rev, corrupt object or missing
            # git must surface rather than masquerade as an empty file.
            if "does not exist in" in stderr or "exists on disk, but not in" in stderr:
                return None
            raise subprocess.CalledProcessError(
                proc.returncode, proc.args, output=proc.stdout, stderr=stderr
            )
        return proc.stdout

    def commit(
        self,
        changes: Sequence[FileChange],
        *,
        expected_head: str,
        message: str,
        restore_on_rollback: bool = False,
    ) -> str | None:
        self._validate_paths(changes)
        paths = [c.path for c in changes]
        self._fetch()
        with journal_lock(self.repo_root):
            head = git(self.repo_root, "rev-parse", "HEAD").lower()
            if head != expected_head.lower():
                raise CASConflict(f"HEAD moved: expected {expected_head.lower()}, now {head}")
            remote_head = git(self.repo_root, "rev-parse", self._remote_ref).lower()
            if not self._is_ancestor(remote_head, head):
                raise CASConflict(
                    f"{self.remote}/{self.branch} moved to {remote_head[:7]} since read_head "
                    f"(not an ancestor of local {head[:7]}); re-read and retry next run"
                )
            for change in changes:
                target = self.repo_root / change.path
                if change.content is None:
                    target.unlink(missing_ok=True)
                else:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(change.content)
            git(self.repo_root, "add", "-A", "--", *paths)
            diff = subprocess.run(
                ["git", "diff", "--cached", "--quiet", "--", *paths],
                cwd=self.repo_root,
                capture_output=True,
            )
            if diff.returncode == 0:
                return None
            # pathspec: commit ONLY these paths, never sweep another writer's staged file.
            git(self.repo_root, "commit", "--quiet", "-m", message, "--", *paths)
            full = git(self.repo_root, "rev-parse", "HEAD").lower()
            short = git(self.repo_root, "rev-parse", "--short", "HEAD")
        try:
            self._push(full)
        except subprocess.CalledProcessError as push_exc:
            if self._landed(full):
                return short  # Pitfall 4: re-read before deciding; a lost response is a success
            self._rollback(full, short, push_exc, paths if restore_on_rollback else ())
        return short

    # -- push / rollback --

    def _push(self, full_sha: str) -> None:
        # Pushes exactly this commit and its ancestors; plain push, never forced (GOV-04).
        git(self.repo_root, "push", "--quiet", self.remote, f"{full_sha}:refs/heads/{self.branch}")

    def _landed(self, full_sha: str) -> bool:
        try:
            self._fetch()
            return self._is_ancestor(full_sha, self._remote_ref)
        except subprocess.CalledProcessError:
            # Cannot verify -> treat as not landed. Residual: if it DID land, the next read_head
            # sees the same content and either fast-forwards or raises JournalDiverged loudly.
            return False

    def _rollback(
        self,
        full: str,
        short: str,
        push_exc: subprocess.CalledProcessError,
        restore_paths: Sequence[str],
    ) -> None:
        stderr = (push_exc.stderr or "").strip()
        with journal_lock(self.repo_root):
            now = git(self.repo_root, "rev-parse", "HEAD").lower()
            if now != full:
                raise RollbackRefused(
                    f"push of {short} failed and HEAD is now {now[:7]}, not {short}; another "
                    f"writer committed on top -- NOT rolling back. push stderr: {stderr}"
                ) from push_exc
            # --mixed, NEVER --hard: keeps every working-tree change (D-01).
            git(self.repo_root, "reset", "--mixed", "--quiet", f"{full}^")
            for path in restore_paths:
                exists = subprocess.run(
                    ["git", "cat-file", "-e", f"{full}^:{path}"],
                    cwd=self.repo_root,
                    capture_output=True,
                )
                if exists.returncode == 0:
                    git(self.repo_root, "checkout", f"{full}^", "--", path)
                    git(self.repo_root, "reset", "--quiet", "--", path)
                else:
                    (self.repo_root / path).unlink(missing_ok=True)
        raise PushRolledBack(
            f"push of {short} to {self.remote}/{self.branch} failed; local commit rolled back "
            f"(git reset --mixed {short}^), content left unstaged in the working tree; the write "
            f"is un-landed and will be retried next run. push stderr: {stderr}"
        ) from push_exc
