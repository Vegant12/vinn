---
phase: 18-reflection-lessons-agent
plan: 03
subsystem: reflection
tags: [lessons, evidence, detectors, drafts]
requires: [18-01]
provides:
  - gather_evidence (git thesis diffs, overrides, R3 artifacts at pinned head; shallow refused)
  - four D-06 conformance detectors with code-owned counts
  - build_drafts / DraftPlan (floor-gated status, supersede-never-delete)
affects: [18-04, 18-05, 18-07]
key-files:
  created:
    - engine/reflection/evidence.py
    - engine/reflection/detectors.py
    - engine/reflection/drafts.py
    - engine/tests/test_lessons_evidence.py
    - engine/tests/test_lessons_detectors.py
    - engine/tests/test_lessons_drafts.py
key-decisions:
  - "Draft status is derived from the IPS floor in code; LLM only fills prose flagged needs_observation/needs_hypothesis"
  - "Existing lessons are never dropped: superseded with a recorded reason (D-09)"
requirements-completed: [REFL-01, REFL-06]
duration: 20min
completed: 2026-10-03
---

# Phase 18 Plan 03: Evidence, Detectors, Drafts Summary

Code-owned evidence gathering from git at a pinned head, four conformance detectors (D-06) that return () when nothing is found, and a floor-gated draft plan that supersedes rather than deletes.

## Tasks
1. evidence.py + tests (71e4738)
2. detectors.py, drafts.py + tests (f2cf921)

## Deviations from Plan
None of substance. Test override rows use the real OverrideEntry literals (check_id `liquidity`, decision `PROCEED`) rather than placeholder values. `OverrideEntry` is imported from engine.schema.override (loaders does not re-export it for mypy).

## Verification
22 new tests pass; mypy engine/reflection and ruff on touched files clean.

## Known Stubs
None.

## Self-Check: PASSED
