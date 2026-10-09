---
phase: 23-ta-tier-3-confirmation-signals
plan: 03
subsystem: ta-compute
tags: [ta, tier3, momentum, rsi, macd, obv, adtv]
requires: [23-01]
provides:
  - engine/ta/momentum.py (TimeframeMomentum, compute_tf_momentum, liquidity_adtv, momentum_state)
  - engine/tests/test_ta_momentum.py
affects: [23-04..23-10]
key-files:
  created:
    - engine/ta/momentum.py
    - engine/tests/test_ta_momentum.py
metrics:
  tasks: 2
  files: 2
  completed: 2026-10-09
---

# Phase 23 Plan 03: Momentum series Summary

RSI14, MACD 12/26/9 and OBV on any timeframe with exact daily parity to compute_from_bars, RAW-value ADTV (daily only) and a causal as-of momentum state.

## Commits

- 5cc50f2: compute_tf_momentum and parity tests (MOM-01, MOM-03)
- 5ac7632: liquidity_adtv, momentum_state and tests (MOM-02, MOM-04)

## Verification

test_ta_momentum.py (27 tests), test_ta_indicators.py and test_ta_confirmation_policy_parity.py all pass; mypy strict and ruff clean on touched files; compute_from_bars and engine/ta/indicators.py untouched.

## Deviations from Plan

None in behavior. The module docstring avoids the literal token `vol_ma20` (it says "volume moving average") because the plan's own acceptance grep and MOM-03 scan forbid the `vol_ma` substring in momentum.py.

## Known Stubs

None.

## Self-Check: PASSED
