---
phase: 25-a2-integration-with-ta-evidence
plan: 05
subsystem: agent-definitions
tags: [a2, pipe-19, pipe-21, pipe-22]
requires: ["25-02", "25-03"]
provides:
  - A2 grants get_technical_setup and get_technical_levels; Technical evidence prompt section
affects: [25-06, 25-07]
key-files:
  modified: [.claude/agents/a2.md, engine/tests/test_agent_definitions.py]
decisions:
  - "A6: A2 calls get_technical_setup daily always, weekly/monthly only when a fired trigger needs it; get_technical_levels only for zones the setup call did not return"
metrics:
  tasks: 2
  files: 2
  completed: 2026-10-12
---

# Phase 25 Plan 05: A2 Prompt and Tool Grant Summary

A2 now holds both technical tools (derived into --allowedTools via the tools: frontmatter), keeps its original call order with setup after indicators, and states PIPE-22 caps and word lists that are test-bound to the schema constants.

## Decisions
A6 call policy as in the frontmatter. Final a2.md length: 104 lines (budget 120).

## Commits
- Task 1 a2.md edit; Task 2 tests (see git log, feat(25-05) and test(25-05)).

## Deviations from Plan
None.

## Known Stubs
None.

## Self-Check: PASSED
test_agent_definitions, test_mcp_tier_configs, test_dispatch all pass; ruff clean on the test file. Full-suite failures remain those logged in deferred-items.md.
