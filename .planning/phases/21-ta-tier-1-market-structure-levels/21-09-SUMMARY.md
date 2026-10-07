---
phase: 21-ta-tier-1-market-structure-levels
plan: 09
subsystem: ta
tags: [walk-forward, policy-parity, measurements, verification]
requires: ["21-08"]
provides:
  - end-to-end evidence future-invariance and capped-history consistency tests
  - rule -> marker -> test coverage enforcement
  - firing-rate measurement report for operator sign-off (21-10)
affects: [21-10]
key-files:
  created:
    - engine/tests/test_ta_tier1_walk_forward.py
    - engine/tests/test_ta_tier1_report.py
    - scripts/ta_tier1_report.py
    - .planning/phases/21-ta-tier-1-market-structure-levels/21-TIER1-MEASUREMENTS.md
  modified:
    - engine/tests/test_ta_policy_parity.py
    - engine/ta/structure.py
    - engine/ta/levels.py
    - engine/ta/breakouts.py
decisions:
  - "Marker scanner stays strict (`# RULE-ID` per rule); combined markers like `# BOS-01 / BOS-02` do not count for the second ID, so separate marker comments were added."
metrics:
  completed: 2026-10-07
  tasks: 3
---

# Phase 21 Plan 09: Verification loop and firing-rate measurements Summary

End-to-end evidence is proven future-invariant and event-consistent on 6 fixtures, criterion 2 (rule -> code marker -> test) is mechanised, and measured firing rates are written for operator review with six implausible-rate flags raised.

## Tasks and commits
1. Evidence walk-forward, evidence mutant, CI guard: 32e2fce. 21 tests, about 10 s total; deep step 25 (10 dates per fixture), replay step 5. Mutant (leaky `to_timeframe` patched into `engine.ta.evidence`) is rejected; unpatched control passes.
2. Rule/marker/test and no-tunable checks: 5fed3a0 (6 new tests in test_ta_policy_parity.py).
3. Report script, smoke tests, generated measurements: ffd676d.

## Deviations from Plan
- [Rule 3 - upstream gap fixed per plan] Four rules lacked a standalone `# RULE-ID` marker: BOS-02, CHOCH-02 (structure.py), ZONE-06 (levels.py), BRK-06 (breakouts.py). Added comment-only markers; no behaviour change, no policy/params/rules.py edits.
- Report labels a missing retest as `not_applicable` (failed/developing events) to avoid confusion with the real `none` value.
- Test fixtures: capped-list consistency filters full-history swings by `confirmed_date <= d`, events by `broken_on <= d`, triggers by `trigger_date <= d`.

## Verification
Full suite: only the known baseline failures (2 in test_phase9_coverage, 2 snapshot failures counted by pytest-snapshot). New and touched files pass ruff and mypy. Repo-wide mypy (384 errors) and ruff (6 errors in cloud_run tests) are pre-existing and unrelated.

## Measurements: Flags section (for operator, plan 21-10)
```
- IMPLAUSIBLE: BBCA daily has a trigger on 42.4% of bars (554 triggers over 1141 bars)
- IMPLAUSIBLE: BBCA weekly has a trigger on 32.7% of bars (87 triggers over 245 bars)
- IMPLAUSIBLE: BBRI daily has a trigger on 42.5% of bars (554 triggers over 1141 bars)
- IMPLAUSIBLE: BBRI weekly has a trigger on 36.7% of bars (101 triggers over 245 bars)
- IMPLAUSIBLE: BBRI monthly has a trigger on 24.6% of bars (15 triggers over 57 bars)
- IMPLAUSIBLE: CBDK daily has a trigger on 31.8% of bars (143 triggers over 390 bars)
```
Carry-over operator flags from earlier plans, confirmed by the measurements:
- 21-07 breakout firing rate: about 0.5 triggers per daily bar; on daily, 55% of resolved events fail (BBCA 306 failed of 554), 37% weak, 8% confirmed. Review BRK-01 sign-off or its band-crossing definition (every band crossed counts, re-crosses fire again).
- 21-05 zone band width: median width is exactly 0.50 ATR on nearly all rows (the single-source floor, 2 x SINGLE_SOURCE_HALF_BAND_ATR); max 0.65-0.74 ATR, so CLUSTER_WIDTH_ATR (0.75) produces almost no genuine clusters. Review CLUSTER_WIDTH_ATR and SINGLE_SOURCE_HALF_BAND_ATR.
- Other observations: daily trend share is balanced (sideways 31-48%, below the 80% flag); alignment is dominated by `mixed` (66-82%, below the 90% flag); CBDK monthly has 0 triggers and 63% insufficient_data (19 bars).

## Known Stubs
None.

## Threat Flags
None.

## Self-Check: PASSED
Files and commits 32e2fce, 5fed3a0, ffd676d verified present.
