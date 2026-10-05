---
phase: 19-backlog-seeds-manual-disclosure-quarterly-de-cumulation
plan: 06
subsystem: docs-ops
tags: [runbook, backfill, manual_kpis, ratios]
requires: [19-05]
provides: [RUNBOOK Phase 19 procedures and known limits, live _q backfill on Neon]
affects: [RUNBOOK.md, engine/compute/version.py]
key-files:
  modified: [RUNBOOK.md, engine/compute/version.py]
requirements-completed: [DATA-19, IND-08]
duration: 15min
completed: 2026-10-05
---

# Phase 19 Plan 06: RUNBOOK and live backfill Summary

RUNBOOK now carries Phase 19 procedures (schema apply, KPI entry/correction, ledger load, Cloud Run read grant check, `_q` backfill, fixture refresh) and a six-row known-limits table; `manual_kpis` schema applied and `_q` rows backfilled on the live Neon database.

## Commits
- 79f865a: RUNBOOK sections plus line-length fix in engine/compute/version.py
- bebe7fe: Known limits row 6 filled from the live backfill

## Live results (IDX_POSTGRES_DSN in .env points at Neon, not local)
- Schema applied via `engine.etl.db.apply_schema` (psql could not source `.env` because of an unquoted `&`); `manual_kpis` exists.
- `engine.etl.manual_kpis`: 0 row(s) submitted (ledger empty, still empty).
- `engine.compute.ratios --tickers BBCA,BBRI,CBDK`: BBCA 76, BBRI 65, CBDK 6 rows written at engine_ver 1.1.0 (dry-run first).
- `_q` rows: real values for BBCA 2023Q1, 2024Q3 onward through 2026Q2 and BBRI 2023Q4, 2024Q3 through 2026Q1 (e.g. BBCA 2025Q4 NIM_q 5.93%, BBRI 2025Q4 NIM_q 8.19%). Every `missing_inputs` entry is `missing_period:*` or `no_prior_period`; nothing else.
- Grant check: `has_table_privilege('idx_data_ro','manual_kpis','SELECT')` returned true on Neon. No grant was changed.

## Verification
- Phase test set: passes. Full suite: only known pre-existing failures: test_phase9_coverage.py (2 tests) and one syrupy snapshot. Ruff: remaining errors are in test_cloud_run_deploy_scripts.py and test_verify_cloud_run_scripts.py (not Phase 19). mypy was not re-run repo-wide.

## Deviations
- [Rule 1] engine/compute/version.py line 57 exceeded 100 chars (introduced in 19-04); shortened the comment.
- Live steps ran against Neon because that is what IDX_POSTGRES_DSN is configured to; the writes are the idempotent derived-row upsert.

## Known Stubs
None.

## Self-Check: PASSED
