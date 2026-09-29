# Phase 15: Mac Split-Brain Fix - Pattern Map

**Mapped:** 2026-09-29
**Files analyzed:** 3 (1 new, 2 modified) + 1 existing-extended
**Analogs found:** 3 / 3 (all analogs are in-repo, no external pattern needed)

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match Quality |
|--------------------|------|-----------|-----------------|----------------|
| `engine/journal/backend.py` (NEW) | service (git-backed persistence abstraction) | CRUD (compare-and-swap write) | `engine/journal/cas.py` (`write_with_cas`, `journal_lock`, `cas_check`) | exact — same module family, same repo, same primitives to wrap |
| `scripts/daily_engine.py` (`_commit_brief`, `_persist_run_log`, `_write_graded`) | controller/orchestrator step (git commit sites inside a larger batch job) | CRUD (locked read-modify-commit) + event-driven (`step()` failure isolation) | itself, pre-refactor (same file) — the three functions are mutual analogs; `_write_graded` is closest to the new backend's `commit()` contract since it already isolates lock scope tightly | exact (self-analog) |
| `scripts/record_override.py` (`commit_entry`) | controller (single CLI write path) | CRUD (locked commit, no CAS re-check today) | `scripts/daily_engine.py::_commit_brief` (same lock, same subprocess-git shape, same repo) | exact |
| `engine/journal/cas.py` (existing, read/extend) | utility/primitive (CAS + lock) | CRUD primitive | n/a — this *is* the primitive; `ARCHITECTURE.md` Pattern 4 specifies extracting a `JournalBackend` Protocol from it | n/a (source of pattern, not a target needing an analog) |

## Pattern Assignments

### `engine/journal/backend.py` (NEW — service, CRUD)

**Analog:** `engine/journal/cas.py` (whole module) — this is a wrap/extend, not a fresh design. `ARCHITECTURE.md` Pattern 4 gives the exact target shape.

**Protocol shape to implement** (from `.planning/research/ARCHITECTURE.md` lines 215-236):
```python
class FileChange(NamedTuple):
    path: str
    content: bytes | None  # None = delete

class JournalBackend(Protocol):
    def read_head(self, cas_path: str) -> tuple[str, str]: ...      # (head_sha, blob_sha)
    def commit(
        self, changes: Sequence[FileChange], *, expected_head: str, message: str
    ) -> str | None: ...                                            # short sha, or None (no-op)

class LocalCloneBackend:      # Mac: git subprocess + flock, same primitives as today
    ...
```

**Imports pattern** to follow, copied from `engine/journal/cas.py` lines 20-29:
```python
from __future__ import annotations

import subprocess
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path

from filelock import FileLock, Timeout

from engine.config import get_settings
```
`backend.py` should additionally import the exception types and primitives it wraps rather than redefine them:
```python
from engine.journal.cas import (
    CASConflict,
    JournalLockUnavailable,
    cas_check,
    git,
    journal_lock,
    read_cas_token,
)
```

**Lock-then-check core pattern** — copy directly from `write_with_cas` (`cas.py` lines 124-180), this is the load-bearing discipline the new `LocalCloneBackend.commit()` must preserve, extended with a fetch-and-fast-forward check:
```python
def commit(
    self,
    changes: Sequence[FileChange],
    *,
    expected_head: str,
    message: str,
) -> str | None:
    with journal_lock(self.repo_root):
        # NEW for Phase 15 (ARCHITECTURE.md Split-Brain Analysis, lines 357-367):
        # re-validate against origin/main immediately before commit -- the discipline
        # GraphQL's expectedHeadOid already provides for free, extended here to the
        # Mac's local clone.
        git(self.repo_root, "fetch", "origin", "main")
        remote_head = git(self.repo_root, "rev-parse", "origin/main").lower()
        local_head = git(self.repo_root, "rev-parse", "HEAD").lower()
        if local_head != remote_head:
            # attempt fast-forward; if it cannot fast-forward, this is a real divergence
            git(self.repo_root, "merge", "--ff-only", "origin/main")

        cas_check(self.repo_root, cas_path, expected_head, expected_blob)  # existing primitive
        for change in changes:
            self._apply_one(change)  # write bytes to disk, or delete
        git(self.repo_root, "add", *[c.path for c in changes])

        diff_check = subprocess.run(
            ["git", "diff", "--cached", "--quiet"], cwd=self.repo_root, capture_output=True
        )
        if diff_check.returncode == 0:
            return None  # no-op write, mirrors write_with_cas's contract exactly

        git(self.repo_root, "commit", "-m", message)
        sha = git(self.repo_root, "rev-parse", "--short", "HEAD")

    # Push OUTSIDE the lock, same as every existing caller (cas.py's docstring, Pitfall 2;
    # daily_engine.py's _push, writes.py's _push_tolerantly). D-01's rollback is the new
    # behavior here: unlike _push_tolerantly, a push failure undoes the local commit.
    try:
        git(self.repo_root, "push", "origin", "main")
    except subprocess.CalledProcessError as exc:
        with journal_lock(self.repo_root):
            git(self.repo_root, "reset", "--hard", f"{sha}~1")  # D-01: roll back, un-land the write
        raise  # or a dedicated PushFailed exception -- caller (step()) must record this loudly
    return sha
```

**Error handling / exception vocabulary** — reuse existing types verbatim, do not invent new ones for the common cases:
```python
# from engine/journal/cas.py:32-37
class CASConflict(RuntimeError): ...
class JournalLockUnavailable(RuntimeError): ...
```
Consider one new exception only for D-01's specific "committed locally, push failed, rolled back" case, since none of the existing three names that outcome:
```python
class PushRolledBack(RuntimeError):
    """D-01: the commit landed locally, the push to origin failed, and the local commit was
    reset away. The write is genuinely un-landed -- callers should treat this like
    CASConflict/JournalLockUnavailable: record it in step()'s errors and let the next run
    retry from scratch."""
```

**Retry/rebuild contract** — mirror `write_with_cas`'s `max_attempts`/`on_retry` shape (`cas.py` lines 124-180) if `LocalCloneBackend.commit()` needs to retry a fast-forward conflict in-process; CONTEXT.md's Claude's Discretion section leaves fail-fast-and-retry-next-run as the reasonable default, so a v1 implementation can validly omit the retry loop and simply raise `CASConflict`/`PushRolledBack` on the first non-fast-forwardable divergence, one `max_attempts=1` caller.

---

### `scripts/daily_engine.py` — `_commit_brief`, `_persist_run_log`, `_write_graded` (MODIFIED — controller/orchestrator, CRUD)

**Analog:** each other (same file, same lock, same shape) — this is a refactor-in-place, not a new pattern. Read the current implementations directly:
- `_commit_brief` — lines 1023-1064
- `_persist_run_log` — lines 432-517 (locked block at 494-517)
- `_write_graded` — lines 895-918

**Current core pattern to replace** (raw subprocess-in-lock, e.g. `_commit_brief`, lines 1029-1057):
```python
try:
    with journal_lock(repo_root):
        subprocess.run(["git", "add", *add_paths], cwd=repo_root, check=True,
                        capture_output=True, text=True)
        diff_check = subprocess.run(["git", "diff", "--cached", "--quiet"],
                                     cwd=repo_root, capture_output=True)
        if diff_check.returncode == 0:
            return False, None
        subject = _commit_subject(day, quiet=quiet, decisions=decisions)
        subprocess.run(["git", "commit", "-m", subject], cwd=repo_root, check=True,
                        capture_output=True, text=True)
        sha = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=repo_root,
                              check=True, capture_output=True, text=True).stdout.strip()
        return True, sha
except JournalLockUnavailable as exc:
    raise JournalLockUnavailable(
        f"{day.isoformat()} brief/ledger commit could not acquire the journal lock: {exc}"
    ) from exc
```

**Target shape** — replace the body with a `JournalBackend.commit(...)` call, preserving the exact same re-raise-with-context idiom for `JournalLockUnavailable` (do not lose this — every one of the three functions attaches the date/purpose string before re-raising, and `step()` reads that string into `DailyRunOutcome.errors`):
```python
def _commit_brief() -> tuple[bool, str | None]:
    try:
        sha = backend.commit(
            [FileChange(path=p, content=_read_bytes(repo_root / p)) for p in add_paths],
            expected_head=expected_head,
            message=_commit_subject(day, quiet=quiet, decisions=decisions),
        )
        return (sha is not None), sha
    except JournalLockUnavailable as exc:
        raise JournalLockUnavailable(
            f"{day.isoformat()} brief/ledger commit could not acquire the journal lock: {exc}"
        ) from exc
    except PushRolledBack as exc:
        # D-01: a push-failure hard stop -- fits step()'s existing per-step-isolation model
        # (Claude's Discretion in CONTEXT.md resolves toward "most likely" = fits, since
        # this function is already wrapped in step() at the call site)
        raise
```

**Failure-isolation wrapper to preserve unchanged** — `step()` in `run_date()` (lines 727-732). Nothing about this phase's refactor should touch this; the three functions stay individually wrapped exactly as today:
```python
def step(name: str, fn: Callable[[], T]) -> T | None:
    try:
        return fn()
    except Exception as exc:  # noqa: BLE001 -- a broken step must not cost the day its brief
        errors.append(f"{name}: {_exc_detail(exc)}")
        return None
```
Call sites to leave untouched: `step("commit", _commit_brief)` (line 1066), `step("run-log", lambda: _persist_run_log(...))` (line 1088), `step("ledger-write", lambda: _write_graded(...))` (line 925).

**Error detail extraction to keep using** — `_exc_detail()` (lines 331-343) already unwraps `CalledProcessError.stderr`; if `LocalCloneBackend` raises through a subprocess error rather than a purpose-built exception, this helper still fires correctly and should not be duplicated in `backend.py`.

**Lock-scope discipline to preserve** — `_write_graded`'s existing narrow lock scope (lines 895-918) is the tightest existing example and the best model for how narrowly `JournalBackend.commit()` itself should hold the lock: nothing outside the `with journal_lock(...)` block, reads before it, push after it.

---

### `scripts/record_override.py::commit_entry` (MODIFIED — controller, CRUD)

**Analog:** `scripts/daily_engine.py::_commit_brief` (identical lock, identical subprocess-git shape, same repo) — copy its migration, not a separate design.

**Current pattern** (lines 154-170):
```python
def commit_entry(entry: OverrideEntry, *, repo_root: Path, store: Path) -> str:
    rel_store = store.relative_to(repo_root)
    with journal_lock(repo_root):
        subprocess.run(["git", "add", str(rel_store)], cwd=repo_root, check=True,
                        capture_output=True, text=True)
        subprocess.run(["git", "commit", "-m", _commit_subject(entry)], cwd=repo_root,
                        check=True, capture_output=True, text=True)
        return git("rev-parse", "--short", "HEAD", cwd=repo_root)
```

**Duplicate helper to retire** — `record_override.py`'s own `git()` helper (lines 43-46) duplicates `cas.py`'s `git()` (lines 40-44) byte-for-byte except for argument order (`git(*args, cwd=...)` vs. `git(repo, *args)`). `LocalCloneBackend` should subsume this: once `commit_entry` calls `backend.commit(...)`, the only remaining use of the local `git()` helper is the final `rev-parse --short HEAD` in the success-path print — which the backend's return value already supplies, making the local helper deletable. Import `engine.journal.cas.git` instead if any residual call remains, rather than keeping a second copy.

**Error-message idiom to preserve exactly** (this is user-facing CLI output, not a log line — lines 208-216):
```python
except JournalLockUnavailable as exc:
    print(
        f"could not commit: {lock_path_for(REPO_ROOT)} is held by another writer ({exc}); "
        f"the override was recorded in {STORE_PATH.relative_to(REPO_ROOT)} but NOT committed"
        "; rerun after the other writer finishes, or commit it manually",
        file=sys.stderr,
    )
    return 1
```
D-01's rollback case needs an equivalent message here too (currently absent because push-tolerant commits never rolled back before): a new `except PushRolledBack` branch should tell the operator the override is recorded on disk (`append_entry` already ran) but not committed, exactly like the lock-unavailable branch does, so the two failure modes read the same way at the terminal.

---

## Shared Patterns

### Advisory locking — one lock path, never a second `FileLock`
**Source:** `engine/journal/cas.py::journal_lock` (lines 94-121)
**Apply to:** `engine/journal/backend.py::LocalCloneBackend.commit()`, and (unchanged) every existing caller.
```python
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
```
`LocalCloneBackend` must call this existing context manager, not construct a new `FileLock`. A planned test (`engine/tests/test_journal_lock_retrofit.py::test_all_three_writers_use_one_lock_path`) already asserts `"FileLock(" not in de_source` / `rov_source` — extend that same assertion to include `backend.py` if it is added as a fourth file to that test.

### Error-detail surfacing from subprocess failures
**Source:** `scripts/daily_engine.py::_exc_detail` (lines 331-343)
**Apply to:** any place `LocalCloneBackend`'s push-failure or fetch-failure path is logged into `DailyRunOutcome.errors` via `step()`. Do not let a new bare `f"...: {exc}"` reintroduce the exact bug this helper was written to fix (git-push-fails-under-launchd, 2026-09-18).

### Push happens outside the lock, always
**Source:** three independent confirmations — `daily_engine.py::_push` (lines 346-357, called outside `_commit_brief`'s lock), `mcp_servers/idx_journal/tools/writes.py::_push_tolerantly` (lines 186-205, explicit docstring: "Runs OUTSIDE the journal lock"), `cas.py`'s own Pitfall 2 docstring.
**Apply to:** `LocalCloneBackend.commit()` — network I/O (`git push`, and the new `git fetch origin main`) must never execute while the lock is held, except for the rollback (`git reset --hard`) itself, which must re-acquire the lock (a second, short-lived acquisition) since it mutates the same working tree the lock protects.
**Existing test to extend, not duplicate:** `engine/tests/test_journal_lock_retrofit.py::test_push_is_outside_the_lock` (lines 153-169) walks `daily_engine.py`'s source textually to assert no `with journal_lock(` block contains `_push(`. If the refactor moves the push call inside `backend.py`, this test's assertion target moves too — plan to either adapt it to scan `backend.py`, or keep an equivalent structural check there.

### CAS re-check must happen INSIDE the lock, immediately before commit (TOCTOU discipline)
**Source:** `engine/journal/cas.py`'s own module docstring, "PITFALL 2" (lines 16-18), already enforced by `write_with_cas` (lines 153-170).
**Apply to:** `LocalCloneBackend.commit()`'s new fetch-and-fast-forward check — it must be the LAST thing checked before `git commit`, inside the lock, not a pre-check done before acquiring it. This is the exact mechanism D-01 and the Split-Brain Analysis both hinge on.

### Failure isolation at the orchestrator level (`step()` / per-function try-except)
**Source:** `scripts/daily_engine.py::run_date`'s `step()` closure (lines 727-732), already wrapping all three commit sites.
**Apply to:** No new wrapper needed — CONTEXT.md's Claude's Discretion section resolves this in favor of the existing model. Any new exception type (`PushRolledBack`) must be a subclass compatible with `step()`'s bare `except Exception`, so it is caught and recorded rather than propagated.

## No Analog Found

None. Every file in scope has a direct in-repo analog: `backend.py` extends `cas.py` per an explicit architecture spec, and both modified scripts are analogs of each other.

## Metadata

**Analog search scope:** `engine/journal/`, `scripts/daily_engine.py`, `scripts/record_override.py`, `mcp_servers/idx_journal/tools/writes.py`, `engine/tests/test_journal_lock_retrofit.py`, `engine/tests/test_no_force_push.py`, `.planning/research/ARCHITECTURE.md`
**Files scanned:** `engine/journal/cas.py` (181 lines, full read), `scripts/daily_engine.py` (full read, all commit sites + `step()` + `run_date`), `scripts/record_override.py` (full read), `mcp_servers/idx_journal/tools/writes.py` (`_push_tolerantly` + call sites), `engine/tests/test_journal_lock_retrofit.py` (full read), `.planning/research/ARCHITECTURE.md` (Pattern 4, Split-Brain Analysis, Journal CAS Interface Redesign sections)
**Pattern extraction date:** 2026-09-29
