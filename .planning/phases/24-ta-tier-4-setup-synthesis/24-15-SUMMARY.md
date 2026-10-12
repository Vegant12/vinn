---
phase: 24-ta-tier-4-setup-synthesis
plan: 15
subsystem: ta
tags: [operator-gate, re-stamp, gap-closure, live-synthesis]
requires: ["24-14"]
provides:
  - "Live re-stamp 24-15 line in policy/ta-setups.md; UAT test 2 (1.6.0 re-stamp) passed"
affects: [policy/ta-setups.md, 24-HUMAN-UAT.md]
key-files:
  modified:
    - policy/ta-setups.md
    - .planning/phases/24-ta-tier-4-setup-synthesis/24-HUMAN-UAT.md
key-decisions:
  - "Live ta_pivots re-stamped at TA_ENGINE_VER 1.6.0 by the operator (done variant, N=7)"
metrics:
  tasks: 2
  completed: 2026-10-12
---

# Phase 24 Plan 15: Live re-stamp at 1.6.0 Summary

The operator re-stamped live ta_pivots at TA_ENGINE_VER 1.6.0 in their own shell (the DSN was never shared with or read by Claude), and the outcome is recorded in policy and human-UAT.

## Operator output (Task 1, checkpoint:human-action)
- All 7 tracked tickers (BBCA, BBRI, CBDK, PANI, PTRO, AMMN, RAJA) report ta_engine_ver=1.6.0, as_of=2026-09-10. BBCA wrote 318 rows (daily 242, weekly 63, monthly 13).
- BBCA live synthesis: status available, 4 setups, 3 scenarios, 8 components; zone_distance_ratio_reason values None and close_inside_invalidation_zone.

## Commits
- Task 1: operator-run, no files changed.
- Task 2: e850e09 appended `- Live re-stamp 24-15: done (...)` under Sign-off 24-14 (24-10 line untouched); added UAT test 2 (passed), total 2/passed 2.

## Verification
- `Live re-stamp 24-15:` count 1; 24-10 line count 1; `### 2.` heading present; `git diff` connection-string grep prints 0.
- `pytest -k ta_synth_policy_parity`: 16 passed.
- Broader `pytest -k ta_` not re-run (known baseline: 1 snapshot failure noted in 24-14).

## Deviations from Plan
None.

## Self-Check: PASSED
