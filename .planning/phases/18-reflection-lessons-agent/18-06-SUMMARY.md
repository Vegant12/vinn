---
phase: 18-reflection-lessons-agent
plan: 06
subsystem: reflection
tags: [agents, mcp, r3, REFL-01, REFL-02]
requires: ["18-04"]
provides:
  - "reflect R-tier agent with a single tool (write_lessons)"
  - "idx-journal-only reflect.json MCP config"
  - "r3 reads lessons via get_lessons (non-evidence instruction)"
affects: [.claude/agents/r3.md]
key-files:
  created: [.claude/agents/reflect.md, .claude/mcp-configs/reflect.json]
  modified: [.claude/agents/r3.md, engine/tests/test_agent_definitions.py, engine/tests/test_mcp_tier_configs.py]
decisions:
  - "reflect is modelled as a non-pipeline agent; AgentId, ANALYST_IDS and dispatch._AGENT_IDS unchanged"
metrics:
  tasks: 2
  files: 5
completed: 2026-10-03
---

# Phase 18 Plan 06: reflect agent and r3 lesson wiring Summary

Standalone reflect agent (only `mcp__idx-journal__write_lessons`, idx-journal-only stdio config) plus a two-line r3 edit granting `get_lessons` with a "never evidence, never in citations" instruction; roster tests now treat reflect as non-pipeline.

## Tasks

| Task | Commit |
|------|--------|
| 1. reflect agent, config, r3 edit | 9de7be4 |
| 2. Roster and tier-config tests | 7a149b7 |

## Deviations from Plan

None. Full suite shows only the known pre-existing failures (test_phase9_coverage x2, test_spike_idx_access resume test); ruff clean on touched files.

## Known Stubs

None.

## Self-Check: PASSED
