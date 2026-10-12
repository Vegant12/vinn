---
phase: 24-ta-tier-4-setup-synthesis
plan: 12
subsystem: ta
tags: [synthesis, gap-closure, WR-01, WR-03, version]
requires: ["24-11"]
provides:
  - "measured_move guard (ZON-07); Setup.zone_distance_ratio_reason (ZON-09); TA_ENGINE_VER 1.6.0"
affects: [engine/ta/types.py, engine/ta/synth_zones.py, engine/ta/synthesis.py, engine/ta/synth_rules.py, policy/ta-setups.md, engine/compute/version.py]
key-files:
  modified:
    - engine/ta/types.py
    - engine/ta/synth_zones.py
    - engine/ta/synthesis.py
    - engine/ta/synth_rules.py
    - policy/ta-setups.md
    - engine/compute/version.py
    - engine/tests/__snapshots__/test_ta_engine_ver.ambr
    - engine/tests/test_ta_synth_zones.py
    - engine/tests/test_ta_types.py
    - engine/tests/test_ta_synthesis.py
    - engine/tests/test_ta_tier4_report.py
    - engine/tests/test_ta_synth_policy_parity.py
key-decisions:
  - "TA_ENGINE_VER 1.6.0 (minor: output field added), not 1.5.1; D-24-18 recorded [ASSUMED] pending 24-14 sign-off"
metrics:
  tasks: 3
  completed: 2026-10-12
---

# Phase 24 Plan 12: measured_move guard, zone_distance_ratio_reason, TA_ENGINE_VER 1.6.0 Summary

WR-01 and WR-03 closed: measured_move is unavailable unless wholly beyond the close and distinct from next_level; every unavailable zone_distance_ratio carries a closed-vocabulary reason (range_bound reads close_inside_invalidation_zone); the batch ships as TA_ENGINE_VER 1.6.0 with regenerated snapshots.

## Commits
- a537b17: Task 1, ZON-07 guard, reason codes, rule text, Known limitations, tests
- d72caf6: Task 2, Setup.zone_distance_ratio_reason, invariants, ZON-09 text, tests
- b235855: Task 3, D-24-18, parity tests, version 1.6.0, snapshot regenerated

## Verification
- Full `uv run pytest`: 3915 passed, 290 skipped. Syrupy summary still prints the pre-existing "snapshot failed" count (2 in the full run, 1 in the `ta_` run) with every test passing.
- Snapshot diff: only 1.5.0 -> 1.6.0 strings and zone_distance_ratio_reason lines (0 other changed lines); the stale `.1` entry was deleted.
- ruff: 13 errors repo-wide (baseline, unchanged); touched TA files clean. mypy: 430 errors (baseline, unchanged).

## Deviations from Plan
- Tasks were not run RED-first: tests and code for each task were written in the same pass; the RED step was not observed.
- Task 1's commit left two E501 lines in synth_zones.py; fixed in the Task 2 commit.
- Task 1 and 2 verify runs used `-k "ta_ and not engine_ver"`, so the payload snapshot test was not observed red between Task 2 and Task 3.
- Test content for test_zon07..., test_zon09_ratio_reason, test_zon09_ratio_reason_invariants and test_zon07_zon09_hold_on_real_fixtures follows the plan's described behaviours but exact cases were my own transcription.
- An accidental `git stash`/`pop` was used once mid-run; the tree was restored intact (verified by status).

## Known Stubs
None.

## Self-Check: PASSED
