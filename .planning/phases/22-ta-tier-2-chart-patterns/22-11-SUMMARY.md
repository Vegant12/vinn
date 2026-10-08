---
phase: 22-ta-tier-2-chart-patterns
plan: 11
subsystem: ta
tags: [chart-patterns, lifecycle, orchestration, evidence]
requires: ["22-07", "22-08", "22-09", "22-10"]
provides:
  - "engine.ta.patterns: detect_patterns, pattern_set, pattern_evidence, _first_eval_index"
affects: [22-12]
key-files:
  created:
    - engine/ta/patterns.py
    - engine/tests/test_ta_patterns_lifecycle.py
  modified: []
requirements-completed: [TA-13, TA-12]
duration: 40min
completed: 2026-10-08
---

# Phase 22 Plan 11: Pattern lifecycle and orchestration Summary

detect_patterns replays event-bar-created candidates through a close-based developing/confirmed/invalidated lifecycle (invalidation first, frozen post-confirmation invalidation level, ATR-margin confirmation strictly after creation), and pattern_set/pattern_evidence bound the reported set to 6 with unresolved opposite-bias conflict strings.

## Accomplishments
- `engine/ta/patterns.py`: `_DETECTORS` run only on event bars; immutable identity (PAT-03); PAT-04 pre-invalidation guard; PAT-09 suppression; PSTAT-01..07 replay; levels projected per PSTAT-06; all events built via `build_event`; breakout volume scored at confirmation (CONF-08).
- `pattern_set` (PAT-06/07) and `pattern_evidence` single-call entry point.
- 26 tests covering PSTAT-01..07, PAT-01..09, CONF-08 and the cost bound.

## Task Commits
Tasks 1 and 2 were committed together (same two files, tightly coupled): `1107b77`.

## Deviations from Plan
- Single commit for both tasks instead of one per task (no functional impact).
- No change to `engine/ta/swings.py`: detect_patterns on the BBCA deep daily context (1141 bars) took about 0.03 s, far under the 2 s cost bound, so the bisect optimisation was not needed.
- PAT-04 and PAT-02/03 tests use fabricated or re-levelled candidates injected via monkeypatched `_DETECTORS`, because a natural path cannot produce a close beyond invalidation between the last anchor and creation.

## Known Stubs
None.

## Verification
pytest (lifecycle, confidence, trendlines, reversal, converging, flags, cup, swings) green; mypy strict and ruff clean on both new files.

## Self-Check: PASSED
