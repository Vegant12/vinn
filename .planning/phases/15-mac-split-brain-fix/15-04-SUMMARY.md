---
phase: 15-mac-split-brain-fix
plan: 04
subsystem: journal
tags: [journal-backend, record-override, cas, git-push, rollback]
requires: ["15-01", "15-03"]
provides:
  - record_override.commit_entry routed through LocalCloneBackend
  - operator-readable failure branches (push rolled back, clone not aligned)
affects: [scripts/record_override.py]
key-files:
  modified:
    - scripts/record_override.py
    - engine/tests/test_record_override.py
    - engine/tests/test_journal_lock_retrofit.py
    - engine/tests/test_phase8_coverage.py
requirements-completed: [JRNL-09]
completed: 2026-09-30
---

# Phase 15 Plan 04: record_override via JournalBackend Summary

record_override.py's commit_entry now commits `ledger/overrides.jsonl` through `LocalCloneBackend` (read_head, then commit with fetch-and-fast-forward, path-limited commit, push, rollback on failure), and main() maps each backend refusal to an on-disk-but-NOT-committed operator message.

## Behaviour change

Previously record_override committed locally and relied on the next daily_engine run to push. It now pushes immediately through the backend and exits 1 if it cannot (rolled back locally; the line stays in overrides.jsonl for manual commit).

## Tasks

1. Task 1 (TDD): RED `1386d63`, GREEN `3104a85`. Removed duplicate `git()` helper and `subprocess` import; added `_journal_backend`; added `PushRolledBack` and `(CASConflict, JournalDiverged, RollbackRefused)` branches after the unchanged lock-unavailable message. `_prepare_store` now wires a real origin; four new tests (origin receives commit, pre-receive hook failure, diverged clone, returned sha).
2. Task 2: structural tests retargeted (commit below in git log, "retarget record_override structural lock tests"): lock-held test wires an origin; one-lock-path test asserts `LocalCloneBackend` and no raw `"git", "commit"`; phase8 coverage accepts backend import for record_override.

## Deviations from Plan

- Worktree base was not the expected commit; hard-reset to 46bdb59 per the branch check before starting.
- No code deviations.

## Deferred Issues

- `engine/tests/test_phase9_coverage.py::test_every_pipe_requirement_is_claimed_by_a_plan` and `test_every_validation_md_test_file_exists` fail in this worktree because `.planning/phases/09-analysis-pipeline/09-VALIDATION.md` (and related planning files) are absent. Unrelated to this plan, pre-existing.
- `test_journal_lock_retrofit.py --run-integration` exits 0 but five Postgres-dependent tests SKIP because `IDX_POSTGRES_TEST_DSN` is unset in this environment. The acceptance criterion "no SKIPPED tests" could not be met here; the record_override lock test itself (not DSN-gated) ran and passed. Re-run with a DSN to confirm.

## Threat mitigations

T-15-15: success message printed only after backend.commit returns. T-15-16: path-limited commit in the backend.

## Self-Check: PASSED

Commits 1386d63, 3104a85 and the Task 2 test commit exist; test_record_override.py 42 passed; ruff clean.
