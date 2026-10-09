---
phase: 23-ta-tier-3-confirmation-signals
plan: 02
subsystem: ta
tags: [ta, fixtures, patterns, tier3]
requires: []
provides:
  - "divergence_path, breakout_series, declining_volumes test builders"
  - "PatternAnalysis / pattern_analysis single-detector-run accessor"
affects: [23-03, 23-04, 23-05]
key-files:
  created: [engine/tests/test_ta_pattern_analysis.py]
  modified: [engine/tests/ta_fixtures.py, engine/tests/test_ta_synthetic_fixtures.py, engine/ta/patterns.py]
decisions:
  - "divergence_path default second_leg_bars=15 (plan's 20 gave RSI gap 2.8 < 3.0)"
metrics:
  tasks: 2
  completed: 2026-10-09
---

# Phase 23 Plan 02: Tier 3 fixtures and pattern_analysis Summary

Deterministic divergence/breakout/volume builders self-tested against real Tier 1 code, plus a
`pattern_analysis` sibling so Tier 3 reuses one detector run (D-23-16).

## Commits
- 552c571: Tier 3 builders and self-tests
- c4a6de6: pattern_analysis + equivalence tests

## Final divergence numbers
Default bearish path (pullback 6 bars, second_leg_bars=15): RSI gap 6.02, MACD gap 1.26 (both > thresholds); mirror symmetric.

## Deviations from Plan
**[Rule 1 - tuning, plan-sanctioned]** With second_leg_bars=20 the RSI gap was 2.82 (< 3.0). Per the plan's fallback, the default was shortened to 15; documented shape kept.

## Verification
- test_ta_synthetic_fixtures, test_ta_breakouts, test_ta_pattern_analysis, policy parity, lifecycle, engine_ver all pass with no snapshot update; mypy and ruff clean.
- test_ta_breakouts.py untouched; pattern_evidence signature unchanged.

## Known Stubs
None.

## Self-Check: PASSED
