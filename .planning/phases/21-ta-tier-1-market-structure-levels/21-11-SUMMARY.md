---
phase: 21-ta-tier-1-market-structure-levels
plan: 11
subsystem: ta
tags: [breakouts, hysteresis, versioning, sensitivity]
requires: [21-10]
provides: [BRK-09 re-arm, BRK-10 same-bar collapse, TA_ENGINE_VER 1.1.1, sensitivity grid]
affects: [21-12]
key-files:
  modified: [engine/ta/breakouts.py, engine/ta/params.py, engine/ta/rules.py, policy/ta-structure.md, engine/compute/version.py, scripts/ta_tier1_report.py]
decisions:
  - "D-21-17 re-arm by price state, REARM_MARGIN_ATR 0.5 ASSUMED"
  - "D-21-18 same-bar collapse keeps zone nearest prior close"
metrics:
  completed: 2026-10-07
---

# Phase 21 Plan 11: Breakout de-bounce Summary

BRK-09 price-state re-arm hysteresis (REARM_MARGIN_ATR 0.5 x ATR14) and BRK-10 one-event-per-bar collapse, shipped as TA_ENGINE_VER 1.1.1, plus a one-parameter sensitivity grid in the measurements report.

## Commits
- e48d031: BRK-09/BRK-10, policy/registry/params parity, version 1.1.1 and snapshots (one commit; `.1` tamper entry removed)
- Task 2 commit (HEAD after e48d031): sensitivity grid, regenerated 21-TIER1-MEASUREMENTS.md

## Results
Trigger counts match the planning prototype exactly (daily/weekly/monthly: BBCA 212/38/5, BBRI 223/48/7, CBDK 53/7/0).
Post-fix Breakouts table, bars with a trigger: BBCA 18.6/15.5/8.8%, BBRI 19.5/19.6/12.3%, CBDK 13.6/8.2/0.0% (daily/weekly/monthly). Sensitivity "(current)" daily REARM row: 488 triggers = 212+223+53, consistent.
`--sensitivity` run took about 21 s.

## Flags for 21-12 review
Flags section: None (no "has a trigger on" lines). BBRI daily/weekly sit at 19.5/19.6%, just under the 20% threshold. Failed share of resolved daily events remains about 52%, governed by FOLLOW_THROUGH_BARS and D-21-04; use the Sensitivity section.

## Deviations
None. Test-only note: the BRK-09 helper-window test builds bars via to_timeframe.

## Verification
Targeted TA suites green (3 integration skips). Full suite: only baseline failures (2 in test_phase9_coverage.py; tamper-test snapshot line). Pre-existing ruff E501 in scripts/daily_engine.py:1050 left untouched (out of scope).

## Self-Check: PASSED
