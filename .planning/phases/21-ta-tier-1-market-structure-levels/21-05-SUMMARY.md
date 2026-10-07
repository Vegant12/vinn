---
phase: 21-ta-tier-1-market-structure-levels
plan: 05
subsystem: ta
tags: [zones, support-resistance, clustering, walk-forward]
requires: ["21-01", "21-02", "21-03"]
provides:
  - "engine/ta/levels.py: LevelContext, level_context, cluster_candidates, zone_bands, build_zones, tag_broken_levels"
affects: ["21-07 breakouts (calls zone_bands per bar)"]
key-files:
  created:
    - engine/ta/levels.py
    - engine/tests/test_ta_levels.py
decisions:
  - "Pivots are ordered by (confirmed_date, kind, price); levels.py never reads any formation timestamp"
requirements-completed: [TA-04]
metrics:
  completed: 2026-10-07
---

# Phase 21 Plan 05: Support/Resistance Zones Summary

TA-04 zones: anchor-to-min clustered price bands with ATR/percent-floor widening, touch counts, ordinal strength from integer points, signed distances, per-side cap and an idempotent broken_level tag, proven future-invariant on real fixtures.

## Commits
- 7004af4: feat(21-05) candidates, clustering, bands (ZONE-01..03) plus levels.py complete
- 3719e95: test(21-05) metrics, cap, broken-level tests (ZONE-04..09)
- bf5c1c7: test(21-05) walk-forward on real fixtures and unconfirmed-pivot mutant

## Verification
- 26 tests in test_ta_levels.py pass (about 5 s total, well under 60 s); test_ta_pivots.py still green.
- mypy strict and ruff clean on both files.
- Mutant `_unconfirmed_pivot_zones_fn` fails assert_future_invariant (spike tail, BBCA daily); positive control on identical inputs passes.
- Guard greps: no formation_date, probability/confidence/score, sklearn/scipy in levels.py.

## Wave 0 measurement (last date, deep fixtures): zone count / median width in ATR
| Ticker | daily | weekly | monthly |
|--------|-------|--------|---------|
| BBCA | 7 / 0.50 | 6 / 0.50 | 4 / 0.58 |
| BBRI | 6 / 0.50 | 6 / 0.61 | 4 / 0.50 |
| CBDK | 6 / 0.50 | 5 / 0.55 | 4 / 0.50 |

Median width 0.50 ATR is the single-source band (2 x 0.25 ATR): most zones are single-pivot. For operator sign-off on CLUSTER_WIDTH_ATR / SINGLE_SOURCE_HALF_BAND_ATR.

## Deviations from Plan
- [Rule 3 - Blocking] Plan interfaces say `pivots_from_bars(b, as_of=d)`; the real signature requires `timeframe` and `trading_days`. Tests use the real signature. Pivot detection in tests goes through `_tf_ctx`.
- Test-only: ZONE-06 boundary test varies total points (touches 2/3/4, then 4 plus recency) because touches are capped at 4.
- Deep step kept at 25 and replay step 5 (runtime did not require raising).

## Known Stubs
None.

## Threat Flags
None.

## Self-Check: PASSED
