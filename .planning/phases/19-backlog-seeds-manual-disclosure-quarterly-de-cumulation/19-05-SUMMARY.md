---
phase: 19-backlog-seeds-manual-disclosure-quarterly-de-cumulation
plan: 05
subsystem: mcp-idx-data
tags: [mcp, manual-kpis, a4, discrete-quarter]
requires: [19-03, 19-04]
provides:
  - get_manual_kpis idx-data tool (16th tool)
  - A4-only allowlist and citation guidance for manual KPIs and _q ratio keys
affects: [a4 agent, get_fundamental_ratios description]
tech-stack:
  patterns: [register(mcp)-per-module, Envelope-wrapped read tool, literal bound-param SQL]
key-files:
  created:
    - mcp_servers/idx_data/tools/manual_kpis.py
    - engine/tests/test_idx_data_manual_kpis.py
  modified:
    - mcp_servers/envelope.py
    - mcp_servers/idx_data/server.py
    - mcp_servers/idx_data/tools/fundamental_ratios.py
    - engine/tests/test_phase8_coverage.py
    - engine/tests/test_idx_data_no_general_query.py
    - engine/tests/test_agent_definitions.py
    - .claude/agents/a4.md
key-decisions:
  - "get_manual_kpis allowlisted for A4 alone, pinned by test_only_a4_may_cite_manual_kpis"
metrics:
  tasks: 2
  files: 9
  completed: 2026-10-05
---

# Phase 19 Plan 05: get_manual_kpis tool and A4 surface Summary

Read-only `get_manual_kpis(ticker, kpi_key?, periods)` on idx-data over the `manual_kpis` table (fixed literal SQL, bound params, Envelope, `data=None` on a miss, row clamp with `truncated`), scoped to A4, with A4's prompt and the `get_fundamental_ratios` docstring explaining `_q` discrete-quarter keys versus cumulative YTD rows.

## Tasks

| Task | Commit | Notes |
|------|--------|-------|
| 1. Tool, SRC_MANUAL_KPIS, registration, 16-tool pins, integration tests | a46c8c4 | |
| 2. A4 allowlist/prose, `_q` description, A4-only twin tests | 9fe8103 | a4.md now 119 lines (< 120 budget) |

## Deviations from Plan

None - plan executed as written.

## Verification

- Unit/pin tests pass: test_idx_data_no_general_query, test_phase8_coverage, test_agent_definitions, test_mcp_tier_configs, test_phase999_1_coverage. mypy and ruff clean on touched files.
- The 5 new integration tests in test_idx_data_manual_kpis.py were SKIPPED: IDX_POSTGRES_TEST_DSN is unset in the environment and the Docker daemon is not running. They are written but not yet exercised against Postgres; run with docker compose up and the test DSN set.
- Pre-existing ruff errors (6) exist in unrelated files (test_cloud_run_deploy_scripts.py, test_verify_cloud_run_scripts.py); out of scope.

## Self-Check: PASSED
