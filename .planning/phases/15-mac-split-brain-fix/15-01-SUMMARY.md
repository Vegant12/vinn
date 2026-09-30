---
phase: 15-mac-split-brain-fix
plan: 01
subsystem: journal
tags: [git, cas, split-brain, jrnl-08]
requires: []
provides:
  - "engine.journal.backend: FileChange, JournalBackend Protocol, LocalCloneBackend, JournalDiverged, PushRolledBack, RollbackRefused"
  - "conftest wire_origin / second_clone helpers"
affects: [15-03, 15-04, 16]
tech-stack:
  added: []
  patterns: ["fetch outside lock, ancestry check inside lock, push outside lock", "rollback via reset --mixed with landed re-check"]
key-files:
  created:
    - engine/journal/backend.py
    - engine/tests/test_journal_backend.py
  modified:
    - engine/tests/conftest.py
key-decisions:
  - "Fetch runs before the lock; origin's push rejection is the final CAS"
  - "Rollback uses --mixed only; optional restore_on_rollback restores just the commit's own paths"
requirements-completed: [JRNL-08]
duration: ~15min
completed: 2026-09-30
---

# Phase 15 Plan 01: JournalBackend + LocalCloneBackend Summary

JournalBackend Protocol and LocalCloneBackend implementing fetch-and-fast-forward CAS, D-01 rollback on push failure, and lost-response detection, proven against real bare remotes.

## Tasks
1. RED: wire_origin/second_clone helpers plus 20 test functions (23 cases) - 51386cc
2. GREEN: engine/journal/backend.py - e041e49

## Verification
- test_journal_backend.py, test_idx_journal_cas.py, test_no_force_push.py: 40 passed
- ruff clean on new/changed files; mypy clean on backend.py
- cas.py and writes.py untouched (D-02)

## Deviations from Plan
None in code. Worktree base was wrong at start and was reset to 7da065a per instructions.

`ruff check engine/` reports 4 pre-existing errors in engine/tests/test_cloud_run_deploy_scripts.py (out of scope, not fixed).

## TDD Gate Compliance
test(15-01) commit precedes feat(15-01) commit. Passed.

## Known Stubs
None.

## Self-Check: PASSED
