---
phase: 24-ta-tier-4-setup-synthesis
plan: 05
subsystem: ta-tier-4
tags: [setups, synthesis, risk-factors, CFL-01]
requires: ["24-03"]
provides: ["engine.ta.setups.activations", "engine.ta.setups.risk_factors", "SETUP_CASES"]
affects: ["24-04", "24-08"]
tech-stack:
  added: []
  patterns: ["pure rule functions over Tier 1-3 evidence", "closed pattern-family groupings"]
key-files:
  created: [engine/ta/setups.py, engine/tests/test_ta_setups.py]
  modified: []
key-decisions:
  - "risk_factors is the only reader of conflicts in setups.py; returns EvidenceRef tuple"
requirements-completed: [TA-19]
duration: ~20min
completed: 2026-10-11
---

# Phase 24 Plan 05: Setup Taxonomy Summary

Ten rule-based setup activations (SET-01..SET-06) with fixed SETUP_TYPES precedence (SET-08), SYN-05 evidence citations, and CFL-01-safe risk factors (SET-07).

## Tasks
1. Activations + SETUP_CASES: a53d717
2. risk_factors + CFL-01 isolation tests: b4084a2

## Deviations from Plan
- Worktree base was 8ca649c, not the expected 4a0afff; reset to 4a0afff as the startup check instructs.
- The fixtures required `close=` on every mk_zone and conflict/divergence names from the real vocabularies; tests use those. The expired divergence in the SET-07 test uses status "expired" (DIV-08 forbids detected + non-live).
- mk_trigger for bearish cases passes trend="bearish" (cosmetic).

## Verification
`uv run pytest engine/tests/test_ta_setups.py engine/tests/test_ta_confirmation_vocab.py` passes; mypy and ruff clean on setups.py.

## Known Stubs
None.

## Self-Check: PASSED
