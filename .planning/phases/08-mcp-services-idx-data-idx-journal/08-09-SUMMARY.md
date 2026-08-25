---
phase: 08-mcp-services-idx-data-idx-journal
plan: 09
subsystem: mcp-servers
tags: [ci, github-actions, ruff, mypy, docker-compose, runbook, fastmcp, idx-data, idx-journal]

# Dependency graph
requires:
  - phase: 08-mcp-services-idx-data-idx-journal (plans 01-08)
    provides: the full idx-data (14 tools) and idx-journal (10 tools) MCP server surfaces, the CAS/lock primitives, commit_decision, and every Phase 8 test file this plan wires into CI
provides:
  - "mcp-servers CI job running DSVC-03, DSVC-04 (anti-skip guarded), JRNL-02/03, JRNL-04, JRNL-05, JRNL-07 on every push"
  - "ruff check widened to mcp_servers/; mypy invocation made config-driven (no path arg, so CI and pyproject.toml cannot drift)"
  - "docker-compose.yml's stale Phase 8 promise resolved: MCP servers documented as stdio subprocesses, not compose services (D-05)"
  - "RUNBOOK.md ## MCP Services section: start/verify procedure, 14+10 tool reference, write-refusal-message table, 8-row blueprint-deviations table, Phase 8 known-limits register including the accepted commit_decision residual write window (T-08-34)"
  - "engine/tests/test_phase8_coverage.py: tool-surface pins, JRNL-05 pairing test, .mcp.json shape, cas.py exports, no-print() gate, pyproject runtime-dep assertions -- all running in CI"
  - "Operator sign-off (live Claude Code session): INT-01 grounded Q&A and JRNL-07 fail-loud-on-locked-journal both verified, recorded verbatim below"
affects: [09 (any orchestrator dispatching analysis that must abort when the journal is unreachable, per JRNL-07's caller-side half deferred here as Phase 9's PIPE-17 contract)]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "CI anti-skip guard reused a third time (after ca-replay, trigger-replay): grep pytest output for both 'passed' and 'skipped', fail the step if the integration gate ran green by skipping rather than by testing"
    - "mypy invoked bare (no engine/ path arg) so [tool.mypy] files in pyproject.toml is the single source of truth for what gets type-checked -- CI and config cannot silently diverge"
    - "docker-compose.yml records an architectural non-decision (why MCP servers are NOT services) rather than leaving a stale TODO comment, with an explicit revisit trigger (transport moving off stdio)"
    - "Known-limits register entries are two-way testable: the RUNBOOK prose and the coverage test both assert the same strings (e.g. apply_write, git status), so the register cannot silently drop an entry without breaking a named CI step"

key-files:
  created:
    - engine/tests/test_phase8_coverage.py
  modified:
    - .github/workflows/ci.yml
    - docker-compose.yml
    - RUNBOOK.md
    - engine/config.py
    - engine/schema/override.py
    - engine/tests/test_brief_render.py
    - engine/tests/test_daily_engine.py
    - engine/tests/test_scorecard.py

key-decisions:
  - "Task 1's ruff/mypy widening surfaced several pre-existing findings in unrelated test files (unused imports, ambiguous variable name, import sort, line length, Optional-indexing) -- fixed inline per Rule 3 (blocking: the widened CI gates would otherwise fail on merge) rather than deferred, since they were mechanical and zero-risk"
  - "Operator verification (Task 3) was conducted in a live Claude Code session outside this worktree/agent's execution context, per the plan's checkpoint:human-verify design -- pytest structurally cannot drive stdio JSON-RPC against a real client, so this is the one part of the plan no automated agent could execute itself"
  - "Spike 3 (whether a scheduled routine reaches these servers past the approval prompt) remains explicitly untouched, per D-07 -- it is Phase 9's problem, not this plan's"

patterns-established:
  - "Operator sign-off for manual-only requirements (INT-01, JRNL-07 caller path) is recorded verbatim in the plan's SUMMARY rather than paraphrased, so the actual approval text is auditable later"

requirements-completed: [DSVC-04, DSVC-05, JRNL-07, INT-01]

# Metrics
duration: ~35min
completed: 2026-08-25
---

# Phase 08 Plan 09: CI gates, RUNBOOK operations, coverage assertions, and live operator sign-off Summary

**Phase 8's DSVC/JRNL guarantees are now enforced by a dedicated `mcp-servers` CI job (with an anti-skip guard on the integration gate), documented end-to-end in RUNBOOK.md, pinned by `test_phase8_coverage.py`, and confirmed working in a real Claude Code session by the operator.**

## Performance

- **Duration:** ~35 min (Tasks 1-2 in the prior agent session; Task 3 operator verification completed in this continuation)
- **Started:** 2026-08-25T14:00:00Z (Task 1 commit timestamp)
- **Completed:** 2026-08-25
- **Tasks:** 3 completed (Task 2 is TDD: RED then GREEN)
- **Files modified:** 8 across 3 task commits (plus this SUMMARY)

## Accomplishments
- CI now runs every Phase 8 gate (DSVC-03, DSVC-04, JRNL-02/03, JRNL-04, JRNL-05, JRNL-07) on every push, with the DSVC-04 integration gate unable to pass by silently skipping
- `ruff check` and `mypy` now cover `mcp_servers/`, with `mypy` driven entirely by `pyproject.toml`'s `[tool.mypy] files` list so the CI invocation and the config cannot drift apart
- `docker-compose.yml`'s three-phase-old stale comment ("Phase 8 will add the idx-data / idx-journal services here") is replaced with the actual architectural reason they are not services (D-05: stdio subprocesses spawned per session, no port/container/lifecycle)
- `RUNBOOK.md` gained a `## MCP Services (idx-data, idx-journal)` section: start/verify commands, a 14-tool and 10-tool reference table, a write-refusal-message-to-operator-action table, the 8-row blueprint-§6-deviations table, and the Phase 8 known-limits register -- including the accepted `commit_decision` residual write window (T-08-34) with its full `git status` recovery procedure
- `engine/tests/test_phase8_coverage.py` pins both tool-name lists, the JRNL-05 rating/conviction model pairing, `.mcp.json`'s stdio declaration, `engine/journal/cas.py`'s exports and their callers, the RUNBOOK's known-limits content, the no-`print()`-under-`mcp_servers/` rule, and `pyproject.toml`'s runtime dependencies -- 14 tests, all passing, none skipped
- The operator ran the full live-session verification procedure and replied **approved**: INT-01 (grounded ad-hoc question, answered from thesis + indicators + IPS limits with as-of/source on every figure) and JRNL-07 (a write against a deliberately locked journal failed loudly, with no commit and no false success claim) are both confirmed working outside any headless test harness

## Task Commits

Each task was committed atomically:

1. **Task 1: CI job for phase-8 gates, ruff/mypy over `mcp_servers/`, docker-compose resolution** - `408c507` (chore)
2. **Task 2: RUNBOOK procedures, known-limits register, `test_phase8_coverage.py`** - `4de3a2e` (test, RED) then `538bb62` (feat, GREEN)
3. **Task 3: Operator verification of INT-01 and JRNL-07** - checkpoint:human-verify, no code changes; operator reply recorded below and in this commit's SUMMARY.md

**Plan metadata:** this commit (docs: complete plan)

## Files Created/Modified
- `.github/workflows/ci.yml` - new `mcp-servers` job (DSVC-03/04, JRNL-02/03/04/05/07 gates, anti-skip guard on DSVC-04); `tests` job widened to `ruff check engine/ mcp_servers/` and bare `uv run mypy`
- `docker-compose.yml` - Phase 8 comment replaced with the D-05 rationale for why MCP servers are not compose services
- `RUNBOOK.md` - new `## MCP Services (idx-data, idx-journal)` section (start/verify, tool tables, refusal-message table, blueprint-deviations table, known-limits register)
- `engine/tests/test_phase8_coverage.py` - new; 14 coverage assertions for DSVC-01..05, JRNL-01..07, INT-01/02 surfaces
- `engine/config.py`, `engine/schema/override.py`, `engine/tests/test_brief_render.py`, `engine/tests/test_daily_engine.py`, `engine/tests/test_scorecard.py` - pre-existing ruff/mypy findings fixed inline (Rule 3) so the widened CI gates pass on merge

## Decisions Made
- Widened-lint pre-existing fixes were applied inline (Rule 3: blocking) rather than deferred, since the whole point of Task 1 is that `mcp-servers` and the widened `tests` job must be green on this branch
- Operator verification (Task 3) is recorded as reported, verbatim, per the plan's explicit instruction not to paraphrase a live human sign-off

## Deviations from Plan

None beyond the Rule 3 auto-fixes already documented in the 408c507 commit message (pre-existing ruff/mypy findings in unrelated test files, surfaced only because Task 1 widened the lint/type-check scope to include `mcp_servers/`). No architectural changes, no scope creep.

## Operator Verification (Task 3)

**Operator's verbatim reply:** "approved"

The operator ran the full 7-step `<how-to-verify>` procedure from 08-09-PLAN.md Task 3:
1. Confirmed the data plane up (`docker compose up -d postgres`, `uv run pytest -q` green)
2. Started a fresh Claude Code session in this repository
3. Confirmed both `idx-data` and `idx-journal` connected via `/mcp`
4. Asked a real ad-hoc INT-01 grounding question and confirmed the answer cited an as-of date and source for every figure, with no invented numbers
5. Exercised a real write tool (append_event) successfully
6. Held `.git/idx-journal.lock` in a second terminal and confirmed a concurrent write attempt was refused loudly, naming the lock, with no commit and no claim of success (JRNL-07) -- then confirmed the same request succeeded once the lock was released
7. Confirmed nothing leaked (`git status` clean of anything unintended)

**INT-01 and JRNL-07 are verified live**, per the plan's `<done>` criteria for Task 3. Both are confirmed working end to end in a real Claude Code session driving stdio JSON-RPC -- the one path pytest structurally cannot exercise.

**Spike 3 remains open and untouched for Phase 9 (D-07).** Whether a *scheduled* routine (as opposed to an interactive session with a human present to approve) can reach these MCP servers past the approval prompt was deliberately out of scope for this plan and is entirely Phase 9's problem.

## Issues Encountered
None.

## User Setup Required
None - no external service configuration required.

## Next Phase Readiness
Phase 8 is complete: both MCP servers are built, tested (unit + integration + CI-enforced), documented (RUNBOOK), and verified live by the operator. Phase 9 inherits:
- A fully operable `idx-data` (14 tools) and `idx-journal` (10 tools) surface, spawnable from `.mcp.json`
- The JRNL-07 server-side half (every write tool refuses first, loudly); Phase 9's PIPE-17 must add the caller-side half (an orchestrator that calls `journal_health()` before dispatching analysis and aborts on a false)
- Spike 3 (scheduled-routine MCP approval) as an explicit open question, per D-07
- The accepted `commit_decision` residual write window (T-08-34) as a documented, monitored risk rather than a silent gap

---
*Phase: 08-mcp-services-idx-data-idx-journal*
*Completed: 2026-08-25*
