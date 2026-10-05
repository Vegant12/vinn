---
phase: 19-backlog-seeds-manual-disclosure-quarterly-de-cumulation
plan: 01
subsystem: ledger / manual data entry
tags: [DATA-19, SEED-002, pydantic, ledger]
requires: []
provides:
  - ManualKpiEntry schema + ManualKpiAdapter
  - ledger/manual_kpis.jsonl (empty, authoritative)
  - scripts/manual_kpi_entry.py CLI
affects: [19 later plans (loader, tool)]
tech-stack:
  added: []
  patterns: [append-only jsonl ledger, one commit per entry]
key-files:
  created:
    - engine/schema/manual_kpi.py
    - scripts/manual_kpi_entry.py
    - ledger/manual_kpis.jsonl
    - engine/tests/test_manual_kpi_schema.py
    - engine/tests/test_manual_kpi_entry.py
  modified:
    - ledger/README.md
decisions:
  - "Cumulative/YTD basis rejected at schema level (D-03)"
  - "Separate schema/ledger from ACCESS-06 (D-01)"
metrics:
  duration: ~10min
  completed: 2026-10-05
---

# Phase 19 Plan 01: Manual KPI ledger Summary

ManualKpiEntry Pydantic schema (discrete_quarter/point_in_time only, required http(s) source_url, single-line capped text) plus a prompt/validate/append/commit CLI with a `--correct` path, writing to an empty git-authoritative `ledger/manual_kpis.jsonl`.

## Tasks

| Task | Commit |
|------|--------|
| 1. Schema, empty ledger, README | cd4fdb3 |
| 2. CLI + tests | b1d521d |

## Verification
Schema (23 tests) and CLI (8 tests) plus existing ACCESS-06 tests pass; mypy and ruff clean on new files; ledger file is 0 bytes; ACCESS-06 files untouched.

## Deviations from Plan
None - plan executed as written. Pre-existing ruff E501 in scripts/daily_engine.py is out of scope (not touched).

## Known Stubs
None.

## Self-Check: PASSED
