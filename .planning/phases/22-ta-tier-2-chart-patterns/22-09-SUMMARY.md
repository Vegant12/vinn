---
phase: 22-ta-tier-2-chart-patterns
plan: 09
subsystem: ta-compute
tags: [flags, pennant, chart-patterns]
requires: ["22-03", "22-04", "22-05"]
provides:
  - engine.ta.patterns_flags (detect_flags, pole_for, consolidation, retrace_points)
key-files:
  created:
    - engine/ta/patterns_flags.py
    - engine/tests/test_ta_patterns_flags.py
requirements-completed: [TA-09]
metrics:
  completed: 2026-10-08
---

# Phase 22 Plan 09: Flags and Pennant Summary

Bull flag, bear flag and pennant detector: close-measured 5-ATR pole, bounded consolidation over raw confirmed pivots, convergence deciding pennant vs flag so classification is exclusive.

## Commits
- e4a41e8 feat(22-09): flag and pennant detector (both tasks, one commit)

## Deviations from Plan

**1. [Process] Tasks 1 and 2 committed together.** Helpers and `detect_flags` were written and tested in one pass, so a single commit covers both; no behaviour difference. TDD RED/GREEN commits were not separated.

**2. [Test tooling] FLAG-03 minimum-span test** uses `monkeypatch` on `FLAG_MIN_BARS_DAILY` (read at call time) because path_bars legs >= 2 cannot produce a span under the real minimum of 5.

No production-code deviations. PAT-04 (already-beyond-level creation guard) is not applied here; it belongs to the orchestrating module (22-11).

## Verification
- `uv run pytest engine/tests/test_ta_patterns_flags.py` (16 tests) and the policy parity test: green.
- mypy (strict) and ruff clean on both files.
- Acceptance greps: 13 `# FLAG-0N` markers, 16 test docstrings starting with a FLAG ID, no `TrendLine(`, `formation_date` or Decimal float literals in the module.

## Known Stubs
None.

## Self-Check: PASSED
