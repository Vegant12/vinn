---
phase: 21-ta-tier-1-market-structure-levels
plan: 03
subsystem: ta
tags: [talib, indicators, daily-pipeline, ta_pivots]
requires: []
provides:
  - engine.ta.indicators.compute_tf_indicators (ATR14, vol_ratio, SMA200, 52w bounds per timeframe)
  - ta_pivots DATA step in scripts/daily_engine.py
affects: [21-08, 21-09]
key-files:
  created: [engine/ta/indicators.py, engine/tests/test_ta_indicators.py]
  modified: [scripts/daily_engine.py, engine/brief/gaps.py, engine/tests/test_daily_pipeline_steps.py, engine/tests/test_brief_gaps.py]
decisions:
  - "D-21-15: ta_pivots maps to no brief namespace; failures stay PARTIAL in etl_run_log"
metrics:
  completed: 2026-10-07
---

# Phase 21 Plan 03: TA indicators and ta_pivots daily step Summary

Timeframe-generic ATR14/volume-ratio/SMA200/52w bounds using the same talib calls as compute_from_bars (exactly equal on daily replay and 5y deep fixtures), plus a failure-isolated ta_pivots DATA step registered after indicators.

## Commits
- ce69d5a: feat(21-03): timeframe-generic indicators
- 876dcf9: feat(21-03): ta_pivots DATA step

## Deviations from Plan
- Added one test to engine/tests/test_brief_gaps.py asserting FEED_TO_NAMESPACES["ta_pivots"] == () (the plan only listed it as a behavior). No existing test hard-coded the step list beyond test_data_steps_exact_order.
- engine/compute/indicators.py untouched; ENGINE_VER unmoved.

## Notes
- `pytest engine/tests/test_indicators.py` reports "1 snapshot failed" in the snapshot summary while all tests pass; that file is untouched by this plan (appears pre-existing/unused-snapshot reporting).
- mypy shows 2 pre-existing `object is not indexable` errors in test_daily_pipeline_steps.py (adjust/indicators tests); not touched. Ruff E501 in scripts/daily_engine.py:~1050 is pre-existing.
- test_ta_engine_ver.py does not exist yet in this wave (plan 21-09/other), so that acceptance check could not be run.

## Known Stubs
None.

## Self-Check: PASSED
