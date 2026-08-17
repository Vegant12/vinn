---
phase: 04-adjusted-series-indicators-grading-primitives
plan: 04
subsystem: compute
tags: [decimal, terp, corporate-actions, adjustment-factor, postgres, psycopg]

# Dependency graph
requires:
  - phase: 04-03
    provides: "CorporateAction.subscription_price (RIGHTS-only), BBRI/PANI rights issues live in corporate_actions with a cited subscription price"
provides:
  - "engine/compute/adjust.py -- terp_factor, ratio_factor, event_factor, cumulative_factor, load_share_actions, cum_close_before, compute_adj_factors, write_adj_factors, AdjustedBar/adjusted_bars, CLI main()"
  - "engine/compute/version.py -- ENGINE_VER stamp for the compute plane (adjust.py + future indicators.py)"
  - "ohlcv.adj_factor populated and non-null for all 7,108 live ohlcv rows across the 7 tracked tickers"
affects: [04-05, 04-06, 04-07]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Decimal-only arithmetic throughout, quantized to NUMERIC(18,8)/(18,4) only at the storage boundary with ROUND_HALF_EVEN, enforced by a source-inspection never-float() test mirroring engine/etl/reconcile.py"
    - "cumulative_factor as the reference implementation; compute_adj_factors' running-product optimization is cross-tested against it for agreement on every row"
    - "Passthrough-NOT-NULL-columns upsert pattern: when db.upsert_many's update_columns restricts a write to one column, Postgres still validates every other NOT NULL column on the candidate insert tuple before conflict resolution, so the caller must carry the row's own current values for those columns through the upsert call even though update_columns ensures they're never actually changed"
key-files:
  created:
    - engine/compute/adjust.py
    - engine/compute/version.py
    - engine/tests/test_adjust.py
    - .planning/phases/04-adjusted-series-indicators-grading-primitives/deferred-items.md
  modified: []

key-decisions:
  - "compute_adj_factors/write_adj_factors carry each row's current open/high/low/close/volume/value/source/as_of through db.upsert_many as passthrough values (Rule 1 fix -- see Deviations), because Postgres validates NOT NULL constraints on the candidate INSERT tuple before ON CONFLICT resolution decides to take the UPDATE branch, so the plan's literal (ticker, ts, adj_factor)-only upsert raises NotNullViolation even against an existing row"
  - "live total ohlcv row count is 7,108, not the plan's stated 8,108 -- confirmed as an arithmetic slip in the plan document (1199*5+739+374=7108), since every per-ticker row count and every adj_factor value the plan specifies matches the live database exactly"

requirements-completed: [DATA-06, DATA-07]

# Metrics
duration: ~45min
completed: 2026-08-17
---

# Phase 04 Plan 04: Adjusted Series -- TERP, Ratio and Compounding Adjustment Factors Summary

**Computed and stored `ohlcv.adj_factor` for all 7,108 live rows across 7 tracked tickers -- TERP-based for the two real rights issues (BBRI, PANI), share-ratio for the three real splits (BBCA, PTRO, RAJA), compounded multiplicatively, with an `adjusted_bars` accessor the indicator layer will read starting in plan 04-06 -- from this project's own stored data, never a copied `Adj Close`.**

## Performance

- **Duration:** ~45 min
- **Tasks:** 3
- **Files created:** 4 (`engine/compute/adjust.py`, `engine/compute/version.py`, `engine/tests/test_adjust.py`, `.planning/phases/04-adjusted-series-indicators-grading-primitives/deferred-items.md`)

## Accomplishments

- `terp_factor` reproduces both real rights issues to 8 decimal places from this project's own stored cum-date closes and subscription prices: BBRI `0.97559867`, PANI `0.07104660`
- `ratio_factor` handles SPLIT/REVERSE_SPLIT/BONUS by share ratio, with the BONUS additive convention explicitly flagged as an untested assumption (04-RESEARCH Assumptions Log A3) since no real BONUS row exists yet
- `cumulative_factor` compounds multiple events as a right-to-left multiplicative product, proven order-independent, with the current regime exactly `1.0` by construction
- `compute_adj_factors`'s running-product implementation is cross-tested against `cumulative_factor` (the reference implementation) for agreement on every row of a synthetic two-event ticker
- `write_adj_factors` writes through `db.upsert_many` only (zero literal `INSERT INTO`/`UPDATE ohlcv` text in the module) and is idempotent
- `AdjustedBar`/`adjusted_bars` scales open/high/low/close identically, inversely scales volume, leaves `value` byte-identical to the raw column, and raises `AdjustmentError` rather than defaulting a NULL factor to `1.0`
- Live backfill run against all 7 tracked tickers: `null adj_factor rows = 0`, every one of the five real corporate actions verified to match the plan's Task 3 table exactly (BBCA/RAJA `0.20000000`, PTRO `0.10000000`, BBRI `0.97559867`, PANI `0.07104660`, AMMN/CBDK `1.00000000` for every row)
- Live-data tests prove the adjustment does real work, not vacuous work: adjusted returns across the three real split ex-dates are all within +-15% (BBCA +2.80%, PTRO +4.92%, RAJA -4.89%) while the corresponding raw returns are not (-79.44%, -89.51%, -80.98%)

## Task Commits

Each task was committed atomically:

1. **Task 1: Pure adjustment-factor arithmetic** - `64d6dcd` (feat)
2. **Task 2: Database pipeline -- compute and store ohlcv.adj_factor** - `bd44794` (feat)
3. **Task 3: CLI, live backfill, and verification** - `a1791ca` (feat)

**Plan metadata:** (this commit, docs: complete plan)

## Files Created/Modified

- `engine/compute/version.py` - `ENGINE_VER = "1.0.0"`, the compute-plane numeric-output version stamp covering `adjust.py` and the future `indicators.py`
- `engine/compute/adjust.py` - `terp_factor`, `ratio_factor`, `event_factor`, `cumulative_factor` (pure, Decimal-only); `load_share_actions`, `cum_close_before`, `compute_adj_factors`, `write_adj_factors`, `AdjustedBar`/`adjusted_bars` (database pipeline); `main`/CLI with `--tickers`/`--dry-run`/`--dsn`
- `engine/tests/test_adjust.py` - 39 tests: 22 offline (Task 1 arithmetic + source-inspection guards), 11 `@pytest.mark.integration` (Task 2 database pipeline, `pg_conn`), 6 `@pytest.mark.integration` live-data tests (Task 3, `live_conn`-style fixture mirroring `test_phase3_coverage.py`)
- `.planning/phases/04-adjusted-series-indicators-grading-primitives/deferred-items.md` - two pre-existing, out-of-scope test failures logged (not fixed) per the executor's Scope Boundary rule

## Decisions Made

- **Passthrough-NOT-NULL-columns upsert pattern** (Rule 1 auto-fix, see Deviations below): `compute_adj_factors` now returns each row's current `open`/`high`/`low`/`close`/`volume`/`value`/`source`/`as_of` alongside `ticker`/`ts`/`adj_factor`, and `write_adj_factors` passes all of them to `db.upsert_many` (still restricting `update_columns=("adj_factor",)`). This is required by Postgres's actual `INSERT ... ON CONFLICT DO UPDATE` semantics, not a stylistic choice.
- **7,108 total ohlcv rows, not 8,108**: verified the live database's actual total against the plan's own per-ticker table (1199 x 5 + 739 + 374 = 7,108) and confirmed every individual per-ticker row count and every ex-date/cum-date close the plan cites matches the live database exactly. The plan's stated "8,108" total is an arithmetic slip in the document, not a data discrepancy -- treated as informational, not corrected in the plan file per the executor's scope (execution, not plan editing).

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] `write_adj_factors`'s literal (ticker, ts, adj_factor)-only upsert fails against Postgres's real ON CONFLICT semantics**

- **Found during:** Task 2, first live `pytest --run-integration` run of `test_write_adj_factors_is_idempotent`
- **Issue:** The plan's interface note states `db.upsert_many(columns=("ticker","ts","adj_factor"), update_columns=("adj_factor",))` correctly updates an existing row. Empirically (reproduced both via `psycopg` and raw `psql` against live Postgres 18), this is wrong: `INSERT ... ON CONFLICT (ticker, ts) DO UPDATE SET adj_factor = EXCLUDED.adj_factor` raises `NotNullViolation` on `open` (and every other NOT-NULL `ohlcv` column without a default) even when the `(ticker, ts)` row already exists, because Postgres validates NOT NULL constraints on the *candidate insert tuple* before conflict resolution decides to take the UPDATE branch instead of the INSERT branch.
- **Fix:** `compute_adj_factors` now also selects and returns each row's current `open, high, low, close, volume, value, source, as_of`; `write_adj_factors` passes all of these columns to `db.upsert_many` alongside `adj_factor`, while `update_columns=("adj_factor",)` still restricts what Postgres actually changes on conflict to `adj_factor` alone. Verified manually via `psql` that the passthrough values leave the pre-existing `open` etc. untouched.
- **Files modified:** `engine/compute/adjust.py` (within the same Task 2 commit -- this was found and fixed before the task's own commit, not as a follow-up)
- **Verification:** `uv run pytest engine/tests/test_adjust.py -q --run-integration` green (39/39), including `test_write_adj_factors_is_idempotent`
- **Committed in:** `bd44794` (Task 2 commit)

---

**Total deviations:** 1 auto-fixed (Rule 1 - bug, a genuine PostgreSQL semantics gap in the plan's stated interface, not a scope change)
**Impact on plan:** Necessary correctness fix directly caused by implementing Task 2's own literal interface spec; no scope creep, no new tables, no schema change, no new files beyond what the plan already listed.

## Issues Encountered

- `test_postgres_and_raw_data_settings_default_safely` and `test_ohlcv_covers_every_tracked_ticker` fail under `--run-integration` whenever `.env` is present -- both are pre-existing, out-of-scope artifacts unrelated to this plan's changes (the first documented in `04-03-SUMMARY.md`; the second is a Phase 3 fact about CBDK/AMMN's short backfilled span, and `adjust.py` never touches `ohlcv` row count or `ts` range). Logged to `deferred-items.md`, not fixed. Confirmed the full offline suite (`uv run pytest -q`) is 100% green with `.env` absent.
- `.env` does not exist in a fresh worktree (gitignored); copied from the parent repo for the session (same precedent as `04-03-SUMMARY.md`) and added `IDX_POSTGRES_TEST_DSN` pointing at the pre-existing `idx_test` database on the shared `idx-postgres` container. Neither the copied `.env` nor any database state is part of any commit.

## User Setup Required

None -- no external service configuration required. The operator's own `.env` and the shared `idx-postgres` container's `idx_test` database (created in plan 04-03) already existed; this session only added the `IDX_POSTGRES_TEST_DSN` line to a local, gitignored `.env` copy.

## Next Phase Readiness

- `ohlcv.adj_factor` is live and correct for all 7,108 rows across all 7 tracked tickers -- plan 04-05/04-06's indicator calculator can now read `adjusted_bars` instead of raw `ohlcv` rows, and plan 04-07's IND-05 replay gate has a real adjusted series to test against instead of a placeholder `1.0`.
- No blockers for 04-05 onward. `AdjustedBar`/`adjusted_bars` is the stable accessor contract other plans should import rather than reading `ohlcv.adj_factor` directly.

---
*Phase: 04-adjusted-series-indicators-grading-primitives*
*Completed: 2026-08-17*

## Self-Check: PASSED

All 4 created files verified present on disk. All 3 task commits (`64d6dcd`, `bd44794`, `a1791ca`) confirmed present in `git log`.
