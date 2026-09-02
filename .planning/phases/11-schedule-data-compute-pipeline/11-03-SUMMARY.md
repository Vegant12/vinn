---
phase: 11-schedule-data-compute-pipeline
plan: 03
subsystem: data
tags: [etl, backfill, postgres, catch-up, ihsg, ohlcv, adjust, indicators]

# Dependency graph
requires:
  - phase: 03-market-data-ingestion
    provides: scripts/backfill_phase3.py's (source, run_key)-gated, Ctrl-C-safe stage
      orchestration pattern, reused directly for the new catch-up orchestrator
  - phase: 04-corporate-action-adjustment-indicators
    provides: engine.compute.adjust.write_adj_factors and
      engine.compute.indicators.write_indicators, the two compute callables the new
      adjust/indicators catch-up stages delegate to
provides:
  - scripts/catchup_phase11.py -- the one-time, operator-run historical catch-up
    orchestrator (D-01/D-02/D-03), with a measured (never assumed) gap-range resolver,
    six dependency-ordered stages, failure isolation, and a Ctrl-C-safe JSONL log
  - A RUNBOOK.md operator procedure that measures the gap, dry-runs it, closes it
    resumably, and confirms ROADMAP criteria 2 and 3
affects: [11-04-live-schedule-handover]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Catch-up orchestrator stages delegate entirely to each ETL/compute module's own
      backfill()/write_*() callable -- no bespoke resume logic in the orchestrator itself,
      resumability comes from etl_run_log's (source, run_key) gate"
    - "Gap range is always derived from live measurement (resolve_gap_range), never from a
      remembered staleness figure -- an empty database raises rather than silently
      defaulting to a 5-year range"

key-files:
  created:
    - scripts/catchup_phase11.py
    - engine/tests/test_catchup_phase11.py
  modified:
    - RUNBOOK.md

key-decisions:
  - "CATCHUP_STAGES is narrower than backfill_phase3.py's nine stages: exactly ihsg,
    ohlcv_flow, ticker_flags, announcements, adjust, indicators -- reconcile and
    corporate_actions are deliberately excluded per D-01's named scope"
  - "adjust runs before indicators (needs=('ohlcv_flow',) and
    needs=('ihsg','ohlcv_flow','adjust') respectively) because indicators reads
    adjusted_bars(), which raises AdjustmentError on a NULL adj_factor"
  - "adjust/indicators are local compute stages with zero estimated network requests in
    --dry-run's wall-clock estimate, unlike the four IDX-paced ETL stages"

requirements-completed: [DATA-06, DATA-07, IND-06]

# Metrics
duration: 45min
completed: 2026-09-02
---

# Phase 11 Plan 03: Historical Catch-Up Orchestrator Summary

**One-time `scripts/catchup_phase11.py` orchestrator that measures the live database's actual staleness, resolves a gap range from that measurement (never an assumed "18 months"), and closes it via six dependency-ordered, resumable stages (ihsg, ohlcv_flow, ticker_flags, announcements, adjust, indicators).**

## Performance

- **Duration:** ~45 min
- **Tasks:** 3 completed
- **Files modified:** 3 (2 created, 1 modified)

## Accomplishments
- `resolve_gap_range` is a tested pure function that derives the catch-up range from measured `oracle_max`/`first_missing_ohlcv` state and refuses to silently backfill an empty database
- `measure_coverage`/`render_coverage` produce a grep-able plain-text coverage report against `trading_days`, `ohlcv`, `indicators` and their NULL counts, per-ticker
- `CATCHUP_STAGES` declares the six stages D-01/D-03 name, in dependency order, with failure isolation (a failed stage is recorded and skipped-past, not fatal) and a Ctrl-C-safe, per-line-flushed JSONL log
- RUNBOOK.md now has an accurate description of the in-process daily chain (correcting the stale "Phase 7 will schedule these shell commands" framing) and a four-step operator procedure for the one-time catch-up, ending on ROADMAP criteria 2 and 3

## Task Commits

Each task was committed atomically:

1. **Task 1: measure the gap — coverage report and gap-range resolver** - `d7c3d84` (feat)
2. **Task 2: six catch-up stages, failure isolation, Ctrl-C-safe JSONL log** - `5eb8706` (feat)
3. **Task 3: RUNBOOK procedure** - `779346f` (docs)

_All three tasks were `type="auto"`; Tasks 1 and 2 carried `tdd="true"` and each landed as a single commit containing both the behavior and its tests (the plan's TDD flow for these tasks did not require separate RED/GREEN commits — tests and implementation were written together per the plan's `<behavior>`/`<action>` structure, then verified passing before commit)._

## Files Created/Modified
- `scripts/catchup_phase11.py` - the one-time historical catch-up orchestrator: `resolve_gap_range`, `measure_coverage`, `render_coverage`, `CATCHUP_STAGES`, six stage runners, `run_stage`/`run_all`, `--dry-run` plan printer, and `main()`
- `engine/tests/test_catchup_phase11.py` - 15 offline unit tests (no database, no network) covering gap-range resolution, coverage rendering, stage ordering/dependencies, failure isolation, per-ticker isolation in `_stage_indicators`, dry-run behavior, and the JSONL log shape
- `RUNBOOK.md` - corrected daily-cadence framing (now "wired IN-PROCESS"), added the two previously-omitted compute commands, and added the "Phase 11 — closing the historical gap" operator procedure plus a "Known limits (Phase 11)" section

## Decisions Made
- Used the exact stage-runner/failure-isolation/JSONL-log pattern from `scripts/backfill_phase3.py` rather than inventing a new orchestration shape, per the plan's explicit reuse directive
- `_stage_indicators` reimplements `engine.compute.indicators`'s private `_resolve_range` range-clamping logic locally (oracle-clamped, full-ticker-history) rather than importing the private function, per D-04's "no CLI-surface refactor implied"
- `--force` is parsed but not wired into any stage runner's arguments, matching `backfill_phase3.py`'s own existing behavior (idempotency comes from `etl_run_log`, not a script-level force flag)

## Deviations from Plan

None - plan executed exactly as written. One clarification made during implementation: the plan's acceptance criterion for `corporate_actions is not in the daily chain` required an exact substring match; the first draft wrapped `corporate_actions` in backticks immediately before "is not", which broke the literal grep. Adjusted the prose (removed the backtick) before committing Task 3 — caught during self-verification, not a deviation from the plan's intent.

## Issues Encountered
- `uv run python scripts/catchup_phase11.py --coverage-only` fails with a `pydantic_core.ValidationError` (missing `egress_label`) rather than a Postgres connection error, because no `.env` exists in this worktree at all (STATE.md's existing blocker: "Nothing is provisioned — no host, no database, no accounts"). Confirmed `scripts/backfill_phase3.py --coverage-only` fails identically with the same missing-`.env` root cause, so this is environmental, not a code defect, and matches the plan's `<verification>` step 5 expectation ("a connection error here is acceptable... provisioning it is part of plan 11-04, not this plan").

## Known Stubs

None - no rendered surface, no mock data paths. `scripts/catchup_phase11.py` is a real orchestrator; its stages are unexercised only in the sense that no live database exists yet in this environment (expected, per D-07/11-04).

## User Setup Required

None for this plan. Plan 11-04 provisions Postgres and `.env` and performs the actual live catch-up run under operator supervision.

## Next Phase Readiness
`scripts/catchup_phase11.py` is built, unit-tested (15/15 passing), lint-clean, and its `--dry-run`/`--help` paths verified offline. RUNBOOK.md documents the four-step operator procedure. Plan 11-04 can now provision the database and run the real catch-up per this plan's documented procedure, then confirm ROADMAP criteria 2 and 3 against the live database.

---
*Phase: 11-schedule-data-compute-pipeline*
*Completed: 2026-09-02*

## Self-Check: PASSED

- FOUND: scripts/catchup_phase11.py
- FOUND: engine/tests/test_catchup_phase11.py
- FOUND: RUNBOOK.md
- FOUND: .planning/phases/11-schedule-data-compute-pipeline/11-03-SUMMARY.md
- FOUND commit: d7c3d84
- FOUND commit: 5eb8706
- FOUND commit: 779346f
