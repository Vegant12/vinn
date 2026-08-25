---
phase: 08-mcp-services-idx-data-idx-journal
plan: 10
subsystem: infra
tags: [git, filelock, journal, cas, daily_engine, pytest]

# Dependency graph
requires:
  - phase: 08-mcp-services-idx-data-idx-journal
    provides: "engine/journal/cas.py::journal_lock (plan 08-03), scripts/daily_engine.py's _commit_brief retrofit (plan 08-05), scripts/record_override.py's commit_entry retrofit (plan 08-05)"
provides:
  - "scripts/daily_engine.py::_persist_run_log's git add/diff/commit sequence serialised behind the same engine/journal/cas.py::journal_lock as _commit_brief"
  - "engine/tests/test_journal_lock_retrofit.py 7/7 green under --run-integration, including a direct proof that a concurrent writer's staged file survives a run_date() call uncommitted"
  - "engine/tests/test_phase8_coverage.py's static invariant that daily_engine.py's git-commit call sites always equal its journal_lock blocks (currently 2 == 2)"
  - "RUNBOOK.md Known limits (Phase 8) register documents the closed race and the residual leftover-staged-index sweep window"
affects: [09-scheduling-delta-pipeline]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Every git-committing code path in a shared working tree acquires engine/journal/cas.py::journal_lock before git add/commit, and re-raises JournalLockUnavailable with the calling context (date, which commit) attached rather than swallowing it"
    - "File writes that must survive a refused commit (run-log row, status.md) stay OUTSIDE the lock; only the git subprocess sequence sits inside it"

key-files:
  created: []
  modified:
    - scripts/daily_engine.py
    - engine/tests/test_journal_lock_retrofit.py
    - engine/tests/test_phase8_coverage.py
    - RUNBOOK.md

key-decisions:
  - "Wrapped _persist_run_log's git sequence in journal_lock rather than folding the two commits into one -- folding would destroy OPS-02 provenance (the row records the brief commit's own sha, which does not exist until that commit lands) and would break OPS-04/OPS-05's ability to distinguish a failed run from a Mac that never woke."
  - "Corrected test_daily_engine_commit_succeeds_when_lock_is_free's assertion from before+1 to before+2 with subject/order checks -- Phase 7's OPS-02 run-log commit already made run_date a two-commit operation before Phase 8 began; the old assertion was a stale premise, not a weakened gate."

patterns-established: []

requirements-completed: [JRNL-02]

# Metrics
duration: 16min
completed: 2026-08-25
---

# Phase 08 Plan 10: Lock daily_engine's second git commit path Summary

**Closed the last Phase 8 gap: `scripts/daily_engine.py::_persist_run_log`'s `ops(OPS-02)` commit now runs inside the same `engine/journal/cas.py::journal_lock` as `_commit_brief`, so a concurrent `idx-journal` writer's staged file can no longer be swept into it.**

## Performance

- **Duration:** ~16 min (base commit 18:21:35 WIB -> final commit 18:37:11 WIB)
- **Tasks:** 2
- **Files modified:** 4

## Accomplishments

- `_persist_run_log`'s `git add` -> `git diff --cached` -> `git commit` sequence now runs inside `with journal_lock(repo_root):`, identical to `_commit_brief`'s existing pattern and `record_override.py::commit_entry`'s. `upsert_run_row` and the `reports/status.md` render/write stay outside the lock on purpose -- a refused commit still leaves the run recorded on disk for the next successful run to commit, preserving OPS-04's watchdog signal.
- `engine/tests/test_journal_lock_retrofit.py` is now 7/7 green under `--run-integration`: the two previously-failing tests (`test_daily_engine_commit_takes_the_lock`, `test_daily_engine_commit_succeeds_when_lock_is_free`) pass, and two new tests directly prove the fix -- `test_run_log_commit_takes_the_lock` (a held lock refuses `_persist_run_log` directly, raising `JournalLockUnavailable`, with the run-log file still surviving on disk) and `test_held_lock_cannot_sweep_another_writers_staged_file` (the exact 08-VERIFICATION.md reproduction: a concurrent writer's staged `positions/<T>.md` edit survives a full `run_date()` call still staged and uncommitted, with a flat commit count).
- `test_push_is_outside_the_lock` now scans EVERY `with journal_lock(` block in `daily_engine.py`, not just the first -- there are two now, and the new one is textually earlier in the file.
- `engine/tests/test_phase8_coverage.py` gained `test_daily_engine_has_no_unlocked_git_commit`, a static invariant asserting the number of `git commit` call sites in `daily_engine.py` equals the number of `journal_lock` blocks equals 2, with no `FileLock(` anywhere -- a future third, unlocked commit path fails this test immediately. 15/15 tests pass (up from 14).
- `RUNBOOK.md`'s `### Known limits (Phase 8)` register gained a new bullet, placed immediately after the existing `commit_decision`/T-08-34 bullet, documenting that both of `daily_engine.py`'s commit paths are now lock-serialised and naming the one residual, accepted sweep surface: a *leftover* (not concurrent) staged file from an earlier T-08-34-window failure can still be swept by the next run, since `git commit` carries no pathspec. No existing bullet was edited -- confirmed the diff is a pure addition.

## Task Commits

Each task was committed atomically:

1. **Task 1: Serialise `_persist_run_log` behind the shared journal lock, and take the retrofit suite green (JRNL-02)** - `3c5aceb` (fix)
2. **Task 2: Record the closed race and the residual index-sweep window in RUNBOOK.md, and pin it in the phase coverage suite** - `75fe17b` (docs)

_Note: this plan's own tasks were `type="auto"`/`type="auto" tdd="true"` but did not require separate RED/GREEN commits per task -- the fix and its accompanying/strengthened tests landed together in Task 1's single commit, matching how the existing `_commit_brief` retrofit (plan 08-05) was committed._

## Files Created/Modified

- `scripts/daily_engine.py` - `_persist_run_log`'s git sequence wrapped in `with journal_lock(repo_root):`, mirroring `_commit_brief`; re-raises `JournalLockUnavailable` with the run date attached
- `engine/tests/test_journal_lock_retrofit.py` - corrected the stale `before+1` premise to `before+2` with subject/order assertions; strengthened `test_push_is_outside_the_lock` to scan every locked block; added `test_run_log_commit_takes_the_lock` and `test_held_lock_cannot_sweep_another_writers_staged_file`
- `engine/tests/test_phase8_coverage.py` - added `_persist_run_log`/`ops(OPS-02)` needles to the known-limits coverage test; added `test_daily_engine_has_no_unlocked_git_commit`
- `RUNBOOK.md` - new Known limits (Phase 8) bullet documenting the closed race and the residual leftover-staged-index sweep window

## Decisions Made

- Wrap, don't fold: `_persist_run_log`'s git block moves inside `journal_lock` as its own critical section rather than merging into `_commit_brief`'s. Folding would either force a forward reference to a commit sha that does not yet exist, or a `git commit --amend` (history rewrite, forbidden by GOV-04), and would delete OPS-04/OPS-05's ability to record a failed run's status when the brief commit itself fails. Wrapping *inside the function* (not hoisting a lock into `run_date`) also automatically covers both call sites -- the trading-day path and the market-holiday skip path -- with one change.
- `test_daily_engine_commit_succeeds_when_lock_is_free`'s assertion was corrected from `before + 1` to `before + 2`, plus new subject/order assertions (`ops(OPS-02): ...` at index 0, `brief(BRIEF-01): ...` at index 1 in `git log` newest-first order). This is a correction of a stale premise, not a weakened gate: Phase 7's OPS-02 run-log commit already made `run_date` a two-commit operation, deliberately and documentedly, before Phase 8 began -- plan 08-05's original test asserted against a premise that was already false when it was written.

## Deviations from Plan

None - plan executed exactly as written. All code changes match the plan's `<action>` blocks verbatim (the `_persist_run_log` wrap, the test corrections/additions, and the RUNBOOK.md bullet), with one cosmetic ruff auto-fix (`SIM117`, combining two nested `with` statements into one in `test_run_log_commit_takes_the_lock`) applied before committing so `uv run ruff check` passes clean.

## Issues Encountered

- **Local test environment gap (not a plan defect).** This worktree had no `.env` file (gitignored, not present in a fresh worktree checkout) and no `IDX_POSTGRES_TEST_DSN`/`IDX_EGRESS_LABEL` set. `--run-integration` tests skip cleanly when `IDX_POSTGRES_TEST_DSN` is unset, but once set, `test_daily_engine_commit_succeeds_when_lock_is_free` failed with a `Settings` validation error (`egress_label` required) because the `daily_repo` fixture `chdir`s into a scratch tmp directory before the real (non-monkeypatched) `get_settings()` is first called, and `pydantic-settings`' `env_file=".env"` is resolved relative to CWD. Resolved by exporting `IDX_EGRESS_LABEL` as a real environment variable (which `pydantic-settings` reads regardless of CWD) rather than relying on a `.env` file, for the duration of local verification. A running `docker` Postgres container (`idx-postgres`, port 5433) with a pre-existing `idx_test` database was already available in the environment. No code or test file needed to change for this -- it is purely local test-runner setup and does not affect CI (`.github/workflows/ci.yml`'s `mcp-servers` job sets `IDX_EGRESS_LABEL` as a job-level env var already, for exactly this reason).
- **Verification pass avoided the known-dangerous test.** `engine/tests/test_daily_engine.py::test_main_with_start_end_iterates_and_continues_past_a_failing_date` is flagged in `08-VERIFICATION.md` as committing real synthetic data to whatever repository `de.main()`'s default `repo_root` resolves to, when run via `de.main()` without an explicit `repo_root` override. This is Phase 6/7 scope, unrelated to and untouched by this plan. It was explicitly `--deselect`ed when running `test_daily_engine.py` to confirm the pre-existing 4-failure/11-pass baseline was unchanged by this plan's edits, per the plan's own "known-failing and deliberately untouched" verification instruction. It was never invoked directly or indirectly by anything in this plan's own commits.

## Before/After Test Counts

- `engine/tests/test_journal_lock_retrofit.py` under `--run-integration`: **3/5 pass -> 7/7 pass** (2 previously-failing tests now pass; 2 new tests added, both pass).
- `engine/tests/test_phase8_coverage.py`: **14 -> 15 tests, all pass**.
- `engine/tests/test_daily_engine.py` (Phase 6/7 scope, deliberately untouched by this plan), excluding the known-dangerous `test_main_with_start_end_iterates_and_continues_past_a_failing_date`: **4 failed, 11 passed, both before and after this plan's changes** -- unchanged, confirming no regression on the out-of-scope Phase 6 `_seed_index_daily` seed-data bug (`test_quiet_day_writes_brief_and_scorecard_and_makes_one_commit`, `test_rerun_with_identical_content_makes_no_commit`, `test_non_trading_date_is_a_clean_skip`, `test_ledger04_grades_a_matured_prediction_and_the_scorecard_reflects_it`).
- Default (non-integration) suite: `uv run pytest -q` exits 0 both before and after, with the same single pre-existing documented snapshot-report line ("1 snapshot failed. 10 snapshots passed.").
- `uv run ruff check scripts/daily_engine.py engine/tests/test_journal_lock_retrofit.py engine/tests/test_phase8_coverage.py RUNBOOK.md` and `uv run mypy engine/` both exit 0. `uv run ruff check .` reports one pre-existing, unrelated issue in `scripts/lookup_ref_price.py` (import-order, Phase 1 throwaway script, untouched by this plan).
- The `.github/workflows/ci.yml` `mcp-servers` job's exact local equivalent (`test_idx_data_no_general_query.py`, `test_idx_journal_cas.py`, `test_commit_decision.py`, `test_update_position_schema.py`, `test_journal_health.py`, the "Phase 8 suites" step's six files including `test_journal_lock_retrofit.py`, and `test_phase8_coverage.py` separately) all pass locally -- this job should now go from RED to GREEN on push, with no workflow file change required.

## Deferred Items Carried Forward (unchanged, out of scope for this plan)

- `scripts/daily_engine.py::main()`'s `repo_root` threading bug (`de.main()` never passes a scratch `repo_root` down to `run_date()`, so a test calling `de.main()` without care can commit synthetic data to the real checkout). Phase 6/7 scope, documented in `08-VERIFICATION.md`'s URGENT section, not touched by this plan's `files_modified`.
- `engine/tests/test_daily_engine.py`'s `_seed_index_daily` seed-data bug and the four pre-existing test failures it causes. Phase 6 scope, unchanged since commit `a1d797f`.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

Phase 8's JRNL-02 requirement is now fully satisfied: every git-committing code path across all three writers of the shared working tree (`idx-journal`'s own writes via `write_with_cas`, `scripts/daily_engine.py`'s two commit paths, and `scripts/record_override.py::commit_entry`) is serialised behind the single `engine/journal/cas.py::journal_lock`. The residual, accepted risk (a *leftover* staged file from an already-documented T-08-34-class failure being swept by the next run) is now named in `RUNBOOK.md` with an explicit revisit trigger. No blockers for Phase 9.

---
*Phase: 08-mcp-services-idx-data-idx-journal*
*Completed: 2026-08-25*

## Self-Check: PASSED

- FOUND: scripts/daily_engine.py
- FOUND: engine/tests/test_journal_lock_retrofit.py
- FOUND: engine/tests/test_phase8_coverage.py
- FOUND: RUNBOOK.md
- FOUND: .planning/phases/08-mcp-services-idx-data-idx-journal/08-10-SUMMARY.md
- FOUND commit: 3c5aceb (fix(08-10): serialise _persist_run_log behind the shared journal lock)
- FOUND commit: 75fe17b (docs(08-10): record the closed race and residual index-sweep window)
