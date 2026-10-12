---
phase: 24-ta-tier-4-setup-synthesis
plan: 13
subsystem: ta
tags: [instrumentation, gap-closure, WR-03, measurements]
requires: ["24-12"]
provides:
  - "Zones table counts zone_distance_ratio:<reason>; 24-TIER4-MEASUREMENTS.md at TA_ENGINE_VER 1.6.0"
affects: [scripts/ta_tier4_report.py, engine/tests/test_ta_tier4_report.py]
key-files:
  modified:
    - scripts/ta_tier4_report.py
    - engine/tests/test_ta_tier4_report.py
    - .planning/phases/24-ta-tier-4-setup-synthesis/24-TIER4-MEASUREMENTS.md
key-decisions:
  - "Report reads zone_distance_ratio_reason only, never the ratio attribute (D-24-08 scanner stays green)"
metrics:
  tasks: 2
  completed: 2026-10-12
---

# Phase 24 Plan 13: Report ratio reasons and 1.6.0 measurements Summary

The Zones table now shows `zone_distance_ratio:<reason>` counts, and the Tier 4 measurements are regenerated at TA_ENGINE_VER 1.6.0 with a 1.5.0 -> 1.6.0 reviewer note.

## Commits
- 4290bb5: Task 1, report reason counting plus test_bite_ratio_reason_is_counted
- fa4cda2: Task 2, regenerated measurements and reviewer notes

## Findings (1.5.0 -> 1.6.0)
- Only the "Unavailable reasons" column of `## Zones` changed. No measured_move or Ratio present figure moved, so the WR-01 guard never fired on the sampled dates (projection_not_beyond_price and projection_zone_is_next_level both 0).
- zone_distance_ratio reasons summed over fixtures: close_inside_invalidation_zone 150, no_invalidation 22, no_zone_beyond_price 9. Every range_bound row's count equals its occurrences.
- `## Setups`, `## Scenarios`, `## Components`, `## Sensitivity` identical to 1.5.0. `## Flags`: `- none`.

## Verification
- test_ta_tier4_report.py and test_ta_synthesis.py pass; ruff clean on touched files; mypy 430 errors (baseline unchanged).
- The `grep` scanner for `.zone_distance_ratio` in the report script matches nothing.
- The full `pytest -k ta_` run was started but not observed to completion; only the targeted report and synthesis test files were confirmed passing.

## Deviations from Plan
- RED was observed for Task 1 (test failed before the script change).
- The first Task 2 commit attempt was rewritten by a pre-commit hook (whitespace fix), so it was restaged and committed again; no content change beyond hook whitespace.
- The Task 1 test helper `_setup` gained an `inside` keyword plus `_inside_invalidation` rather than a `ratio_reason` keyword, since the reason is derived from the zone shape.

## Known Stubs
None.

## Self-Check: PASSED
