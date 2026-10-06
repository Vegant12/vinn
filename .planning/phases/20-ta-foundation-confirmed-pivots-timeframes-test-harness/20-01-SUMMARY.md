---
phase: 20-ta-foundation-confirmed-pivots-timeframes-test-harness
plan: 01
subsystem: ta
tags: [ta, pivots, schema, versioning]
requires: []
provides:
  - TA_ENGINE_VER stamp (engine/compute/version.py)
  - engine/ta/types.py (Timeframe, TimeframeBar, Pivot, TA_PIVOT_COLUMNS)
  - ta_pivots table (infra/schema.sql)
affects: [20-03, 20-04, 20-05, 20-06, 20-07, 20-08]
tech-stack:
  added: []
  patterns: [frozen hashable dataclasses, version stamp coupled to ENGINE_VER]
key-files:
  created: [engine/ta/__init__.py, engine/ta/types.py, engine/tests/test_ta_types.py]
  modified: [engine/compute/version.py, infra/schema.sql, engine/tests/conftest.py, engine/tests/test_schema_sql.py]
key-decisions:
  - "TA_ENGINE_VER is a third stamp; an ENGINE_VER bump forces a conscious TA decision"
  - "ta_pivots uses computed_as_of (not as_of) and is excluded from the source/as_of fact-table list"
metrics:
  duration: 15min
  tasks: 2
  files: 7
  completed: 2026-10-06
---

# Phase 20 Plan 01: TA Contracts Summary

TA_ENGINE_VER 1.0.0, frozen TA value types, and the ta_pivots table carrying both formation_date and confirmed_date with a NOT NULL, default-free ta_engine_ver.

## Commits
- 2557f58: TA_ENGINE_VER and engine/ta types plus contract tests
- 23dffde: ta_pivots DDL, conftest TRUNCATE, schema tests

## Deviations from Plan

**1. [Rule 3 - Blocking] Stale .venv**
- `.venv` pointed at the pre-rename `idx-research` interpreter path, so pytest/mypy could not run. Removed the (gitignored) `.venv` and ran `uv sync`.

**2. [Rule 1 - Style] Package docstring wrapped**
- The one-line `engine/ta/__init__.py` docstring exceeded ruff E501 (100); wrapped over several lines with identical text.

## Verification notes
- test_ta_types.py (6) and test_schema_sql.py pass; the integration constraint test skips without a test DSN (not run live).
- `uv run mypy` over the whole repo reports 380 pre-existing errors in test files; `engine/ta` and `version.py` are clean. Out of scope.
- test_indicators.py reports "1 snapshot failed" in the syrupy summary both before and after my changes (pre-existing; tests pass).
- indicators.py, ENGINE_VER and RATIO_ENGINE_VER are untouched; schema.sql change is pure addition.

## Known Stubs
None.

## Self-Check: PASSED
