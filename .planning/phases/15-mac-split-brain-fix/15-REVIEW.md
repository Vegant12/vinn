---
phase: 15-mac-split-brain-fix
reviewed: 2026-09-30T00:00:00Z
depth: standard
files_reviewed: 14
files_reviewed_list:
  - engine/journal/backend.py
  - engine/ledger/store.py
  - engine/tests/_split_brain_workers.py
  - engine/tests/conftest.py
  - engine/tests/test_daily_engine_idempotent.py
  - engine/tests/test_daily_engine.py
  - engine/tests/test_journal_backend.py
  - engine/tests/test_journal_lock_retrofit.py
  - engine/tests/test_ledger_store.py
  - engine/tests/test_phase8_coverage.py
  - engine/tests/test_record_override.py
  - engine/tests/test_split_brain.py
  - scripts/daily_engine.py
  - scripts/record_override.py
findings:
  critical: 0
  warning: 5
  info: 4
  total: 9
status: issues_found
---

# Phase 15: Code Review Report

**Reviewed:** 2026-09-30
**Depth:** standard
**Files Reviewed:** 14
**Status:** issues_found

## Summary

The LocalCloneBackend design is sound: lock, then CAS check inside the lock, network I/O outside it, `--mixed` reset (never `--hard`), pathspec-limited commits, and a re-check of whether the push landed before rolling back. No security issues found. Every git call uses an argv list with `--` separators, and `_validate_paths` rejects absolute paths, `..` and `.git`. The main and helper sources (backend, store, daily_engine, record_override, split-brain workers, test_split_brain, conftest diff) were read in full. The remaining test files were only spot-checked with grep. Findings are edge-case and error-handling gaps, mostly on the operator-facing script.

## Warnings

### WR-01: record_override does not handle a failed fetch; the entry is left appended and blocked from rerun

**File:** `scripts/record_override.py:208-239`
**Issue:** `append_entry` runs before `commit_entry`. `commit_entry` calls `backend.read_head`, which calls `_fetch`. When origin is unreachable, `_fetch` raises `subprocess.CalledProcessError`. The `except` clauses catch only `JournalLockUnavailable`, `PushRolledBack`, `CASConflict`, `JournalDiverged` and `RollbackRefused`. The result is an uncaught traceback. The override line is already on disk and uncommitted, and `is_duplicate` then refuses a rerun. The same applies to any other `CalledProcessError` from merge, commit or `rev-parse`. This is an offline Mac, a case the phase now makes fatal where a local commit used to succeed.
**Fix:** Add `except subprocess.CalledProcessError as exc:` (import `subprocess`). Print the same "recorded but NOT committed; commit manually" message, including `exc.stderr`, and return 1.

### WR-02: `_ledger_rows_at_head` is called outside `step()`, so a git or ledger format error aborts the whole day with no brief

**File:** `scripts/daily_engine.py:949-953` and `965`
**Issue:** The module docstring guarantees that a broken step never costs the day its brief. Both `_ledger_rows_at_head(...)` calls run unwrapped. `parse_predictions` can raise `LedgerFormatError` (a committed ledger with a bad trailing newline or schema drift). The second call at line 965 runs after a grading commit, so a failure there also escapes. Either exception propagates out of `run_date`, and no brief or run-log row is written for that day. The pre-Phase-15 `store.read_predictions()` call had the same shape, but the new HEAD-based path adds more failure modes (`git show`).
**Fix:** Wrap both calls, e.g. `ledger_rows = step("ledger-read", lambda: _ledger_rows_at_head(...)) or ()`. On the second call, fall back to the previous `ledger_rows` if it fails.

### WR-03: `read_file` conflates "path absent at rev" with any git failure

**File:** `engine/journal/backend.py:169-175`
**Issue:** Any non-zero `git show` exit (bad rev, corrupt object, missing git) returns `None`, the same as a new file. In `_ledger_rows_at_head` this silently yields an empty ledger, so grading is a no-op and the scorecard is empty rather than erroring. In `_write_graded`, `None` becomes `""`. `render_graded_fields` then raises `KeyError` with a misleading "no prediction with id" message.
**Fix:** Distinguish the cases. For example, run `git cat-file -e {at}:{path}` first, or inspect stderr for "exists on disk, but not in" / "does not exist in". Raise `CalledProcessError` for everything else.

### WR-04: The run log counts grades that never landed

**File:** `scripts/daily_engine.py:1018` and `1111`
**Issue:** `graded_count` is `len(grading_outcome.graded)` regardless of whether the `ledger-write` step succeeded or was rolled back or refused (CASConflict, PushRolledBack). `RunLogRow.graded` therefore overstates persisted grades, and the brief/scorecard reflect grades not in the committed ledger. The run is PARTIAL via `errors`, but the numeric field is wrong. It is also never corrected, because the next run regrades from HEAD and gets a new row.
**Fix:** Have `_write_graded` return `changed` and store it. Use `graded_count = written if ledger-write succeeded else 0` when populating the run-log row and outcome.

### WR-05: Dry run reads the ledger and conviction scale from the current working directory, not `repo_root`

**File:** `scripts/daily_engine.py:950-951` and `1013`
**Issue:** `store.read_predictions()` and `store.load_conviction_scale()` use the relative defaults `Path("ledger/predictions.jsonl")` and `Path("policy/conviction-scale.yml")`. When `--repo-root` points elsewhere (or the script is launched from another cwd, e.g. launchd), the dry-run reads a different repo's ledger. The non-dry path reads from the `repo_root` HEAD blob, so the two paths can disagree. The scorecard for a real run also loads the scale from the cwd.
**Fix:** Pass `repo_root / store.LEDGER_PATH` and `repo_root / store.CONVICTION_SCALE_PATH` explicitly.

## Info

### IN-01: `render_graded_fields` uses `model_copy(update=...)`, which skips validation

**File:** `engine/ledger/store.py:123`
**Issue:** Patch values (for example `graded_at` given as a string, as the test worker had to work around at `_split_brain_workers.py:27-28`) are inserted unvalidated, and `model_dump_json` may then serialize a wrong type. The docstring promises that only valid graded rows reach disk. The `assert` at line 131 is also stripped under `python -O`.
**Fix:** `PredictionRow.model_validate({**row.model_dump(), **patch})`. Replace the assert with an explicit check or remove it.

### IN-02: `write_graded_fields` and `append_prediction` remain non-atomic, CAS-less writers

**File:** `engine/ledger/store.py:136-177`
**Issue:** `write_graded_fields` truncates with `open(..., "w")`, and both bypass the journal lock. The daily-engine path no longer uses them, but they stay as importable footguns that contradict the phase's single-writer intent.
**Fix:** Deprecate or remove `write_graded_fields`. Document that `append_prediction` must only be called under `journal_lock`.

### IN-03: `_validate_paths` accepts an empty or `.` path

**File:** `engine/journal/backend.py:101-107`
**Issue:** `""` passes validation and later fails inside `git add` with an opaque error. `"."` targets a directory, so `write_bytes` or `unlink` raises `IsADirectoryError` after the lock is taken.
**Fix:** Also reject `not p.parts` and `p == PurePosixPath(".")`.

### IN-04: `_rollback` assumes `full^` exists

**File:** `engine/journal/backend.py:256`
**Issue:** If the rolled-back commit is the repository's root commit (first commit in a fresh clone), `full^` does not resolve and the reset fails with an unhandled `CalledProcessError`. It also masks `PushRolledBack`. This is unlikely in production, but it is possible in the test scratch repos.
**Fix:** Handle the root-commit case with `git update-ref -d HEAD`, or guard with `rev-parse --verify {full}^`.

---

_Reviewed: 2026-09-30_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
