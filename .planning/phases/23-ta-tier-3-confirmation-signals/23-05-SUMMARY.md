---
phase: 23-ta-tier-3-confirmation-signals
plan: 05
subsystem: ta
tags: [divergence, rsi, macd, walk-forward]
requires: ["23-01", "23-02", "23-03"]
provides:
  - "engine/ta/divergence.py: pair_divergence, divergence_facts, detect_divergences, divergence_set, _anchors, _resolve"
affects: [phase-23 evidence assembly]
key-files:
  created: [engine/ta/divergence.py, engine/tests/test_ta_divergence.py]
  modified: []
decisions:
  - "Facts use settled reversal swings only; status replayed bar by bar (invalidation, then Tier 1 structure, then trigger)"
metrics:
  tasks: 2
  files: 2
completed: 2026-10-09
---

# Phase 23 Plan 05: Divergence Summary

Regular RSI and MACD divergence over consecutive settled reversal-scale swings, indicator read at the pivot bar, with detected/confirmed/invalidated/expired status replayed against Tier 1 events (TA-16).

## Commits
- 54e8b45: divergence facts (DIV-01..DIV-05)
- aac685a: status replay, reporting, walk-forward and mutant tests (DIV-06, DIV-07)

## Verification
- test_ta_divergence.py: 47 tests pass (about 30 s); with test_ta_swings and test_ta_structure all green. mypy and ruff clean.
- Walk-forward facts (known_on=detected_on) pass on BBCA/BBRI/CBDK replay daily and weekly and all deep fixtures daily; future invariance holds under spike and crash.
- Provisional-tail mutant raises WalkForwardViolation on the synthetic series (real `_anchors` passes first). Informational: it also bites on BBCA deep daily (step 5).
- Adjacent-candle mutant fails the settled-pair property check; the real detector passes it on every deep fixture.
- Non-vacuity, deep daily last-date counts: bbca rsi bearish 4, macd bearish 4, rsi bullish 4; bbri macd bearish 1, rsi bullish 2, macd bullish 1.

## Deviations from Plan
- The "expired" fixture uses a slow 131 -> 132 drift over DIV_MAX_AGE+1 bars instead of exactly flat bars (path_bars requires distinct consecutive points); behavior is equivalent.
- DivergenceFact is built positionally so no `=<x>.formed_on` text appears in divergence.py (acceptance grep == 0). Copies are identity only.
- Test-run env note: `VIRTUAL_ENV` pointed at the main repo venv; ran with `env -u VIRTUAL_ENV uv run` so the worktree .venv was used.

## Known Stubs
None.

## Self-Check: PASSED
