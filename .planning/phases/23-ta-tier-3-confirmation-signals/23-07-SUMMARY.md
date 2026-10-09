---
phase: 23-ta-tier-3-confirmation-signals
plan: 07
subsystem: ta-compute
tags: [ta, tier3, conflicts, confirmation]
requires: [23-03, 23-04, 23-05, 23-06]
provides:
  - engine/ta/conflicts.py (find_conflicts, CFL-01..CFL-08)
  - engine/ta/confirmation.py (confirmation_evidence assembler)
  - AST no-verdict scan and consumer scan in test_ta_confirmation_vocab.py
affects: [23-08]
key-files:
  created:
    - engine/ta/conflicts.py
    - engine/ta/confirmation.py
    - engine/tests/test_ta_conflicts.py
    - engine/tests/test_ta_confirmation.py
  modified:
    - engine/tests/test_ta_confirmation_vocab.py
metrics:
  tasks: 2
  files: 5
  completed: 2026-10-09
---

# Phase 23 Plan 07: Conflicts and confirmation assembler Summary

Named momentum-vs-structure conflicts (12-name closed vocabulary, vocabulary order, dated evidence) plus one assembler that composes Tier 3 evidence per timeframe, with mechanical scans proving nothing resolves conflicts into a direction.

## Commits

- 6e44de8: find_conflicts truth table and tests (Task 1)
- Task 2 commit: confirmation_evidence, test_ta_confirmation.py, vocab scans (see git log, "feat(23-07): confirmation_evidence assembler")

## Verification

test_ta_conflicts, test_ta_confirmation, test_ta_confirmation_vocab and test_ta_types pass; mypy strict and ruff clean on the new modules. Only engine/ta/confirmation.py imports engine.ta.conflicts outside tests. evidence.py, types.py and version.py are untouched (wiring is 23-08).

## Decisions

- CFL-03 counts divergences with status detected or confirmed; evidence date is fact.detected_on.
- CFL-04 is trend-independent; CFL-05/06/07 require a bullish or bearish trend.
- Empty tf_bars short-circuits in confirmation_evidence to a neutral set.

## Deviations from Plan

None.

## Known Stubs

None.

## Self-Check: PASSED
