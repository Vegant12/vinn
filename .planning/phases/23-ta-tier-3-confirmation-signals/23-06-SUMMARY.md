---
phase: 23-ta-tier-3-confirmation-signals
plan: 06
subsystem: ta-compute
tags: [ta, tier3, volume, breakout, obv]
requires: [23-01, 23-02, 23-03]
provides:
  - engine/ta/volume.py (volume_quality, breakout_volume, pattern_volume, trend_volume, volume_climaxes, volume_contractions, volume_evidence)
  - engine/tests/test_ta_volume.py
affects: [23-07..23-10]
key-files:
  created:
    - engine/ta/volume.py
    - engine/tests/test_ta_volume.py
metrics:
  tasks: 2
  files: 2
  completed: 2026-10-09
---

# Phase 23 Plan 06: Volume confirmation Summary

Pure volume-evidence module (VOL-01..VOL-06) on one quality ladder shared with Tier 1 BRK-05 and Tier 2 CONF-08, reading only existing vol_ratio, OBV and adtv20_idr series.

## Commits

- 6425660: volume.py and test_ta_volume.py (both tasks in one commit, since the module and tests were written together)

## Verification

test_ta_volume.py (35 tests) and test_ta_momentum.py pass; mypy strict and ruff clean; breakouts.py, pattern_confidence.py, patterns.py untouched; no talib/vol_ma or literal thresholds in volume.py. Deep-fixture checks: Tier 1 confirmed breakouts are never weak/unavailable; PatternVolume equals the CONF-08 input; future invariance holds under spike and crash tails (replay daily/weekly at step 5, deep fixtures daily at step 25).

## Decisions

- Contraction verdict: `contracting = second_half <= first_half and second_half <= CONTRACTION_VOL_RATIO_MAX`.
- Trend label: supports needs with > against and OBV agreeing; diverges needs with < against and OBV disagreeing; otherwise mixed.
- Tests fabricate PatternEvent/PatternAnalysis and override StructureResult.trend where a real geometry is impractical.

## Deviations from Plan

None in behavior. Tasks 1 and 2 were committed together.

## Known Stubs

None.

## Self-Check: PASSED
