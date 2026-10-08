---
phase: 22-ta-tier-2-chart-patterns
plan: 08
subsystem: ta-compute
tags: [triangles, wedges, trendlines, chart-patterns]
requires: ["22-03", "22-04", "22-05"]
provides:
  - engine.ta.patterns_converging (classify_geometry, detect_converging)
affects: [22-11]
key-files:
  created:
    - engine/ta/patterns_converging.py
    - engine/tests/test_ta_patterns_converging.py
requirements-completed: [TA-09, TA-10]
metrics:
  completed: 2026-10-08
---

# Phase 22 Plan 08: Triangles and Wedges Summary

Ascending, descending and symmetrical triangles plus rising and falling wedges are detected from two declared trendlines over settled converging-scale swings, classified by a single exhaustive geometry table.

## Commits
- b609a8f feat(22-08): add triangle/wedge geometry decision table (TRI-03)
- e090cd2 feat(22-08): detect triangles and wedges from declared trendlines (TRI-01..05, WEDGE-01..02)

## What was built
- `classify_geometry(upper_slope, lower_slope)`: one outcome per slope pair, thresholds read at call time. A 225-pair generated grid is checked against an independent oracle; all five families occur.
- `detect_converging(ctx, c)`: trailing runs of 6, 5, 4 settled swings (longest first), line_through only (no TrendLine construction), containment on interior swings, span and convergence gates, at most one candidate per call and only on the bar where the run's last swing settles.
- Levels per TRI-04 / WEDGE-01, height per TRI-05 quantized to 4 dp, five static confidence components, fixed bias per WEDGE-02.

## Deviations from Plan
**1. [Rule 3 - Tooling] Worktree base.** HEAD did not match the expected base; reset to 41431e4 as instructed.

Otherwise the plan was executed as written. Test note: when a run is rejected (span or containment) the detector correctly falls back to a shorter run, so those tests assert the fallback rather than total absence.

## Verification
- test_ta_patterns_converging, test_ta_trendlines, both policy parity tests: green.
- mypy (strict) and ruff clean on both files.

## Known Stubs
None.

## Self-Check: PASSED
