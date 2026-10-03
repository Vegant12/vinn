---
phase: 18-reflection-lessons-agent
plan: 07
subsystem: reflection
tags: [script, reflect, budget, REFL-01]
requires: ["18-03", "18-04", "18-05", "18-06"]
provides:
  - "scripts/run_reflection.py operator entry point (on-demand, D-02)"
  - "engine/reflection/agent.py: load_reflect_spec, build_reflect_prompt, verify_against_drafts, write_lessons_in_process"
affects: [18-08]
key-files:
  created: [engine/reflection/agent.py, scripts/run_reflection.py, engine/tests/test_run_reflection.py]
  modified: [engine/tests/test_agent_isolation.py]
key-decisions:
  - "reflect launched through existing dispatch.build_argv/run_agent; dispatch.py untouched"
  - "No prose needed -> in-process write_lessons, no model spend and no budget gate"
requirements-completed: [REFL-01]
completed: 2026-10-03
---

# Phase 18 Plan 07: run_reflection operator script Summary

One on-demand command gathers evidence at the journal head, builds code-owned drafts, and either writes through `write_lessons` in-process or launches the isolated reflect agent, then verifies the committed file against the drafts.

## Tasks

| Task | Commit |
|------|--------|
| 1. Launch helpers + reflect argv isolation test | fc895db |
| 2. scripts/run_reflection.py + 15 tests | 3e0772c |

## Guards
Aborts (exit 1, plain stderr) on: dirty lessons.md, unreachable/misaligned journal ("aborting"), shallow clone, budget refusal (before any subprocess), agent failure, post-run mismatch. `--dry-run` spends and commits nothing.

## Deviations from Plan
None. The plan's `uv run pytest/mypy` commands were run as `uv run python -m ...` per the executor notes. The real (non-dry-run) script was not run against the live journal (plan 18-08).

## Verification
15 new tests plus the isolation test pass; ruff and mypy clean on touched files; full suite shows only the known pre-existing failures (test_phase9_coverage x2, test_spike_idx_access resume).

## Known Stubs
None.

## Self-Check: PASSED
