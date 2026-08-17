---
phase: 04-adjusted-series-indicators-grading-primitives
plan: 02
subsystem: compute
tags: [decimal, pydantic, tdd, pure-functions, idx-lot-tick, prediction-grading]

# Dependency graph
requires:
  - phase: 01-governance-policy-thesis-foundation
    provides: "engine/schema/prediction.py PredictionRow/Rating schema (LEDGER-02)"
  - phase: 03-idx-etl-and-data-plane
    provides: "engine/etl/auto_rejection.py band-lookup shape and engine/etl/reconcile.py Decimal/pure-function/source-inspection-guard conventions"
provides:
  - "engine/compute/ package (Phase 4 pure-compute plane, no network/LLM/ingestion)"
  - "engine/compute/lot_tick.py -- LOT_SIZE, TICK_BANDS, tick_for_price, round_to_tick, shares_to_lots, lots_to_shares (IND-07)"
  - "engine/compute/grader.py -- GradedResult, grade() mechanical prediction grader (LEDGER-03), zero database"
affects: [phase-06-daily-brief-and-ledger-wiring, phase-05-indicator-and-trigger-consumers]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Ordered (upper_bound_exclusive, tick) tuple band-walk, mirroring auto_rejection.py's Tier/tier_for_price shape"
    - "Deliberate float (not Decimal) in grader.py, matching PredictionRow's existing float-typed schema fields -- documented inline so a later reader does not 'fix' it into Decimal"
    - "Source-inspection guard tests (inspect.getsource) for never-float and never-touches-database/ETL discipline"

key-files:
  created:
    - engine/compute/__init__.py
    - engine/compute/lot_tick.py
    - engine/compute/grader.py
    - engine/tests/test_lot_tick.py
    - engine/tests/test_grader.py
  modified: []

key-decisions:
  - "grader.py stays float-typed throughout (never Decimal) because PredictionRow.ref_price/outcome_px are already float in the Phase 1 schema -- introducing a Decimal boundary here would create a mixed regime for no benefit; adjust.py (plan 04-01) is the Decimal-only module"
  - "Docstring/prose referring to the ETL layer was reworded from 'engine.etl'/'engine/etl' to 'the ETL layer' in grader.py, since both a literal-substring test and the plan's grep-based acceptance criterion (grep -c \"psycopg\\|engine.etl\", where '.' is an unescaped regex wildcard) would otherwise false-positive on the module's own explanatory prose"

patterns-established:
  - "Pattern 1: IDX lot/tick constants are stable, code-level tuples (not YAML+Pydantic like auto_rejection.py's operator-editable ARA/ARB regimes) because IND-07's bands have had no revision since 2014-01-06"
  - "Pattern 2: grader.py's hit rule reads _DIRECTIONAL.get(rating) -- HOLD's absence from the dict, not a branch, is what produces hit=None (D-05)"

requirements-completed: [IND-07, LEDGER-03]

# Metrics
duration: 12min
completed: 2026-08-17
---

# Phase 4 Plan 02: IDX Lot/Tick Utilities and Prediction Grader Summary

**Pure Decimal-based IDX lot-size/tick-size arithmetic (IND-07) and a pure-float prediction grader with alpha-relative hit rule and HOLD carve-out (LEDGER-03), both zero-database and zero-network.**

## Performance

- **Duration:** 12 min
- **Started:** 2026-08-17T04:29:00Z
- **Completed:** 2026-08-17T04:41:00Z
- **Tasks:** 2
- **Files modified:** 5 (all created)

## Accomplishments
- `engine/compute/lot_tick.py`: five-tier IDX tick-size band table plus 100-share lot size, both as Decimal constants; `tick_for_price`, `round_to_tick` (ROUND_HALF_EVEN), `shares_to_lots`, `lots_to_shares`, each with a named `ValueError` on invalid input rather than a silent guess
- `engine/compute/grader.py`: `GradedResult` frozen dataclass and `grade()` -- D-04's alpha-relative sign rule identical for BUY/STRONG_BUY and SELL/STRONG_SELL, D-05's HOLD -> `hit=None` carve-out with `raw_return`/`bench_return`/`alpha` still populated, provably no database access
- 47 new tests (28 + 19) covering every tick-band boundary, the band table's structural invariants, the full 10-way rating x alpha-sign hit-rule matrix, zero-alpha-is-not-a-hit, exact arithmetic to 1e-12, and source-inspection purity guards

## Task Commits

Each task was committed atomically:

1. **Task 1: IDX lot-size and tick-size utilities (IND-07)** - `16c4105` (feat)
2. **Task 2: Pure-function prediction grader (LEDGER-03)** - `5597264` (feat)

**Plan metadata:** (this commit)

## Files Created/Modified
- `engine/compute/__init__.py` - Phase 4 pure-compute plane package docstring
- `engine/compute/lot_tick.py` - LOT_SIZE, TICK_BANDS, tick_for_price, round_to_tick, shares_to_lots, lots_to_shares
- `engine/compute/grader.py` - GradedResult, grade()
- `engine/tests/test_lot_tick.py` - 28 tests: per-band boundaries, round_to_tick precision/HALF_EVEN, lot conversions, band-table structural test, never-float guard, no-auto_rejection-import guard
- `engine/tests/test_grader.py` - 19 tests: 10-case hit-rule matrix, HOLD field population, zero-alpha cases, arithmetic-matches-definition, non-positive-price guards, frozen-dataclass check, purity source-inspection guard

## Decisions Made
- `grader.py` deliberately uses `float`, not `Decimal`, matching `PredictionRow`'s existing schema types (documented inline in the module docstring, per the plan's explicit instruction, so a future reader does not "fix" it into Decimal and break the schema round-trip)
- Reworded the module docstring's mention of the ETL layer from a literal `engine.etl`/`engine/etl` path to prose ("the ETL layer") so neither the test's `"engine.etl" not in source` substring check nor the plan's grep-based acceptance criterion (`grep -c "psycopg\|engine.etl"`, where an unescaped `.` matches any character including `/`) false-positives on the module's own explanatory comment about not importing that layer

## Deviations from Plan

None - plan executed exactly as written. The docstring rewording above is a wording adjustment made while writing the module (to satisfy the plan's own stated verification), not a deviation from the plan's design or behavior.

## Issues Encountered
- First `mypy --strict` pass flagged `sorted()` on a `Decimal | None`-typed list comprehension in `test_lot_tick.py`'s structural band-table test; rewrote the loop to narrow the type with an explicit `assert upper is not None` before appending, which mypy accepts. No production code affected.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness
- `engine/compute/lot_tick.py` and `engine/compute/grader.py` are ready for Phase 6's LEDGER-04 daily wiring (grader) and any position-sizing/order-rounding consumer (lot_tick) to import directly -- both are pure functions with no setup required.
- No blockers. `uv run pytest engine/tests/ -q`, `uv run mypy engine/`, and `uv run ruff check engine/` all exit 0 across the full existing test suite (no regressions).

---
*Phase: 04-adjusted-series-indicators-grading-primitives*
*Completed: 2026-08-17*

## Self-Check: PASSED

All 6 created files verified present on disk; both task commits (`16c4105`, `5597264`) verified in `git log --oneline --all`.
