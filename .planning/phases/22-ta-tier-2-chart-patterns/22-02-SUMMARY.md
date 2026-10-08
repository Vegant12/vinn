---
phase: 22-ta-tier-2-chart-patterns
plan: 02
subsystem: testing
tags: [ta, fixtures, pivots, swing-order]
requires: []
provides:
  - path_bars, turn_indices, mirror_points, spike_volumes, WARMUP_BARS test builders
  - SWING-01 confirmation-order pin (research A14 settled)
affects: [22-03, 22-07..22-13]
key-files:
  created: [engine/tests/test_ta_swings.py]
  modified: [engine/tests/ta_fixtures.py, engine/tests/test_ta_synthetic_fixtures.py]
decisions:
  - "A14 settled: confirmation order equals formation order on every committed fixture and timeframe (D-22-03)"
metrics:
  completed: 2026-10-08
---

# Phase 22 Plan 02: Tier 2 test foundations Summary

Deterministic Decimal-exact path builders (turning points plus per-leg bar counts, mirroring, volume spikes) and a SWING-01 test proving replay in confirmed_date order equals formation order.

## Tasks

| Task | Commit | Files |
|------|--------|-------|
| 1. Tier 2 builders | 30023a9 | engine/tests/ta_fixtures.py, engine/tests/test_ta_synthetic_fixtures.py |
| 2. SWING-01 order pin | eeef129 | engine/tests/test_ta_swings.py |

## A14 result

Settled: for BBCA, BBRI, CBDK replay fixtures and all deep fixtures, across daily, weekly and monthly, sorting by (confirmed_date, kind) equals swing_order, and distinct formation dates have strictly increasing confirmed dates. A bite test confirms the check fails on a violating pair.

## Deviations from Plan

**1. [Rule 1 - Bug] Plan arithmetic error in same-direction joint test**
- Issue: plan states path_bars([100,140,180,120],[20,5,5]) has its pivot high at index 30; with those legs the peak (180) is at index 25 (turn_indices 0,20,25,30).
- Fix: test asserts the single high at 25 and no pivot at 20 (the joint).
- Commit: 30023a9

Also: worktree HEAD was not at the expected base; reset to dc1b278 per instructions.

## Verification

35 tests pass across the two test files; mypy and ruff clean on touched files; ta_fixtures.py change is append-only (plus `Final` import added to an existing import line).

## Known Stubs

None.

## Self-Check: PASSED
