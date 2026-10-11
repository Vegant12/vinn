---
phase: 24-ta-tier-4-setup-synthesis
plan: 03
subsystem: ta-compute
tags: [ta, tier4, evidence, liveness, references]
requires: ["24-01", "24-02"]
provides:
  - "engine/ta/synth_evidence.py: daily_evidence, liveness (SYN-02..04), zone/swing helpers, 13 ref_* builders, zone_ref/trigger_ref, resolve_evidence, Activation"
affects: [24-04, 24-05, 24-06, 24-07]
key-files:
  created:
    - engine/ta/synth_evidence.py
    - engine/tests/test_ta_synth_evidence.py
requirements-completed: [TA-19]
metrics:
  tasks: 2
  completed: 2026-10-11
---

# Phase 24 Plan 03: Tier 4 Evidence Layer Summary

Shared Tier 4 evidence layer: daily view, SYN-02..04 liveness from Tier 1-3 fields only, 13 evidence-reference builders with a resolver proving each reference maps to exactly one source object, and the internal `Activation` contract for setups.py and synth_zones.py.

## Tasks
1. Daily view, liveness, helpers, Activation, and 2. references plus resolve_evidence: 8dd9a8e (single module, both tasks' code and tests in one commit), plus a docstring tweak committed with this summary.

## Verification
test_ta_synth_evidence.py and test_ta_confirmation_vocab.py (CFL-01 scanners) pass; mypy strict and ruff clean; no formed_on comparisons; `sp.` and `cp.per_timeframe` read at call time.

## Deviations from Plan
- Worktree base did not match the expected commit; reset to fdcef78 at startup per instructions.
- Tasks 1 and 2 were committed together because the module is one file; tests were written after the implementation rather than strictly RED first.
- Module docstring reworded to avoid the literal string `engine.ta.conflicts`, which the acceptance grep forbids.
- Test fixture label names were corrected to the real vocabulary (volume_supports_trend).

## Known Stubs
None.

## Self-Check: PASSED
