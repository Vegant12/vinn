---
phase: 21-ta-tier-1-market-structure-levels
plan: 04
subsystem: ta-compute
tags: [market-structure, bos, choch, walk-forward]
requires: [21-01, 21-02, 21-03]
provides:
  - engine.ta.structure (label_swings, trend_from_swings, analyze_structure, StructureResult)
affects: [21-07, 21-08]
tech-stack:
  added: []
  patterns: [bar-by-bar replay gated on confirmed_date, mutant plus positive-control harness proofs]
key-files:
  created:
    - engine/ta/structure.py
    - engine/tests/test_ta_structure.py
  modified: []
key-decisions:
  - "Events come from a per-bar replay with incremental trend, never from the final swing list"
  - "Mutants keep every confirmed_date on a real bar closed_on so weekly/monthly lookups stay valid"
requirements-completed: [TA-02, TA-03]
duration: 25min
completed: 2026-10-07
---

# Phase 21 Plan 04: Market structure and BOS/CHoCH Summary

Pure-function swing labelling (HH/LH/EH/HL/LL/EL), label-derived trend and a confirmed_date-gated replay emitting BOS/CHoCH, proven walk-forward-safe on BBCA/BBRI/CBDK across daily, weekly and monthly.

## Commits
- 04d9745: structure.py (labelling, trend, replay) plus Task 1 tests
- c750ab1: Task 2 known-answer BOS/CHoCH/replay tests
- 561ada4: Task 3 walk-forward, mutants, formed_on guard

## Results
- 34 tests in test_ta_structure.py (all pass); whole file runs in about 12 s. mypy strict and ruff clean; test_ta_pivots (incl. D-03 scan) and policy parity still green.
- Deep-fixture decimation step: 25 (about 10+ dates per ticker x timeframe); replay fixtures use the full 250 dates.
- Full-history counts on deep fixtures (swings / BOS / CHoCH):
  - BBCA daily 225/30/23, weekly 58/10/4, monthly 13/0/1
  - BBRI daily 258/30/33, weekly 62/9/7, monthly 15/3/1
  - CBDK daily 92/13/5, weekly 18/0/1, monthly 5/0/1
- Mutants `_instant_confirmation_structure_fn` (daily, weekly) and `_final_pivot_list_bos_fn` raise WalkForwardViolation, each with a paired passing control.

## Deviations from Plan

1. **[Rule 1 - test expectation] STRUCT-01 known answers.** The plan expected lows `[None, "HL", "HL"]` for `[100,120,105,125,110,130,115]`; the series has only 2 lows (path start/end are not pivots), so the tests assert `[None, "HL"]` (and `[None, "LH"]` for the mirror). Behaviour is per the rule.
2. **Task 1 commit contains the full structure.py** (labelling, trend and replay were written together); Task 2 added only its tests.
3. **Within-bar BOS-before-CHoCH ordering** is implemented (BOS fired first in code) but has no dedicated test, since it needs a low above the latest high, which label-derived trends cannot produce on the fixtures; events are asserted sorted by broken_on.

No edits to policy/ta-structure.md, rules.py or params.py.

## Known Stubs
None.

## Self-Check: PASSED
Files engine/ta/structure.py and engine/tests/test_ta_structure.py exist; commits 04d9745, c750ab1, 561ada4 present.
