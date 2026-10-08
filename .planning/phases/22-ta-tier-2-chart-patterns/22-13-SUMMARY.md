---
phase: 22-ta-tier-2-chart-patterns
plan: 13
subsystem: testing
tags: [ta, chart-patterns, fixtures, matrix]
requires: ["22-11", "22-02"]
provides:
  - "TA-25 13x7 synthetic fixture matrix with coverage guard"
affects: []
tech-stack:
  added: []
  patterns: ["registered-cell matrix with coverage test"]
key-files:
  created:
    - engine/tests/test_ta_patterns_matrix.py
  modified: []
decisions:
  - "One Fixture table row per family, generic checks per case class; 91 thin @cell functions"
metrics:
  duration: "~40 min"
  completed: 2026-10-08
requirements-completed: [TA-25]
---

# Phase 22 Plan 13: Pattern Fixture Matrix Summary

91-cell (13 families x 7 case classes) synthetic matrix run through the full detect_patterns and pattern_set pipeline, guarded by a coverage test.

## Result

- `uv run pytest engine/tests/test_ta_patterns_matrix.py -q`: 92 passed (91 cells + coverage test).
- ruff and mypy clean; `grep -c "@cell("` = 91; no skip, xfail or integration marks.
- No production code changed.

## Design

Each family has one `Fixture` row (dev, confirms, invalid, near_miss, multiple, conflict, conflict_string). Tops and bottoms, asc/desc triangles, wedges and flags share geometry through `Series.mirror`. Generic checks assert family, status, side, confirmed_on after created_on, invalidation dates and conflict strings explicitly (T-22-46). The reject check first asserts the textbook series detects, so a near-miss cannot pass vacuously.

## Deviations from Plan

- Tasks 1 and 2 landed in a single commit (one file, one registry), commit 3f41683, rather than two.
- Pennant `detect` asserts bullish bias (FLAG-06: bias follows the pole) rather than the neutral TEXTBOOK_BIAS entry.
- Wedge confirmation cells check the earliest-created record of the family, since a second wedge forms after the breakdown.
- No cell needed a monkeypatched parameter and no cell was blocked: no "Blocked cells".

## Known Stubs

None.

## Self-Check: PASSED
