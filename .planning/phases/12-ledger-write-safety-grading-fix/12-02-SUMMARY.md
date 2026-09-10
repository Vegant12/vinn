---
phase: 12-ledger-write-safety-grading-fix
plan: 02
subsystem: testing
tags: [pytest, ledger-grading, git-commit-contract, postgres, integration-test]

# Dependency graph
requires:
  - phase: 08-mcp-services-idx-data-idx-journal
    provides: "JRNL-02 two-commit run_date contract (ops(OPS-02) + brief(BRIEF-01)), corrected in test_journal_lock_retrofit.py by plan 08-10"
  - phase: 09-analysis-pipeline
    provides: "the daily_repo fixture and _prediction_row/_calendar_dates test scaffolding this plan edits"
provides:
  - "LEDGER-04 provably true: a matured prediction is graded live, only the six graded fields change"
  - "LEDGER-05 provably true: reports/scorecard.md shows the graded count after a live run"
  - "test_daily_engine.py has exactly one remaining red test (test_rerun_with_identical_content_makes_no_commit), explicitly owned by plan 12-03"
affects: [12-03-fixture-window-and-rerun-idempotency]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Test-data-only fix for a grading-benchmark-lookup false negative: move made_at inside the fixture's seeded index_daily window instead of widening the fixture or touching production grading code"
    - "Punch an explicit interior calendar hole (DELETE FROM index_daily WHERE ts = ...) to test a genuine non-trading-day skip, rather than relying on a fixture boundary that was never actually a hole"

key-files:
  created: []
  modified:
    - engine/tests/test_daily_engine.py

key-decisions:
  - "made_at moved from DAY-365 to DAY-180 (single line + explanatory comment) rather than widening daily_repo's 200-day fixture window, per ROADMAP Phase 12 success criterion 2's explicit prohibition"
  - "engine/ledger/grading.py and engine/compute/grader.py left untouched -- 12-RESEARCH.md Pitfall 1 confirmed the production code is correct and the defect was entirely in test data"
  - "Task 2's two test corrections (quiet-day commit count, non-trading-date skip) committed separately from Task 1 with an explicit 'no requirement ID' marker in the subject line, per 12-RESEARCH.md Open Question 2's recommendation -- included for verification hygiene, not counted against LEDGER-04/05"

requirements-completed: [LEDGER-04, LEDGER-05]

# Metrics
duration: ~20min
completed: 2026-09-10
---

# Phase 12 Plan 02: Ledger Grading Fixture Fix Summary

**Moved a prediction ledger test's `made_at` from 365 to 180 days before maturity so it falls inside the daily_repo fixture's seeded 200-day benchmark-price window, proving LEDGER-04/LEDGER-05 live without touching production grading code; also corrected two scope-adjacent tests whose assertions were stale against the real two-commit `run_date` contract and the real trading-day-hole semantics.**

## Performance

- **Duration:** ~20 min
- **Completed:** 2026-09-10T16:05:00Z
- **Tasks:** 2
- **Files modified:** 1 (`engine/tests/test_daily_engine.py`, across 2 commits)

## Accomplishments

- LEDGER-04 and LEDGER-05 both proven true in a live integration run: `test_ledger04_grades_a_matured_prediction_and_the_scorecard_reflects_it` passes with `outcome.graded == 1`, only the six graded fields (`graded_at`, `outcome_px`, `raw_return`, `bench_return`, `alpha`, `hit`) changed on the ledger row, and `reports/scorecard.md` renders `| Graded (matured) | 1 |`.
- Root cause confirmed and fixed at the source: the test built a prediction with `made_at = DAY - 365 days`, outside the `daily_repo` fixture's seeded `index_daily` window (`_calendar_dates(DAY, 200)` = 2025-11-28 .. 2026-06-15). `grading.MAX_PRICE_LOOKBACK_DAYS = 10` correctly found no benchmark row and `grade_matured` correctly returned a `SkippedGrade` per its documented D-11 contract -- `outcome.graded == 0` was a test-data defect, never a grading-code bug. No fixture widening, no change to `engine/ledger/grading.py` or `engine/compute/grader.py`.
- Two scope-adjacent tests in the same file, root-caused live in the same research session (12-RESEARCH.md), were also corrected so the file's own verification run has no unexplained red: `test_quiet_day_writes_brief_and_scorecard_and_makes_one_commit` now asserts the real two-commit `run_date` contract (`ops(OPS-02)` then `brief(BRIEF-01)`), and `test_non_trading_date_is_a_clean_skip` now punches a genuine interior calendar hole and asserts the skip path's real one-commit behavior.
- `engine/tests/test_daily_engine.py` full suite run live: 34 passed, 1 failed (`test_rerun_with_identical_content_makes_no_commit`, explicitly plan 12-03's target and expected to remain red per this plan's own `<verification>` block).
- Sibling ledger/grading test suites (`test_daily_grading.py`, `test_ledger_store.py`, `test_scorecard.py`, `test_ledger_coverage.py`) run live: 90 passed, confirming no regression.

## Task Commits

Each task was committed atomically:

1. **Task 1: LEDGER-04/LEDGER-05 -- move the seeded prediction's made_at inside the fixture's window** - `0253b5d` (fix)
2. **Task 2 (SCOPE-ADJACENT, no requirement ID): correct the two remaining red tests in the same file** - `93ea15a` (test)

**Plan metadata:** (this commit, SUMMARY.md only -- STATE.md/ROADMAP.md owned by the orchestrator)

## Files Created/Modified

- `engine/tests/test_daily_engine.py` - Task 1: `made_at` for the LEDGER-04 test moved from `DAY - 365` to `DAY - 180` days with an explanatory comment. Task 2: `test_quiet_day_writes_brief_and_scorecard_and_makes_one_commit` corrected to assert `before + 2` commits, ordered `ops(OPS-02)` then `brief(BRIEF-01)` subjects, and inspect `HEAD~1` for the brief's file list; `test_non_trading_date_is_a_clean_skip` rewritten to delete the interior `2026-01-01` `COMPOSITE` row explicitly and assert the real `before + 1` skip-commit contract.

## Decisions Made

- Kept the explicitly-forbidden fixture-widening and grading-code-edit paths off the table (ROADMAP criterion 2 and 12-RESEARCH.md Pitfall 1), confirmed by the acceptance-criteria greps: `_calendar_dates(DAY, 200)` still defines the fixture at its one original call site (line 301), and `git diff` against `engine/ledger/grading.py`/`engine/compute/grader.py` across both commits is empty.
- Task 2's two corrections were committed separately from Task 1, with the commit subject explicitly stating "no requirement ID", so a later audit can distinguish the two requirement-mapped LEDGER-04/05 commits (`0253b5d`) from the scope-adjacent test-hygiene commit (`93ea15a`) without re-reading diffs.
- LEDGER-05's verification ceiling stays at "live integration test against real Postgres and a real scratch git repo" per 12-RESEARCH.md Open Question 3 -- seeding a synthetic short-horizon prediction into the real production ledger was explicitly rejected as it would corrupt the scorecard's own decision-quality record (production's earliest real `matures_at` is 2026-12-19).

## Deviations from Plan

None from the plan's own instructions -- both tasks were implemented exactly as the `<action>` blocks specified, verbatim comment/docstring text included.

Two acceptance-criteria greps in the plan text return counts that differ from what the plan's own literal wording states, because the plan's own prescribed replacement text quotes the exact strings the greps are checking for:

- Task 1's acceptance criterion `grep -c "_calendar_dates(DAY, 200)" ... returns 1` actually returns `2` -- the second occurrence is inside the explanatory comment the plan itself specifies verbatim for the `made_at` line, which references `_calendar_dates(DAY, 200)` by name. The fixture definition itself (line 301) is still the only place `_calendar_dates(DAY, 200)` is *called*; the comment reference does not touch the fixture. Not a defect -- a property of the plan's own prescribed comment text.
- Task 2's acceptance criterion `grep -c "never inserted into index_daily" ... returns 0` actually returns `1` -- the plan's own prescribed docstring for `test_non_trading_date_is_a_clean_skip` deliberately quotes the old (wrong) comment verbatim ("the old comment ('never inserted into index_daily') was wrong about its own fixture") as part of explaining the correction. The actual buggy *comment* that asserted the false premise as fact is gone; only a quoted reference to it, inside an explanation of why it was wrong, remains.

Both are cosmetic grep-count mismatches against the plan's own prescribed text, not functional gaps -- the functional acceptance criteria (test pass counts, diff scope, ruff, commit subject markers) all passed exactly as specified.

## Issues Encountered

While running the full `test_daily_engine.py --run-integration` suite (35 tests) for the plan-level `<verification>` block, four unrelated tracked files in this worktree (`ledger/run_log.jsonl`, `reports/daily/2026-06-15.md`, `reports/scorecard.md`, `reports/status.md`) appeared as working-tree modifications with a timestamp coinciding with the test run window. Every `run_date(...)` call site in `test_daily_engine.py` was checked and confirmed to pass `repo_root=daily_repo` (the scratch git fixture, not the real worktree), and `scripts/daily_engine.py`'s only top-level side effect is properly guarded by `if __name__ == "__main__":` -- so this plan's own test code is not the cause. Neither of this plan's two commits touches any of those four files (confirmed via `git diff --name-only` per commit). The stray changes were discarded individually via `git checkout -- <path>` per file (never a blanket reset/clean, per the destructive-git-operations rule) before the final SUMMARY commit, restoring a clean working tree. Root cause not further investigated -- out of this plan's scope.

## User Setup Required

None - no external service configuration required. (A local `.env` was created in this worktree, copied from the repo's gitignored `.env`, solely to run the plan's live-Postgres verification commands; it is gitignored and not part of any commit.)

## Next Phase Readiness

- `engine/tests/test_daily_engine.py` is ready for plan 12-03: exactly one red test remains (`test_rerun_with_identical_content_makes_no_commit`), confirmed live and matching this plan's own `<verification>` block's stated expectation.
- LEDGER-04 and LEDGER-05 are closed; ROADMAP Phase 12 success criteria 2 and 4 are both satisfied with live evidence (see Accomplishments).
- No blockers for 12-03.

---
*Phase: 12-ledger-write-safety-grading-fix*
*Completed: 2026-09-10*

## Self-Check: PASSED

- FOUND: engine/tests/test_daily_engine.py
- FOUND: commit 0253b5d (Task 1)
- FOUND: commit 93ea15a (Task 2)
- FOUND: .planning/phases/12-ledger-write-safety-grading-fix/12-02-SUMMARY.md
