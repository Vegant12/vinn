---
phase: 21-ta-tier-1-market-structure-levels
plan: 12
subsystem: ta
tags: [operator-gate, policy, live-restamp, integration]
requires: [21-11]
provides: [operator approval of BRK-01/09/10 and Tier 1 parameters, live ta_pivots at 1.1.1, evidence integration tests run]
affects: []
key-files:
  modified: [policy/ta-structure.md, .planning/phases/21-ta-tier-1-market-structure-levels/21-VALIDATION.md]
decisions:
  - "Operator option approve-all (2026-10-07): BRK-01 amended, BRK-09, BRK-10, D-21-04/17/18 and all remaining parameters APPROVED; CLUSTER_WIDTH_ATR re-confirmed. BRK-01 veto closed."
metrics:
  completed: 2026-10-08
---

# Phase 21 Plan 12: Operator re-review gate Summary

The operator reviewed the 1.1.1 firing rates and sensitivity grid and replied `approve-all`. Every ASSUMED row in policy/ta-structure.md is now APPROVED (0 ASSUMED, 29 APPROVED). No value changed, so TA_ENGINE_VER stays 1.1.1 and no snapshot moved.

## Commits
- 83a1351: policy sign-off ("Re-review 21-12"), 21-VALIDATION.md approved
- 246912b: live re-stamp and evidence check recorded
- final docs commit: integration result, this SUMMARY, tracking

## Task 3 (run by the operator; the executor made no credentialed write)
- `python -m engine.ta.store`: all 7 tickers written at ta_engine_ver=1.1.1, as_of 2026-09-10. Pivot counts equal 21-10: BBCA 318, BBRI 355, CBDK 115, PANI 358, PTRO 345, AMMN 220, RAJA 349.
- `python -m engine.ta.evidence --tickers BBCA`: no StalePivotsError. At most one breakout event per (timeframe, trigger_date, direction). The live 2026-09-10 case is now a single breakdown against 6613.59-6686.41 (was two). The top-level ta_engine_ver line was cut off in the operator's paste and not seen; the store output confirms 1.1.1.
- Integration: `pytest engine/tests/test_ta_evidence.py --run-integration -m integration` against the disposable idx_test database on local docker Postgres: 3 passed, no skips. The first attempts failed on a malformed DSN and a wrong container password (operator-side setup, not code).

## Deviations
None to code. Task 2 was applied inline by the orchestrator, not a spawned agent.

## Gaps for closure
None.

## Self-Check: PASSED
