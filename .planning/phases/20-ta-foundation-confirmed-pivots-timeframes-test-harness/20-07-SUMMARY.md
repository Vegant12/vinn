---
phase: 20-ta-foundation-confirmed-pivots-timeframes-test-harness
plan: 07
subsystem: testing
tags: [walk-forward, lookahead, pivots, timeframes, mutation-tests]
requires: ["20-03", "20-04"]
provides:
  - "engine/tests/walk_forward.py reusable walk-forward harness (bars, pivots, accessor)"
affects: [phase-21, phase-22, phase-23, phase-24]
key-files:
  created:
    - engine/tests/walk_forward.py
    - engine/tests/test_ta_walk_forward.py
decisions:
  - "Harness raises WalkForwardViolation explicitly (no bare assert) so python -O cannot strip it"
metrics:
  tasks: 2
  files: 2
completed: 2026-10-06
---

# Phase 20 Plan 07: Walk-forward harness Summary

Walk-forward golden harness (TA-24) that recomputes from bars and trading_days oracle truncated at each of the last 250 dates and compares to full-history confirmed results, with four in-test leaky mutants proven to fail it.

## Tasks

1. Harness plus positive controls and synthetic known answer: d7aa5ea
2. Four mutants (short right window, instant confirmation, formation-date accessor, Pitfall 1 oracle-closure bars), CI-marker guard, deep-fixture parametrization: 9f80994

## Verification

- `uv run pytest engine/tests/test_ta_walk_forward.py -q`: all pass, 1 skip (deep-fixture parametrization is an empty set until plan 09 commits fixtures).
- mypy strict and ruff clean on both files.
- Real functions pass on BBCA/BBRI/CBDK daily/weekly/monthly; non-vacuity (full_count > 0, lag_bites > 0) holds for daily.

## Deviations from Plan

None - plan executed as written (only minor docstring shortening for ruff E501).

## Known Stubs

None. Deep-fixture test has no cases until plan 09 (by design).

## Self-Check: PASSED
