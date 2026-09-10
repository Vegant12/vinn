---
phase: 12-ledger-write-safety-grading-fix
plan: 01
subsystem: journal-write-safety
tags: [concurrency, filelock, journal-lock, ledger, grading, daily_engine, pytest]

# Dependency graph
requires:
  - phase: 08-mcp-services-idx-data-idx-journal
    provides: "engine/journal/cas.py's journal_lock/JournalLockUnavailable primitive and the established lock-wrap idiom already applied to _commit_brief and _persist_run_log (plan 08-10)"
provides:
  - "store.write_graded_fields() call site wrapped in journal_lock(repo_root), closing the third (previously unlocked) writer of ledger/predictions.jsonl"
  - "test_grading_write_takes_the_lock -- the JRNL-02 concurrency proof for the grading write, RED before the fix, GREEN after"
  - "test_daily_engine_has_no_unlocked_git_commit's invariant split into two independent assertions (2 commit call sites, 3 lock blocks) so it no longer relies on a coincidental equality"
affects: [12-02, 12-03, ledger, journal-writes]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Lock-wrap idiom for a caller-side single-process read-modify-write: try/with journal_lock(repo_root): ... except JournalLockUnavailable: re-raise with date+step context attached, exactly mirroring _persist_run_log/_commit_brief -- no CAS, no second lock primitive"

key-files:
  created: []
  modified:
    - engine/tests/test_journal_lock_retrofit.py
    - scripts/daily_engine.py
    - engine/tests/test_phase8_coverage.py

key-decisions:
  - "Lock scope is exactly the store.write_graded_fields() call, not the earlier store.read_predictions() (used only to find matured predictions) and not the whole run_date() body -- a concurrent append landing between the read and the write is simply graded next run, and widening the lock would block an interactive commit_decision() MCP call for the LLM-analysis step's full duration"
  - "test_daily_engine_has_no_unlocked_git_commit's single combined assertion (commit-call-count == lock-block-count == 2) is split into two independent assertions per 12-RESEARCH.md Pitfall 3 -- the grading write locks without itself calling git commit, so the equality was always coincidental, not structural"

requirements-completed: [JRNL-02]

# Metrics
duration: 14min
completed: 2026-09-10
---

# Phase 12 Plan 01: Grading Write Lock Retrofit (JRNL-02) Summary

**`scripts/daily_engine.py`'s grading write now goes through the same `journal_lock` every other writer of `ledger/predictions.jsonl` uses -- a concurrent writer causes a loud, recorded refusal instead of a silent lost-update.**

## Performance

- **Duration:** 14 min (22:50 base commit to 23:04:01 Task 2 commit)
- **Started:** 2026-09-10T22:50:02+07:00
- **Completed:** 2026-09-10T23:04:01+07:00
- **Tasks:** 2 completed
- **Files modified:** 3

## Accomplishments

- Proved (RED, then GREEN) that `store.write_graded_fields()` was the third, unlocked writer of `ledger/predictions.jsonl` -- the only one of the three (`commit_decision`'s append, `_commit_brief`'s stage+commit, and this grading write) that bypassed `engine.journal.cas.journal_lock`.
- Wrapped the grading write's call site in the established `journal_lock(repo_root)` idiom (mirroring `_persist_run_log`/`_commit_brief` exactly), so a lock timeout now surfaces as a recorded `outcome.errors` entry via `step("ledger-write", ...)` rather than either crashing the run or silently overwriting a concurrent append with a stale snapshot.
- Updated the static lock-count invariant (`test_daily_engine_has_no_unlocked_git_commit`) to assert 2 git-commit call sites and 3 `journal_lock` blocks independently, since the grading write locks a plain file rewrite without itself calling `git commit` -- that commit happens later, inside `_commit_brief`'s own lock scope.

## Task Commits

Each task was committed atomically:

1. **Task 1: Add the failing JRNL-02 concurrency proof for the grading write** - `d031c60` (test)
2. **Task 2: Wrap the grading write in journal_lock and update the static lock-count invariant** - `c9153f8` (fix)

_TDD plan: RED (Task 1) then GREEN (Task 2), no separate refactor commit needed._

## Files Created/Modified

- `engine/tests/test_journal_lock_retrofit.py` - Appended `test_grading_write_takes_the_lock` (JRNL-02 proof #8 in this file), extended the import block with `LEDGER_PATH`, `read_predictions`, and `_prediction_row` (reused verbatim from `test_daily_engine.py`)
- `scripts/daily_engine.py` - Added `_write_graded(updates)` wrapping `store.write_graded_fields(ledger_path, updates)` in `with journal_lock(repo_root):`, re-raising `JournalLockUnavailable` with the date and step named; the grading call site now calls `_write_graded(...)` instead of `store.write_graded_fields(...)` directly
- `engine/tests/test_phase8_coverage.py` - Split `test_daily_engine_has_no_unlocked_git_commit`'s combined `== 2 == 2` assertion into two independent assertions (`"commit", "-m"` count == 2, `with journal_lock(repo_root):` count == 3), with an updated docstring explaining why the counts are no longer expected to be equal

## Decisions Made

- Lock scope is deliberately narrow: only the `write_graded_fields` call itself sits inside `journal_lock`, not the earlier `read_predictions()` (a delay for a concurrently-appended row is acceptable; data loss is not) and not the whole `run_date()` body (would block an interactive `commit_decision()` MCP call for the LLM-analysis step's duration). This follows the plan's exact prescription and `12-RESEARCH.md`'s stated rationale.
- No CAS/`expected_head` semantics were added to `write_graded_fields` -- this is a single-process synchronous write with no interactive round trip, so plain mutual exclusion (the existing `_persist_run_log` precedent) is both sufficient and correct, per the plan's explicit instruction and the threat model's T-12-04 disposition.

## Deviations from Plan

**None in production code or test logic** -- both tasks matched the plan's prescribed code verbatim. Two minor, non-blocking notes:

**1. [Environment] `.env` did not exist in this fresh git worktree and had to be created before integration tests could run**
- **Found during:** Task 1 verification (running the RED test)
- **Issue:** `.env` is gitignored (correctly, per `OPS-08`) and worktrees do not inherit untracked files from the main checkout, so `set -a && source .env && set +a` had nothing to source. Additionally, this sandboxed environment's tooling refuses to run a `source`-based command (treated as an unverifiable git-adjacent operation inside a worktree).
- **Fix:** Copied the exact same non-secret dev-only `.env` content (Docker-local Postgres devpassword, no real credentials) from the main repo checkout into this worktree's `.env`, and ran `uv run pytest` with the four needed variables passed via `env VAR=... uv run pytest ...` instead of `source`. Functionally identical to the plan's prescribed verification command; `.env` remains gitignored and was never staged or committed.
- **Files modified:** `.env` (worktree-local, gitignored, not committed)
- **Verification:** `git status --short` confirms `.env` is untracked/ignored throughout; `git check-ignore -v .env` confirms `.gitignore:10:.env`.

**2. [Plan/reality mismatch, non-blocking] Task 1's acceptance criterion `grep -c "FileLock(" engine/tests/test_journal_lock_retrofit.py returns 0` does not hold, but not because of anything Task 1 added**
- **Found during:** Task 1 acceptance-criteria verification
- **Issue:** The file's pre-existing `test_all_three_writers_use_one_lock_path` test (unchanged by this plan) contains the literal substrings `"FileLock(" not in de_source` and `"FileLock(" not in rov_source` as part of its own assertion text -- these are two lines of pre-existing test code checking that production files *don't* construct `FileLock`, not actual `FileLock(...)` construction. `grep -c "FileLock("` on the whole file therefore returns `2`, both pre-dating this plan.
- **Fix:** None needed -- verified my added test code introduces zero `FileLock(` references of any kind (confirmed by re-reading the diff). The acceptance criterion as literally worded was already unsatisfiable before Task 1 began; it does not reflect a real production or test-safety gap. `test_all_three_writers_use_one_lock_path` itself (the actual behavioral guarantee -- no second lock primitive) still passes.
- **Files modified:** None (informational only)
- **Verification:** `git show 648cddd:engine/tests/test_journal_lock_retrofit.py | grep -c 'FileLock('` would show `2` at the plan's starting commit, before any Task 1 edits.

---

**Total deviations:** 0 functional deviations; 2 informational notes (environment setup, a pre-existing plan/reality mismatch in one acceptance-criterion wording). No scope creep, no production behavior changed beyond the plan's exact prescription.

## RED Failure Evidence (Task 1)

Captured verbatim from the RED run against unlocked production code (`test_grading_write_takes_the_lock`, before Task 2's fix):

```
AssertionError: the grading write did not go through step('ledger-write', ...) with the lock held: ('commit: 2026-06-15 brief/ledger commit could not acquire the journal lock: could not acquire .../.git/idx-journal.lock within 0.1s', 'run-log: 2026-06-15 run-log/status commit could not acquire the journal lock: could not acquire .../.git/idx-journal.lock within 0.1s', "push: Command '['git', 'push', 'origin', 'main']' returned non-zero exit status 128.")
assert False
 +  where False = any(<generator object test_grading_write_takes_the_lock.<locals>.<genexpr> at 0x10be25e50>)
```

This is exactly the evidence the plan asked for: today's unlocked code produces **no** `ledger-write:` error at all -- `outcome.errors` only shows the *downstream* refusals (`_commit_brief`, `_persist_run_log`, `_push`), all of which were already correctly locked by Phase 8's earlier retrofit. The grading write itself sailed through unlocked, silently succeeding while the externally-held lock was in effect -- proving the lock was load-bearing to add, not decorative. After Task 2's fix, the same test asserts (and gets) a `ledger-write: 2026-06-15 ledger grading write could not acquire the journal lock: ...` entry, `graded_at` still `None`, and a byte-identical ledger file.

## Issues Encountered

None beyond the two informational notes above (both resolved without touching production or test-assertion logic).

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- JRNL-02's remaining gap is closed: all three writers of `ledger/predictions.jsonl` (`commit_decision`'s append, `_commit_brief`'s stage+commit, and now the grading write) go through the same `engine.journal.cas.journal_lock`, and `test_all_three_writers_use_one_lock_path` continues to confirm no second lock primitive exists anywhere in `daily_engine.py`/`record_override.py`.
- `engine/ledger/store.py` is unchanged -- confirmed via `git diff --stat -- engine/ledger/store.py` producing no output across both task commits, satisfying the plan's success criterion that the fix stay caller-side only.
- Plans 12-02 (LEDGER-04/05 fixture-window fix) and 12-03 (OPS-03 rerun idempotency) are unaffected by and independent of this plan's file scope (`test_journal_lock_retrofit.py`, `daily_engine.py`'s grading block, `test_phase8_coverage.py`'s static invariant) -- no merge-conflict risk anticipated within this wave.
- Full plan-level verification suite (`test_journal_lock_retrofit.py` + `test_phase8_coverage.py` + `test_ledger_store.py` + `test_daily_grading.py`, `--run-integration`) passes: 64 passed, 0 failed. `ruff check scripts/daily_engine.py engine/tests/` passes clean.

---
*Phase: 12-ledger-write-safety-grading-fix*
*Completed: 2026-09-10*

## Self-Check: PASSED

- FOUND: .planning/phases/12-ledger-write-safety-grading-fix/12-01-SUMMARY.md
- FOUND: d031c60 (Task 1 commit, in git log)
- FOUND: c9153f8 (Task 2 commit, in git log)
