---
phase: 21-ta-tier-1-market-structure-levels
plan: 06
subsystem: ta
tags: [alignment, multi-timeframe, provisional, future-invariance]
requires: ["21-01", "21-02"]
provides:
  - "engine.ta.alignment: timeframe_state, higher_timeframe_proximity, alignment_label, trend_conflicts, align"
affects: ["21-08"]
tech-stack:
  added: []
  patterns: ["independent-predicate exhaustive decision-table test", "in-progress-period mutant"]
key-files:
  created:
    - engine/ta/alignment.py
    - engine/tests/test_ta_alignment.py
  modified: []
decisions:
  - "timeframe_state rejects a datetime as_of with ValueError (plan behaviour), not store._validate_as_of's TypeError; no store/psycopg import"
metrics:
  tasks: 2
  files: 2
  completed: 2026-10-07
requirements: [TA-07]
---

# Phase 21 Plan 06: Alignment Summary

Per-timeframe closed-bar state (as_of_bar, sessions_since_bar_close, provisional) and a total, deterministic cross-timeframe alignment label table implementing MTF-01..MTF-05.

## Tasks

| Task | Commit | Notes |
|------|--------|-------|
| 1 MTF-01 timeframe_state + future-invariance + mutant | a394937 | holiday week 2024-W52, month-end, mid-week, replay and deep fixtures |
| 2 MTF-02..05 label, proximity, conflicts, align | bcf3225 | 256-case exhaustive test |

## Verification

pytest (43 tests), mypy strict and ruff all clean on both files. The `_in_progress_period_as_closed_fn` mutant fails future-invariance for weekly and monthly, with a passing positive control. The exhaustive test checks that all 256 cases satisfy exactly one of eight independently written predicates and that all 8 labels are reachable.

## Deviations from Plan

- Fixture file names are lowercase (`bbca_5y.json`), so tests load that name.
- Calendar facts in the BBCA fixture: 2024-05-09 and 05-10 did not trade, so the suspended-daily test expects last bar 2024-05-08 with 3 sessions.
- The plan said to import `_validate_as_of`, but it raises TypeError while the plan requires ValueError; an equivalent local check is used.

## Known Stubs

None.

## Self-Check: PASSED
