---
phase: 22-ta-tier-2-chart-patterns
plan: 03
subsystem: ta-compute
tags: [swings, trendlines, walk-forward, chart-patterns]
requires: ["22-01", "22-02"]
provides:
  - engine.ta.swings (raw_swings, significant_swings, settled_by, known_raw, pattern_context)
  - engine.ta.trendlines (line_through, level_at, slope_atr, slope_class, contained, touches, width_at, converges, lines_meet_index)
affects: [22-04, 22-05, family detectors]
tech-stack:
  patterns: [ATR zigzag over confirmed pivots, append-only settled prefix, single TrendLine constructor with AST scan]
key-files:
  created:
    - engine/ta/swings.py
    - engine/ta/trendlines.py
    - engine/tests/test_ta_trendlines.py
  modified:
    - engine/tests/test_ta_swings.py
requirements-completed: [TA-14, TA-09, TA-10]
metrics:
  completed: 2026-10-08
---

# Phase 22 Plan 03: Swings and Trendline Convention Summary

Significant-swing series at reversal (3.0 ATR) and converging (2.0 ATR) scales built over the same confirmed k=2 pivots with a walk-forward-proven append-only settled prefix, plus the one-module trendline convention (TL-01..TL-07) with an AST scan keeping `TrendLine(` construction there.

## Commits
- 6d2d0b2 feat(22-03): significant swings, settled prefix, PatternContext
- 7523b94 feat(22-03): trendline convention module (TL-01..TL-07)

## SWING-COUNTS (for operator gate 22-05)

Settled counts; raw = all confirmed pivots, deep fixtures, last bar.

| Ticker | TF | raw | reversal_settled | converging_settled |
|--------|----|-----|------------------|--------------------|
| BBCA | daily | 225 | 40 | 86 |
| BBCA | weekly | 58 | 13 | 23 |
| BBCA | monthly | 13 | 2 | 6 |
| BBRI | daily | 258 | 46 | 106 |
| BBRI | weekly | 62 | 13 | 21 |
| BBRI | monthly | 15 | 1 | 3 |
| CBDK | daily | 92 | 23 | 41 |
| CBDK | weekly | 18 | 3 | 6 |
| CBDK | monthly | 5 | 0 | 0 |

Monthly reversal-scale series are essentially empty (0-2 settled swings); CBDK weekly has 3. Monthly pattern detection will be sparse at 3.0 ATR.

## Deviations from Plan

**1. [Rule 1 - Test data] SWING-02 example path adjusted.** The plan's path `[100,160,150,170,110,140]` gives a 150 low (149) that is 12 below the 161 high versus 3 x ATR 3.63 = 10.9, so it is NOT ignored. Used `[100,160,153,170,110,140]` (low 152, diff 9) so the documented behaviour (higher high replaces tail, pullback ignored, 110 low appended) is exercised. Similarly the "same-kind less-extreme" test uses `[100,170,164,168,110]`. No production code impact.

**2. [Rule 3 - Tooling] Worktree base.** Worktree HEAD did not match the expected base; reset to a95c5fc as instructed.

## Verification
- test_ta_swings, test_ta_trendlines, test_ta_pivots, test_ta_structure, both policy parity tests: green.
- mypy (strict) and ruff clean on the four new/changed files.
- Provisional-tail mutant raises WalkForwardViolation on BBCA daily; control passes.

## Known Stubs
None.

## Self-Check: PASSED
