---
phase: 19-backlog-seeds-manual-disclosure-quarterly-de-cumulation
plan: 04
subsystem: compute
tags: [ratios, decumulation, ind-08, nim, credit-cost]
requires: [19-02]
provides:
  - net_interest_margin_q and credit_cost_q annualized discrete-quarter ratio rows
affects: [fundamental_ratios, policy/fundamental-ratios.yml]
tech-stack:
  patterns: [registry-declared variants, pure compute over de-cumulated payloads]
key-files:
  modified:
    - engine/schema/fundamental_ratios.py
    - policy/fundamental-ratios.yml
    - engine/compute/version.py
    - engine/compute/ratios.py
    - engine/tests/test_fundamental_ratios_schema.py
    - engine/tests/test_ratios.py
    - engine/tests/test_ratios_decumulation.py
    - RUNBOOK.md
key-decisions:
  - "RATIO_ENGINE_VER 1.1.0 (minor: ratio keys added)"
  - "--periods-filtered runs skip _q rows to avoid spurious gap rows overwriting good ones"
requirements-completed: [IND-08]
duration: 15min
completed: 2026-10-05
---

# Phase 19 Plan 04: Discrete-quarter ratios Summary

Annualized (x4) discrete-quarter `net_interest_margin_q` and `credit_cost_q` rows computed from de-cumulated components, with named `missing_period:` gaps and RATIO_ENGINE_VER bumped to 1.1.0.

## Commits
- 254bc84: DiscreteQuarterSpec contract, policy entries, version bump, registry/version snapshots
- 20619f1: compute_discrete_quarter_rows, wiring, tests, payload snapshots, RUNBOOK note

## 2025 values (annualized _q vs annual FY)

| Ticker | NIM FY | NIM_q Q1/Q2/Q3/Q4 | CC FY | CC_q Q1/Q2/Q3/Q4 |
|---|---|---|---|---|
| BBCA | 0.06050590 | 0.06125 / 0.06103 / 0.06015 / 0.05933 | 0.00506348 | 0.00506 / 0.00495 / 0.00615 / 0.00426 |
| BBRI | 0.08078103 | 0.07814 / 0.07946 / 0.07893 / 0.08193 | 0.03386940 | 0.03870 / 0.03251 / 0.03013 / 0.03637 |

2024Q1 and 2024Q2 are NULL with `missing_period:2024Q1` (no 2024 Q1 filing in fixture).

## Deviations from Plan

**1. [Rule 2 - checker_note] Filtered runs skip _q**
Added `include_discrete_quarter` kwarg to `compute_ratios_from_payloads`; `compute_ratios` passes `periods is None`. Docstrings and RUNBOOK document that `_q` backfills run without `--periods`; test `test_filtered_run_never_writes_q_gap_rows` added.

**2.** `test_bank_ticker_yields_three_ratios_and_general_yields_one` was filtered to exclude `_q` keys (additive rows).

## Notes
- casa_ratio is NULL in the BBCA/BBRI fixture payloads (pre-existing; fixture lacks those components). Not touched.
- Existing-key values unchanged: snapshot diff for test_ratios.ambr contains only additions plus engine_ver/version changes.

## Self-Check: PASSED
