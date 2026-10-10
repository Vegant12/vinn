---
phase: 23-ta-tier-3-confirmation-signals
plan: 15
subsystem: ta-engine
tags: [vol-06, contraction, gap-closure, wr-01, ta-engine-ver]
requires: [23-14]
provides:
  - VOL-06 contracting decided on the whole-window mean (approved rule)
  - TA_ENGINE_VER 1.4.2
affects: [engine/ta/volume.py, engine/compute/version.py]
key-files:
  modified:
    - engine/ta/volume.py
    - engine/tests/test_ta_volume.py
    - engine/compute/version.py
    - engine/tests/__snapshots__/test_ta_engine_ver.ambr
    - .planning/phases/23-ta-tier-3-confirmation-signals/23-TIER3-MEASUREMENTS.md
    - .planning/phases/23-ta-tier-3-confirmation-signals/23-HUMAN-UAT.md
decisions:
  - "Code moved to approved VOL-06 / D-23-08; policy, rules and parameters untouched"
metrics:
  tasks: 2
  completed: 2026-10-10
requirements-completed: [TA-15]
---

# Phase 23 Plan 15: VOL-06 whole-window mean Summary

`_contraction` now sets `contracting = mean <= cp.CONTRACTION_VOL_RATIO_MAX and second <= first`, matching approved rule VOL-06 and D-23-08 (review WR-01); shipped as TA_ENGINE_VER 1.4.2.

## Commits
- 7dfb18f test(23-15): failing VOL-06 whole-window-mean test (RED; failed on the heavy-first-half assertion)
- 4757c01 fix(23-15): VOL-06 fix, version bump 1.4.2, both snapshots regenerated, measurements regenerated, UAT version updated (GREEN)

## Results
- Tier 1/2 payload before/after: `cmp` identical.
- `test_ta_change_without_version_bump_is_caught.1` snapshot entry removed; no `'1.4.1'` left in the .ambr.
- Divergence anchors, Divergences, Volume (except contraction), Failures, Conflicts, Flags sections unchanged. Only contraction figures moved.
- Flags at 1.4.2: none. Halt rule not triggered; no thresholds touched.
- Contraction before/after: Volume BBRI weekly "Contracting at last date" 1 -> 0. Sensitivity "Contracting active share" at the current parameters: daily 13.3% -> 3.3%, weekly 16.7% -> 6.7% (CONTRACTION_VOL_RATIO_MAX 0.9 row: 23.3% -> 13.3% daily, 23.3% -> 10.0% weekly; 0.7 row weekly 10.0% -> 6.7%). Full 59-row table is in the measurements file under "### 1.4.1 -> 1.4.2".
- Policy, confirm_rules.py, confirm_params.py and all scripts were not edited.

## Deviations from Plan
- Header lines of the regenerated measurements file lost their trailing double spaces via the repo trailing-whitespace hook; content unaffected.
- The sensitivity before/after table lists all changed cells (59 rows) since every grid row moved in the contraction column.
- `ruff check engine/tests` reports pre-existing E501/UP037 errors in `engine/tests/test_cloud_run_deploy_scripts.py` (unrelated, out of scope); `engine/ta`, `test_ta_volume.py` and `scripts/ta_tier3_report.py` are clean. mypy strict on `engine/ta` clean.

## Self-Check: PASSED
