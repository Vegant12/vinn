---
phase: 24-ta-tier-4-setup-synthesis
plan: 04
subsystem: ta
tags: [ta, zones, tier4, synthesis]
requires:
  - phase: 24-03
    provides: Activation contract, zone_ref, trigger_ref, nearest_above/below, latest_swing
provides:
  - engine/ta/synth_zones.py (distances, zone_at_price, invalidation_zone, entry_zone, target_zones, distance_ratio, setup_zones, SetupZones)
affects: [24-05, 24-07]
key-files:
  created:
    - engine/ta/synth_zones.py
    - engine/tests/test_ta_synth_zones.py
requirements-completed: [TA-21]
duration: 15min
completed: 2026-10-11
---

# Phase 24 Plan 04: Tier 4 Zones Summary

Entry, target and invalidation zones built only from verbatim Tier 1 zone and breakout-trigger bounds, with ZONE-07 distances and a descriptive `distance_ratio`; single prices resolve only through the containing Tier 1 zone.

## Accomplishments
- `invalidation_zone` covers all 10 setup types (ZON-03); `entry_zone` is pullback-only with `no_invalidation` gating (ZON-04/05).
- `target_zones`: next_level plus a labelled measured_move resolved via `zone_at_price`; the projected price is a local variable and is never emitted (ZON-06/07, D-24-14).
- `distance_ratio` returns a quantised Decimal or None (ZON-09); `setup_zones` output builds a valid `types.Setup` for every SetupType (tested).
- 15 tests pass, mypy strict and ruff clean.

## Deviations from Plan
- Both tasks were implemented and committed together as a single commit (code was written in one pass; tests cover both tasks' behaviors).
- Worktree base was not 4a0afff at start; reset to it before any work as instructed.

## Known Stubs
None.

## Self-Check: PASSED
