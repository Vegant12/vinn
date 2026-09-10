---
phase: 12-ledger-write-safety-grading-fix
plan: 03
subsystem: run-log-idempotency
tags: [git-commit-dedup, run-log, ops-03, daily_engine, pytest, flaky-test]

# Dependency graph
requires:
  - phase: 12-ledger-write-safety-grading-fix
    provides: "12-01's journal_lock retrofit and 12-02's fixture-window fix, which left exactly one red test (test_rerun_with_identical_content_makes_no_commit) for this plan to close"
provides:
  - "RUN_LOG_TIMING_FIELDS/RUN_LOG_BUSINESS_FIELDS -- the explicit, disjoint, fail-safe field partition on RunLogRow"
  - "upsert_run_row's committed/commit_sha carry-forward, mirroring the existing ack_at idiom"
  - "_committed_run_row/_same_run_row_ignoring_timing -- the HEAD-anchored no-op detection that suppresses _persist_run_log's git add/commit when only timing changed"
  - "test_rerun_with_identical_content_makes_no_commit passing live and deterministically (was previously flaky for two independent reasons, both fixed)"
affects: [ops-03, daily-brief-pipeline, watchdog-heartbeat]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Field-partition-by-exclusion for content-equality checks: declare the excluded (timing) set explicitly, derive the compared (business) set as everything else, so a future field is compared by default rather than silently ignored"
    - "HEAD-anchored no-op detection for a caller-side git-committing helper: compare the freshly built row against git HEAD's row for the same key, never against the working-tree file the current call already rewrote"

key-files:
  created:
    - .planning/phases/12-ledger-write-safety-grading-fix/deferred-items.md
  modified:
    - engine/schema/run_log.py
    - engine/ledger/run_log_store.py
    - engine/tests/test_run_log_store.py
    - scripts/daily_engine.py
    - engine/tests/test_daily_engine.py

key-decisions:
  - "D-01 (from 12-RESEARCH.md, adopted by this plan, NOT yet operator-signed-off): wall-clock-only fields are excluded from the rerun-is-a-no-op comparison but are still written to disk every run; the comparison anchors on git HEAD, not the working-tree file; committed/commit_sha carry forward from the existing row on a no-commit rerun; suppression skips git add entirely rather than staging-then-reverting"
  - "A second, independent flakiness source was found live during verification (not predicted by 12-RESEARCH.md or the plan text): render_brief embeds generated_at at second resolution, and run_date() captures a fresh wall-clock timestamp per call when generated_at is omitted, so two back-to-back calls straddling a second boundary produce a genuinely different brief body and a real new brief(BRIEF-01) commit -- unrelated to the run_log timing-field bug this plan targets. Fixed as a Rule-1 auto-fix by pinning both of the test's run_date() calls to one explicit generated_at, isolating the variable the test means to prove from wall-clock drift. No production code changed for this second issue -- it is a pre-existing, already-documented limitation (see the skip_if_complete comment block in daily_engine.py) that production works around differently (skip the rerun entirely) for its one real occurrence."

requirements-completed: [OPS-03]

# Metrics
duration: ~65min
completed: 2026-09-10
---

# Phase 12 Plan 03: Run-Log Rerun Idempotency (OPS-03) Summary

**A same-date rerun with no business-relevant change no longer produces a second git commit: `RunLogRow`'s three wall-clock fields are excluded from a HEAD-anchored equality check, `commit_sha` is carried forward instead of nulled, and a second, independently-discovered flake in the test itself (a real-time timestamp embedded in the brief body) was also fixed.**

## Performance

- **Duration:** ~65 min (includes live flakiness diagnosis via a debug-print loop, not just the three planned tasks)
- **Completed:** 2026-09-10
- **Tasks:** 3 completed
- **Files modified:** 5 production/test files, 1 new deferred-items.md

## Accomplishments

- `RUN_LOG_TIMING_FIELDS`/`RUN_LOG_BUSINESS_FIELDS` added to `engine/schema/run_log.py` as an explicit, disjoint field partition, the business set derived by exclusion so a future `RunLogRow` field is compared (and can earn a commit) by default rather than silently falling through a suppression check unnoticed.
- `upsert_run_row` now carries `committed`/`commit_sha` forward from the existing on-disk row when a rerun's row records no commit of its own, mirroring the pre-existing `ack_at` carry-forward idiom one-for-one -- proven by three new unit tests plus the existing partition test.
- `scripts/daily_engine.py::_persist_run_log` gained `_committed_run_row` (reads `git show HEAD:ledger/run_log.jsonl`, returns `None` on no HEAD/no row/a malformed historical line) and `_same_run_row_ignoring_timing` (equality on every `RunLogRow` field except the three timing fields), and now returns before `git add` when HEAD already holds an equivalent row for the date. The run log and status page are still written to disk on every call; only the git-add/commit is skipped.
- `test_rerun_with_identical_content_makes_no_commit` passes live and, after the second fix below, deterministically -- confirmed with 15/15 consecutive runs in isolation plus three repeated full-suite sweeps with zero failures.
- **A second, independent flakiness source was found and fixed live**, not predicted by 12-RESEARCH.md or the plan text: `engine/brief/render.py` embeds `generated_at` into the brief body at second resolution, and `run_date()` captures a fresh `dt.datetime.now(JAKARTA_TZ)` per call when `generated_at` is omitted. Two back-to-back `run_date()` calls that straddle a wall-clock second therefore produce a genuinely *different* brief body and a real new `brief(BRIEF-01)` commit -- completely independent of the run-log timing-field bug this plan targets, and invisible unless the two calls happen to straddle a second boundary (empirically ~25-30% of runs on this machine). Diagnosed via a temporary debug-print instrumentation loop (removed before committing) that isolated the diverging field to `commit_sha`, traced to `_commit_brief` making a genuinely new commit rather than the run-log suppression logic failing to carry a value forward.

## Task Commits

Each task was committed atomically:

1. **Task 1: Partition RunLogRow's fields and carry commit_sha forward across a no-commit rerun** - `2a18feb` (feat)
2. **Task 2: Make _persist_run_log skip staging entirely when nothing but timing changed** - `9305459` (fix)
3. **Task 3: Record the diagnosis in the test, fix a second live-discovered flake, and sweep the full phase surface** - `059694a` (test)

## Files Created/Modified

- `engine/schema/run_log.py` - Added `RUN_LOG_TIMING_FIELDS = ("started_at", "finished_at", "duration_s")` and `RUN_LOG_BUSINESS_FIELDS` (derived by exclusion from `RUN_LOG_COLUMNS`), immediately after the existing `RUN_LOG_COLUMNS` constant
- `engine/ledger/run_log_store.py` - `upsert_run_row` carries `committed`/`commit_sha` forward from the existing row when the incoming row records no commit of its own (`not row.committed and row.commit_sha is None and existing.commit_sha is not None`), mirroring the `ack_at` carry-forward two lines above it; module docstring's `upsert_run_row` sentence extended to mention the second carry-forward
- `engine/tests/test_run_log_store.py` - Four new tests: `test_upsert_preserves_existing_commit_sha_when_rerun_made_no_commit`, `test_upsert_lets_a_real_new_commit_sha_overwrite`, `test_upsert_has_nothing_to_carry_forward_on_a_first_run`, `test_run_log_timing_and_business_fields_partition_the_schema`
- `scripts/daily_engine.py` - Extended the schema import to include `RUN_LOG_TIMING_FIELDS`; added module-level helpers `_committed_run_row` and `_same_run_row_ignoring_timing` immediately above `_persist_run_log`; rewrote `_persist_run_log`'s body to compute `prior_committed` before the upsert, read back the upserted `effective_row`, and return before `git add` when `prior_committed is not None and _same_run_row_ignoring_timing(prior_committed, effective_row)`. The lock-wrapped `git add`/`git diff --cached --quiet`/`git commit` block, the `JournalLockUnavailable` re-raise, and every other line of the function are unchanged.
- `engine/tests/test_daily_engine.py` - Added a docstring to `test_rerun_with_identical_content_makes_no_commit` recording the corrected Phase 12 diagnosis (superseding 09-12 deferred-items.md's disproven hypothesis) and explaining why `generated_at` is now pinned to a fixed value across both `run_date()` calls; no assertion was added, removed, or weakened
- `.planning/phases/12-ledger-write-safety-grading-fix/deferred-items.md` (new) - Logs two pre-existing, out-of-scope `test_brief_load.py` failures found during the Task 3 CI-sweep, confirmed unrelated to this plan

## Decisions Made

- D-01 (from `12-RESEARCH.md`, adopted by this plan as its explicit recorded decision per the plan's own `<decisions>` block): wall-clock-only fields are excluded from the "did anything change" comparison but always written to disk; the comparison anchors on git HEAD rather than the working-tree file (so a lock-refused prior commit still lets the next run commit); `committed`/`commit_sha` carry forward on a no-commit rerun; suppression skips `git add` entirely rather than staging-then-reverting, because `_commit_brief`'s pathspec-less `git commit` would otherwise sweep a staged-but-suppressed `run_log.jsonl` into the next `brief(BRIEF-01)` commit under the wrong subject. **This decision still needs eventual operator confirmation** -- no `/gsd-discuss-phase` session ran for Phase 12, so if the operator later reads OPS-03's "same result" as applying only to the brief/scorecard with a growing run-log audit trail always intended, this decision is the thing to revisit; reverting it is a single early-return removed from `_persist_run_log`.
- **Residual behavior, as directed by the plan's `<output>` block**: after a suppressed rerun, `ledger/run_log.jsonl` and `reports/status.md` are left modified-but-unstaged in the working tree until the next run whose row differs meaningfully commits them. This is intentional (D-01 item 4) -- the working tree self-heals on the next meaningfully-different run rather than drifting silently, and unstaged content cannot be swept into an unrelated commit.
- Fixed the second, live-discovered flake (generated_at wall-clock drift) as a **test-only** change, not a production-code change: `_commit_brief`'s own diff-check is working exactly as designed (a genuinely different brief body correctly earns a genuinely new commit); the defect is that the test's own two `run_date()` calls didn't hold the clock still while trying to assert "identical content produces no commit." Production already has a different, deliberate workaround for its one real same-day-rerun scenario (`skip_if_complete`, which refuses to re-run an already-OK day rather than relying on content-level dedup) -- documented in the code's own `resolved_generated_at` comment block, added by an earlier phase (`quick-260909-ubs`).

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] A second, independent source of flakiness in `test_rerun_with_identical_content_makes_no_commit`, found live during Task 3's verification sweep**
- **Found during:** Task 3, running the wave-merge sweep repeatedly to record pass/fail counts as instructed -- the target test failed intermittently (~1 in 3-4 runs) even after Task 1 and Task 2's fix was verified correct and complete.
- **Issue:** `render_brief` embeds `generated_at` into the brief markdown at second resolution (`isoformat(timespec="seconds")`). `run_date()` computes `resolved_generated_at = generated_at or dt.datetime.now(JAKARTA_TZ)` per call when the caller omits it. The test's two `run_date()` calls both omit it, so each captures a fresh, independent wall-clock timestamp. When the two calls straddle a real second boundary, the brief body genuinely differs by that one field, `_commit_brief`'s own (unmodified, correct) `git diff --cached --quiet` check correctly detects a real change, and a genuinely new `brief(BRIEF-01)` commit lands -- with a commit_sha that legitimately differs from the first run's, defeating the run-log-level suppression this plan built (which was working correctly; the row it was comparing was itself just carrying a real, new, correct commit_sha).
- **Diagnosis method:** Added temporary debug-print instrumentation to `_persist_run_log` (removed before any commit), ran the failing test in a loop, and found the invariant `prior_committed.commit_sha == effective_row.commit_sha` broke specifically when `effective_row.commit_sha` was a genuinely new sha (not `None`, so no carry-forward was even attempted) -- proving the divergence was upstream of anything Task 1/2 touched, in `_commit_brief` itself, which in turn led to the `generated_at` embedding.
- **Fix:** Pinned both `run_date()` calls in the test to the same explicit `generated_at=dt.datetime.combine(DAY, dt.time(20, 0), tzinfo=de.JAKARTA_TZ)`, holding the clock still exactly as the test already holds `day` still, isolating the variable the test's name and docstring actually claim to prove (business-content idempotency) from wall-clock drift. Documented in the test's own docstring, including why this is a pre-existing, already-documented production limitation (not a new defect) with a different, deliberate production workaround (`skip_if_complete`).
- **Files modified:** `engine/tests/test_daily_engine.py` (test-only; no production code changed for this issue)
- **Verification:** 15/15 consecutive isolated runs passed after the fix (0/8 to 2/3 failure rate before it, on the same machine); three repeated full-file and full-sweep runs all green afterward.

### Out-of-Scope Items Logged, Not Fixed

**2. [Scope boundary] Two pre-existing failures in `engine/tests/test_brief_load.py`, found during Task 3's CI `daily-engine` job command-set sweep**
- **Found during:** Task 3, running the exact CI `daily-engine` job command set as instructed.
- **Issue:** `test_market_context_computes_ihsg_change_pct` and `test_load_brief_inputs_raises_on_non_trading_day` both raise `engine.etl.calendar.CalendarRangeError: 2026-06-15 is outside the loaded range 2025-11-28..2026-06-14` -- the `trading_days` view (a plain view over `index_daily WHERE index_code = 'COMPOSITE'`) reports a range one day short of what the test's own seeding helper writes.
- **Confirmed pre-existing and unrelated:** `engine/tests/test_brief_load.py` is byte-identical to the plan-12-03 base commit; neither it nor `engine/etl/calendar.py` is in this plan's `files_modified` list or was read/edited by any of its three tasks; the two failures reproduce identically when run in complete isolation from every other test in the suite. With these two tests excluded, the rest of the CI `daily-engine` job command set passes clean (239 passed, 0 failed).
- **Action:** Logged to `.planning/phases/12-ledger-write-safety-grading-fix/deferred-items.md` per the executor's scope-boundary rule rather than fixed -- root cause not diagnosed beyond "the `trading_days` view under-reports by one day relative to the seeded fixture," worth a dedicated `/gsd-debug` session before any future phase touches `engine/etl/calendar.py` or `engine/brief/load.py`.
- **Files modified:** None (informational; new file `deferred-items.md` created)

### Environment Notes (non-functional)

**3. [Environment] `.env` did not exist in this fresh worktree; created from the same non-secret dev-only template used by 12-01/12-02**
- Same pattern as both prior Phase 12 plans: copied the main checkout's gitignored `.env` (Docker-local Postgres `devpassword123`, no real credentials) into this worktree so `--run-integration` tests could run; confirmed gitignored throughout (`git check-ignore -v .env`), never staged or committed.

**4. [Environment] Recurring stray modifications to real-repo files during `--run-integration` runs, matching 12-02's own "Issues Encountered" note verbatim**
- **Found during:** Task 3's verification runs (recurred on every full-sweep run).
- **Issue:** `ledger/run_log.jsonl`, `reports/daily/2026-06-15.md`, `reports/scorecard.md`, and `reports/status.md` -- real, tracked repository files, not scratch-fixture files -- appear modified after running the integration suite. Root-caused one step further than 12-02's note: one seeded row shows `"errors":["commit: [Errno 17] File exists: '.../.git'"]`, indicating some test path defaults `repo_root` to the real worktree and attempts a git operation that trips on this worktree's `.git` being a file rather than a directory (a worktree-specific artifact, not a bug in this plan's own code). The specific offending test/call site was not pinned down (out of scope per the scope-boundary rule and the fix-attempt-limit guidance) -- none of this plan's own test additions or edits reference `REAL_REPO_ROOT` as a `repo_root` argument.
- **Fix:** None needed for correctness -- confirmed via `git diff --name-only` that none of this plan's three commits touch any of these four files. Discarded individually via `git checkout -- <path>` per file before each commit and before the final SUMMARY, per the destructive-git-operations rule (never a blanket reset/clean).
- **Files modified:** None (informational only; the four files were restored to their committed state, not altered)

---

**Total deviations:** 1 functional Rule-1 auto-fix (the `generated_at` wall-clock-drift flake, test-only); 1 scope-boundary item logged to `deferred-items.md` rather than fixed; 2 informational environment notes, both matching precedent already established by 12-01/12-02. No production behavior changed beyond the plan's exact prescription in Tasks 1 and 2.

## Issues Encountered

Covered above under Deviations. No unresolved blockers.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- ROADMAP Phase 12 success criterion 3 is satisfied: `test_rerun_with_identical_content_makes_no_commit` passes live and deterministically (15/15 consecutive runs, three repeated full-sweep runs), and the cause is recorded both here and in the test's own docstring as a real duplicate-commit bug, not test-state leakage.
- The OPS-03 fix lives entirely in production code (`scripts/daily_engine.py`, `engine/ledger/run_log_store.py`, `engine/schema/run_log.py`) -- `git diff` for `engine/tests/test_daily_engine.py` shows zero deleted or weakened assertion lines.
- Plan 12-01's invariants survive unchanged: `grep -c 'with journal_lock(repo_root):' scripts/daily_engine.py` = 3, `grep -c '"commit", "-m"' scripts/daily_engine.py` = 2.
- All four Phase 12 requirement IDs are now proven by an automated command: JRNL-02 (12-01), LEDGER-04 + LEDGER-05 (12-02), OPS-03 (this plan).
- One residual, pre-existing, out-of-scope item is on record (`deferred-items.md`): two `test_brief_load.py` failures unrelated to Phase 12, worth a dedicated `/gsd-debug` session before any future phase touches `engine/etl/calendar.py` or `engine/brief/load.py`.
- D-01 remains formally un-signed-off by the operator (adopted from research recommendation, no `/gsd-discuss-phase` session ran for Phase 12) -- flagged here per the plan's own `<output>` instruction for visibility at the next appropriate checkpoint.

---
*Phase: 12-ledger-write-safety-grading-fix*
*Completed: 2026-09-10*

## Self-Check: PASSED

- FOUND: engine/schema/run_log.py
- FOUND: engine/ledger/run_log_store.py
- FOUND: engine/tests/test_run_log_store.py
- FOUND: scripts/daily_engine.py
- FOUND: engine/tests/test_daily_engine.py
- FOUND: .planning/phases/12-ledger-write-safety-grading-fix/deferred-items.md
- FOUND: .planning/phases/12-ledger-write-safety-grading-fix/12-03-SUMMARY.md
- FOUND: 2a18feb (Task 1 commit, in git log)
- FOUND: 9305459 (Task 2 commit, in git log)
- FOUND: 059694a (Task 3 commit, in git log)
