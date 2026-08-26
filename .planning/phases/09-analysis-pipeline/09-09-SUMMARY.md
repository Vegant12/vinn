---
phase: 09-analysis-pipeline
plan: 09
subsystem: llm-pipeline
tags: [claude-agents, fastmcp, pydantic, frontmatter, tools-allowlist, pytest]

# Dependency graph
requires:
  - phase: 09-analysis-pipeline (plan 09-03/09-08)
    provides: AnalysisArtifact schema (RATING_LITERALS/VALUATION_PHRASES/data_gaps) and the write_analysis_artifact/append_event MCP tools this plan's agent bodies instruct agents to call
  - phase: 09-analysis-pipeline (Spike 3)
    provides: verdict that a headless claude -p session reaches a project MCP server with no blocking approval prompt (gate for this plan)
provides:
  - .claude/agents/{a2,a4,a5,r3}.md — the four Phase 9 agent definitions with exact tools: allowlists
  - engine/tests/test_agent_definitions.py — 37 data-driven CI assertions pinning those allowlists
affects: [09-11 (dispatcher/orchestrator), 09-12 (daily brief assembly), 09-13 (CI rating-vocabulary check)]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "tools: as an allowlist is the primary HARD RULE enforcement layer for agent definitions; the prompt body is defense-in-depth, never the guarantee"
    - "Import both MCP servers for their registered tool names without invoking lifespan (FastMCP registers @mcp.tool at import time), verified safe with no live Postgres pool"

key-files:
  created:
    - .claude/agents/a2.md
    - .claude/agents/a4.md
    - .claude/agents/a5.md
    - .claude/agents/r3.md
    - engine/tests/test_agent_definitions.py
  modified: []

key-decisions:
  - "Verified both mcp_servers/idx_data/server.py and mcp_servers/idx_journal/server.py import cleanly without a database connection (lifespan is not invoked at import time), so Test 9 uses live imports as the primary ground truth rather than the verbatim-mirror fallback the plan allowed for"
  - "Fixed a markdown blockquote line-wrap bug in the Test 12 body-normalization step (stripping '> ' prefixes before collapsing whitespace) after the first test run caught a real parsing bug in the harness, not the agent files"

patterns-established:
  - "Every A-tier agent body's 'Forbidden: the tokens ... and the phrases ...' sentence is machine-parsed and each token/phrase is re-checked against rating_vocabulary_hits(), so the prompt's claimed vocabulary can never silently drift from what engine/schema/analysis_artifact.py actually enforces (PIPE-05 three-layer consistency, Test 12)"

requirements-completed: [PIPE-04, PIPE-11, PIPE-13]

# Metrics
duration: 45min
completed: 2026-08-26
---

# Phase 9 Plan 9: A2/A4/A5/R3 Agent Definitions Summary

**Four `.claude/agents/*.md` files with exact `tools:` allowlists that make blueprint 8.2's two HARD RULEs structural (no tool omitted from the session can be reached by any prompt injection), backed by 37 data-driven pytest assertions that fail CI the moment an allowlist widens.**

## Performance

- **Duration:** ~45 min
- **Started:** 2026-08-26 (worktree base 2781dac949239afc91f1a618afbdcd222fd68424)
- **Completed:** 2026-08-26
- **Tasks:** 3
- **Files modified:** 5 (all created, none modified)

## Accomplishments

- Wrote `.claude/agents/a2.md`, `a4.md`, `a5.md` — the three A-tier analyst definitions, each with a `tools:` allowlist that omits `read_analysis_artifacts` and every write tool but `write_analysis_artifact`, and a body stating HARD RULE 1, the prompt-injection posture, and the full `write_analysis_artifact` output contract.
- Wrote `.claude/agents/r3.md` — the research-manager definition, six-tool allowlist with zero `mcp__idx-data__*` tokens and no `commit_decision`, body specifying the `INTACT`/`STRENGTHENED` → `REVIEW` and `WEAKENED`/`BROKEN` → `PENDING_DECISION` event branches and the mandatory `disconfirming_evidence` section.
- Wrote `engine/tests/test_agent_definitions.py` — 37 tests (13+ distinct assertion groups, several parametrized over the four agent ids) covering roster/routing consistency, tool-allowlist shape, HARD RULE 1/2, and PIPE-04/05/06/07/08/10/11/13, D-06/D-07.
- Confirmed via live import that both MCP servers' tool registries are available without a database connection, so Test 9 checks every `mcp__` token in every agent's `tools:` list against the servers' real registered tool names rather than a static mirror.
- Ran the mandated negative control: widening `r3.md`'s tools with `mcp__idx-data__get_ohlcv` fails `test_r3_has_zero_idx_data_tools`; reverting restores 37/37 green. Confirmed the reverted file has zero `git diff`.

## Task Commits

Each task was committed atomically:

1. **Task 1: the three A-tier agent definitions** - `53fb92e` (feat)
2. **Task 2: the R3 research-manager definition** - `4dad7e7` (feat)
3. **Task 3: engine/tests/test_agent_definitions.py** - `0ccf3da` (test)

**Plan metadata:** committed separately by the orchestrator after all worktree agents in the wave complete (this executor does not write STATE.md/ROADMAP.md, per parallel-execution instructions).

## Files Created/Modified

- `.claude/agents/a2.md` - Technical analyst (A2): `get_quote`/`get_ohlcv`/`get_indicators`/`get_flags`/`get_index`/`get_triggers` + `write_analysis_artifact`
- `.claude/agents/a4.md` - Disclosure analyst (A4): `get_announcements`/`get_financials`/`get_corporate_actions`/`get_flags`/`get_triggers` + `write_analysis_artifact`
- `.claude/agents/a5.md` - Macro analyst (A5): `get_macro`/`get_index`/`get_triggers` + `write_analysis_artifact`
- `.claude/agents/r3.md` - Research manager (R3): `read_analysis_artifacts`/`get_position`/`read_policy`/`get_open_predictions`/`write_analysis_artifact`/`append_event` — no `idx-data` tool, no `commit_decision`, no `update_position`
- `engine/tests/test_agent_definitions.py` - 373-line data-driven test suite over all four agent files

## Decisions Made

- **Live MCP server import over static mirror for Test 9.** The plan allowed falling back to a hardcoded 14+11 tool-name mirror "if the servers cannot be imported without a database". I verified empirically (`uv run python -c "..."`) that both `mcp_servers.idx_data.server` and `mcp_servers.idx_journal.server` import and answer `list_tools()` cleanly with no Postgres connection — FastMCP's `@mcp.tool` decorators register at import time, and the `lifespan` callable (which opens the pool) is never invoked outside an actual server run. Used the live-import path as ground truth, with the verbatim mirror retained as a documented fallback and a decorator-count assertion (`test_mcp_tool_name_mirror_matches_decorator_count`) keeping it honest even though the primary path is in use.
- **PIPE-05 three-layer consistency check parses the agent body's own "Forbidden: ..." sentence.** Rather than hand-copying `RATING_LITERALS`/`VALUATION_PHRASES` into the test, Test 12 extracts the exact comma-separated token/phrase lists each A-tier body claims are forbidden and re-checks each one against the schema's own `rating_vocabulary_hits()`. This makes it structurally impossible for a future prompt edit to advertise a forbidden word the code does not actually enforce.

## Deviations from Plan

None architectural. Two small in-flight fixes during Task 3's own verification loop (Rule 1 — bug in the test harness I was actively writing, not in delivered agent content):

### Auto-fixed Issues

**1. [Rule 1 - Bug] Test 12's body-normalization step mis-parsed a phrase that wrapped across a markdown blockquote line**
- **Found during:** Task 3, first `pytest` run of the new suite
- **Issue:** `.claude/agents/a2.md`'s HARD RULE 1 section is written as a `>`-prefixed markdown blockquote; the phrase "worth buying/selling" wraps across two `> `-prefixed lines. Collapsing whitespace without first stripping the blockquote marker produced the literal substring `"worth > buying/selling"`, which `rating_vocabulary_hits()` correctly does not flag (it isn't real text) — a genuine test-harness bug, not a defect in the agent file's actual guarantee.
- **Fix:** Added a line-level `> ` strip before whitespace-collapsing in `test_a_tier_forbidden_vocabulary_claim_is_a_subset_of_the_schema`.
- **Files modified:** `engine/tests/test_agent_definitions.py`
- **Verification:** All 37 tests pass after the fix; re-ran the exact phrase list through `rating_vocabulary_hits()` interactively to confirm every token/phrase in all three A-tier bodies is genuinely flagged.
- **Committed in:** `0ccf3da` (part of Task 3 commit — found and fixed before the task's own commit, not a separate patch)

**2. [Rule 3 - Blocking] `"None found" is not acceptable` phrase split across a markdown line-wrap in r3.md, breaking a literal `grep` acceptance check**
- **Found during:** Task 2, self-verification of acceptance criteria before commit
- **Issue:** The mandatory-disconfirming-evidence sentence wrapped `"None\n   found" is not acceptable` across two lines, so `grep -q '"None found" is not acceptable' .claude/agents/r3.md` failed even though the content was semantically present.
- **Fix:** Reflowed the paragraph so the quoted phrase stays on one line.
- **Files modified:** `.claude/agents/r3.md`
- **Verification:** `grep -q '"None found" is not acceptable' .claude/agents/r3.md` now succeeds; file still under the 150-line budget (107 lines).
- **Committed in:** `4dad7e7` (part of Task 2 commit)

---

**Total deviations:** 2 auto-fixed (1× Rule 1, 1× Rule 3), both caught and fixed during this plan's own verification loop before the affected task's commit.
**Impact on plan:** No scope creep — both fixes are exact-wording corrections needed to satisfy this plan's own stated acceptance criteria; no behavior outside the plan's scope was touched.

## Issues Encountered

None beyond the two items above.

## TDD Gate Compliance

Task 3 is marked `tdd="true"`, but its "feature under test" (the four `.claude/agents/*.md` files) was built in Tasks 1–2 of this same plan, each already committed with its own `feat` commit before Task 3 began. A classical RED phase (write a failing test against not-yet-existing code) does not apply here: the artifacts were correct by construction from the moment they were written, per each task's own acceptance criteria, which were verified independently before Task 3 started.

In place of a RED→GREEN commit pair, the plan itself mandates an equivalent falsifiability proof: Task 3's acceptance criteria require a **negative control** — deliberately widen `r3.md`'s `tools:` list, prove the suite fails, then revert and prove it passes again. That control was executed exactly as specified:

- **Widened** (`r3.md` tools + `mcp__idx-data__get_ohlcv`): `uv run pytest engine/tests/test_agent_definitions.py -x` → `test_r3_has_zero_idx_data_tools` **FAILED** with `AssertionError: r3.md tools must contain zero mcp__idx-data__* tokens ... found ['mcp__idx-data__get_ohlcv']`.
- **Reverted**: `uv run pytest engine/tests/test_agent_definitions.py -x` → **37 passed**, and `git diff --stat .claude/agents/r3.md` showed zero diff (the edit-then-revert left no trace).

This is the mechanism the plan actually asks for in lieu of a RED gate — proof the suite can genuinely fail, not merely that it currently passes — and it is satisfied. The single git commit for Task 3 (`0ccf3da`, type `test`) is consistent with `task_commit_protocol`'s "Test-only changes" category, since this task adds no implementation code, only assertions over already-committed artifacts.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- `.claude/agents/{a2,a4,a5,r3}.md` exist and are CI-pinned; plan 09-11 (dispatcher/orchestrator) can now shell out `claude -p --agent a2/a4/a5/r3 ...` against these definitions.
- `engine/tests/test_agent_definitions.py` will fail CI the moment any future edit widens a `tools:` list, adds a forbidden Claude Code tool, or lets an agent-body's claimed forbidden vocabulary drift from `engine/schema/analysis_artifact.py`'s actual enforcement — this is the guard rail plan 09-13's CI rating-vocabulary check can build on rather than duplicate.
- No blockers. `git diff --exit-code .mcp.json .claude/mcp-configs/` confirms this plan touched neither file, as the plan's own verification section requires.

---
*Phase: 09-analysis-pipeline*
*Completed: 2026-08-26*

## Self-Check: PASSED

- FOUND: .claude/agents/a2.md
- FOUND: .claude/agents/a4.md
- FOUND: .claude/agents/a5.md
- FOUND: .claude/agents/r3.md
- FOUND: engine/tests/test_agent_definitions.py
- FOUND: .planning/phases/09-analysis-pipeline/09-09-SUMMARY.md
- FOUND commit: 53fb92e
- FOUND commit: 4dad7e7
- FOUND commit: 0ccf3da
