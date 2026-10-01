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
Since Phase 16 (D-10, operator decision 2026-09-30) idx-journal's stdio write tools also commit
through this backend: push-strict. A push failure un-lands the tool's commit and surfaces as a
ToolError; `_push_tolerantly` and the 'committed locally but NOT pushed' outcome are retired. Tools
read at HEAD through the read methods below, never the working tree, so an uncommitted working-tree
file is invisible to them (deliberate).
"""
from __future__ import annotations

import datetime as dt
import subprocess
import time
from collections.abc import Sequence
from pathlib import Path
from typing import NamedTuple, Protocol
from zoneinfo import ZoneInfo

from engine.journal.cas import CASConflict, JournalLockUnavailable, git, journal_lock
from engine.journal.paths import validate_repo_path

__all__ = [
    "BackendUnavailable",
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


class BackendUnavailable(RuntimeError):
    """The backend cannot reach or authenticate to its authoritative store right now (network,
    auth, rate budget exhausted). Distinct from CASConflict: never a conflict, never a success."""


class JournalBackend(Protocol):
    """What any journal writer programs against, whether bytes land in a local clone or via
    GraphQL (ARCHITECTURE.md Pattern 4).

    Extends Pattern 4's two-method sketch with `read_file`: Phase 16's GraphQLBackend needs a
    content read too, since writers must render bytes from current content. `read_head` returns
    `None` for the blob when `cas_path` is absent at head (new files, e.g. a new day's brief).
    `restore_on_rollback` is a no-op for backends with no working tree (GraphQLBackend).

    Phase 16 adds the read-side methods (D-03) so tool modules never build paths from REPO_ROOT.
    `head()` is the cheap, non-fetching head for listing and policy reads; CAS tokens that a later
    write must present come from `read_head` (local: fetch-and-fast-forward, so the tokens are
    commit-able against origin/main). `last_commit_oid` is per-instance state (tools obtain a
    fresh backend per call, see mcp_servers/idx_journal/backends.py in 16-07).
    """

    last_commit_oid: str | None  # full oid of this instance's last successful commit

    def head(self) -> str: ...  # 40-hex lowercase; no fetch, no lock

    def read_head(self, cas_path: str) -> tuple[str, str | None]: ...

    def read_file(self, path: str, *, at: str) -> bytes | None: ...

    def read_files(self, paths: Sequence[str], *, at: str) -> dict[str, bytes | None]: ...

    def list_dir(self, path: str, *, at: str) -> list[str] | None: ...

    def last_commit_date(self, path: str, *, at: str) -> dt.date | None: ...

    def commit(
        self,
        changes: Sequence[FileChange],
        *,
        expected_head: str,
        message: str,
        restore_on_rollback: bool = False,
    ) -> str | None: ...


# Alias so tool modules can map a failed git invocation without importing subprocess themselves.
GitCommandError = subprocess.CalledProcessError

_REF_LOCK_MARKERS = ("cannot lock ref", ".lock': File exists")


class LocalCloneBackend:
    def __init__(self, repo_root: Path, *, remote: str = "origin", branch: str = "main") -> None:
        self.repo_root = repo_root
        self.remote = remote
        self.branch = branch
        self._remote_ref = f"refs/remotes/{remote}/{branch}"
        self.last_commit_oid: str | None = None

    # -- helpers --

    @staticmethod
    def _validate_paths(changes: Sequence[FileChange]) -> None:
        if not changes:
            raise ValueError("commit requires at least one FileChange")
        for change in changes:
            validate_repo_path(change.path)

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

    def head(self) -> str:
        """Local HEAD, lowercase. Never fetches and never takes the journal lock."""
        return git(self.repo_root, "rev-parse", "HEAD").lower()

    def read_file(self, path: str, *, at: str) -> bytes | None:
        validate_repo_path(path)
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

    def read_files(self, paths: Sequence[str], *, at: str) -> dict[str, bytes | None]:
        return {p: self.read_file(validate_repo_path(p), at=at) for p in paths}

    def list_dir(self, path: str, *, at: str) -> list[str] | None:
        """Sorted blob names directly under `path` at `at`; None if `path` is not a tree there."""
        validate_repo_path(path)
        spec = f"{at}:{path}"
        cmd = ["git", "cat-file", "-t", spec]
        proc = subprocess.run(cmd, cwd=self.repo_root, capture_output=True, text=True)
        if proc.returncode != 0:
            err = proc.stderr or ""
            if (
                "Not a valid object name" in err
                or "does not exist" in err
                or "exists on disk, but not in" in err
            ):
                return None
            raise subprocess.CalledProcessError(proc.returncode, cmd, proc.stdout, err)
        if proc.stdout.strip() != "tree":
            return None
        out = git(self.repo_root, "ls-tree", "-z", spec)
        names: list[str] = []
        for rec in out.split("\0"):
            if not rec:
                continue
            meta, _, name = rec.partition("\t")
            if meta.split()[1] == "blob":
                names.append(name)
        return sorted(names)

    def last_commit_date(self, path: str, *, at: str) -> dt.date | None:
        """Asia/Jakarta calendar date of the last commit touching `path` reachable from `at`.

        Pinned to the Asia/Jakarta date on BOTH backends (16-RESEARCH A8), so `read_policy`'s
        as_of cannot drift by a day between stdio and Cloud Run. This replaces reads.py's
        `git log -1 --format=%cs`, which used the committer's local zone.
        """
        validate_repo_path(path)
        out = git(self.repo_root, "log", "-1", "--format=%cI", at, "--", path)
        if not out:
            return None
        return dt.datetime.fromisoformat(out).astimezone(ZoneInfo("Asia/Jakarta")).date()

    def dirty_paths(self, paths: Sequence[str]) -> list[str]:
        """Subset of `paths` with uncommitted (staged, unstaged or untracked) edits. Local only:
        lets stdio write tools refuse rather than overwrite an operator's uncommitted edit."""
        for p in paths:
            validate_repo_path(p)
        if not paths:
            return []
        proc = subprocess.run(
            ["git", "status", "--porcelain", "-z", "--untracked-files=all", "--", *paths],
            cwd=self.repo_root,
            check=True,
            capture_output=True,
            text=True,
        )
        # Records are "XY <path>"; -z gives NUL separation (rename targets are not expected here).
        return sorted({rec[3:] for rec in proc.stdout.split("\0") if len(rec) > 3})

    def commit(
        self,
        changes: Sequence[FileChange],
        *,
        expected_head: str,
        message: str,
        restore_on_rollback: bool = False,
    ) -> str | None:
        self._validate_paths(changes)
        self.last_commit_oid = None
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
                self.last_commit_oid = full
                return short  # Pitfall 4: re-read before deciding; a lost response is a success
            self._rollback(full, short, push_exc, paths if restore_on_rollback else ())
        self.last_commit_oid = full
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
