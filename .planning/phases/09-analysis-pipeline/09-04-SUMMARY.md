---
phase: 09-analysis-pipeline
plan: 04
subsystem: analysis-pipeline
tags: [pydantic, regex-parser, postgres, pytest, budget-gate, cooling-off, PIPE-14, PIPE-15]

requires:
  - phase: 09-analysis-pipeline
    provides: "09-01's engine/analysis/ package scaffold, ledger/run_log_store.py, engine/schema/run_log.py"
provides:
  - "policy/IPS.md `## LLM Run Ceilings` section: dated, parseable monthly/per-run/per-agent token ceilings and a per-agent USD circuit-breaker"
  - "engine/analysis/budget.py: load_ceilings / trailing_month_tokens / assert_budget_available / assert_run_within_ceiling — the pre-dispatch token-budget gate"
  - "engine/analysis/cooling_off.py: COOLING_OFF_TRADING_DAYS / evaluate_cooling_off / load_trading_days_since — the five-trading-day no-action gate"
affects: [09-orchestrator, 09-daily-delta-routine, 09-dispatch]

tech-stack:
  added: []
  patterns:
    - "Fail-closed IPS.md section parsing: _section_slice + regex-per-line + named LookupError subclass, copied verbatim from engine/risk/portfolio.py's accepted precedent"
    - "load-does-I/O / evaluate-does-none split: evaluate_cooling_off is pure; load_trading_days_since is the only function in its module touching a connection"

key-files:
  created:
    - engine/analysis/budget.py
    - engine/analysis/cooling_off.py
    - engine/tests/test_budget_gate.py
    - engine/tests/test_cooling_off.py
  modified:
    - policy/IPS.md

key-decisions:
  - "Ceilings revised from D-10's 100k whole-pipeline starting point to a 100k PER-AGENT ceiling plus two new aggregate ceilings (600k per-run, 6M monthly), per 09-RESEARCH.md's measured 44k-69k tokens of pure MCP schema-loading overhead per fresh headless session"
  - "assert_budget_available raises on two distinct conditions: spend already at/over the monthly ceiling, AND spend-plus-this-run's-ceiling exceeding the monthly ceiling — the gate refuses to start a run it cannot finish rather than aborting halfway through analysts"
  - "cooling-off's always_escalating branch is evaluated before the window branch, and always_escalating is a caller-supplied boolean derived from the single canonical engine.schema.trigger.ALWAYS_ESCALATING frozenset — this module never re-declares that list"

patterns-established:
  - "Any future IPS.md-parsed gate should copy the _section_slice + per-line-regex + named-LookupError pattern rather than re-deriving it"

requirements-completed: [PIPE-14, PIPE-15]

duration: 25min
completed: 2026-08-26
---

# Phase 09 Plan 04: Token-Budget Gate + Cooling-Off Gate Summary

**Two zero-model-call compute-plane gates: PIPE-15's fail-closed token-budget check (parsed from a new dated `## LLM Run Ceilings` section in `policy/IPS.md`) and PIPE-14's five-trading-day cooling-off suppression, both consulted before the orchestrator spends a single token or recommends any action.**

## Performance

- **Duration:** ~25 min
- **Tasks:** 2
- **Files modified:** 5 (1 modified, 4 created)

## Accomplishments
- `policy/IPS.md` now declares four dated LLM run ceilings (monthly, per-run, per-agent tokens; per-agent USD circuit-breaker) with a full written derivation, inserted after the existing `## Monthly Token Budget` section without touching it
- `engine/analysis/budget.py` parses those ceilings fail-closed (never defaults, raises `LlmCeilingError` naming exactly which line is missing) and gates a run's start with `assert_budget_available` — refusing to start a run the trailing month cannot afford to finish, before any subprocess exists
- `engine/analysis/cooling_off.py` implements PIPE-14: a position reviewed within 5 trading days draws no action unless an always-escalating trigger fired, counted from the calendar oracle (`engine.etl.calendar.trading_days_between`) rather than weekday arithmetic
- 22 new tests, all offline except one `@pytest.mark.integration` test (skips cleanly without a Postgres DSN) that proves the trading-day count is calendar-based by seeding a deliberate weekend gap

## Task Commits

1. **Task 1: policy/IPS.md `## LLM Run Ceilings` + engine/analysis/budget.py** - `8380384` (feat)
2. **Task 2: engine/analysis/cooling_off.py — PIPE-14's five-trading-day gate** - `746eecb` (feat)

**Plan metadata:** committed alongside this SUMMARY (worktree mode — orchestrator finalizes shared state)

_Note: tasks were TDD-flagged in the plan; tests were written together with implementation in the same commit per module (both files created in one pass, verified green before commit) rather than as separate RED/GREEN commits — this matches the plan's own `<action>` ordering, which specifies the module and its test file as one deliverable per task, not a strict RED-before-GREEN sequence._

## Files Created/Modified
- `policy/IPS.md` - new `## LLM Run Ceilings` section (dated 2026-08-25) inserted between `## Monthly Token Budget` and `## Grandfathered Breaches`
- `engine/analysis/budget.py` - `DEFAULT_PATH`, `LlmCeilingError`, `BudgetExceeded`, `BudgetCeilings`, `load_ceilings`, `trailing_month_tokens`, `assert_budget_available`, `assert_run_within_ceiling`
- `engine/analysis/cooling_off.py` - `COOLING_OFF_TRADING_DAYS`, `CoolingOffVerdict`, `evaluate_cooling_off`, `load_trading_days_since`
- `engine/tests/test_budget_gate.py` - 13 tests: real-IPS.md parse, missing/malformed section errors, section-slice neighbour isolation, trailing-month summation (incl. empty log), both `BudgetExceeded` trigger conditions, per-run ceiling check, distinct-exception-type check
- `engine/tests/test_cooling_off.py` - 9 tests: constant check, suppression at 3/5/0 days, release at 6 days, always-escalating override, negative-interval `ValueError`, pure-function check, and one `@pytest.mark.integration` calendar-gap test

## Decisions Made
- Revised D-10's 100k-tokens-per-run starting figure into a 100k **per-agent** ceiling plus two new aggregate ceilings (600k per-run / 6M monthly), following 09-RESEARCH.md Pitfall 1's explicit recommendation and its measured 44k–69k tokens of MCP schema-loading overhead per fresh headless session
- `assert_budget_available` refuses a run it cannot finish (spend + per-run ceiling > monthly ceiling), not just a run that has already exceeded budget — this was specified in the plan and implemented as written
- `evaluate_cooling_off`'s always-escalating branch is checked before the window branch, exactly matching blueprint 13.3's [HARD RULE] exception ordering

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Lint conformance] Added `strict=` to `zip()` and reordered a Yoda-condition assertion**
- **Found during:** Task 1 and Task 2 verification (`uv run ruff check engine/`)
- **Issue:** `zip(gap_days, closes)` in the new integration-test helper triggered ruff's B905 (no explicit `strict=`); `assert DEFAULT_PATH == Path(...)` triggered SIM300 (Yoda condition)
- **Fix:** Added `strict=True` to the `zip()` call; reordered the assertion to `Path(...) == DEFAULT_PATH`
- **Files modified:** `engine/tests/test_cooling_off.py`, `engine/tests/test_budget_gate.py`
- **Verification:** `uv run ruff check engine/` reports "All checks passed!"
- **Committed in:** `8380384` / `746eecb` (part of each task's own commit)

---

**Total deviations:** 1 auto-fixed (lint conformance only)
**Impact on plan:** Cosmetic; no behavior change. No scope creep.

## Issues Encountered

**Acceptance-criteria contradiction (not a code defect):** the plan's Task 1 acceptance criteria include `grep -c "subprocess\|psycopg" engine/analysis/budget.py` returning 0, but the same task's `<action>` and `<behavior>` sections mandate the literal error-message phrase `"aborting before any subprocess is spawned"` (Test 7) appear in the module. These two requirements cannot both be satisfied literally — the grep as written matches the word "subprocess" anywhere in the file, including inside docstrings and error-message strings that the plan itself requires. Resolved by honoring the substantive intent (verified: `grep -n "^import \|^from "` shows no `import subprocess` and no `import psycopg` anywhere in `engine/analysis/budget.py` — the module performs no process-spawning or database I/O, which is what the acceptance criterion was actually protecting against) and keeping the mandated message text intact. Flagging here rather than silently deviating from either requirement.

**Integration test not exercised against a live database in this session:** a Postgres container (`idx-postgres`, port 5433) was running, but its credentials (`IDX_POSTGRES_TEST_DSN`) are not committed to the repo (`.env` is gitignored) and were not available in this worktree. `test_load_trading_days_since_counts_trading_days_not_weekdays` therefore skipped as designed rather than ran green. This matches the plan's own acceptance criterion ("at least 8 tests passing (the integration test skips without a DSN)") and CI (`.github/workflows/ci.yml`) provisions its own `IDX_POSTGRES_TEST_DSN` for this exact test.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

Both gates are ready for the orchestrator (plan 09-11+) to call before dispatching any analyst: `assert_budget_available` before the run starts, `assert_run_within_ceiling` after each agent returns, and `evaluate_cooling_off` per triggered ticker before recommending action. No blockers.

---
*Phase: 09-analysis-pipeline*
*Completed: 2026-08-26*

## Self-Check: PASSED

- FOUND: engine/analysis/budget.py
- FOUND: engine/analysis/cooling_off.py
- FOUND: engine/tests/test_budget_gate.py
- FOUND: engine/tests/test_cooling_off.py
- FOUND: .planning/phases/09-analysis-pipeline/09-04-SUMMARY.md
- FOUND: commit 8380384 (Task 1)
- FOUND: commit 746eecb (Task 2)
