---
phase: 19-backlog-seeds-manual-disclosure-quarterly-de-cumulation
plan: 03
subsystem: etl
tags: [postgres, ledger, manual-kpis, DATA-19]
requires: [19-01]
provides:
  - manual_kpis cache table (additive DDL)
  - engine.etl.manual_kpis loader and CLI (rows_from_ledger, import_manual_kpis, main)
affects: [19-04, 19-06]
tech-stack:
  added: []
  patterns: [git-authoritative ledger with derived Postgres cache, latest entered_at wins]
key-files:
  created:
    - engine/etl/manual_kpis.py
    - engine/tests/test_manual_kpis_etl.py
  modified:
    - infra/schema.sql
    - engine/tests/conftest.py
    - engine/tests/test_schema_sql.py
key-decisions:
  - "Absent or empty ledger loads 0 rows without error; first malformed line aborts with path:line before any upsert"
  - "Table CHECK refuses cumulative basis, mirroring the D-03 upstream rejection"
requirements-completed: [DATA-19]
duration: 8min
completed: 2026-10-05
---

# Phase 19 Plan 03: manual_kpis Cache Loader Summary

Idempotent loader of ledger/manual_kpis.jsonl into an additive manual_kpis Postgres table, with latest-entered_at-wins corrections and path:line validation errors.

## Tasks

| Task | Commit |
|------|--------|
| 1. manual_kpis DDL, conftest TRUNCATE, schema tests | 611bee6 |
| 2. Loader + CLI + tests | a488529 |

## Deviations from Plan

None - plan executed exactly as written.

## Notes

Two integration tests skip without IDX_POSTGRES_TEST_DSN (not set here); unit tests, mypy, ruff and the dry run pass. The committed ledger is empty and was not modified.

## Self-Check: PASSED
