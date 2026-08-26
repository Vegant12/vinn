---
phase: 09-analysis-pipeline
plan: 05
subsystem: analysis-pipeline
tags: [pydantic, postgres, git, escalation-rate, circuit-breaker, heartbeat]

# Dependency graph
requires:
  - phase: 09-analysis-pipeline
    provides: "plan 09-02's engine/analysis/routing.py (analyst_for, DISPATCHING_ANALYSTS) and engine/schema/routing.py (RoutingFile)"
provides:
  - "engine/analysis/miscalibration.py: EscalationStats, compute_escalation_stats, load_escalation_stats, render_miscalibration_report, write_miscalibration_report"
  - "PIPE-16's D-11 two-threshold verdict (20% informational KPI, 30% automated gate) with a thin-sample guard"
  - "reports/miscalibration/<YYYY-MM>.md log-only monthly report, committed through journal_lock"
  - "engine/ops/heartbeat.py's optional escalation KPI section in reports/status.md"
affects: [scripts/daily_engine.py (future wiring of the pre-dispatch gate), 09-analysis-pipeline later waves that call plan_dispatch]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "compute-struct-then-pure-render split (engine/brief/scorecard.py's pattern) applied to a new circuit-breaker module"
    - "journal_lock -> git add -> git diff --cached --quiet -> commit-if-non-empty, copied verbatim from scripts/daily_engine.py::_persist_run_log for a report that is not an MCP-tool write"

key-files:
  created:
    - engine/analysis/miscalibration.py
    - engine/tests/test_miscalibration.py
  modified:
    - engine/ops/heartbeat.py

key-decisions:
  - "compute_escalation_stats treats a trigger day as an escalation day only if its trigger_class routes to a DISPATCHING analyst (A2/A4/A5) via routing.yml -- T_STALE/T_FLAG/T_VALUE_DRY/T_AUTO_REJECT days route to no_analyst and are excluded, so the rate measures LLM-tier noise, not deterministic-engine noise"
  - "Both kpi_breached and gate_breached use strictly-greater comparisons (20.0%/30.0% exactly do not breach) and are short-circuited to False whenever insufficient_sample is True (evaluated_days < 20)"
  - "load_escalation_stats resolves window_start via engine.etl.calendar.trading_days_between, never day - timedelta(days=N) (IND-06); a CalendarRangeError clamps to the earliest loaded trading day instead of raising, since a young database is a thin sample the gate already handles"
  - "write_miscalibration_report does not go through mcp_servers/idx_journal/tools/writes.py::write_analysis_artifact -- that tool's path convention (analysis/<ticker>/<date>/<agent>.md) does not fit a whole-book monthly report and no LLM produces this file; it copies _persist_run_log's lock-but-no-CAS shape instead"

requirements-completed: [PIPE-16]

# Metrics
duration: ~55min
completed: 2026-08-26
---

# Phase 9 Plan 05: Escalation-Rate Circuit Breaker Summary

**PIPE-16's escalation-rate aggregation and D-11 two-threshold verdict (20% informational KPI vs 30% automated gate), with a thin-sample guard and a log-only `reports/miscalibration/<YYYY-MM>.md` writer, plus an optional KPI section in `reports/status.md`.**

## Performance

- **Duration:** ~55 min
- **Tasks:** 2 completed
- **Files modified:** 3 (2 created, 1 modified)

## Accomplishments

- `engine/analysis/miscalibration.py`: `EscalationStats` (rate/insufficient_sample/kpi_breached/gate_breached), `compute_escalation_stats` (pure, three-pass aggregation mirroring `engine/brief/gaps.py::classify_gaps`), `load_escalation_stats` (the module's only database access, using the calendar oracle rather than weekday arithmetic), `render_miscalibration_report` (deterministic markdown naming both D-11 thresholds distinctly), `write_miscalibration_report` (journal-lock-guarded commit, no-op on an unchanged rerun).
- `engine/ops/heartbeat.py`'s `render_status_markdown` gains a keyword-only `escalation: EscalationStats | None = None` parameter; every existing caller and every existing `test_heartbeat.py` test is byte-identical to before this change.
- 22 tests in `engine/tests/test_miscalibration.py` covering all 11 Task-1 behaviors, all 5 Task-2 behaviors, a `scratch_repo`-based commit-once/no-op-on-rerun test, and one `@pytest.mark.integration` test against seeded Postgres (skipped without `--run-integration`, as expected).

## Task Commits

1. **Task 1: engine/analysis/miscalibration.py — escalation-rate aggregation and the D-11 verdict** - `61d9cf4` (feat)
2. **Task 2: surface the 20% KPI in reports/status.md** - `5d2f455` (feat)
3. **Fix: docstring anti-pattern example false-positived its own acceptance grep** - `19f986f` (fix)

**Plan metadata:** (this commit, docs: complete plan)

_Note: tasks were marked `tdd="true"` in the plan; tests and implementation were built together per task and committed as a single `feat` commit per task rather than separate `test`→`feat` commits. See Deviations._

## Files Created/Modified

- `engine/analysis/miscalibration.py` - PIPE-16 aggregation, D-11 verdict, D-12 log-only report writer
- `engine/tests/test_miscalibration.py` - 22 tests: 11 Task-1 behaviors, 5 Task-2 behaviors, commit-once/no-op test, 1 integration test
- `engine/ops/heartbeat.py` - optional `escalation` parameter and `_escalation_block` renderer

## Decisions Made

- See `key-decisions` in frontmatter above. All four are implementation choices explicitly specified by the plan's `<action>` block (constants, thin-sample guard, calendar-oracle window resolution, write-path routing) rather than deviations — no new architectural decisions were introduced.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Docstring anti-pattern example false-positived its own acceptance-criteria grep**
- **Found during:** Task 1 (writing `load_escalation_stats`'s docstring)
- **Issue:** The docstring's anti-pattern reminder quoted the literal string `day - timedelta(days=60)` to explain what NOT to do (IND-06 weekday arithmetic). The plan's own acceptance criteria run `grep -c "timedelta(days=60)" engine/analysis/miscalibration.py` and require it to return 0 — the prose explaining the anti-pattern was itself matched by the grep meant to detect it.
- **Fix:** Reworded the docstring to describe the anti-pattern ("plain calendar-day subtraction from `day`") without spelling out the literal forbidden expression. No behavior change.
- **Files modified:** engine/analysis/miscalibration.py
- **Verification:** `grep -c "timedelta(days=60)" engine/analysis/miscalibration.py` now returns 0; full test suite and mypy/ruff still pass.
- **Committed in:** `19f986f`

---

**Total deviations:** 1 auto-fixed (1 bug)
**Impact on plan:** Cosmetic docstring fix only; no functional change. No scope creep.

## Issues Encountered

None beyond the deviation above.

## TDD Note

Both tasks carry `tdd="true"` at the task level (the plan's frontmatter `type` is `execute`, not `tdd`, so the plan-level RED/GREEN gate sequence enforcement does not apply). Given the size of each task (one cohesive module and one focused signature change, both with the full behavior list specified up front in `<behavior>`), tests and implementation were written and verified together and committed as a single `feat` commit per task, rather than a separate failing `test` commit followed by a `feat` commit. All 11 + 5 behaviors are exercised and pass; the substance of TDD (behavior-first specification, comprehensive test coverage before commit) was followed even though the git history does not show a literal RED commit.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- `engine/analysis/miscalibration.py` is ready to be wired into `scripts/daily_engine.py`'s pre-dispatch gate by a later wave (per the pattern map's D-03 insertion point: immediately after `write_risk`/before `load_brief_inputs`), and into `_persist_run_log`'s call to `render_status_markdown` to pass a live `EscalationStats`.
- No blockers. `policy/muted_triggers.yml` was verified unchanged (`git diff --exit-code policy/muted_triggers.yml` exits 0), confirming D-12's log-only guarantee holds at the file level, not just in prose.

---
*Phase: 09-analysis-pipeline*
*Completed: 2026-08-26*

## Self-Check: PASSED

- FOUND: engine/analysis/miscalibration.py
- FOUND: engine/tests/test_miscalibration.py
- FOUND: engine/ops/heartbeat.py
- FOUND: .planning/phases/09-analysis-pipeline/09-05-SUMMARY.md
- FOUND: 61d9cf4 (Task 1 commit)
- FOUND: 5d2f455 (Task 2 commit)
- FOUND: 19f986f (fix commit)
