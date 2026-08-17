---
status: complete
phase: 04-adjusted-series-indicators-grading-primitives
source: [04-01-SUMMARY.md, 04-02-SUMMARY.md, 04-03-SUMMARY.md, 04-04-SUMMARY.md, 04-05-SUMMARY.md, 04-06-SUMMARY.md, 04-07-SUMMARY.md]
started: 2026-08-17T06:39:51Z
updated: 2026-08-17T06:52:00Z
---

## Current Test

[testing complete]

## Tests

### 1. Dependencies and schema live on Postgres
expected: `uv run python -c "import talib, syrupy"` succeeds with no import error. Querying the live `idx-postgres` container shows an `indicators` table with 33 columns and a `corporate_actions.subscription_price` column present -- both reachable without a manual schema edit, since 04-01 applied them as an idempotent migration.
result: pass

### 2. IDX lot/tick-size utilities
expected: Calling `tick_for_price`/`round_to_tick`/`shares_to_lots` from `engine/compute/lot_tick.py` on a known IDX price returns the correct five-tier tick band and 100-share lot rounding, and an invalid price/share count raises a named `ValueError` instead of silently guessing.
result: pass

### 3. Pure prediction grader
expected: Calling `grade()` from `engine/compute/grader.py` on a BUY rating that beat the IHSG benchmark returns `hit=True` with `raw_return`/`bench_return`/`alpha` populated; calling it on a HOLD rating returns `hit=None` while still populating the three return fields -- with zero database access from the function.
result: pass

### 4. Rights-issue subscription prices backfilled
expected: Querying `corporate_actions` for BBRI (2021-09-08) and PANI (2022-08-09) shows both RIGHTS rows carrying a non-null `subscription_price` (Rp3,400 and Rp500 respectively), and every non-RIGHTS row still has `subscription_price` null.
result: pass

### 5. Adjustment factors backfilled across all tracked tickers
expected: Querying `ohlcv.adj_factor` across all 7 tracked tickers shows zero NULL rows, with BBCA/RAJA at `0.20000000`, PTRO at `0.10000000`, BBRI at `0.97559867`, PANI at `0.07104660`, and AMMN/CBDK at `1.00000000` for every row (no corporate action in their history yet).
result: pass

### 6. Indicators populated and golden-tested
expected: Running the indicator writer (or querying live) shows the `indicators` table populated for all 7 tracked tickers (~6,668 rows) with zero NULL `engine_ver`, and `uv run pytest engine/tests/test_indicators.py -q` passes all golden snapshot tests including the one proving a formula change without an `ENGINE_VER` bump gets caught.
result: pass
note: |
  Initially logged as an issue: user reported "1 snapshot failed. 8 snapshots passed." from
  `uv run pytest engine/tests/test_indicators.py -q`. Diagnosed via debug agent
  (.planning/debug/indicators-golden-snapshot-failure.md) and independently re-verified: this is
  syrupy's own internal snapshot-usage tally, not a pytest test failure. `-v` and `-rf -q` both
  confirm 41 passed, 16 skipped, 0 failed. The tally comes from
  `test_formula_change_without_version_bump_is_caught` (test_indicators.py:979-1002), which
  deliberately asserts `tampered != snapshot` against a snapshot name with no second committed
  `.ambr` entry -- proving IND-03's drift-detection guard actually rejects an unversioned formula
  change. Syrupy counts that comparison as "1 snapshot failed" in its own summary even though the
  Python-level `assert` passes. Documented in the test's own docstring and in 04-06-SUMMARY.md's
  Issues Encountered section at plan-completion time; the original UAT test description did not
  account for this known, intentional artifact.

### 7. Corporate-action replay gate (IND-05, the phase's completion gate)
expected: `uv run pytest engine/tests/test_ca_replay.py -q --run-integration` passes all 12 tests -- adjusted turnover equals raw turnover across the BBRI and PANI rights-issue event windows, ex-date return stays within 15%, realized volatility stays within 2x baseline, and the negative control (unadjusted PANI) actually fails both quantitative assertions, proving the gate measures something real rather than passing vacuously.
result: pass

### 3. Pure prediction grader
expected: Calling `grade()` from `engine/compute/grader.py` on a BUY rating that beat the IHSG benchmark returns `hit=True` with `raw_return`/`bench_return`/`alpha` populated; calling it on a HOLD rating returns `hit=None` while still populating the three return fields -- with zero database access from the function.
result: [pending]

### 4. Rights-issue subscription prices backfilled
expected: Querying `corporate_actions` for BBRI (2021-09-08) and PANI (2022-08-09) shows both RIGHTS rows carrying a non-null `subscription_price` (Rp3,400 and Rp500 respectively), and every non-RIGHTS row still has `subscription_price` null.
result: [pending]

### 5. Adjustment factors backfilled across all tracked tickers
expected: Querying `ohlcv.adj_factor` across all 7 tracked tickers shows zero NULL rows, with BBCA/RAJA at `0.20000000`, PTRO at `0.10000000`, BBRI at `0.97559867`, PANI at `0.07104660`, and AMMN/CBDK at `1.00000000` for every row (no corporate action in their history yet).
result: [pending]

### 6. Indicators populated and golden-tested
expected: Running `uv run python -m engine.compute.write_indicators` (or querying live) shows the `indicators` table populated for all 7 tracked tickers (~6,668 rows) with zero NULL `engine_ver`, and `uv run pytest engine/tests/test_indicators.py -q` passes all golden snapshot tests including the one proving a formula change without an `ENGINE_VER` bump gets caught.
result: [pending]

### 7. Corporate-action replay gate (IND-05, the phase's completion gate)
expected: `uv run pytest engine/tests/test_ca_replay.py -q --run-integration` passes all 12 tests -- adjusted turnover equals raw turnover across the BBRI and PANI rights-issue event windows, ex-date return stays within 15%, realized volatility stays within 2x baseline, and the negative control (unadjusted PANI) actually fails both quantitative assertions, proving the gate measures something real rather than passing vacuously.
result: [pending]

## Summary

total: 7
passed: 7
issues: 0
pending: 0
skipped: 0
blocked: 0

## Gaps

- truth: "uv run pytest engine/tests/test_indicators.py -q passes all golden snapshot tests"
  status: resolved_not_a_defect
  reason: "User reported: 1 snapshot failed, 8 snapshots passed when running engine/tests/test_indicators.py -q"
  severity: blocker
  test: 6
  root_cause: "Syrupy's own internal snapshot-usage tally counts test_formula_change_without_version_bump_is_caught's deliberate comparison against an intentionally-uncommitted second snapshot entry as '1 snapshot failed' for bookkeeping purposes, even though the enclosing Python assert (tampered != snapshot) passes -- this is the IND-03 drift-detection guard proving it works, not a regression. Independently re-verified: `pytest -v` and `pytest -rf -q` both show 41 passed, 16 skipped, 0 failed at HEAD (a9c4641)."
  artifacts:
    - path: "engine/tests/test_indicators.py"
      issue: "Lines 979-1002 (test_formula_change_without_version_bump_is_caught) intentionally has no second committed .ambr entry -- working as designed, documented in the test's own docstring and in 04-06-SUMMARY.md's Issues Encountered section."
  missing: []
  debug_session: ".planning/debug/indicators-golden-snapshot-failure.md"
