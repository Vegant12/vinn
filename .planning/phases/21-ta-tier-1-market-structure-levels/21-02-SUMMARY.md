---
phase: 21-ta-tier-1-market-structure-levels
plan: 02
subsystem: testing
tags: [walk-forward, lookahead, test-harness, synthetic-fixtures]
requires:
  - phase: 20
    provides: walk-forward harness, pivots_from_bars, to_timeframe
provides:
  - assert_events_walk_forward, assert_future_invariant, spike_future, crash_future, decimate
  - weekday_calendar, synthetic_bars, zigzag_bars, flat_bars, staircase_bars
affects: [21-04, 21-05, 21-06, 21-07]
key-files:
  modified:
    - engine/tests/walk_forward.py
    - engine/tests/test_ta_walk_forward.py
    - engine/tests/ta_fixtures.py
  created:
    - engine/tests/test_ta_synthetic_fixtures.py
key-decisions:
  - "PEP 695 generics (type EvidenceFn[T], def f[E]) used because ruff UP047 rejects TypeVar-style generic functions on Python 3.13"
requirements-completed: [TA-02, TA-03, TA-04, TA-05, TA-07]
duration: ~15min
completed: 2026-10-07
---

# Phase 21 Plan 02: Walk-forward events and future-invariance modes Summary

Two new harness modes (events, future-invariance) proven to pass on real Phase 20 pivots and fail on leaky mutants, plus deterministic Decimal-exact synthetic series builders.

## Tasks

1. Harness modes - commit d79bd65. Existing names/signatures unchanged; explicit raises only.
   Mutants proven caught: `_peek_pivot_fn` (daily+weekly, spike+crash), oracle-closure weekly bars
   (future-invariance), right-window pivots (events mode). Each has a paired positive control.
2. Synthetic builders - committed separately (see git log, `test(21-02)`/`feat(21-02)` for ta_fixtures).

## Verification

- `uv run pytest engine/tests/test_ta_walk_forward.py -q`: 87 tests pass, ~40 s wall (includes uv env
  creation on first run in the worktree; under the 60 s limit).
- Combined with test_ta_synthetic_fixtures.py: 95 tests pass. mypy and ruff clean.
- `grep -c "float(" engine/tests/ta_fixtures.py` = 0; no bare `assert` in walk_forward.py.

## Planning-time measurements (carried from plan, not re-measured)

Confirmed pivots at last fixture date: BBCA 5y daily 114H/111L, weekly 25H/33L, monthly 6H/7L;
BBRI 135/123, 31/31, 6/9; CBDK (390 bars) 44/48, 9/9, 2/3; replay BBCA (252 bars) 47 daily,
10 weekly, 1 monthly. Monthly trend computable on 5y fixtures, insufficient_data on 1y replay.
Weekly to_timeframe on 252 bars ~0.24 ms/call.

## Deviations from Plan

**1. [Rule 3 - Blocking] Lint-driven generics style.** ruff UP047 failed TypeVar-based generic
functions; switched to PEP 695 syntax. No behavior change.

Also: the staircase builder uses high = close + 1, low = close - 1 (plan was silent), matching zigzag.

## Known Stubs

None.

## Self-Check: PASSED
