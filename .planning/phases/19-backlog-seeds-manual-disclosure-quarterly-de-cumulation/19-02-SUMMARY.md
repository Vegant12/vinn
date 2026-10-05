---
phase: 19-backlog-seeds-manual-disclosure-quarterly-de-cumulation
plan: 02
subsystem: compute
tags: [ratios, decumulation, xbrl, fixtures, IND-08]
requires: []
provides:
  - decumulate_payloads() pure quarterly de-cumulation
  - flow_item_keys() / FLOW_STATEMENTS
  - committed real BBCA/BBRI cumulative-payload fixture
affects: [19-04]
tech-stack:
  added: []
  patterns: [named missing_period gaps, offline fixture capture via production extractor]
key-files:
  created:
    - scripts/capture_decumulation_fixture.py
    - engine/tests/fixtures/decumulation_bbca_bbri.json
    - engine/tests/test_ratios_decumulation.py
  modified:
    - engine/etl/financial_items.py
    - engine/compute/ratios.py
key-decisions:
  - "Flow (IS/CF) items de-cumulated; instant items take previous stored period's value as opening balance; input prior_value never read"
  - "Missing adjacent stored period yields payload None plus named missing_period:<label>, never a guess"
requirements-completed: [IND-08]
duration: 15min
completed: 2026-10-05
---

# Phase 19 Plan 02: Quarterly De-cumulation Foundation Summary

Pure Decimal-exact `decumulate_payloads()` with a golden identity test (Q1 + (Q2-Q1) + (Q3-Q2) + (FY-Q3) == FY) proven against a committed 44 KB fixture of real BBCA/BBRI filings.

## Tasks
1. Capture script and fixture - commit 1f38f50. 14 filings extracted via production `reextract_from_cache`; all status OK (no PARTIAL exception was needed). BBCA 2025 interest_income matches measured values (24366718000000 / 49313964000000 / 73985468000000 / 98912652000000). No 2024 tw1 present, real gap preserved.
2. decumulate_payloads and tests - commit f366f0b. 14 tests pass (including the var/raw drift test, which skips in CI); existing ratio tests and snapshots unchanged; mypy and ruff clean.

## Deviations from Plan
None - plan executed as written. (ruff import-order autofix applied to the test file.)

## Known Stubs
None.

## Self-Check: PASSED
