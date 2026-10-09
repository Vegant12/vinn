---
phase: 23-ta-tier-3-confirmation-signals
plan: 04
subsystem: ta
tags: [ta, tier3, failures, breakouts, walk-forward]
requires: [23-01, 23-02]
provides:
  - "detect_failures / failure_set in engine/ta/failures.py (FAIL-01..FAIL-05)"
affects: [23-05..23-10]
key-files:
  created: [engine/ta/failures.py, engine/tests/test_ta_failures.py]
  modified: []
requirements: [TA-17]
metrics:
  tasks: 2
  completed: 2026-10-09
---

# Phase 23 Plan 04: Failed breakouts Summary

Pure `detect_failures` forward-replays closes from each Tier 1 trigger to report failed breakouts and breakdowns inside the follow-through window and in a late window after it, each linked to the Tier 1 trigger object, retest, trend at failure and the last BOS/CHoCH known at the trigger.

## Commits
- 2fd6401: detect_failures, failure_set and synthetic tests
- Task 2 commit: real-fixture, walk-forward, future-invariance, peek-mutant tests (plus FAIL-05 comment in failures.py)

## Verification
test_ta_failures + test_ta_breakouts: all pass. mypy strict and ruff clean. breakouts.py, structure.py and levels.py untouched. Slowest test about 2 s. Non-vacuity holds on BBCA/BBRI/CBDK deep daily (within and after follow-through failures both present). Peek mutant raises WalkForwardViolation; real function passes as positive control.

## Deviations from Plan
None of substance. Test-only note: the edge-equal test passes the Decimal edge itself since breakout edges are non-integer.

## Known Stubs
None.

## Self-Check: PASSED
