---
phase: 09-analysis-pipeline
plan: 08
subsystem: mcp-services
tags: [fastmcp, pydantic, git, journal-lock, citation-resolution, idx-journal]

# Dependency graph
requires:
  - phase: 09-analysis-pipeline
    provides: "AnalysisArtifact schema with hard-rule enforcement (plan 09-03), verify_synthesis citation resolver (plan 09-06)"
  - phase: 08-mcp-services-idx-data-idx-journal
    provides: "idx-journal FastMCP server, journal_lock advisory lock, _persist_run_log's lock-but-no-CAS commit shape"
provides:
  - "write_analysis_artifact MCP tool -- the only write path for analysis/<ticker>/<date>/<agent>.md"
  - "ArtifactWriteResult result model"
  - "PENDING_DECISION EventType value (D-06/PIPE-12 parking mechanism)"
affects: [09-09, 09-10, 09-11, 09-12, 09-13, 09-14]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Declarative overwrite instead of CAS for fresh, date-stamped, agent-scoped paths (09-RESEARCH.md Pattern 3): journal_lock + git add + empty-diff check + commit, mirroring daily_engine.py::_persist_run_log rather than write_with_cas"
    - "Schema-as-gate: AnalysisArtifact's own model_validator enforces PIPE-05/06/07/10/11 at construction, so the MCP tool body only has to handle the one thing the schema cannot see -- R3's citations against sibling artifacts on disk (PIPE-08/09)"

key-files:
  created:
    - engine/tests/test_write_analysis_artifact.py
  modified:
    - mcp_servers/idx_journal/tools/writes.py
    - engine/tests/test_commit_decision.py
    - engine/tests/test_phase8_coverage.py

key-decisions:
  - "write_analysis_artifact takes no CAS tokens -- the path is fresh and date-stamped per (ticker, date, agent), so there is no concurrent edit to protect against and PIPE-18 explicitly wants overwrite-on-rerun, not conflict-on-rerun"
  - "No write_report tool added, despite RUNBOOK's Phase-8 known-limits list naming both as Phase-9 work -- the one other Phase-9 report (reports/miscalibration/YYYY-MM.md) is pure Python aggregation with no LLM caller, so a second stdio write surface would add attack surface for no consumer"
  - "A corrupt/unparseable sibling artifact refuses the whole R3 synthesis rather than being silently skipped, so a citation can never resolve against nothing"

requirements-completed: [PIPE-05, PIPE-06, PIPE-07, PIPE-08, PIPE-09, PIPE-10, PIPE-12, PIPE-17, PIPE-18]

duration: 45min
completed: 2026-08-26
---

# Phase 09 Plan 08: write_analysis_artifact MCP tool Summary

**The only write path for analysis artifacts: a schema-gated MCP tool that resolves R3 citations against sibling A-tier findings on disk and refuses a mismatched or uncited figure with a `ToolError` naming the exact discrepancy.**

## Performance

- **Duration:** ~45 min
- **Tasks:** 2 completed
- **Files modified:** 4 (1 created, 3 modified)

## Accomplishments

- `write_analysis_artifact` registered on `idx-journal`: writes, commits and pushes `analysis/<ticker>/<date>/<agent>.md`, with `AnalysisArtifact._hard_rules` (from plan 09-03) doing the PIPE-05/06/07/10/11 gating at parameter-construction time, before the tool body runs at all
- R3 citation resolution wired end-to-end: sibling A-tier artifacts are globbed from the same directory, parsed, and checked via `engine.analysis.citation_resolver.verify_synthesis` (plan 09-06) -- a citation asserting a wrong number is refused with `MISMATCH` and both values named; an uncited numeric claim is refused with `PIPE-08` and the token named; a citation to a missing sibling is refused as `UNRESOLVED`
- `PENDING_DECISION` added to the `EventType` closed vocabulary (D-06/PIPE-12) -- R3 can park a WEAKENED/BROKEN verdict for human resolution via a later `commit_decision()` call, since the D-tier decision router is M4 scope
- `ArtifactWriteResult` models PIPE-18's write result shape distinctly from `WriteResult` (no CAS tokens, no `changed_fields` -- the whole artifact file is rewritten each run)
- 18 tests added (`engine/tests/test_write_analysis_artifact.py`), all green, exercising the tool exclusively through `fastmcp.Client` so every refusal surfaces uniformly as `ToolError`

## Task Commits

Each task was committed atomically:

1. **Task 1: PENDING_DECISION EventType and the ArtifactWriteResult model** - `5c6ba93` (feat)
2. **Task 2: the write_analysis_artifact MCP tool** - `5138c0b` (feat)

_Both tasks were `tdd="true"`; tests were written and run alongside the corresponding production code in each commit rather than as separate RED/GREEN commits, following the same combined-commit convention plan 08-07/08-08 used for this file's other tools._

## Files Created/Modified

- `mcp_servers/idx_journal/tools/writes.py` - `PENDING_DECISION` EventType value, `ArtifactWriteResult` model, `_artifact_subject` helper, `write_analysis_artifact` tool
- `engine/tests/test_write_analysis_artifact.py` - 18 tests covering the EventType vocabulary, `ArtifactWriteResult` shape, the happy path, PIPE-18 rerun/no-op behavior, every hard-rule refusal, PIPE-08/09 citation resolution (match/mismatch/unresolved), PIPE-17 journal-unwritable refusal, path safety, and tool registration/read-back
- `engine/tests/test_commit_decision.py` - `test_exactly_ten_tools_registered` renamed to `test_exactly_eleven_tools_registered`, list extended with `write_analysis_artifact`
- `engine/tests/test_phase8_coverage.py` - `IDX_JOURNAL_TOOLS` extended with `write_analysis_artifact`, count assertion updated from 10 to 11

## Decisions Made

- **No CAS tokens on `write_analysis_artifact`.** Every other write tool in this module (`update_position`, `append_event`, `commit_decision`) takes `expected_head`/`expected_blob` because it patches existing, potentially-concurrently-edited content. Analysis artifacts are written to a path keyed by `(ticker, date, agent)` that no other writer ever touches, so `journal_lock` (serializing against `commit_decision`/daily-brief commits sharing this working tree's index) is sufficient; CAS would only invite a caller to chain a write off tokens that mean nothing here (documented in `ArtifactWriteResult`'s docstring).
- **Corrupt sibling artifact refuses the synthesis, not skips it.** If an R3 citation names an agent whose `.md` file exists but fails to parse, the tool raises `ToolError` immediately rather than treating that agent as absent (which would silently downgrade a real citation to `UNRESOLVED` against a corrupted rather than missing source).
- **The two pre-existing Phase-8 "exactly N tools" tests were updated in this plan**, not deferred -- they pin the *exact* tool surface of the shared `idx-journal` FastMCP server, and adding an 11th tool is this plan's explicit job. Plan 08-08 established the same precedent when it added the 10th tool (`commit_decision`) onto this same server.

## Deviations from Plan

None - plan executed exactly as written. The two "exactly ten tools" test updates are documented above as expected, plan-anticipated consequences (the Task 2 action text explicitly names the `test_all_nine_plan_08_07_tools_are_registered` precedent for exactly this situation), not unplanned deviations.

## Issues Encountered

None.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

`write_analysis_artifact` closes the last write-path gap Phase 8 deliberately left open (`read_analysis_artifacts`'s own docstring named it). Plans 09-09 through 09-14 (agent definitions, orchestrator, scheduled routine) can now call this tool as the terminal step of every analyst/researcher session with no further MCP-side work required. No blockers.

---
*Phase: 09-analysis-pipeline*
*Completed: 2026-08-26*

## Self-Check: PASSED

- FOUND: mcp_servers/idx_journal/tools/writes.py
- FOUND: engine/tests/test_write_analysis_artifact.py
- FOUND: .planning/phases/09-analysis-pipeline/09-08-SUMMARY.md
- FOUND commit: 5c6ba93
- FOUND commit: 5138c0b
