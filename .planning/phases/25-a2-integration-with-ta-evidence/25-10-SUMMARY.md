---
phase: 25-a2-integration-with-ta-evidence
plan: 10
subsystem: analysis
tags: [gap-closure, WR-01, PIPE-20, D-25-05]
requires: []
provides:
  - R3 prompt names verified agent_ids as an explicit read filter
  - post_synthesis_check hook in dispatch (fail closed, read-only)
  - _r3_citation_audit wired in daily_engine
affects: [engine/analysis/dispatch.py, scripts/daily_engine.py, .claude/agents/r3.md]
key-files:
  modified:
    - engine/analysis/dispatch.py
    - engine/tests/test_dispatch.py
    - scripts/daily_engine.py
    - engine/tests/test_daily_engine.py
    - .claude/agents/r3.md
decisions:
  - "WR-01 closed via option (A): verified agent_ids read filter plus a read-only post-R3 citation audit. Option (B) tombstone rejected."
metrics:
  tasks: 2
  completed: 2026-10-12
---

# Phase 25 Plan 10: R3 restricted to verified analyst artifacts Summary

WR-01 is closed. R3 is told to read only the verified analyst set (`agent_ids=["a4"]` when A2 failed PIPE-20), and the daily engine audits the committed R3 artifact; a citation to an excluded analyst fails the R3 call closed.

## Commits
- Task 1 RED: c6a8e35; GREEN: 7a45da7
- Task 2 RED: bc28125; GREEN: 35fd69d

## Option decision (A vs B)

| Constraint | (A) verified agent_ids filter + audit (chosen) | (B) tombstone failed artifact |
|---|---|---|
| dispatch writes nothing, runs no git | Holds | Breaks |
| journal MCP only writer | Holds | Breaks / new write tool |
| no dual-write | Holds, failed artifact untouched | Breaks (second home for validity) |
| R-tier cites only A-tier | Holds, narrowed to verified | Holds, but reads.py and writes.py must learn tombstones |
| forensic value | Preserved in git | Lost or obscured |

## Changes
- `build_r3_prompt` emits `agent_ids=[...]` (lower-case stems) for the succeeded analysts only; never names an excluded one.
- `dispatch(post_synthesis_check=...)` runs after each successful R3; problems or an exception mark R3 ok=False and append `<T>/R3: ...` to errors (tokens still counted). Still no file writes, no git, one subprocess call site.
- `scripts/daily_engine.py::_r3_citation_audit(repo_root)` reads `analysis/<T>/<D>/r3.md` at HEAD and flags citations outside `citable_ids`; wired into `_llm_analysis_step`.
- `r3.md` instructs R3 to pass exactly the prompt's `agent_ids` and never read or cite others.
- Pre-existing E501 in daily_engine scorecard step fixed by a pure line wrap.

## Accepted residual (T-25-51)
Purely qualitative, uncited reuse of an excluded artifact's prose cannot be detected. PIPE-08 forces every figure R3 states to carry a citation, so numeric reuse is caught; prose-only reuse is a recorded, accepted residual. The R3 artifact is flagged, not reverted, because dispatch writes nothing. The failed A2 artifact stays committed and unmodified.

## Verification
test_dispatch, test_agent_definitions, test_daily_engine, test_daily_pipeline_steps green (integration cases skip without Postgres; the new `post_synthesis_check` wiring assertion runs in plan 25-11). ruff and mypy clean on touched files.

## Deviations from Plan
None. Task 2 RED commit initially lacked the integration wiring assertion edit (a sed failure); it was added with the Edit tool before the RED commit.

## Known Stubs
None.

## Self-Check: PASSED
