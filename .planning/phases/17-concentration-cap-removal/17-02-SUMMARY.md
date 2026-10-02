---
phase: 17-concentration-cap-removal
plan: 02
subsystem: risk
tags: [risk_verdicts, check_id, sql-scoping, history-retention]
requires: []
provides:
  - "load_risk_verdicts scoped to CHECK_IDS (bound parameter)"
  - "write_date stale-row DELETE scoped to CHECK_IDS"
affects: [17-03]
key-files:
  modified:
    - engine/brief/load.py
    - engine/risk/engine.py
    - engine/tests/test_brief_load.py
    - engine/tests/test_risk_engine.py
decisions:
  - "Scoping lands as a no-op while CHECK_IDS holds six ids; 17-03's narrowing makes it effective (D-05)"
metrics:
  tasks: 2
  files: 4
  completed: 2026-10-02
---

# Phase 17 Plan 02: Live-id scoping of risk_verdicts history paths Summary

Both history-touching SQL paths (`load_risk_verdicts` and `write_date`'s stale-row DELETE) now filter on `check_id = ANY(%(live)s::text[])`, bound from `list(CHECK_IDS)`. Behaviour is unchanged today; after 17-03 narrows `CheckId`, retired rows stay as history and no longer break rendering or get erased on rerun.

## Commits
- 3f6256f: scope load_risk_verdicts (Task 1)
- b5610a7: scope write_date DELETE (Task 2)

## Verification
- Unit tests (SQL text and bound params) and new integration tests pass against the local test Postgres (DSN exported from .env).
- Risk and live-id-related test subset: 16 passed. ruff and mypy clean for touched files.

## Deviations from Plan
None to the code. The docstring example in write_date was updated as specified.

## Deferred Issues (pre-existing, out of scope)
- `test_market_context_computes_ihsg_change_pct` and `test_load_brief_inputs_raises_on_non_trading_day` in test_brief_load.py fail identically with my changes stashed (CalendarRangeError / calendar-dependent). Not caused by this plan.
- Repo-wide ruff (6 errors in test_cloud_run_deploy_scripts.py / test_verify_cloud_run_scripts.py) and mypy (379 errors) failures pre-exist in unrelated files. The `.venv/bin/mypy` shebang is stale; use `uv run python -m mypy`.
- Full `uv run pytest -q` was not completed as a clean gate because of the above.

## Self-Check: PASSED
