---
phase: 15-mac-split-brain-fix
plan: 02
subsystem: ledger
tags: [ledger, tdd, journal-backend, pure-functions]
requires: []
provides:
  - "parse_predictions(text, *, source) pure ledger parser"
  - "render_graded_fields(text, updates, *, source) pure grading renderer"
affects: [15-03]
tech-stack:
  added: []
  patterns: ["pure text core + thin Path wrapper"]
key-files:
  created: []
  modified:
    - engine/ledger/store.py
    - engine/tests/test_ledger_store.py
key-decisions:
  - "Pure cores keep identical validation/messages; only the path in messages becomes `source`"
requirements-completed: [JRNL-09]
duration: 10min
completed: 2026-09-30
---

# Phase 15 Plan 02: Pure ledger parse/render cores Summary

`engine/ledger/store.py` now exposes `parse_predictions` and `render_graded_fields` as filesystem-free text-in/text-out functions, with `read_predictions` and `write_graded_fields` reduced to thin wrappers of unchanged behaviour, so plan 15-03 can grade from HEAD content via JournalBackend.

## Tasks
1. RED: 9 new tests (commit 19666fc), failing with ImportError.
2. GREEN: implementation (see git log, `feat(15-02)` commit); all tests in test_ledger_store.py, test_ledger.py, test_grader.py pass; ruff and mypy clean.

## Deviations from Plan
None - plan executed exactly as written. (Worktree base was corrected via the prescribed reset before starting.)

## Known Stubs
None.

## Self-Check: PASSED
