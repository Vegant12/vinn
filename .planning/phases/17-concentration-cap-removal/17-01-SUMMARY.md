---
phase: 17-concentration-cap-removal
plan: 01
subsystem: testing
tags: [risk, brief, syrupy, regression-golden]
requires: []
provides:
  - Brief risk-section absence degradation tests (absent / live_pass / live_breach)
  - RISK-12 golden pinning liquidity / ticker_flag / correlated_cluster rows pre-removal
affects: [17-03]
key-files:
  created:
    - engine/tests/__snapshots__/test_risk_checks.ambr
  modified:
    - engine/tests/test_brief_render.py
    - engine/tests/__snapshots__/test_brief_render.ambr
    - engine/tests/test_risk_checks.py
    - engine/tests/test_record_override.py
    - engine/tests/test_journal_lock_retrofit.py
    - .pre-commit-config.yaml
key-decisions:
  - "syrupy .ambr snapshots excluded from the trailing-whitespace pre-commit hook"
metrics:
  duration: ~20min
  completed: 2026-10-02
requirements: [RISK-12]
---

# Phase 17 Plan 01: Pre-removal tests Summary

Absence-first brief degradation tests and a ruleset_ver-excluded RISK-12 golden were written and pass on the pre-removal code; generic fixtures moved off retired check ids.

## Tasks
1. Brief absence tests + live-id render fixtures - 66b58f3
2. RISK-12 live-check golden + override/journal-lock fixture migration - 7ada21d

## Deviations from Plan

**1. [Rule 3 - Blocking] trailing-whitespace hook broke syrupy snapshots**
- The hook stripped trailing spaces from `test_brief_render.ambr` (HEAD has 37 such lines), failing the golden tests. Added `exclude: '\.ambr$'` to that hook in `.pre-commit-config.yaml`. Commit 66b58f3.

**2. [Rule 3 - Blocking] Stale venv after repo rename**
- `.venv/bin/pytest` shebang pointed at the old `idx-research` dir. Ran tests as `uv run python -m pytest` instead; no repo change.

## Deferred / Out of scope
- `uv run ruff check engine/ mcp_servers/` (6 errors, e.g. test_cloud_run_deploy_scripts.py) and `uv run mypy` (378 errors) fail on pre-existing code; files touched here are ruff-clean.
- `engine/tests/test_phase9_coverage.py` fails (missing `.planning/phases/09-analysis-pipeline/09-VALIDATION.md`); unrelated and pre-existing.
- A full-suite run did not complete within the tool timeout; the four touched test files pass.

## Known Stubs
None.

## Self-Check: PASSED
