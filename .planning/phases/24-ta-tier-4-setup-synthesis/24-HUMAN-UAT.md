---
status: passed
phase: 24-ta-tier-4-setup-synthesis
source: [24-VERIFICATION.md]
started: 2026-10-11
updated: 2026-10-12
---

## Current Test

none

## Tests

### 1. Re-stamp live ta_pivots at TA_ENGINE_VER 1.5.0 and confirm live synthesis
expected: `uv run python -m engine.ta.store` reports ta_engine_ver=1.5.0 for every tracked ticker; `uv run python -m engine.ta.evidence --tickers BBCA` returns a "synthesis" object (3 scenarios, 8 components); DSN never printed.
result: passed (operator ran the store CLI 2026-10-12: BBCA, BBRI, CBDK, PANI, PTRO, AMMN, RAJA all ta_engine_ver=1.5.0, as_of=2026-09-10; evidence output showed synthesis with 3 scenarios, 8 components)

### 2. Re-stamp live ta_pivots at TA_ENGINE_VER 1.6.0 and confirm live synthesis
expected: `uv run python -m engine.ta.store` reports ta_engine_ver=1.6.0 for every tracked ticker; `uv run python -m engine.ta.evidence --tickers BBCA` returns synthesis with 3 scenarios, 8 components and zone_distance_ratio_reason on every setup; DSN never printed.
result: passed (operator ran the store CLI 2026-10-12: BBCA, BBRI, CBDK, PANI, PTRO, AMMN, RAJA all ta_engine_ver=1.6.0, as_of=2026-09-10; BBCA synthesis status available, 4 setups, 3 scenarios, 8 components; ratio reasons None and close_inside_invalidation_zone)

## Summary

total: 2
passed: 2
issues: 0
pending: 0
skipped: 0
blocked: 0

## Gaps
