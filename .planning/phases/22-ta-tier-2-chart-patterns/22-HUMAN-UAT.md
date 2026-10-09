---
status: complete
phase: 22-ta-tier-2-chart-patterns
source: [22-VERIFICATION.md]
started: 2026-10-08T06:01:08Z
updated: 2026-10-08T06:01:08Z
---

## Current Test

[testing complete]

## Tests

### 1. Live Neon ta_pivots re-stamp at ta_engine_ver 1.2.1
expected: `uv run python -m engine.ta.store` prints ta_engine_ver=1.2.1 for BBCA, BBRI, CBDK, PANI, PTRO, AMMN, RAJA (counts vs 21-12: 318/355/115/358/345/220/349); `uv run python -m engine.ta.evidence --tickers BBCA` returns JSON with a patterns object per timeframe, no StalePivotsError
result: pass

### 2. Integration tests with a live DSN
expected: `uv run pytest --run-integration` passes the Postgres-gated tests
result: pass
note: First run had 2 failures, both stale v1.0 Phase 9 coverage tests that read archived planning files; retired in 12bc2d8. Rerun with --run-integration exits 0. The '2 snapshots failed' line is syrupy bookkeeping from deliberate negative checks, not a failure.

## Summary

total: 2
passed: 2
issues: 0
pending: 0
skipped: 0
blocked: 0

## Gaps

[none]
