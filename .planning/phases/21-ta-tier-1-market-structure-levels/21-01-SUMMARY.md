---
phase: 21-ta-tier-1-market-structure-levels
plan: 01
subsystem: ta
tags: [ta, contracts, policy, parity-test]
requires: []
provides:
  - Tier 1 frozen output types (engine/ta/types.py)
  - pivots.swing_order
  - engine/ta/params.py (28 tunables), engine/ta/rules.py (32 rules, RULE_MODULES)
  - policy/ta-structure.md
  - doc/registry/params parity test
affects: [21-04, 21-05, 21-06, 21-07, 21-08]
key-files:
  created:
    - engine/ta/params.py
    - engine/ta/rules.py
    - policy/ta-structure.md
    - engine/tests/test_ta_policy_parity.py
  modified:
    - engine/ta/types.py
    - engine/ta/pivots.py
    - engine/tests/test_ta_types.py
decisions:
  - "D-21-01..D-21-16 recorded in policy/ta-structure.md, all ASSUMED pending 21-10 sign-off"
metrics:
  tasks: 2
  completed: 2026-10-07
---

# Phase 21 Plan 01: Tier 1 contracts Summary

Frozen Tier 1 output types with a strict zone-band invariant, plus a 32-rule policy doc and 28-parameter table held mechanically equal to code by a parity test.

## Commits
- a7b1b5a: Tier 1 types and swing_order
- 28d6dba: params, rules, policy doc, parity test (see git log)

## Deviations from Plan

**1. [Rule 3 - Blocking] Worktree base reset.** The worktree HEAD was not based on e9c5069; reset to it before starting, as the plan's branch check directs.

**2. [Rule 1 - Bug] Parity test int-param regex.** The plan's `*_MIN` pattern for int params also matched `BREAKOUT_VOL_RATIO_MIN` (a Decimal). Narrowed to `STRENGTH_*_MIN`.

**3. Lint.** `engine/ta/rules.py` carries `# ruff: noqa: E501` because rule statements must stay byte-identical to the policy doc and so cannot be wrapped. The doc was generated from RULES with a scratch script (not committed).

## Verification
test_ta_types, test_ta_pivots (D-03 allowlist and k-fixed), test_ta_policy_parity, test_policy_docs, test_repo_layout pass; mypy and ruff clean on touched files. mcp_servers reads.py, STATE.md and ROADMAP.md untouched.

## Known Stubs
None.

## Self-Check: PASSED
