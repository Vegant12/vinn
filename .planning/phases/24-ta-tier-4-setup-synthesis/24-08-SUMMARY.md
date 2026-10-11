---
phase: 24-ta-tier-4-setup-synthesis
plan: 08
subsystem: testing
tags: [walk-forward, vocabulary, ta, synthesis]
requires: [24-07]
provides:
  - Tier 4 future-invariance proof (spike and crash perturbations)
  - Emitted-string vocabulary scan on synthetic and real fixtures
key-files:
  created: [engine/tests/test_ta_synth_walk_forward.py]
  modified: [engine/tests/test_ta_synth_vocab.py]
requirements-completed: [TA-19, TA-20, TA-21]
completed: 2026-10-11
---

# Phase 24 Plan 08: Synthesis walk-forward and vocabulary proofs Summary

Tier 4 synthesis is proven non-repainting through the Phase 20 harness, and every emitted key and string is scanned for advice, sizing, order and composite vocabulary.

## Tasks

1. Walk-forward test file (commit 1430841): future invariance across replay and deep fixtures with spike and crash perturbations, leak mutant rejected with a positive control, non-vacuity test. 14 tests pass.
2. Vocabulary walk (additions only to test_ta_synth_vocab.py): emitted_offenders helper, synthetic-case, real-fixture, scenario-template-only and scanner-bite tests. All pass, including the existing 24-01 tests and test_ta_evidence.py.

## Observed setup types (non-vacuity)

All 10 setup types fire across deep fixtures at step 25: bearish_breakdown, bearish_reversal, bullish_breakout, bullish_reversal, failed_breakdown, failed_breakout, pullback_bearish_trend, pullback_bullish_trend, range_bound, trend_continuation. No shortfall, no blocker for 24-09/24-10.

## Deviations from Plan

- The worktree HEAD was not at the expected base; reset to e0261bd before any work (as instructed).
- Not-vacuous test checks `label == "next_level"` for the available target zone.

## Known Stubs

None.

## Self-Check: PASSED
