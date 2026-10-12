---
phase: 25-a2-integration-with-ta-evidence
plan: 06
subsystem: dispatch-guard
tags: [pipe-19, pipe-20, dispatch, daily-engine]
requires: ["25-04"]
provides:
  - dispatch(post_analyst_check=...) fail-closed hook
  - scripts/daily_engine.py _a2_ta_check wired into _llm_analysis_step
  - test pinning ta_pivots refresh ahead of llm dispatch
affects: [25-07]
key-files:
  modified:
    - engine/analysis/dispatch.py
    - engine/tests/test_dispatch.py
    - scripts/daily_engine.py
    - engine/tests/test_daily_engine.py
    - engine/tests/test_daily_pipeline_steps.py
decisions:
  - "D-25-05 (dispatch half): flag-and-exclude, fail closed. A failing or raising post-A2 check marks the call not-ok, surfaces problems in outcome.errors, and removes A2 from R3 analysts_run; dispatch still writes nothing. Operator confirms reject-vs-flag at 25-07."
  - "D-25-11: ta_pivots refresh ordering for the scheduled run is pinned by test; no-ingest gap is flagged, not fixed."
metrics:
  tasks: 3
  files: 5
  completed: 2026-10-12
---

# Phase 25 Plan 06: Post-A2 PIPE-20 Guard Summary

Every real A2 run is now followed by a live exact-equality check of its TA findings against a recompute; failures exclude A2 from R3 and surface in the run errors, failing closed.

## Commits
- af149ec feat: post_analyst_check hook in dispatch (5 tests)
- 92ba766 feat: _a2_ta_check wiring in daily_engine (3 unit tests plus wiring assertion in the triggered-day integration test)
- 8334cb0 test: ta_pivots refresh ordering test
- b299349 test: typing tidy

## Deviations from Plan
None in behaviour. The test artifact uses `ta_source("1")` because the schema validator requires the versioned envelope source.

## Flagged for operator

1. **No-ingest gap.** `--no-ingest`, `--dry-run`, and historical or multi-date runs do not run DATA_STEPS, so `ta_pivots` is not refreshed. A2's `get_technical_setup` then raises StalePivotsError, A2 gets `data=None` and records a DEGRADED gap with no TA findings; the PIPE-20 check returns no problems because there are no TA findings. Not fixed (out of scope). Remedy: `uv run python -m engine.ta.store --tickers <T>` before the run.
2. **Tracked-universe coverage: covered.** positions/ holds BBCA, BBRI, CBDK; universe/tracked.yml lists BBCA, BBRI, CBDK, PANI, PTRO, AMMN, RAJA, a superset, so every position ticker is refreshed by `_data_step_ta_pivots`.

## Known Stubs
None.

## Deferred / pre-existing
Repo-wide mypy (436 errors) and ruff (E501 at scripts/daily_engine.py compute_scorecard line, test_daily_pipeline_steps.py 406-409) failures are pre-existing; new code in owned files adds none. Full-suite failures are those in deferred-items.md. The full suite exceeds the 2-minute tool timeout; targeted suites (dispatch, daily_engine, daily_pipeline_steps) pass.

## Self-Check: PASSED
Commits af149ec, 92ba766, 8334cb0, b299349 exist; owned test files pass.
