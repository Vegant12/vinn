---
phase: 22-ta-tier-2-chart-patterns
plan: 06
subsystem: ta-instrumentation
tags: [ta-26, firing-rate, instrumentation]
requires: ["22-03", "22-04"]
provides: ["scripts/ta_pattern_report.py library: build_swing_report, build_report, build_sensitivity"]
affects: ["22-14 (adds CLI main with the real detector)"]
key-files:
  created:
    - scripts/ta_pattern_report.py
    - engine/tests/test_ta_pattern_report.py
decisions:
  - "Report is a library only; no main() until plan 22-14"
metrics:
  tasks: 2
  files: 2
completed: 2026-10-08
requirements: [TA-26]
---

# Phase 22 Plan 06: Pattern Firing-Rate Instrumentation Summary

TA-26 report library measuring any detector's per-family active share, onset rate, status and confidence mix over the committed fixtures, with IMPLAUSIBLE flags proven to bite by an every-day stub detector.

## Tasks

| Task | Commit | Result |
|------|--------|--------|
| 1. Report library | 92040b1 | swing report, firing-rate report, flags, sensitivity grid (mock.patch.object) |
| 2. Tests | 4c3d96a | 9 tests: smoke, bite, silent, collapse x2, empty, sensitivity restore/unknown, policy mirror |

## Verification

pytest (9 passed), ruff and mypy clean on both files.

## Deviations from Plan

None - plan executed as written. The worktree base was reset to 4f8f9f5 as the startup check required.

## Known Stubs

None. Test stub detectors are intentional test doubles.

## Self-Check: PASSED
