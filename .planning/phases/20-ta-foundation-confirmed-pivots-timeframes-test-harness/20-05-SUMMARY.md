---
phase: 20-ta-foundation-confirmed-pivots-timeframes-test-harness
plan: 05
subsystem: ta
tags: [ta, timeframes, corporate-actions, ci, replay-gate]
requires: [20-03]
provides:
  - engine/tests/test_ta_timeframes_ca_replay.py (weekly/monthly IND-05 replay gate)
  - TA-06 step in the ca-replay CI job with must-not-skip junit guard
affects: [20-09]
key-files:
  created: [engine/tests/test_ta_timeframes_ca_replay.py]
  modified: [.github/workflows/ci.yml]
key-decisions:
  - "CRASH_FLOOR = -0.50; PANI is the discriminating fixture, BBRI documented as non-discriminating"
requirements-completed: []
duration: 10min
completed: 2026-10-06
---

# Phase 20 Plan 05: Timeframe Corporate-Action Replay Summary

Weekly and monthly bars spanning the real PANI and BBRI rights issues are proven to be on the adjusted basis (PANI weekly +49.49%, monthly +97.12% adjusted vs -89.38% / -86.00% unadjusted negative control), and an integration test ties the hermetic factor-injected bars to the real seed -> write_adj_factors -> adjusted_bars pipeline.

## Commits
- 9b2220c: hermetic weekly/monthly gate (value raw-sum, no-crash, negative control, locality)
- d28044c: integration equivalence test and ca-replay CI step

## Verification
Hermetic tests: 9 passed locally. mypy and ruff clean. CI YAML parses and contains the new step (pure addition, `ta-ca-replay.xml` x2).
The integration equivalence test was NOT run locally (IDX_POSTGRES_TEST_DSN unset; 2 skipped). CI's ca-replay job is the proof of that test.

## Deviations from Plan
None of substance.

## Known Stubs
None.

## Self-Check: PASSED
