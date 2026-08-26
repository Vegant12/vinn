---
phase: 09-analysis-pipeline
plan: 12
subsystem: api
tags: [orchestration, pydantic, postgres, pytest, mcp]

# Dependency graph
requires:
  - phase: 09-04
    provides: engine/analysis/budget.py (PIPE-15 token/cost ceiling gate)
  - phase: 09-05
    provides: engine/analysis/miscalibration.py (PIPE-16 escalation gate) and engine/ops/heartbeat.py's escalation KPI section
  - phase: 09-10
    provides: engine/brief/load.py's pending-decision surfacing this step's dispatched analysis feeds into
  - phase: 09-11
    provides: engine/analysis/dispatch.py (the subprocess-per-agent orchestrator this step calls)
provides:
  - "scripts/daily_engine.py::_llm_analysis_step -- D-03's LLM analysis step wired into run_date between write_risk and load_brief_inputs"
  - "Four preflight gates (PIPE-01 empty trigger set, PIPE-17 journal writable, PIPE-15 budget, PIPE-16 escalation) that return before any subprocess exists"
  - "scripts/daily_engine.py::_cooling_off_map -- PIPE-14 per-ticker cooling-off verdicts built from positions/*.md and the calendar oracle"
  - "RunLogRow.token_usage now carries the run's real summed dispatch token count instead of a hardcoded 0"
  - "reports/status.md gains an escalation-rate KPI section when stats were computed this run"
affects: [10-verification, future-phases-reading-run-log-token-usage]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Preflight gates that return early INSIDE a helper function, called through step() only to catch an unexpected crash -- not to catch the gates themselves, which must abort rather than be swallowed"
    - "A stubbed monkeypatch spy pattern (_spy()) recording (args, kwargs) tuples on .calls, reused across 16 of this plan's integration tests"

key-files:
  created: []
  modified:
    - scripts/daily_engine.py
    - engine/tests/test_daily_engine.py
    - engine/tests/test_daily_engine_idempotent.py

key-decisions:
  - "check_journal imported as a plain Python function (never a claude -p subprocess) per 09-RESEARCH.md Pitfall 4 -- a token-spending preflight would defeat its own purpose"
  - "The PIPE-16 escalation-gate failure path fails OPEN (dispatches anyway) rather than closed, deliberately: it is a noise circuit-breaker, not a safety interlock, and the budget gate above already bounds worst-case spend"
  - "No cost_usd field added to RunLogRow -- D-02 makes total_cost_usd a subscription estimate, not a charged amount, and the Phase 7 schema's extra=forbid contract stays untouched"

patterns-established:
  - "Gate functions inside a step()-wrapped call: the outer step() catches only unexpected crashes; each gate's own early-return is the actual abort mechanism"

requirements-completed: [PIPE-01, PIPE-14, PIPE-15, PIPE-16, PIPE-17]

# Metrics
duration: 55min
completed: 2026-08-26
---

# Phase 09 Plan 12: D-03 LLM Analysis Step Summary

**Wired the D-03 LLM analysis step (routing → dispatch → R3) into `run_date` with four token-spend preflight gates (PIPE-01/14/15/16/17), and replaced `RunLogRow.token_usage`'s hardcoded zero with the run's real dispatched token count.**

## Performance

- **Duration:** 55 min
- **Tasks:** 2
- **Files modified:** 3

## Accomplishments

- `_llm_analysis_step` sits between `write_risk` and `load_brief_inputs` in `run_date`, exactly per D-03's ordering contract, and returns having spawned nothing on a quiet day, an unwritable journal, a breached monthly/per-run budget, or a breached 30% escalation gate
- `_cooling_off_map` (PIPE-14) builds a per-dispatched-ticker `CoolingOffVerdict` map from `positions/*.md` and the calendar oracle, tolerating a single bad position file without silencing the rest of the map
- `RunLogRow.token_usage` now carries `DispatchOutcome.total_tokens` (0 on a quiet day, dry run, or gate-aborted run) instead of the pipeline-wide hardcoded `0`
- `reports/status.md` gains a `## Escalation rate (KPI)` section when `EscalationStats` were computed this run, and renders byte-identical to before when they were not
- 18 new tests covering all four gates, dispatch composition (plan + cooling-off), the PIPE-14 suppression rule, step-ordering, crash containment, and token-usage persistence/rerun semantics

## Task Commits

Each task was committed atomically:

1. **Task 1: the four preflight gates and the LLM analysis step** - `f203981` (feat)
2. **Task 2: token accounting into RunLogRow and the escalation KPI into status.md** - `cf46d8f` (feat)

## Files Created/Modified

- `scripts/daily_engine.py` - `_llm_analysis_step`, `_cooling_off_map`, the `run_date` call site, `_build_run_log_row`'s `token_usage` param, `_persist_run_log`'s `escalation` param
- `engine/tests/test_daily_engine.py` - 18 new tests (11 for the gates/step, 7 for token accounting/escalation KPI); tightened the pre-existing zero-token import filter
- `engine/tests/test_daily_engine_idempotent.py` - `_FakeTriggerOutcome` gained a `.fired = ()` attribute the new step reads

## Decisions Made

- `check_journal` is a direct Python call, never a subprocess (09-RESEARCH.md Pitfall 4 / CLAUDE.md's four-plane rule)
- The escalation gate (gate 4) fails open on its own internal error; gates 1-3 fail closed
- `--dry-run` skips the LLM step entirely (no gate evaluation, no dispatch) — plan 06-10's zero-DB-writes contract extended to zero-token-spend
- `token_usage`/`escalation` are NOT folded into `decisions`, `quiet`, or `tickers_covered` — those remain Phase 6/7 semantics this phase must not redefine
- No `cost_usd` field added to `RunLogRow` (D-02's estimate-vs-charged distinction; the per-invocation `--max-budget-usd` breaker needs no persistence)

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Tightened `test_zero_token_no_llm_or_mcp_import_anywhere_on_the_brief_path`'s forbidden-import filter**
- **Found during:** Task 1
- **Issue:** The existing test's filter treated any module name `startswith('mcp')` as forbidden. Task 1's required import (`from mcp_servers.idx_journal.health import check_journal`, per the plan's own acceptance criteria and 09-RESEARCH.md Pitfall 4) registers `mcp_servers`, `mcp_servers.idx_journal`, and `mcp_servers.idx_journal.health` in `sys.modules`, which the old filter flagged as a false positive — `mcp_servers` is this project's own package name, not the `mcp`/`fastmcp` SDKs the test exists to catch, and `health.py` imports no LLM client (only `pydantic`, `subprocess`, `pathlib`, and this project's own `engine.*` modules).
- **Fix:** Narrowed the filter to `n == 'fastmcp' or n.startswith('fastmcp.') or n == 'mcp' or n.startswith('mcp.')`, which still catches the actual MCP SDK/fastmcp imports the test was written to forbid, while allowing this project's own zero-cost health-probe package.
- **Files modified:** `engine/tests/test_daily_engine.py`
- **Verification:** `test_zero_token_no_llm_or_mcp_import_anywhere_on_the_brief_path` passes; re-ran the full `engine/tests/` suite and confirmed the failure set is byte-identical to the wave's base commit (no other test regressed from this change).
- **Committed in:** `f203981` (Task 1 commit)

**2. [Rule 3 - Blocking] `_FakeTriggerOutcome` in `test_daily_engine_idempotent.py` gained `.fired = ()`**
- **Found during:** Task 1
- **Issue:** `test_daily_engine_idempotent.py`'s `_FakeTriggerOutcome` stand-in only defined `.results`; the new `_llm_analysis_step` call site reads `trigger_outcome.fired`, so every test in that file using the stand-in raised `AttributeError` (surfaced as a `PARTIAL` instead of `OK` run status).
- **Fix:** Added `self.fired: tuple[object, ...] = ()` to `_FakeTriggerOutcome.__init__`, matching that file's existing "every Postgres-touching call is stubbed, `conn` is a throwaway sentinel" design — an empty `.fired` makes the LLM step return at PIPE-01's gate before touching `conn` at all, preserving the file's zero-real-connection contract.
- **Files modified:** `engine/tests/test_daily_engine_idempotent.py`
- **Verification:** `uv run pytest engine/tests/test_daily_engine_idempotent.py --run-integration -q` — all 16 tests pass.
- **Committed in:** `f203981` (Task 1 commit)

---

**Total deviations:** 2 auto-fixed (1 bug, 1 blocking issue), both directly caused by Task 1's own change to `run_date`'s interface expectations on `trigger_outcome` and its new module import.
**Impact on plan:** Both fixes were necessary to keep pre-existing tests green after this plan's change; no scope creep beyond what Task 1 itself required.

## Issues Encountered

- **Pre-existing test-suite issues, confirmed unrelated and left untouched (logged to `deferred-items.md`):**
  - Four pre-existing failures in `engine/tests/test_daily_engine.py` (`test_quiet_day_writes_brief_and_scorecard_and_makes_one_commit`, `test_rerun_with_identical_content_makes_no_commit`, `test_non_trading_date_is_a_clean_skip`, `test_ledger04_grades_a_matured_prediction_and_the_scorecard_reflects_it`) reproduce identically on the wave's unmodified base commit (`20d098a`) with no plan-09-12 code applied — confirmed by stashing all changes and re-running. Not investigated further (out of scope); the plan's own verification block (`uv run pytest engine/tests/test_daily_engine.py -x`) will therefore still show red on these four, independent of this plan's correctness. A full, non-`-x` run of the whole `engine/tests/` suite shows an identical failure set before and after this plan's changes (63 pre-existing failures either way; the one test that appeared to newly fail, `test_daily_engine_idempotent.py::test_ok_run_writes_one_run_log_row`, was the Rule-3 fix above, not a remaining regression).
  - A separate pre-existing bug in `test_main_with_start_end_iterates_and_continues_past_a_failing_date` (calls `de.main()` without `--repo-root`, so `run_date` falls back to the real `REPO_ROOT` and writes into the actual checkout's `ledger/run_log.jsonl`/`reports/daily/2026-06-15.md`/`reports/scorecard.md`/`reports/status.md`) was worked around during verification (`git checkout --` on the polluted tracked files after every full-suite run) rather than fixed, since it is unrelated to this plan's scope.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- `scripts/daily_engine.py::run_date` now composes triggers → risk → grading → **LLM analysis** → brief → scorecard → commit, matching D-03's full architecture diagram
- `RunLogRow.token_usage` is a live figure the next plan (or a real production run) can trust for the monthly budget gate — no plan after this one still reads a hardcoded zero
- `reports/status.md`'s escalation KPI section is wired end-to-end and ready to render on the first real run with a non-trivial trailing window
- Four pre-existing test failures (see Issues Encountered) remain unresolved and are the phase's responsibility to triage, not this plan's — they do not block Phase 9's overall verification since they predate this plan and are unrelated to the LLM analysis step

---
*Phase: 09-analysis-pipeline*
*Completed: 2026-08-26*

## Self-Check: PASSED

- FOUND: `.planning/phases/09-analysis-pipeline/09-12-SUMMARY.md`
- FOUND: `scripts/daily_engine.py`
- FOUND: `engine/tests/test_daily_engine.py`
- FOUND: `engine/tests/test_daily_engine_idempotent.py`
- FOUND commit: `f203981`
- FOUND commit: `cf46d8f`
