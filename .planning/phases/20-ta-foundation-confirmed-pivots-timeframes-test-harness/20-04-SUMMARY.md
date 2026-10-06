---
phase: 20-ta-foundation-confirmed-pivots-timeframes-test-harness
plan: 04
subsystem: ta
tags: [ta, pivots, fractal, confirmed-date, source-scan]
requires: [20-01, 20-03]
provides:
  - engine/ta/pivots.py (detect_pivots, confirmed_as_of, pivots_from_bars, pivot_rows)
  - D-03 source-scan tests (formation_date allowlist, ta_pivots table only in store.py)
affects: [20-06, 20-09]
key-files:
  created: [engine/ta/pivots.py, engine/tests/test_ta_pivots.py]
  modified: []
key-decisions:
  - "Pivots reuse indicators.fractal_pivots unchanged; k is not a parameter anywhere (D-01/D-02)"
  - "confirmed_as_of is the only as-of filter and keys off confirmed_date only"
requirements-completed: []
duration: 12min
completed: 2026-10-06
---

# Phase 20 Plan 04: Confirmed Pivots Summary

Daily, weekly and monthly k=2 pivots carrying formation_date and confirmed_date (closed_on of the bar two positions later in the same timeframe), built on the unchanged fractal detector, with a source scan that keeps as-of consumers on confirmed_date.

## Commits
- 79a617e: pivots.py plus all tests for Tasks 1 and 2 (both tasks edit the same test file, so they were committed together)

## Verification
test_ta_pivots.py (20 tests) and test_ta_timeframes.py pass; mypy and ruff clean on engine/ta and the new test file. indicators.py untouched.

## Deviations from Plan
- Tasks 1 and 2 committed as one commit rather than two (shared test file). The `noqa: E501` on the allowlist line keeps the plan's single-line literal.
- TA-01 not marked complete in REQUIREMENTS.md, per the orchestrator instruction (store side is plan 06).

## Known Stubs
None. engine/ta/store.py is allowlisted before it exists, as the plan intends.

## Self-Check: PASSED
