---
phase: 20-ta-foundation-confirmed-pivots-timeframes-test-harness
plan: 06
subsystem: ta
tags: [ta, pivots, persistence, as-of, ta-engine-ver]
requires: [20-01, 20-04]
provides:
  - engine/ta/store.py (compute_ta_pivots, write_ta_pivots, pivots_as_of, latest_ohlcv_date, main CLI)
  - engine/tests/test_ta_store.py (hermetic contract tests + 9 integration tests)
affects: [21, 20-07, 20-08, 20-09]
key-files:
  created: [engine/ta/store.py, engine/tests/test_ta_store.py]
  modified: []
key-decisions:
  - "ta_pivots write path is delete-then-upsert_many per ticker inside one transaction; no hand-written INSERT"
  - "pivots_as_of is the single as-of reader: ticker/timeframe/as_of keyword-only, validated before any SQL, filters confirmed_date only"
  - "CLI only in Phase 20; scripts/daily_engine.py wiring deferred to Phase 21"
requirements-completed: []
duration: 15min
completed: 2026-10-06
---

# Phase 20 Plan 06: ta_pivots Store Summary

Single validated writer and as-of reader of `ta_pivots`: per-ticker full-replace writes stamped with TA_ENGINE_VER, a `pivots_as_of` accessor that filters on `confirmed_date <= as_of` only, and a CLI (`python -m engine.ta.store`).

## Commits
- f412e9e: store.py plus hermetic contract tests
- 0f92d5e: integration tests (twin equality across dates, ghost removal, adj_factor 0.5 rewrite, stamping, idempotency, CLI)

## Verification
- `uv run pytest engine/tests/test_ta_store.py engine/tests/test_ta_pivots.py` green; mypy and ruff clean.
- Integration tests were run locally with `--run-integration` against a scratch Postgres (pgserver, Python 3.12, since no Docker or postgres server was available): all 20 tests in test_ta_store.py passed.
- scripts/daily_engine.py unmodified.

## Deviations from Plan
None of substance. A redundant `cast` in `_validate_timeframe` was removed to satisfy mypy.

## Known Stubs
None.

## Self-Check: PASSED
