---
phase: 18-reflection-lessons-agent
plan: 04
subsystem: journal-mcp
tags: [lessons, mcp, cas]
requires: [18-01, 18-02]
provides:
  - write_lessons (CAS single writer of policy/lessons.md)
  - get_lessons (capped active-only injection read)
affects: [18-05, 18-06]
key-files:
  modified:
    - mcp_servers/idx_journal/tools/writes.py
    - mcp_servers/idx_journal/tools/reads.py
    - engine/tests/test_commit_decision.py
    - engine/tests/test_phase8_coverage.py
    - engine/tests/test_agent_definitions.py
  created:
    - engine/tests/test_lessons_write.py
    - engine/tests/test_lessons_get.py
key-decisions:
  - "write_lessons re-reads IPS floor, banned terms, ledger and overrides at expected_head; banner count is code-computed"
  - "get_lessons omits citations and carries a non-evidence note"
requirements-completed: [REFL-01, REFL-02]
duration: 25min
completed: 2026-10-03
---

# Phase 18 Plan 04: write_lessons and get_lessons Summary

Two journal MCP tools: write_lessons (CAS write with server-side floor, citation, deletion, language and banner enforcement) and get_lessons (active, floor-met, capped injection read). Journal tool surface is now 13, pinned in every test that pins it.

## Tasks
1. write_lessons CAS tool + 10 tests (c320b18)
2. get_lessons + pinned 13-tool tests (8e89fac)

## Deviations from Plan
None. Test for envelope source uses `SRC_POLICY` ("git:policy") rather than the literal "policy".

## Verification
New tests and the pinned test files pass. Full suite failures are only the known pre-existing ones (test_phase9_coverage x2, test_spike_idx_access resume). mypy repo-wide count unchanged (380, pre-existing); touched files clean; ruff clean on touched files.

## Known Stubs
None.

## Self-Check: PASSED
