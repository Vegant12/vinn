---
phase: 17-concentration-cap-removal
plan: 04
subsystem: docs
tags: [docs, runbook, follow-ups, RISK-09, RISK-11]
requires: ["17-03"]
provides:
  - "RUNBOOK, report-conventions and docstrings consistent with the cap removal"
  - "Five operator follow-ups recorded in STATE.md"
key-files:
  modified:
    - RUNBOOK.md
    - policy/report-conventions.md
    - engine/triggers/positions.py
    - engine/risk/portfolio.py
    - engine/tests/test_daily_engine.py
    - .planning/STATE.md
metrics:
  tasks: 2
  commits: a9d9ccc
  completed: 2026-10-02
---

# Phase 17 Plan 04: Doc sweep and operator follow-ups Summary

RUNBOOK now states the three live risk checks and the Phase 17 retirement, the known-limits table swaps the grandfather row for an accurate `position_cap_pct` row, and docstrings quote the new IPS Scope wording. Five operator-decision items are recorded in STATE.md and none were acted on.

## Commits
- a9d9ccc docs(17-04): sweep docs and docstrings for retired caps (Task 1)
- Task 2 changes (STATE.md) are in the final metadata commit.

## Final audit
- `uv run pytest -q`: only known pre-existing failures (test_phase9_coverage x2, plus those listed in 17-03); 14 snapshots passed, 1 snapshot failure matches the stashed baseline noted in 17-03. `test_live_checks_golden` passes, no snapshot update.
- ruff: 6 pre-existing errors (cloud_run deploy script tests). mypy: 378 errors, same as baseline.
- `pytest --collect-only | grep -c archive`: 0.
- grep audit: remaining hits are only `engine/schema/risk_verdict.py` (RETIRED_CHECK_IDS, grandfathered field/validator), `engine/risk/checks.py` (history-only wording and `grandfathered=False`), `engine/risk/version.py` and `engine/brief/load.py` (retirement notes), `mcp_servers/idx_data/tools/triggers_risk.py` (grandfathered column), tests that seed history or reject retired ids, and the IPS removal section. None present the caps as live.
- `positions/`, `engine/schema/position.py`, `engine/schema/watchlist.py` unchanged.

## Deviations from Plan
None. The RUNBOOK Phase 5 section did not enumerate the checks, so the three-check sentence was added after the "What gets written" paragraph.

## Self-Check: PASSED
