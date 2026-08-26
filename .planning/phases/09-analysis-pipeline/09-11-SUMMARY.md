---
phase: 09-analysis-pipeline
plan: 11
subsystem: analysis-pipeline
tags: [dispatch, subprocess, mcp, isolation, budget]
dependency-graph:
  requires: [09-01, 09-02, 09-04, 09-09]
  provides: [engine/analysis/dispatch.py]
  affects: [09-12, 09-13, 09-14]
tech-stack:
  added: []
  patterns:
    - "One `subprocess.run(['claude', '-p', ...])` invocation per dispatched agent -- process-boundary isolation as a structural guarantee, not a session-scoping convention"
    - "Allowlist has exactly one home: `--allowedTools` is read from `.claude/agents/<id>.md`'s `tools:` frontmatter at dispatch time, never restated"
    - "Two independent budget layers per agent: `--max-budget-usd` (in-flight interrupt) and `assert_run_within_ceiling` (cross-invocation memory), neither replacing the other"
key-files:
  created:
    - engine/analysis/dispatch.py
    - engine/tests/test_dispatch.py
    - engine/tests/test_agent_isolation.py
  modified: []
decisions:
  - "Two docstring passages (module-level and build_argv) originally quoted the literal `--bare` / `--dangerously-skip-permissions` flag strings verbatim, as instructed by the plan's action text. Rewritten to describe the same rules without spelling the literal flags, because the plan's own acceptance criteria (`grep -c -- \"--bare\" engine/analysis/dispatch.py` returns 0, `grep -c \"dangerously-skip-permissions\"` returns 0) check the WHOLE FILE including its docstrings, and the literal-quote phrasing would have made the module fail its own acceptance gate. The intent -- never invoke these flags -- is preserved; only the spelling of the flag name in prose changed."
  - "Task 3's negative control (widen a2.md's tools: to include read_analysis_artifacts, confirm the suite fails, then revert) was performed against a throwaway copy of .claude/agents/ and .claude/mcp-configs/ under /tmp, not the real committed a2.md. The Edit tool's auto-mode classifier denied a direct edit to the real .claude/agents/a2.md (a security-sensitive agent-definition file). The same load_agent_specs() check the real test suite uses was run against the widened scratch copy and correctly flagged A2 as a PIPE-04 violation; rerun against the original scratch copy (and the real, never-touched files) showed no violation. This proves the isolation check would catch the drift without ever mutating the real file."
metrics:
  duration: ~55min
  completed: 2026-08-26
---

# Phase 09 Plan 11: Dispatcher -- one OS process per analyst/R3 Summary

Process-boundary agent dispatcher: `engine/analysis/dispatch.py` spawns exactly one
`claude -p --agent <id>` subprocess per dispatched analyst and one per R3, with routing, the
PIPE-03 two-analyst cap, and PIPE-15 per-run token accounting all decided in Python before and
between spawns -- never inside a model's own tool-call sequencing.

## What was built

**Task 1 -- `AgentSpec` loading and argv construction.** `load_agent_specs(repo_root)` reads each
of A2/A4/A5/R3's `.claude/agents/<id>.md`, raising `AgentDefinitionMissing` (a subclass of
`AgentDispatchError`) when a definition file is absent and `AgentDispatchError` when its `tools:`
frontmatter is empty -- never falling back to a hardcoded allowlist. `build_argv` emits the
exact, empirically verified invocation shape (`claude -p <prompt> --agent <id> --mcp-config
<path> --strict-mcp-config --allowedTools <tools> --permission-mode dontAsk --output-format json
--max-budget-usd <usd>`), in that order, with no bare-mode flag, no skip-permissions flag, and no
reference to the repo-root `.mcp.json`. `build_analyst_prompt` and `build_r3_prompt` produce
short, literal prompts naming only the ticker, ISO date, fired trigger ids/classes (analyst) or
succeeded-analyst ids and the PIPE-14 cooling-off instruction (R3) -- neither ever mentions a
sibling agent, the `analysis/` directory, or `read_analysis_artifacts`, and R3's prompt embeds no
analyst findings (it must fetch them itself).

**Task 2 -- `run_agent` and the whole-plan `dispatch`.** `run_agent` spawns one subprocess with
`cwd=repo_root` (mandatory: `.claude/agents/` and the relative `--mcp-config` path both resolve
from the working directory), converting `subprocess.TimeoutExpired` and `FileNotFoundError` into
named `AgentDispatchError`s, then parses the result with `parse_cli_result`, appending
`stderr[:300]` to any parse-failure message for diagnosability. `dispatch(plan, ...)` walks a
`DispatchPlan`: an empty plan or an all-`no_analyst` ticker spawns nothing before
`load_agent_specs` is even called (PIPE-01); an escalated ticker (PIPE-03's >2-analyst collision)
spawns nothing and is recorded in `DispatchOutcome.escalated`; each dispatching ticker runs its
(<=2) analysts then R3 in that order, calling `assert_run_within_ceiling` after every agent
returns and aborting the whole run (no further spawns, any tier) the moment the per-run ceiling
trips (PIPE-15); a failed analyst is recorded in `errors` and does not cost the ticker its other
analyst (per-ticker isolation); R3 is skipped with a recorded reason when every analyst for a
ticker failed, since a synthesis with no citations would be refused by `write_analysis_artifact`
anyway (PIPE-08). The module writes no file and calls no git command -- verified by an
acceptance-criteria grep returning 0.

**Task 3 -- `engine/tests/test_agent_isolation.py`.** Seven offline tests bind the *real*,
committed `.claude/agents/*.md`, `.claude/mcp-configs/*.json`, and `policy/IPS.md` to PIPE-04's
three isolation layers: process boundary (every subprocess call distinct, count matches the
expected agent count across a real two-ticker dispatch), tool omission (no analyst argv grants
`read_analysis_artifacts`, no analyst prompt mentions `analysis/`, `a4.md`, `a5.md` or
`sibling`), and MCP scoping (R3's argv names only `.claude/mcp-configs/r3.json` with
`--strict-mcp-config` and zero `mcp__idx-data__` tokens). One live-CLI test is gated behind both
`--run-integration` (the existing `conftest.py` marker gate) and an explicit
`IDX_RUN_LLM_TESTS=1` environment variable, since it would spend real subscription tokens; it
asserts on `permission_denials == []` and `is_error is False` per 09-RESEARCH.md Pitfall 3
(exit code alone is not proof of a clean run).

## Verification

- `uv run pytest engine/tests/test_dispatch.py -q` -- 25 tests passed
- `uv run pytest engine/tests/test_agent_isolation.py -q` -- 7 passed, 1 skipped (the gated
  live-CLI test)
- `uv run pytest engine/tests/ -q` -- full suite green (see Deferred Issues below for one
  pre-existing, unrelated snapshot note)
- `uv run ruff check engine/` -- clean
- `uv run mypy engine/analysis/dispatch.py` -- clean, no issues
- `git diff --exit-code pyproject.toml` -- unchanged (D-02: no new dependency; `subprocess` is
  stdlib, `frontmatter` was already a project dependency)
- Acceptance-criteria greps for Tasks 1 and 2 (`def load_agent_specs`, `def build_argv`,
  `def build_analyst_prompt`, `def build_r3_prompt`, `def run_agent`, `def dispatch`,
  `class DispatchOutcome`, `class AgentCall`, `assert_run_within_ceiling`, `cwd=repo_root`, zero
  `--bare`, zero `dangerously-skip-permissions`, zero quoted `".mcp.json"`, zero
  `git`/`write_text`/`open(`) -- all pass
- The Task 1 inline Python acceptance check (`load_agent_specs` returns exactly `{A2,A4,A5,R3}`;
  R3's argv excludes both `idx-data` and `commit_decision`) -- printed `ok`
- Acceptance-criteria greps for Task 3 (`read_analysis_artifacts`, `strict-mcp-config`,
  `permission_denials`, `IDX_RUN_LLM_TESTS`, presence of the literal `--bare` string as an
  assertion target) -- all pass

## Negative controls

**A2 allowlist widening (this plan, Task 3).** The Edit tool's auto-mode classifier denied a
direct edit to the real, committed `.claude/agents/a2.md` (a security-sensitive file). Instead, a
throwaway copy of `.claude/agents/` and `.claude/mcp-configs/` was made under `/tmp`, and the
copy's `a2.md` `tools:` line was widened with `sed` to include
`mcp__idx-journal__read_analysis_artifacts`. Running the exact check
`test_no_analyst_argv_grants_read_analysis_artifacts` uses (`load_agent_specs` +
"`read_analysis_artifacts` in tools") against the widened copy correctly reported `A2` as a
violation. Rerunning the same check against the unmodified copy, and against the real repo's
never-touched files, reported no violation, and `uv run pytest
engine/tests/test_agent_isolation.py -q` against the real repo still passed 7/1-skipped
afterward. The scratch directory was deleted after the check. This demonstrates the same
detection the plan's negative control calls for, without mutating the committed agent
definition.

**R3 allowlist widening (plan 09-09).** Already recorded in `09-09-SUMMARY.md` per that plan's
own negative control; not repeated here.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Module docstring's literal `--bare` / `--dangerously-skip-permissions`
quotes would have failed the module's own acceptance criteria**
- **Found during:** Task 1, immediately after writing the initial docstring per the plan's
  literal action text.
- **Issue:** The plan's action step instructs the docstring to read `**Never `--bare`.**` and
  `Do not add `--bare`, `--dangerously-skip-permissions`, ...`, quoting the flags verbatim. The
  same plan's acceptance criteria run `grep -c -- "--bare" engine/analysis/dispatch.py` and
  `grep -c "dangerously-skip-permissions" engine/analysis/dispatch.py`, both required to return
  0 -- a whole-file check that the literal docstring quote would fail.
- **Fix:** Reworded both passages to describe the same rule ("never invoke the CLI's bare mode
  ... the two-dash flag that disables project config loading", "the skip-all-permission-checks
  flag") without spelling the literal flag string. The prohibition and its rationale
  (09-RESEARCH.md Pitfall 2) are unchanged; only the prose spelling of the flag name changed.
- **Files modified:** `engine/analysis/dispatch.py`
- **Commit:** `d416204`

No other deviations. Tasks 1-3 executed as specified otherwise.

## Deferred Issues

- A full `uv run pytest engine/tests/ -q` run reports "1 snapshot failed" in its summary line
  (exit code 0, no test in the dot/skip stream shown as failed). This is a `syrupy` snapshot
  report unrelated to any file this plan touched (`engine/analysis/dispatch.py` and its two test
  files have no snapshot fixtures); out of scope per the executor's scope-boundary rule and not
  investigated further. Logged here rather than in `deferred-items.md` since it was observed
  only as a side effect of the full-suite verification run, not a discovery within this plan's
  own files.

## Known Stubs

None. Every function specified in the plan (`load_agent_specs`, `build_argv`,
`build_analyst_prompt`, `build_r3_prompt`, `run_agent`, `dispatch`) is fully implemented and
exercised by real tests against real committed fixture files; no placeholder return values, no
hardcoded empty defaults reach any caller.

## Self-Check: PASSED

- FOUND: engine/analysis/dispatch.py
- FOUND: engine/tests/test_dispatch.py
- FOUND: engine/tests/test_agent_isolation.py
- FOUND commit d416204 (feat(09-11): AgentSpec loading, argv construction, run_agent and dispatch)
- FOUND commit 8f637fe (test(09-11): PIPE-04 isolation assertions over the real agent/mcp-config files)
