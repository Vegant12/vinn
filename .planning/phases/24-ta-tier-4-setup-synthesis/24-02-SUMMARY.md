---
phase: 24-ta-tier-4-setup-synthesis
plan: 02
subsystem: testing
tags: [ta, fixtures, tier4, synthetic-evidence]
requires: []
provides:
  - "engine/tests/synth_fixtures.py: 17 mk_* keyword builders plus bar_dates for Tier 1-3 evidence"
affects: [24-03, 24-04, 24-05, 24-06]
key-files:
  created:
    - engine/tests/synth_fixtures.py
    - engine/tests/test_ta_synth_fixtures.py
decisions:
  - "Builders go through real constructors and build_event so type invariants run (T-24-05)"
metrics:
  tasks: 2
  files: 2
  completed: 2026-10-11
requirements: [TA-19]
---

# Phase 24 Plan 02: Synthetic Evidence Builders Summary

Test-only keyword builders (mk_zone with ZONE-04/07 distances, mk_pattern via build_event, mk_daily/mk_empty/mk_timeframes, divergences, failures, conflicts, confirmation) so Tier 4 tests need no Tier 1-3 pipeline.

## Tasks
1. Tier 1 builders and self-tests: 483daf2
2. Tier 2-3 builders and self-tests: c7016bd

## Verification
pytest (synth fixtures + pattern_confidence) green, ruff and mypy clean, 17 `mk_` functions, no references from engine/ta, mcp_servers or scripts.

## Deviations from Plan
- [Rule 3] Worktree base did not match the expected commit; reset to 0d3dcf5 at startup per instructions.
- mk_zone gained an optional `band_basis` keyword and mk_daily types `patterns` as `Sequence[PatternEvent]` (to satisfy mypy); both are additive.

## Known Stubs
None.

## Self-Check: PASSED
