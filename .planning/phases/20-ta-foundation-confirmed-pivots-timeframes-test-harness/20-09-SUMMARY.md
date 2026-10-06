---
phase: 20-ta-foundation-confirmed-pivots-timeframes-test-harness
plan: 09
subsystem: ta-engine
tags: [fixtures, walk-forward, operator-checkpoint, ta_pivots]
requires: ["20-02", "20-03", "20-06", "20-07", "20-08"]
provides:
  - "~5y real BBCA/BBRI/CBDK deep fixtures exercised by walk-forward and gap-week tests"
  - "A1 operator approval; live ta_pivots stamped ta_engine_ver=1.0.0"
affects: [20-VALIDATION.md]
key-files:
  created:
    - engine/tests/fixtures/ta/bbca_5y.json
    - engine/tests/fixtures/ta/bbri_5y.json
    - engine/tests/fixtures/ta/cbdk_5y.json
  modified:
    - .planning/phases/20-ta-foundation-confirmed-pivots-timeframes-test-harness/20-VALIDATION.md
key-decisions:
  - "A1 approved by operator (option-a)"
requirements-completed: [TA-06, TA-24]
duration: short
completed: 2026-10-06
---

# Phase 20 Plan 09: Operator Checkpoints and Deep Fixtures Summary

Operator confirmed A1, ran the live-DB capture, and applied ta_pivots on Neon; deep fixtures are committed and pass the walk-forward and gap-week tests.

## Decisions

- **A1 approved by operator on 2026-10-06 (option-a):** a period is closed iff its last Mon-Fri weekday <= as_of. No code change.

## Holiday-week verification

Window 2021-12-01..2026-09-10, 1142 trading days.
- **2024-W52:** traded 2024-12-23, 24, 27 -- internal gap: **yes** (mid-week-holiday week).
- **2025-W22:** traded 2025-05-26, 27, 28 -- internal gap: **no** (research guess corrected; not a failure, TA-06 rests on the committed-oracle weeks 2026-W01/W22/W25).
- Internal-gap weeks found: 2022-W05, W09, W21, W22, W33; 2023-W12, W20, W29, W33, W39; 2024-W07, W18, W48, W52; 2025-W01, W18; 2026-W01, W22, W25, W35.

## Live DB steps (operator, all succeeded)

- Fixtures: BBCA 1141 rows/128150 B, BBRI 1141 rows/128235 B, CBDK 390 rows/52687 B (all < 1 MiB).
- apply_schema: ta_pivots exists live.
- engine.ta.store: BBCA 318, BBRI 355, CBDK 115, PANI 358, PTRO 345, AMMN 220, RAJA 349 pivot rows, all ta_engine_ver=1.0.0, as_of=2026-09-10.

## Task Commits

- Task 1, 2: operator checkpoints (no commits)
- Task 3: 5839661 (fixtures); VALIDATION.md updated in the docs commit

## Verification

- `-k deep`: 3 walk-forward deep cases and 3 gap-week deep cases PASSED (plus 2 loader tests).
- `uv run python -m engine.checks.repo_hygiene` exit 0.
- Full `uv run pytest -q`: all pass except the 2 pre-existing failures below. The "snapshot failed" report lines come from the intentional tamper test in test_ta_engine_ver.py (plan 20-08), not a regression.
- No changes under engine/ta/.

## Deviations from Plan

None.

## Deferred Issues

- `engine/tests/test_phase9_coverage.py` (2 tests: test_every_pipe_requirement_is_claimed_by_a_plan, test_every_validation_md_test_file_exists) fail because they resolve the stale checkout path `.../GitHub/idx-research`. Unrelated to this plan (no files it touches are involved); not fixed.

## Known Stubs

None.

## Self-Check: PASSED
