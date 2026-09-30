---
phase: 15-mac-split-brain-fix
fixed_at: 2026-09-30T00:00:00Z
review_path: .planning/phases/15-mac-split-brain-fix/15-REVIEW.md
iteration: 1
findings_in_scope: 5
fixed: 5
skipped: 0
status: all_fixed
---

# Phase 15: Code Review Fix Report

**Fixed at:** 2026-09-30
**Source review:** .planning/phases/15-mac-split-brain-fix/15-REVIEW.md
**Iteration:** 1

**Summary:**
- Findings in scope: 5
- Fixed: 5
- Skipped: 0

## Fixed Issues

### WR-01: record_override does not handle a failed fetch

**Files modified:** `scripts/record_override.py`
**Commit:** 955dcc5
**Applied fix:** Added `except subprocess.CalledProcessError` in `main` that prints the "recorded but NOT committed" guidance with git stderr and returns 1.

### WR-02: `_ledger_rows_at_head` called outside `step()`

**Files modified:** `scripts/daily_engine.py`, `engine/tests/test_daily_engine_idempotent.py`, `engine/tests/test_notify_daily.py`
**Commit:** 5f0c4c7 (shared with WR-05, same lines in one file)
**Applied fix:** Both ledger reads are wrapped in `step("ledger-read")` and `step("ledger-reread")`. The re-read falls back to the previous rows on failure. Status: fixed, requires human verification (error-handling logic). Test mocks of `load_conviction_scale` were widened to `lambda *a, **k: None` to accept the new path argument.

### WR-03: `read_file` conflates absent path with any git failure

**Files modified:** `engine/journal/backend.py`
**Commit:** 928dbe1
**Applied fix:** `read_file` returns None only when git stderr says the path does not exist at the rev. Any other non-zero exit raises `CalledProcessError`. Status: fixed, requires human verification (stderr string matching).

### WR-04: The run log counts grades that never landed

**Files modified:** `scripts/daily_engine.py`
**Commit:** 356e73e
**Applied fix:** `graded_count` is zeroed in a non-dry run when grades existed but the `ledger-write` step did not succeed. Status: fixed, requires human verification.

### WR-05: Dry run reads ledger and scale from cwd

**Files modified:** `scripts/daily_engine.py` (plus the test mock changes listed under WR-02)
**Commit:** 5f0c4c7
**Applied fix:** `read_predictions` and `load_conviction_scale` now get `repo_root / store.LEDGER_PATH` and `repo_root / store.CONVICTION_SCALE_PATH`.

---

_Fixed: 2026-09-30_
_Fixer: Claude (gsd-code-fixer)_
_Iteration: 1_
