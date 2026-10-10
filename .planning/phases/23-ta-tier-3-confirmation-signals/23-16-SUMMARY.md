---
phase: 23-ta-tier-3-confirmation-signals
plan: 16
subsystem: ta-engine
tags: [cfl-04, gap-closure, wr-02, in-01, in-03]
requires: [23-15]
provides:
  - CFL-04 ceiling guard on the report sensitivity grid
  - descriptive ValueError for unknown divergence detected_on
affects: [scripts/ta_tier3_report.py, engine/ta/divergence.py, .planning/REQUIREMENTS.md]
key-files:
  modified:
    - scripts/ta_tier3_report.py
    - engine/ta/divergence.py
    - engine/tests/test_ta_tier3_report.py
    - engine/tests/test_ta_conflicts.py
    - engine/tests/test_ta_divergence.py
    - .planning/REQUIREMENTS.md
decisions:
  - "No TA output change; TA_ENGINE_VER stays 1.4.2"
metrics:
  tasks: 2
  completed: 2026-10-10
requirements-completed: [TA-16, TA-18]
---

# Phase 23 Plan 16: CFL-04 ceiling guard Summary

`build_sensitivity` now rejects WEAK_VOLUME_CONFLICT_RATIO_MAX grid values above BREAKOUT_VOL_RATIO_MIN with a `CFL-04` ValueError before patching anything; `_resolve` raises a descriptive ValueError for an unknown `detected_on`.

## Commits
- e20234f fix(23-16): CFL-04 ceiling guard on sensitivity grid, IN-01 rename (WR-02, IN-01)
- aa05905 fix(23-16): descriptive ValueError in divergence `_resolve`; TA-15..18 marked Complete (IN-03)

## Findings
- WR-02: the grid's 1.5 equals the ceiling, which "never above" allows. CFL-04 compares with strict `<` while VOL-01 grades `>= 1.5` as adequate, so even the ceiling cannot flag adequate volume. The missing piece was the grid guard. A characterization test pins this.
- IN-01: loop variable `d` renamed `dv`. IN-03: `_resolve` uses `index_of.get` plus a descriptive error.
- REQUIREMENTS.md TA-15..TA-18 now Complete.
- TA_ENGINE_VER unchanged (1.4.2); snapshots, policy and engine/compute untouched. The report, conflicts, divergence, confirmation, walk-forward, parity, engine-ver and evidence suites pass; mypy and ruff are clean on the touched files.

## Deviations from Plan
- Moved the grid comment onto its own line and used a Yoda-form assert in a test to satisfy ruff (E501, SIM300). No behavioural effect.

## Self-Check: PASSED
