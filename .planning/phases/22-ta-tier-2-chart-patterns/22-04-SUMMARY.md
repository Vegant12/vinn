---
phase: 22-ta-tier-2-chart-patterns
plan: 04
subsystem: ta
tags: [confidence, chart-patterns, cup-ceiling]
requires: [22-01]
provides: [pattern_confidence.compose, pattern_confidence.build_event, FAMILY_CEILING, COMPONENT_MAX]
affects: [22-05..22-11 family plans]
key-files:
  created:
    - engine/ta/pattern_confidence.py
    - engine/tests/test_ta_pattern_confidence.py
decisions:
  - "build_event is the single PatternEvent constructor; enforced by an AST scan with a temp-dir bite"
  - "Cup ceiling enforced in compose via module-global FAMILY_CEILING; exhaustive 324-combination property plus mutant test"
metrics:
  tasks: 2
  files: 2
completed: 2026-10-08
requirements: [TA-11, TA-12]
---

# Phase 22 Plan 04: Pattern Confidence Summary

Ordinal, decomposable pattern confidence (six integer components, thresholds from pattern_params) with the cup_and_handle ceiling of medium enforced structurally in the only module that builds a PatternEvent.

## Tasks
1. Component helpers (move, similarity, touch, duration, trend_context, breakout_volume) and compose() - commit 8b645dc
2. build_event, exhaustive cup property, FAMILY_CEILING mutant test, single-constructor AST scan - commit 8b645dc (both tasks were committed together)

## Verification
- 31 tests pass (plus policy parity); mypy strict and ruff clean; acceptance greps pass (14 `# CONF-NN` markers, no fractional Decimal literal, no percentage).

## Deviations from Plan
- Worktree base was not a95c5fc on start; reset to it as instructed.
- Tasks 1 and 2 share one commit rather than two.

## Known Stubs
None.

## Self-Check: PASSED
