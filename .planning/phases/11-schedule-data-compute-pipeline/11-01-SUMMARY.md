---
phase: 11-schedule-data-compute-pipeline
plan: 01
subsystem: infra
tags: [orchestration, etl, run_log, calendar-oracle, postgres, pydantic]

# Dependency graph
requires:
  - phase: 07-scheduling-delivery-operations
    provides: run_daily.sh / launchd entry point, run_date()'s step() wrapper, the OPS-02/07
      run-log persistence and push machinery this plan hoists and extends
  - phase: 03-market-data-ingestion
    provides: engine/etl/ihsg.py, ohlcv_flow.py, ticker_flags.py, announcements.py,
      reconcile.py -- the five ETL modules wired into DATA_STEPS
  - phase: 04-indicators-and-adjustment (compute plane)
    provides: engine/compute/adjust.py, indicators.py -- the two compute modules wired in
provides:
  - "run_date() ingest=True mode: pre-gate ihsg top-up, post-gate DATA_STEPS chain
    (ohlcv_flow -> ticker_flags -> announcements -> reconcile -> adjust -> indicators),
    all in-process through the existing step() wrapper"
  - "A resilient trading-day gate: CalendarRangeError under ingest=True now yields a SKIPPED
    row (oracle refreshed, market didn't trade) or a FAILED row + push + notify (oracle could
    not be refreshed) instead of an uncaught raise with no run-log row at all"
  - "--ingest/--no-ingest CLI flag with an auto-default (on only for a single-date, non-dry
    run whose date is today in Asia/Jakarta)"
  - "18 unit tests (no database) proving step ordering, per-runner argument wiring, per-ticker
    failure isolation, and all three CalendarRangeError branches"
affects: [11-02, 11-03, 11-04]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "In-process step() chain for ETL/compute (D-04): every new pipeline stage is another
      step() call inside run_date, never a subprocess or a shell-level addition to
      run_daily.sh -- one Python process, one run-log row, one failure channel"
    - "Module-level (name, callable) tuple (DATA_STEPS) for a fixed, testable stage order,
      mirroring scripts/backfill_phase3.py's STAGE_RUNNERS pattern"
    - "_finish_without_brief(): a single no-brief exit path shared by the non-trading-day skip
      and the calendar-abort failure, always leaving a pushed run-log row"

key-files:
  created:
    - engine/tests/test_daily_pipeline_steps.py
  modified:
    - scripts/daily_engine.py
    - infra/schema.sql

key-decisions:
  - "Rule 1 bug fix: _empty_outcome hardcoded skipped=True regardless of caller intent, which
    made a FAILED oracle-abort indistinguishable from a benign SKIPPED holiday in the returned
    DailyRunOutcome. Added a skipped parameter (default True, preserving the one existing call
    site) and threaded it through _finish_without_brief so run_date's return value correctly
    reports FAILED vs SKIPPED, matching the plan's own Task 1 test behaviors 7/8."
  - "Corporate-action ingest cadence (engine.etl.corporate_actions) deliberately NOT added to
    DATA_STEPS -- out of scope per the plan objective and 11-CONTEXT.md D-01."

patterns-established:
  - "Pattern: a step() call that needs a fetcher builds it through the target module's own
    FETCHER_FACTORY seam, never by importing a concrete fetcher class -- keeps daily_engine.py
    monkeypatchable at the same seam scripts/backfill_phase3.py already relies on."
  - "Pattern: a per-ticker compute loop (adjust, indicators) wraps itself in one run_log.run()
    context per DAY, collects failures into a list, and flips the handle to PARTIAL with
    detail={'failed': [...]} rather than raising -- one bad ticker never aborts the others,
    and only an unexpected failure (e.g. a dead run_log.run() itself) propagates to step()."

requirements-completed: [OPS-01, DATA-06, DATA-07, IND-06]

# Metrics
duration: 35min
completed: 2026-09-02
---

# Phase 11 Plan 01: Wire the ETL/compute half of the daily chain into run_date() Summary

**`run_date()` gained an `ingest=True` mode that runs `ihsg` pre-gate and `ohlcv_flow` /
`ticker_flags` / `announcements` / `reconcile` / `adjust` / `indicators` post-gate, all
in-process through the existing `step()` wrapper, and a `CalendarRangeError` under `ingest`
can no longer escape `run_date` with zero trace.**

## Performance

- **Duration:** ~35 min
- **Tasks:** 2
- **Files modified:** 3 (2 modified, 1 created)

## Accomplishments

- `scripts/daily_engine.py::run_date()` now accepts `ingest: bool = False`. When on, the
  `ihsg` top-up runs *before* `calendar.is_trading_day()` is ever called -- closing the exact
  bug that let the calendar oracle go stale for 18+ months with no visible failure.
- A `CalendarRangeError` raised under `ingest=True` is caught and routed to one of two honest
  outcomes: SKIPPED (oracle was successfully refreshed this run and the market simply didn't
  trade) or FAILED (the oracle could not be refreshed at all) -- both leave a pushed run-log
  row and, on FAILED, a desktop notification. Previously this exception propagated uncaught,
  leaving no row, no brief, no push, no notification for that date.
- `DATA_STEPS` is a fixed, testable six-entry chain (`ohlcv_flow`, `ticker_flags`,
  `announcements`, `reconcile`, `adjust`, `indicators`) run between the trading-day gate and
  the existing `triggers` step. `adjust` always precedes `indicators` (asserted by a test)
  because `indicators.write_indicators()` calls `adjusted_bars()`, which raises
  `AdjustmentError` on the NULL `adj_factor` row `ohlcv_flow` just inserted.
- `adjust`/`indicators` each record one `etl_run_log` row per day with per-ticker failure
  isolation: a bad ticker lands in `detail['failed']` and flips the row to PARTIAL, but the
  loop continues and no exception escapes the step -- unless the `run_log.run()` context
  itself fails (e.g. a dead database), which correctly propagates to `step()`.
- `--ingest`/`--no-ingest` CLI flag added, with `_resolve_ingest()` auto-defaulting to True
  only for a single-date, non-dry run whose date is today in Asia/Jakarta -- so a historical
  `--start/--end` backfill or a `--dry-run` never fetches or writes.
- 18 new unit tests (no database, no network) in `engine/tests/test_daily_pipeline_steps.py`.

## Task Commits

1. **Task 1: hoist step() above the trading-day gate, add the pre-gate ihsg top-up, make a
   stale oracle a recorded FAILED run instead of an uncaught raise** - `f0c6c87` (feat)
2. **Task 2: add the DATA_STEPS chain (ohlcv_flow, ticker_flags, announcements, reconcile,
   adjust, indicators) as in-process step() calls before the trigger step** - `16b95d6` (feat)

_Note: no plan-metadata commit yet -- see below; STATE.md/ROADMAP.md are updated by the
orchestrator after this worktree merges._

## Files Created/Modified

- `scripts/daily_engine.py` - `run_date()` gains `ingest`; hoisted `step()`/`errors`; resilient
  trading-day gate via `_finish_without_brief()`; `DataStepContext` + 8 `_data_step_*`
  functions; module-level `DATA_STEPS` tuple; `_resolve_ingest()`; `--ingest`/`--no-ingest`
  CLI flag
- `engine/tests/test_daily_pipeline_steps.py` - 18 unit tests: `_resolve_ingest` auto-default
  and overrides (6), the three `CalendarRangeError` gate branches (3), `DATA_STEPS` order and
  ihsg-exclusion (3), per-runner argument wiring for ohlcv_flow/announcements/reconcile (3),
  per-ticker failure isolation for adjust/indicators (2), a dead-run_log propagation case (1)
- `infra/schema.sql` - `etl_run_log.source` comment now names the two new compute sources
  (`'adjust'`, `'indicators'`); comment-only, no CHECK constraint, no migration

## Decisions Made

- Fixed `_empty_outcome`'s hardcoded `skipped=True` (Rule 1 bug) so `_finish_without_brief`
  can correctly report FAILED vs SKIPPED on the `DailyRunOutcome` it returns, not just in the
  persisted `RunLogRow`. See "Deviations from Plan" below.
- Kept `engine.etl.corporate_actions` out of `DATA_STEPS`, matching the plan objective and
  11-CONTEXT.md D-01 exactly.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] `_empty_outcome` always returned `skipped=True`, making a FAILED
oracle-abort indistinguishable from a benign SKIPPED holiday in the value `run_date` returns**
- **Found during:** Task 1, while making the plan's own Test 7 (`CalendarRangeError` + oracle
  not refreshed -> expect `outcome.skipped is False`) pass.
- **Issue:** The plan's literal action text for `_empty_outcome` (change (b)) only added an
  `errors` parameter; the `skipped=True` inside the returned `DailyRunOutcome(...)` stayed
  hardcoded. `_finish_without_brief` (change (e)) calls `_empty_outcome(day, skip_reason=...,
  errors=tuple(errors))` without ever passing its own `skipped` argument through, so the
  returned outcome's `.skipped` was always `True` -- contradicting the plan's own stated Test
  7 behavior ("returns skipped=False") for the FAILED branch.
- **Fix:** Added a `skipped: bool = True` parameter to `_empty_outcome` (default preserves the
  signature's only other caller) and passed `skipped=skipped` through from
  `_finish_without_brief`.
- **Files modified:** `scripts/daily_engine.py`
- **Verification:** `test_calendar_range_error_with_stale_oracle_is_failed_not_raised` and
  `test_calendar_range_error_with_refreshed_oracle_is_skipped_not_failed` both pass.
- **Committed in:** `f0c6c87` (Task 1 commit)

---

**Total deviations:** 1 auto-fixed (1 bug)
**Impact on plan:** Necessary for the plan's own acceptance tests to pass and for the
FAILED/SKIPPED distinction (D-05/D-06) to be observable from `run_date`'s return value, not
just from the persisted run-log row. No scope creep.

## Issues Encountered

- The plan's acceptance-criteria grep `grep -c "def _data_step_" scripts/daily_engine.py`
  expects `7`, but the actual, correct implementation (1 context builder + 7 runners: `ihsg`
  plus the 6 `DATA_STEPS` entries) produces `8`, because `_data_step_context`'s definition
  line also matches the substring `def _data_step_`. This is a miscount in the plan text
  itself, not a code defect -- verified by listing every `_data_step_*` definition and
  confirming it matches the design exactly. No code change made in response.
- `git diff --stat scripts/run_daily.sh` confirms the file is byte-identical (D-04 satisfied),
  but the plan's literal verification command `grep -n "uv run" scripts/run_daily.sh` was
  expected to return nothing; it actually matches two pre-existing comment lines unrelated to
  this plan's changes (about `uv sync`/`uv run` as a drift-detection remedy). This predates
  Phase 11 and is not a regression.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- Plan 11-02 (per the phase's plan sequence) can now build on `DATA_STEPS`/`DataStepContext`
  as the established seam for any further per-source wiring.
- The one-time historical catch-up backfill (D-01/D-02/D-03) and the live overnight
  `launchd`-fire verification (D-07) are separate, later plans in this phase and are not
  addressed here -- this plan only wires the go-forward daily chain.
- No blockers identified for continuing the phase's remaining plans.

---
*Phase: 11-schedule-data-compute-pipeline*
*Completed: 2026-09-02*

## Self-Check: PASSED

All created/modified files found on disk; both task commits (`f0c6c87`, `16b95d6`) found in
git history.
