---
phase: 22-ta-tier-2-chart-patterns
plan: 01
subsystem: ta
tags: [ta, chart-patterns, policy, parity-test, types]
requires: []
provides:
  - Tier 2 output types in engine/ta/types.py
  - engine/ta/pattern_params.py (68 params, per_timeframe)
  - engine/ta/pattern_rules.py (68 rules, PATTERN_RULE_MODULES)
  - policy/ta-patterns.md (rules, params, decisions D-22-01..D-22-16, instrumentation caps)
  - engine/tests/test_ta_pattern_policy_parity.py
affects: [22-02..22-16]
tech-stack:
  added: []
  patterns: [policy-doc/registry/params parity test, append-only types]
key-files:
  created:
    - engine/ta/pattern_params.py
    - engine/ta/pattern_rules.py
    - policy/ta-patterns.md
    - engine/tests/test_ta_pattern_policy_parity.py
  modified:
    - engine/ta/types.py
    - engine/tests/test_ta_types.py
key-decisions:
  - "D-22-01..D-22-16 recorded in policy as ASSUMED pending operator sign-off (plans 22-05, 22-15)"
metrics:
  completed: 2026-10-08
---

# Phase 22 Plan 01: Tier 2 contracts Summary

Frozen Tier 2 output types, 68 parameters, 68 rules and the policy document (trendline convention declared first), held equal by a parity test.

## Tasks

| Task | Commit | Notes |
|---|---|---|
| 1. Tier 2 types | 109719a | append-only to types.py; TL-01 and PSTAT-06 invariants; TimeframeEvidence untouched |
| 2. Params, rules, policy, parity test | 3b075f3 | policy generated from the registry by a scratch script (not committed) so text is byte-identical |

## Verification

162 tests pass across parity (Tier 1 and Tier 2), policy docs, repo layout, pivots, types, structure, engine-ver; mypy strict and ruff clean on touched files. Tier 1 files (params.py, rules.py, ta-structure.md) unchanged.

## Deviations from Plan

- The worktree HEAD was not at the expected base; reset to dc1b278 as the plan's startup check instructed.
- Decision bullets in the policy keep the plan's parenthetical after the ID (for example `**D-22-01**: (trendline convention, TA-14, research A3): ...`).

## Known Stubs

None.

## Self-Check: PASSED
