---
phase: 26-mobile-push-delivery
plan: 03
subsystem: ci-gate
tags: [ci, mcp, allowlist, github-actions]
requires: [26-01, 26-02]
provides:
  - scripts/check_tool_scope.py (main, diff_scope; exit 0/1/2)
  - .github/workflows/tool-scope.yml (push path-filtered, dispatch, daily 02:23 UTC)
affects: [26-07 deploy, 26-08 live gate run]
key-files:
  created: [scripts/check_tool_scope.py, engine/tests/test_check_tool_scope.py, .github/workflows/tool-scope.yml]
key-decisions:
  - "Exit 2 (unreachable/misconfigured) kept distinct from exit 1 (drift); retry only on transport errors and 502/503/504"
  - "Negative probe calls the first allowed tool with the CI token; success fails the gate"
  - "Client uses explicit fastmcp BearerAuth (verified in installed source)"
requirements-completed: [DELIV-09]
duration: 15min
completed: 2026-10-13
---

# Phase 26 Plan 03: Deployed tool-scope CI gate Summary

CI gate diffing each deployed read service's tools/list (CI list-only token) against the reviewed allowlist in both directions, enforcing forbidden names and a CI-cannot-call probe, with a workflow to run it on push, dispatch and daily.

## Tasks
1. check_tool_scope.py + tests: 7ce812c
2. tool-scope.yml workflow: 06a55a1

## Verification
`uv run pytest engine/tests/test_check_tool_scope.py engine/tests/test_idx_journal_ro.py` green (24 tests). Mutation tests run against the real `reads.register` tools via an in-process client: adding `commit_decision` yields exit 1 naming it, removing `get_lessons` yields exit 1, unmodified passes. Workflow YAML parses; no token echo.

## Deviations from Plan
None. The live run is deferred to Plan 08 (needs Plan 07 deploy and the VINN_CI_TOOLSLIST_TOKEN secret); until then the workflow fails by design.

## Known Stubs
None.

## Self-Check: PASSED
