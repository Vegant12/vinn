---
phase: 23-ta-tier-3-confirmation-signals
plan: 11
subsystem: ta-confirmation
tags: [divergence, liveness, gap-closure, DIV-08, CFL-03]
requires: [23-10]
provides:
  - DivergenceEvent.live (rule DIV-08) and live-only CFL-03
  - TA_ENGINE_VER 1.4.0
key-files:
  modified:
    - engine/ta/types.py
    - engine/ta/divergence.py
    - engine/ta/conflicts.py
    - engine/ta/confirm_params.py
    - engine/ta/confirm_rules.py
    - policy/ta-confirmation.md
    - engine/compute/version.py
    - engine/tests/__snapshots__/test_ta_engine_ver.ambr
    - scripts/ta_tier3_report.py
decisions:
  - "D-23-18 (ASSUMED, pending 23-14 sign-off): confirmed divergence is live for 10 daily / 4 weekly / 3 monthly bars after confirmation; fact and status unchanged"
metrics:
  completed: 2026-10-10
  tasks: 2
---

# Phase 23 Plan 11: Divergence liveness (DIV-08) Summary

Divergences now keep their fact and terminal status but count as live only while detected or for DIV_CONFIRMED_LIVE_BARS (10/4/3) bars after confirmation; CFL-03 and the firing report's divergence active share read `live`. Shipped under TA_ENGINE_VER 1.4.0.

## Commits

- e67570f test(23-11): failing tests for DIV-08 (RED)
- 3bd0af3 feat(23-11): DIV-08 liveness, CFL-03 live-only, 1.4.0 (GREEN)

## Before (1.3.0, commit 1371770) / after (1.4.0)

| Flag | Before | After | Flagged after |
|------|--------|-------|---------------|
| BBCA daily rsi divergence active | 100.0% | 8.0% | no |
| BBCA daily macd divergence active | 100.0% | 0.0% | no |
| BBRI daily rsi divergence active | 56.0% | 18.0% | no |
| BBRI daily macd divergence active | 100.0% | 8.0% | no |
| BBRI weekly macd divergence active | 100.0% | 20.0% | no |
| CBDK daily rsi divergence active | 84.0% | 6.0% | no |
| BBCA daily bearish_structure_vs_bullish_rsi_divergence | 42.0% | 4.0% | no |

Highest divergence active share after: 24.0% (BBCA weekly macd) vs cap 0.40. Total IMPLAUSIBLE flags: 24 before, 16 after.

## Remaining flags for 23-14

No divergence flags remain. The 16 remaining flags are conflict-area (plans 23-12 / 23-13): any-conflict active (BBCA daily 82%, weekly 68%, monthly 62%; BBRI daily 90%, monthly 68%; CBDK daily 88%), breakout/breakdown-vs-weak-volume (BBCA daily/weekly/monthly, BBRI daily x2/weekly/monthly, CBDK daily/weekly, 32-58%), and bearish_structure_vs_failed_breakdown BBCA daily 42%.

## Verification

- Tier 1/2 payload dump byte-identical before/after (cmp).
- Confirmation suite, walk-forward, engine-version, evidence and report tests pass; strict xfail `test_committed_fixtures_have_no_unreviewed_flags` still XFAIL as expected (conflict flags remain), marker kept.
- mypy engine/ta clean. ruff clean on changed files (9 pre-existing E501/UP037 errors in other files untouched).
- Snapshot: regenerated; `test_ta_change_without_version_bump_is_caught.1` entry deleted per procedure.
- Parity: DIV 8 rules, 31 total, 46 parameters, D-23-01..18.

## Deviations from Plan

None - plan executed as written. Temp measurement report written outside the repo, not committed.

## Self-Check: PASSED

Commits e67570f and 3bd0af3 exist; all listed files modified.
