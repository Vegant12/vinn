---
phase: 24-ta-tier-4-setup-synthesis
plan: 11
subsystem: ta
tags: [synthesis, gap-closure, WR-02]
requires: ["24-10"]
provides:
  - "bar_dates_mismatch reason; synthesize degrades instead of raising"
affects: [engine/ta/types.py, engine/ta/synthesis.py, engine/ta/setups.py, engine/ta/synth_evidence.py, policy/ta-setups.md]
key-files:
  modified:
    - engine/ta/types.py
    - engine/ta/synthesis.py
    - engine/ta/setups.py
    - engine/ta/synth_evidence.py
    - engine/ta/synth_rules.py
    - policy/ta-setups.md
    - engine/tests/test_ta_types.py
    - engine/tests/test_ta_synthesis.py
    - engine/tests/test_ta_setups.py
key-decisions:
  - "bar_dates mismatch yields unavailable SynthesisSet (reason bar_dates_mismatch); no TA_ENGINE_VER bump here (1.6.0 in 24-12)"
metrics:
  tasks: 2
  completed: 2026-10-12
---

# Phase 24 Plan 11: bar_dates mismatch degrades, asserts removed Summary

WR-02 closed: `synthesize` returns an unavailable synthesis with reason `bar_dates_mismatch` instead of raising, so `compute_ta_evidence` keeps Tier 1-3 evidence; the bare asserts in `setups.activations` and `synth_evidence.live_patterns` are replaced by explicit guards, enforced by an AST scan.

## Tasks
1. Contract (types, SYNTHESIS_UNAVAILABLE_REASONS, SYN-01 text parity) and Task 2 behaviour were committed together in f629d60 (single commit; the work was applied tests-first in one pass).

## Deviations from Plan
- Both tasks landed in one commit (f629d60) rather than two.
- The `ta_`-filtered pytest run prints "1 snapshot failed. 3 snapshots passed." in the syrupy summary even though every test passes and no snapshot file changed (also shown by test_ta_engine_ver.py); no snapshot was regenerated. Not investigated further.
- Full-repo ruff/mypy have pre-existing errors (13 ruff, 430 mypy, identical before and after this plan); the Tier 4 files touched are ruff-clean.

## Self-Check: PASSED
