---
phase: 22-ta-tier-2-chart-patterns
plan: 12
subsystem: ta
tags: [ta, patterns, walk-forward, engine-ver]
requires: ["22-11"]
provides:
  - "TimeframeEvidence.patterns (PatternSet) for daily, weekly, monthly"
  - "TA_ENGINE_VER 1.2.0 with regenerated payload and version snapshots"
  - "Tier 2 walk-forward, future-invariance and leak-mutant tests"
affects: [engine/ta/evidence.py, engine/ta/types.py, engine/compute/version.py]
tech-stack:
  patterns: ["one-commit version bump with snapshots", "harness mutants with positive controls"]
key-files:
  modified:
    - engine/ta/types.py
    - engine/ta/evidence.py
    - engine/compute/version.py
    - engine/tests/test_ta_engine_ver.py
    - engine/tests/__snapshots__/test_ta_engine_ver.ambr
    - engine/tests/test_ta_types.py
  created:
    - engine/tests/test_ta_patterns_walk_forward.py
key-decisions:
  - "patterns is a trailing defaulted field so existing positional and keyword constructors stay valid"
requirements-completed: [TA-08, TA-09, TA-10, TA-11, TA-12, TA-13]
duration: ~25min
completed: 2026-10-08
---

# Phase 22 Plan 12: Tier 2 evidence wiring, TA_ENGINE_VER 1.2.0, walk-forward proof Summary

Patterns now ship in every timeframe's evidence under TA_ENGINE_VER 1.2.0, and the Phase 20 harness proves them non-repainting with three leak mutants rejected.

## Tasks

1. Evidence wiring and version bump, commit 2d21fcb. Added `TimeframeEvidence.patterns: PatternSet | None = None`. `compute_ta_evidence` calls `pattern_evidence(tf_bars, pv, ind, structure.trend_by_bar, timeframe=tf)` with the same pivots, indicators and trend as Tier 1. Bumped `TA_ENGINE_VER` 1.1.1 to 1.2.0. Regenerated the payload and version snapshots, and removed the stray `.1` tamper entry. Added the patterns assertion and the 11-arg/12-arg constructor test.
2. Walk-forward tests, commit 2344397. 52 tests that run in about 10 s with no integration mark:
   - future invariance (spike and crash) on replay (BBCA, BBRI, CBDK x daily, weekly) and on deep fixtures x 3 timeframes;
   - creation and transition streams through `assert_events_walk_forward`;
   - a non-vacuity test;
   - three mutants, each with a positive control: confirm-before-creation (monkeypatching `_first_eval_index`), next-bar peek, and final-history context.

## Deviations from Plan

None to the plan's behaviour. The worktree base was not the expected commit, so I ran `git reset --hard 5a40b62` as instructed.

## Issues

- `ruff` reports E501 on the pre-existing 1.1.1 comment line in `engine/compute/version.py`. I left it alone because it was not changed by this plan.
- The tamper test prints the expected "1 snapshot failed" syrupy line while passing.
- I ran only the `-k ta_` subset. The full `uv run pytest -q` suite was not run.

## Known Stubs

None.

## Self-Check: PASSED
