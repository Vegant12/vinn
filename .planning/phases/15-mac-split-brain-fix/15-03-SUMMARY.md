---
phase: 15-mac-split-brain-fix
plan: 03
subsystem: journal
tags: [journal, cas, daily-engine, git, jrnl-09]
requires: ["15-01", "15-02"]
provides:
  - daily_engine brief, run-log and grading commits routed through LocalCloneBackend
affects: [scripts/daily_engine.py]
key-files:
  modified:
    - scripts/daily_engine.py
    - engine/tests/test_daily_engine.py
    - engine/tests/test_daily_engine_idempotent.py
    - engine/tests/test_journal_lock_retrofit.py
    - engine/tests/test_phase8_coverage.py
decisions:
  - "Fail-fast, one attempt per call site; existing step() wrappers record CASConflict/JournalDiverged/PushRolledBack and the run continues"
  - "Grading reads ledger from HEAD and commits with restore_on_rollback=True; ledger removed from the brief's add_paths"
metrics:
  completed: 2026-09-30
  tasks: 2
  files: 5
requirements: [JRNL-09]
---

# Phase 15 Plan 03: daily_engine onto JournalBackend Summary

daily_engine's three write sites (`_write_graded`, `_commit_brief`, `_persist_run_log`) now commit through `LocalCloneBackend` (fetch-and-fast-forward check, path-limited commit, push outside the lock, rollback on push failure). daily_engine.py no longer contains a raw `git add`/`git commit` or a `with journal_lock(` block.

## Commits
- 1adc582 refactor(15-03): route daily_engine commits through LocalCloneBackend
- 4dc640c test(15-03): wire real origins into daily_engine fixtures; retarget structural lock tests

## What changed
- Added `_journal_backend`, `_file_changes`, `_ledger_rows_at_head` helpers; `journal_lock` import removed.
- Grading renders from HEAD's blob via `store.render_graded_fields`; both `ledger_rows` reads use HEAD except in dry-run.
- Ledger dropped from the brief's `add_paths`; `_push` docstring notes it is now a catch-all.
- Lock-refusal error strings are unchanged.
- Fixtures `daily_repo` and `repo` call `wire_origin`; `test_push_reaches_remote` derives the bare origin from `remote get-url`.
- Structural tests retargeted: no lock blocks or raw commits in daily_engine.py, at least 3 lock blocks in backend.py with no fetch/push inside, `backend.commit(` count == 3.

## Verification
- ruff clean on scripts/daily_engine.py; all plan grep acceptance checks hold (3 `backend.commit(`, 0 `with journal_lock(`).
- Integration files (`test_daily_engine.py`, `test_journal_lock_retrofit.py`, `test_daily_engine_idempotent.py`) with `--run-integration` against the docker `idx_test` database: all pass, none skipped.
- No other test needed `wire_origin`.

## Deviations from Plan
None to the code. Environment notes:
- The worktree had no `.env`; integration runs used exported `IDX_EGRESS_LABEL`, `IDX_POSTGRES_DSN` and `IDX_POSTGRES_TEST_DSN` (the local dev container). Docker Desktop was started to run them.
- The worktree base was corrected with `git reset --hard 9c932fe` at start (no prior work lost).

## Deferred / pre-existing failures (out of scope)
- `test_phase9_coverage.py` (2 tests) fails in this worktree because `.planning/phases/09-analysis-pipeline/` does not exist in it. It fails without my changes.
- The full `--run-integration` sweep (with the env vars exported) also fails tests in test_brief_load, test_indicators, test_miscalibration, test_phase6/999_1_coverage and test_settings. They depend on live seeded data, or on env vars that I exported. None touch daily_engine or origins. Without `--run-integration` the only failures are the two phase-9 tests. Not investigated further.

## Known Stubs
None.

## Self-Check: PASSED
Both commits exist (1adc582, 4dc640c); all five modified files are present.
