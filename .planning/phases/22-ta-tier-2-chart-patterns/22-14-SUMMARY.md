---
phase: 22-ta-tier-2-chart-patterns
plan: 14
subsystem: ta
tags: [ta, patterns, instrumentation, parity, TA-26]
requires: [22-06, 22-12, 22-13]
provides:
  - scripts.ta_pattern_report.main (real-detector CLI with --out, --sensitivity, --extra-fixtures)
  - 22-PATTERN-MEASUREMENTS.md (first-run firing rates, flags, reviewer notes)
  - rule -> marker -> test and no-tunable parity tests for all 68 Tier 2 rules
affects: [22-15]
key-files:
  created:
    - .planning/phases/22-ta-tier-2-chart-patterns/22-PATTERN-MEASUREMENTS.md
  modified:
    - scripts/ta_pattern_report.py
    - engine/tests/test_ta_pattern_report.py
    - engine/tests/test_ta_pattern_policy_parity.py
    - engine/tests/test_ta_trendlines.py
decisions:
  - "Flags were not tuned away; pattern_params.py and policy/ta-patterns.md untouched (T-22-47)"
metrics:
  tasks: 2
  completed: 2026-10-08
---

# Phase 22 Plan 14: Pattern report and parity coverage Summary

Real-detector TA-26 report CLI with committed first-run measurements (6 IMPLAUSIBLE flags, all in converging-family or any-pattern share) and mechanical Tier 2 rule/marker/test/no-tunable checks.

## Commits
- 45480b8: report CLI, tests, measurements document
- 8d58314: parity coverage tests, TL-05 test

## Results
- Report runs in about 2.5 s including sensitivity. Flags: BBCA daily descending_triangle 32.4%, BBCA daily any 59.2%, BBRI daily/weekly falling_wedge 13.6%/14.3%, CBDK daily falling_wedge 23.2%, CBDK daily any 53.2%. Dominant sensitivity: SWING_MIN_ATR_CONVERGING.
- Zero-instance families: head_and_shoulders, inverse_head_and_shoulders, bull_flag, bear_flag (n=3 fixtures only).
- All 68 rules already had code markers; no module edits were needed. engine/ta is untouched.
- No fractional literals or hidden tunables found.

## Deviations from Plan

**1. [Rule 1 - Bug] TL-05 test docstring coverage**
- Issue: the only TL-05 test had a docstring beginning "TL-03 / TL-05", so the docstring-prefix scan did not count TL-05.
- Fix: added test_tl_05_projection_extends_beyond_and_before_anchors in test_ta_trendlines.py.
- Commit: 8d58314

Note: the first commit attempt was modified by the trailing-whitespace hook (measurements doc); re-staged and committed. Pre-existing ruff errors in test_cloud_run_deploy_scripts.py and test_verify_cloud_run_scripts.py are out of scope.

## Verification
Full suite: only the 2 known test_phase9_coverage.py failures.

## Known Stubs
None.

## Self-Check: PASSED
