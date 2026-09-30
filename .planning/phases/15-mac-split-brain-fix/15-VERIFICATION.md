---
phase: 15-mac-split-brain-fix
verified: 2026-09-30T00:00:00Z
status: human_needed
score: 4/4 must-haves verified
overrides_applied: 0
human_verification:
  - test: "Run the Postgres-dependent tests with IDX_POSTGRES_TEST_DSN set (test_journal_lock_retrofit.py lock-retrofit tests and the --run-integration tests in test_daily_engine.py)"
    expected: "All pass with no skips; Plan 15-04's 'no skipped tests' criterion is only met when they run"
    why_human: "They skip here without a live Postgres, so they cannot be checked in this environment"
  - test: "Decide whether WR-01 (record_override does not catch CalledProcessError from a failed fetch) must be fixed before phase close"
    expected: "An offline `record_override` prints a clean 'recorded but NOT committed' message and exits 1. Today it raises a traceback and leaves the appended entry on disk, so is_duplicate blocks a plain rerun."
    why_human: "This is a scope call on a warning-level defect at the edge of success criterion 3"
---

# Phase 15: Mac split-brain fix. Verification Report

**Phase Goal:** The Mac's own commit paths (`daily_engine.py`, `record_override.py`) move onto the same CAS-checked write discipline `idx-journal` uses, so a second remote writer cannot silently diverge the Mac's local history from `origin/main`.
**Status:** human_needed. All 4 success criteria hold in code and tests. Two human items remain, listed above.
**Re-verification:** No (initial verification)

## Observable Truths (ROADMAP success criteria)

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | `JournalBackend` protocol and `LocalCloneBackend` exist. `GraphQLBackend` is not part of this phase. | VERIFIED | `engine/journal/backend.py` (272 lines) defines the `JournalBackend(Protocol)` with `read_head`, `read_file` and `commit`, plus `LocalCloneBackend`. It also defines `FileChange` and the `JournalDiverged`, `PushRolledBack` and `RollbackRefused` errors. There is no GraphQL code. |
| 2 | `_commit_brief`, `_persist_run_log`, `_write_graded` and `record_override` all commit through `JournalBackend`, with a fetch and fast-forward check against origin/main right before each commit. | VERIFIED | Each of the four call sites uses `_journal_backend(...)`, then `read_head`, then `backend.commit(expected_head=...)`. These are `scripts/daily_engine.py` lines ~522, ~925, ~1064 and `scripts/record_override.py` line 164. In `commit()`, `_fetch()` runs before the lock. Inside the lock it re-checks `HEAD == expected_head` and that `origin/main` is an ancestor of HEAD, else raises `CASConflict`. No raw `git commit` remains in either script. |
| 3 | A push failure is a hard stop. The commit is un-landed and retried next run, not left as a standing local commit. | VERIFIED (with caveat WR-01) | `commit()` pushes outside the lock. On failure it re-checks `_landed`, then `_rollback` does `reset --mixed full^` and raises `PushRolledBack`. If another writer moved HEAD it raises `RollbackRefused` and never resets `--hard`. `test_push_rejected_run_commits_nothing_that_stands` and `test_next_run_after_rollback_lands_exactly_once` pass. The daily_engine steps surface the failure through `step()` and the run-log row reports `committed=False`. |
| 4 | A deliberately reproduced concurrent write to a shared file from two Mac-side callers is serialized. | VERIFIED | `engine/tests/test_split_brain.py` has `test_same_clone_two_process_race_serializes`, `test_mac_vs_remote_writer_race_never_diverges`, and a control test showing the old commit shape diverges. It also has fast-forward and diverged-clone tests. All ran and passed. |

**Score:** 4/4

## Requirements Coverage

| Requirement | Plans | Status | Evidence |
|-------------|-------|--------|----------|
| JRNL-08 | 15-01 | SATISFIED | Protocol and `LocalCloneBackend` exist. `GraphQLBackend` stays under JRNL-11 (Phase 16), as the requirement text says. |
| JRNL-09 | 15-02, 15-03, 15-04, 15-05 | SATISFIED | All four commit paths route through the backend (criterion 2). |

Both IDs appear in PLAN frontmatter and REQUIREMENTS.md. There are no orphaned requirements; the traceability table maps only JRNL-08 and JRNL-09 to Phase 15. The REQUIREMENTS.md checkboxes and status still read Pending, so the orchestrator should tick them.

## Behavioral Spot-Checks

| Check | Result |
|-------|--------|
| pytest on test_journal_backend, test_split_brain, test_daily_engine, test_daily_engine_idempotent, test_record_override and test_ledger_store | All pass. 30 tests are skipped: they need `--run-integration` and a live Postgres. |
| Full suite | Only the known test_phase9_coverage.py failures. They fail the same way on base commit 7da065a, per the orchestration context; I did not re-run them there. |

## Code Review Warnings vs Success Criteria

- **WR-01 (record_override, failed fetch):** This is a failure of `_fetch`, not of the push. The push-failure path is handled: `PushRolledBack` is caught. But an offline `record_override` gives a traceback, and the appended entry stays on disk uncommitted. `is_duplicate` then blocks a plain rerun, which weakens the "retried next run" wording for this one script. Nothing lands, nothing diverges, and the failure is loud. It does not fail criterion 3, but it should be fixed. It is a small change: catch `CalledProcessError`.
- **WR-02 (`_ledger_rows_at_head` outside `step()`):** It can abort a day with no brief when the ledger is malformed. This does not touch criterion 3; it is a robustness regression against the module's "brief always written" guarantee.
- **WR-03 (`read_file` returns None for any git failure):** Errors can pass as a new file, giving an empty ledger or a misleading KeyError. It does not affect push or rollback semantics. Because it hides real errors, fix it soon.
- **WR-04:** `graded_count` in the run log overstates grades when the ledger write was rolled back. This is a data-accuracy problem in the run log, not a commit-discipline problem.
- **WR-05:** The dry run reads from the cwd instead of `repo_root`. This only affects the dry run.
- IN-01 to IN-04 are non-blocking. IN-02 is worth noting: the CAS-less `write_graded_fields` and `append_prediction` are still importable.

None of WR-01 to WR-05 undermines a success criterion. I recommend a gap-closure pass or a follow-up for WR-01 to WR-04.

## Anti-Patterns

- `_push` still runs as a trailing catch-all `git push origin` in `run_date`. It is documented as intentional (idx-journal's writers stay push-tolerant until Phase 16, D-02). It does not create a standing Mac-side commit, because the backend rolls back its own commits on push failure.
- No stubs or TODO blockers found in the reviewed files.

## Gaps Summary

There are no blocking gaps. The phase goal is achieved in code and tests. The two human items are the skipped Postgres-dependent tests and the WR-01 scope decision.

_Verifier: Claude (gsd-verifier)_
