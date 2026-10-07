---
phase: 21-ta-tier-1-market-structure-levels
plan: 08
subsystem: ta
tags: [ta, evidence, cli, versioning, snapshot]
requires: ["21-04", "21-05", "21-06", "21-07"]
provides:
  - engine.ta.evidence (compute_ta_evidence, evidence_to_jsonable, compute_ta_evidence_for, StalePivotsError, main)
  - TA_ENGINE_VER 1.1.0 with tier1 payload snapshot
affects: [21-09, 21-10]
key-files:
  created: [engine/ta/evidence.py, engine/tests/test_ta_evidence.py]
  modified: [engine/compute/version.py, engine/tests/test_ta_engine_ver.py, engine/tests/__snapshots__/test_ta_engine_ver.ambr]
decisions:
  - "D-21-01 honoured: nothing persisted, no SQL writes in evidence.py"
  - "D-21-14: TA_ENGINE_VER 1.0.0 -> 1.1.0"
metrics:
  completed: 2026-10-07
---

# Phase 21 Plan 08: Tier 1 Evidence Assembly Summary

One pure `compute_ta_evidence` call yields bounded, advice-free structure, zones, breakouts and alignment for daily/weekly/monthly, with a stale-pivot-guarded live shell, a JSON CLI, and TA_ENGINE_VER 1.1.0 under a tier1 payload snapshot.

## Tasks and commits

| Task | Commit | Notes |
|------|--------|-------|
| 1 + 2: pure evidence, JSON form, live shell, CLI | 56e3b1b | Both tasks edit the same two files and were committed together |
| 3: TA_ENGINE_VER 1.1.0 and snapshot | 07a9b79 | version, test payload, regenerated .ambr in one commit |

## Verification

- test_ta_evidence.py: 18 passed, 3 integration skipped (IDX_POSTGRES_TEST_DSN not set; collected but skipped, so the stale-pivot, live-vs-pure and no-ohlcv integration tests were not exercised here).
- test_ta_engine_ver / test_ta_types / test_ta_store / test_ta_pivots: pass (the "1 snapshot failed" line is the expected tamper-test message). The `.1` entry was deleted; one entry per test name; `'tier1'` and `'1.1.0'` present in the .ambr.
- mypy and ruff clean on all files touched by this plan. Repo-wide ruff/mypy still report pre-existing errors in unrelated files (cloud_run scripts tests, test_agent_definitions); not touched.
- Acceptance greps: no INSERT/UPDATE/CREATE TABLE, no `formation_date`, no `FROM ta_pivots`, no string-built SQL in evidence.py.

## Deviations from Plan

- [Rule 3] Wrapped the plan's long version.py comment line and the test docstring line to satisfy ruff E501 (content unchanged).
- Tasks 1 and 2 committed together rather than separately (same files, written as one module).
- Worktree was behind the expected base; reset to dd48c73 per the branch check.

## Known Stubs

None.

## Self-Check: PASSED
