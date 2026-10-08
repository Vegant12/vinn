---
phase: 22-ta-tier-2-chart-patterns
plan: 07
subsystem: ta
tags: [chart-patterns, reversal, double-top, head-and-shoulders]
requires: [22-03, 22-04, 22-05]
provides:
  - detect_reversal(ctx, c) for double_top, double_bottom, head_and_shoulders, inverse_head_and_shoulders
affects: [22-11]
key-files:
  created:
    - engine/ta/patterns_reversal.py
    - engine/tests/test_ta_patterns_reversal.py
decisions:
  - "Both tasks landed in one commit: the module is a single file and the head-and-shoulders gate shares helpers with the double gate."
metrics:
  completed: 2026-10-08
  tasks: 2
  files: 2
requirements: [TA-08]
---

# Phase 22 Plan 07: Reversal pattern detectors Summary

Stateless `detect_reversal(ctx, c)` that gates double top/bottom (DBL-01..05) and head and shoulders / inverse (HS-01..05) on settled reversal-scale swings, using explicit numeric criteria read from `pattern_params` at call time.

## What was built

- `engine/ta/patterns_reversal.py`: candidates only when the last settled swing's `settled_on` equals the bar's `closed_on` (PAT-02), ATR None/0 returns () (PAT-01). Neckline for H&S built via `trendlines.line_through` (no `TrendLine(` construction, TL-07). Height quantized to `PRICE_QUANT_DP`; five static components in `CONFIDENCE_COMPONENTS[:5]` order; every rule ID carries its own `# ID` marker.
- `engine/tests/test_ta_patterns_reversal.py`: 12 tests (`test_dbl_*`, `test_hs_*`), each asserting its geometric precondition against `ctx.atr14`; near-miss rejections for similarity, separation min/max, head prominence, shoulder symmetry, neckline slope and span; mirrored paths for the bottom and inverse variants; a complex top that yields both a double bottom and a head and shoulders with no suppression.

## Verification

`pytest test_ta_patterns_reversal.py test_ta_pattern_policy_parity.py` green (22 passed), mypy strict and ruff clean, acceptance greps satisfied (DBL markers 5, HS markers 7, test docstrings 6/6, no `formation_date`, no `TrendLine(`, no fractional Decimal literals).

## Deviations from Plan

- Worktree base check: merge-base differed from the expected commit, so `git reset --hard 41431e4` was applied as instructed.
- Tasks 1 and 2 share one commit rather than two (single module written in one pass).
- Span-minimum near-misses for HS-03 and the DBL-03 maximum use `monkeypatch` of the policy constants (the DBL-03 minimum uses a genuine 9-bar separation), because a sub-10-bar five-swing span cannot clear the 3.0 ATR zigzag filter.

## Known Stubs

None.

## Self-Check: PASSED
