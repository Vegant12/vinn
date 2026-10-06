---
phase: 20-ta-foundation-confirmed-pivots-timeframes-test-harness
plan: 03
subsystem: ta
tags: [ta, timeframes, weekly, monthly, fixtures]
requires: [20-01]
provides:
  - engine/ta/timeframes.py (to_timeframe, period_key, period_first_weekday, period_close_date, TimeframeAlignmentError)
  - engine/tests/ta_fixtures.py (hermetic loaders through the real adjust.adjusted_bars)
affects: [20-04, 20-09]
key-files:
  created: [engine/ta/timeframes.py, engine/tests/ta_fixtures.py, engine/tests/test_ta_timeframes.py]
  modified: []
key-decisions:
  - "ASSUMPTION A1 implemented: a period is closed iff its last Mon-Fri weekday <= as_of, isolated in period_close_date for plan 20-09 to confirm or swap"
  - "Leading period dropped when the window starts after the period's first weekday"
requirements-completed: []
duration: 15min
completed: 2026-10-06
---

# Phase 20 Plan 03: Weekly/Monthly Timeframes Summary

Closed-only weekly and monthly bars derived on demand from adjusted daily bars, Decimal-exact and pure, verified against real IDX mid-week-holiday weeks (2026-W01, W22, W25) and the Lebaran-split March 2026 month from the committed oracle.

## Commits
- 97482f8: fixture loaders and oracle pins (committed before any golden values)
- e44bb01: engine/ta/timeframes.py with goldens, invariants, Pitfall 1, error and purity tests

## Verification
28 tests pass (1 skipped: deep-fixture parametrization is empty until plan 09 captures `*_5y.json`). mypy and ruff are clean on engine/ta and the new test files.

## Deviations from Plan
**[Rule 1 - Style]** The module docstring originally said "Adj Close", which tripped the plan's own purity test (string absent from source); reworded. An unused `type: ignore` was removed.

## Notes
- TA-06 is not marked complete in REQUIREMENTS.md, per the orchestrator instruction. A1 awaits operator confirmation in plan 20-09, and the research's 2024-12-23 / 2025-05-26 weeks (outside the committed oracle window) are verified there.

## Known Stubs
None.

## Self-Check: PASSED
