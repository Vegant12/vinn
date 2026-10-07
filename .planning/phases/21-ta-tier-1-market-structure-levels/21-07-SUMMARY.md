---
phase: 21-ta-tier-1-market-structure-levels
plan: 07
subsystem: ta
tags: [breakouts, walk-forward, TA-05]
requires: ["21-03", "21-04", "21-05"]
provides: [detect_triggers, detect_breakouts, broken_edges]
affects: [engine/ta/breakouts.py, engine/tests/test_ta_breakouts.py]
key-files:
  created: [engine/ta/breakouts.py, engine/tests/test_ta_breakouts.py]
  modified: []
requirements: [TA-05]
metrics:
  duration: ~25m
  completed: 2026-10-07
---

# Phase 21 Plan 07: Breakouts Summary

Close-based breakout/breakdown detection against zones built through bar t-1, classified developing/confirmed/weak/failed with a non-status-changing retest field, proven immutable and future-invariant on real fixtures.

## Commits
- 21b9fe5 feat: trigger detection, measures, structure link (BRK-01, 02, 08)
- 9001bfd feat: lifecycle classification, retest, broken_edges (BRK-03..07)
- a173a67 test: walk-forward on replay and deep fixtures, follow-through-peek mutant

## Implementation
- `detect_triggers` calls `zone_bands(ctx, end_index=i - 1)`, so the trigger bar cannot shape its zone (unit-tested with a precondition that zone_bands at i differs from i - 1).
- `_classify` / `detect_breakouts` / `broken_edges` implement BRK-03..07. Policy, rules, params, levels and structure were not touched.
- 18 hermetic unit tests (all four states, both directions, BRK rule-ID docstrings) plus walk-forward tests: triggers via `assert_events_walk_forward`, events via `assert_future_invariant` (spike and crash) for BBCA/BBRI/CBDK replay and every deep fixture, across daily/weekly/monthly. The `_follow_through_peek_fn` mutant fails under both perturbations, with a paired positive control.

## Test config and runtime
Replay step 5 (>= 25 dates), deep step 25 (>= 10 dates). Whole file about 17 s (limit 60 s).

## Wave 0 firing-rate measurement (deep fixtures, last as_of)
| Ticker | TF | Events | per 100 bars | Status counts |
|---|---|---|---|---|
| BBCA | daily | 554 | 48.55 | weak 204, confirmed 42, failed 306, developing 2 |
| BBCA | weekly | 87 | 35.51 | failed 47, confirmed 6, weak 33, developing 1 |
| BBCA | monthly | 11 | 19.30 | failed 5, weak 5, confirmed 1 |
| BBRI | daily | 554 | 48.55 | weak 201, failed 286, confirmed 66, developing 1 |
| BBRI | weekly | 101 | 41.22 | failed 49, confirmed 8, weak 42, developing 2 |
| BBRI | monthly | 15 | 26.32 | weak 8, failed 7 |

Operator note: the firing rate is high (about one event per two daily bars; every zone band crossed counts, and a crossed close can re-cross). Over half fail inside the window. Consumers (21-08/evidence payload) rely on MAX_BREAKOUTS_REPORTED; operator may wish to review BRK-01 sign-off or params.

## Deviations from Plan
None to behavior. Test-only: the zero-ATR distance test uses a 260-bar flat base so Wilder ATR14 decays to exactly 0.0000 at the quantized precision.

## Known Stubs
None.

## Self-Check: PASSED
Files exist; commits 21b9fe5, 9001bfd, a173a67 present; pytest, mypy and ruff clean.
