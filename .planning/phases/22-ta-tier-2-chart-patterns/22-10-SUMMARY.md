---
phase: 22-ta-tier-2-chart-patterns
plan: 10
subsystem: ta
tags: [chart-patterns, cup-and-handle, tier2]
requires: ["22-03", "22-04", "22-05"]
provides: ["engine.ta.patterns_cup.detect_cup"]
affects: [22-11]
key-files:
  created:
    - engine/ta/patterns_cup.py
    - engine/tests/test_ta_patterns_cup.py
decisions:
  - "Cup band ceiling stays only in pattern_confidence; detect_cup has no band logic"
metrics:
  tasks: 1
  files: 2
completed: 2026-10-08
---

# Phase 22 Plan 10: Cup and Handle Summary

detect_cup(ctx, c) finds cup and handle from settled reversal-scale rim and low plus raw confirmed right rim and handle, with a dwell-count U-versus-V proxy (CUP-03) and the medium ceiling inherited from build_event.

## Tasks
1. detect_cup and tests (CUP-01..06) - commit 8255c1c

## Verification
pytest (cup, confidence, policy parity) green, mypy and ruff clean; acceptance greps pass (11 CUP markers in source, 8 CUP docstring tests).

## Deviations from Plan
None. Worktree was based on the wrong commit and was reset to 41431e4 as instructed.

## Known Stubs
None.

## Self-Check: PASSED
