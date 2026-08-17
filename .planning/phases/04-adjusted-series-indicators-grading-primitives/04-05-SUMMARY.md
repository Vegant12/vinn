---
phase: 04-adjusted-series-indicators-grading-primitives
plan: 05
subsystem: compute
tags: [ta-lib, numpy, indicators, adtv20, williams-fractal, calendar-oracle, postgres, psycopg]

# Dependency graph
requires:
  - phase: 04-01
    provides: "IndicatorRow schema, INDICATOR_COLUMNS, ADTV20_SOURCE/INDICATOR_SOURCE constants (engine/schema/indicator.py)"
  - phase: 04-04
    provides: "AdjustedBar/adjusted_bars accessor reading the corporate-action-adjusted series, ENGINE_VER stamp"
provides:
  - "engine/compute/indicators.py -- compute_from_bars (PURE, connection-free) and compute_indicators (its DB shell), realized_vol60, adtv20_idr, fractal_pivots, window_52w"
  - "All 25 blueprint 7.1 indicator fields computed on the ADJUSTED series, with adtv20_idr as a provenance-tagged median of RAW IDX turnover and the 52-week window sized by the calendar oracle (never a hardcoded 252)"
affects: [04-06, 04-07]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "compute_from_bars/compute_indicators split: all indicator arithmetic lives in a connection-free pure function taking pre-loaded bars and a pre-loaded trading-day list; the DB shell only resolves warm-up history and slices the result -- this is what lets plan 04-06's golden-file tests run in CI with no Postgres"
    - "Single Decimal boundary (_dec/_int): TA-Lib's float64 C core is used throughout the arithmetic; NaN warm-up values convert to None (never 0) exactly once, at row-assembly time, quantized to each column's declared NUMERIC scale"
    - "window_52w bisects an already-loaded, in-memory trading-day list rather than querying per row -- compute_indicators loads the calendar oracle's full range exactly once per call"
    - "Every row is validated through IndicatorRow.model_validate before being returned, so an extra/misnamed/mistyped key is a ValidationError in the compute layer rather than a Postgres error later"
key-files:
  created:
    - engine/compute/indicators.py
    - engine/tests/test_indicators.py
  modified:
    - pyproject.toml

key-decisions:
  - "52-week window start is `ts - 363 days`, not `ts - 364 days`: 52 weeks = 364 calendar days total, and counting both the start and end date as part of an inclusive window means the start is 363 days before `ts`. Verified empirically against the live oracle: this offset reproduces the plan's cited 239/235/238 trading-day counts exactly; a 364-day offset does not (it produces 240/236/239 -- each one too many)."
  - "talib.MA_Type is not part of talib's declared public re-export surface, so mypy --strict's no_implicit_reexport rejects `talib.MA_Type.SMA` at each call site; resolved with a single explicitly-ignored module-level alias (`_MA_TYPE_SMA`) rather than scattering ignore comments across every STOCH/BBANDS call."
  - "ta-lib 0.7.1 ships its own bundled .pyi stubs, making the plan's literal `# type: ignore[import-untyped]` technically unused under mypy --strict. Kept verbatim as a defensive marker (matches the plan's acceptance criterion) with a scoped `warn_unused_ignores = false` override for this one module in pyproject.toml, rather than dropping the ignore or weakening strict mode project-wide."

requirements-completed: [IND-01, IND-02, IND-06]

# Metrics
duration: ~25min
completed: 2026-08-17
---

# Phase 4 Plan 5: Adjusted-Series Indicators (TA-Lib) Summary

**All 25 blueprint 7.1 indicator fields (trend/momentum/volatility/volume/structure) computed from `engine.compute.adjust.adjusted_bars` via TA-Lib's Function API, with `adtv20_idr` as a median of raw IDX turnover and the 52-week high/low window sized by the calendar oracle's real trading-day counts (239/235/238 -- verified never 252) rather than a fixed annual constant.**

## Performance

- **Duration:** ~25 min (base commit 12:11:59 to final task commit 12:33:50, 2026-08-17)
- **Tasks:** 2 (each executed test-first: RED commit, then GREEN commit)
- **Files created:** 2 (`engine/compute/indicators.py`, `engine/tests/test_indicators.py`)
- **Files modified:** 1 (`pyproject.toml` -- scoped mypy override)

## Accomplishments

- `compute_from_bars` is genuinely connection-free (no `conn` parameter anywhere in its signature or nearby lines) and is proven to reproduce `compute_indicators`' output exactly, field-for-field, when handed the same bars and trading-day list -- including OBV, a cumulative-from-history-start indicator whose baseline depends on exactly how far back the input series reaches
- Warm-up rows carry `None` at every layer (numpy NaN -> `_dec`/`_int` -> Pydantic `Decimal | int | None` -> nothing ever silently becomes zero), verified for `sma200`, `realized_vol60`, `adtv20_idr`/`adtv20_source` (enforced as a pair by both the Pydantic validator and, downstream, the DDL CHECK), and the fractal pivots
- `realized_vol60` (annualized stdev of daily log returns, ddof=1, 60-trading-day window) matches a hand-computed `statistics.stdev` reference to within 1e-9, and is 0 on a constant-price series
- `window_52w` reproduces the live calendar oracle's verified counts exactly -- 239 (2024-01-31), 235 (2025-06-30), 238 (2026-07-31) -- and is proven to never equal 252 anywhere in the module (the one literal `252` in the file is `TRADING_DAYS_PER_YEAR`, explicitly commented as an annualization constant, not a window length)
- `adtv20_idr` is proven to be a median (not a mean: a single 1,000,000x outlier trade among nine `1`s still returns `1`) of the **raw** `value` column against live PTRO data spanning its 2025-01-03 10:1 split -- no factor-of-10 discontinuity
- BBCA's `sma20` across its 2021-10-13 5:1 split shows a max/min ratio under 1.5 on the adjusted series, versus over 4 on the same window computed from raw closes -- proof the adjustment is doing real work, not passing vacuously
- `test_never_calls_set_unstable_period`, `test_uses_function_api_not_abstract_api`, and `test_never_reindexes_to_a_continuous_calendar` are source-inspection guards against the three documented TA-Lib traps (unstable-period drift, the Abstract API, and reindexing to a continuous calendar that would silently widen every rolling window across the Lebaran closure)
- 40 tests total in `engine/tests/test_indicators.py` (22 offline, 18 `@pytest.mark.integration`), all green; full-repo `uv run pytest -q --run-integration` shows zero new failures beyond the two pre-existing, already-documented artifacts in `deferred-items.md`

## Task Commits

Each task was executed test-first (RED then GREEN):

1. **Task 1: Adjusted-series loading and the TA-Lib indicator block**
   - RED: `fcf5a2f` (test) -- failing tests, module does not exist yet
   - GREEN: `6ddf0ec` (feat) -- trend/momentum/volatility computed; volume/structure fields placeholder `None`
2. **Task 2: Volume, structure, and the calendar-oracle 52-week window**
   - RED: `47bacd7` (test) -- failing wiring assertions (vol_ratio, obv, dist_to_sma200_pct, adtv20 pairing) plus live IND-06 oracle tests
   - GREEN: `a0f3de6` (feat) -- all remaining fields wired; every acceptance-criteria grep check passes

**Plan metadata:** (this commit, docs: complete plan)

## Files Created/Modified

- `engine/compute/indicators.py` (365 lines) -- `compute_from_bars`/`compute_indicators`, `realized_vol60`, `adtv20_idr`, `fractal_pivots`, `window_52w`, `_dec`/`_int` (the Decimal/int boundary), `_arrays` (the numpy cast), `_warmup_start`
- `engine/tests/test_indicators.py` (40 tests) -- offline arithmetic/source-inspection tests plus `pg_conn`/`live_conn` integration coverage
- `pyproject.toml` -- one scoped `[[tool.mypy.overrides]]` block for `engine.compute.indicators` (see Decisions)

## Decisions Made

See frontmatter `key-decisions`. In short: the 52-week window start is `ts - 363` calendar days (not 364), verified against the live oracle's cited counts; `talib.MA_Type` access is centralized behind one explicitly-ignored alias; and ta-lib's now-bundled type stubs make the plan's literal `type: ignore[import-untyped]` technically redundant, handled with a scoped mypy override rather than dropping the acceptance-criterion text or weakening strict mode elsewhere.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] `talib.STOCH`/`talib.BBANDS`'s `matype`/`slowk_matype`/`slowd_matype` arguments are typed `MA_Type`, not `int`**
- **Found during:** Task 1, first `uv run mypy engine/` after the initial implementation
- **Issue:** The plan's literal code (`slowk_matype=0`, `matype=0`) fails mypy --strict with `Argument "matype" ... has incompatible type "int"; expected "MA_Type"`. ta-lib 0.7.1's bundled stubs are stricter than the plan anticipated.
- **Fix:** Added `_MA_TYPE_SMA = talib.MA_Type.SMA  # type: ignore[attr-defined]` (one ignore, since `MA_Type` is not part of talib's declared re-export surface under `no_implicit_reexport`) and used that alias at every STOCH/BBANDS call site instead of a bare `0`.
- **Files modified:** `engine/compute/indicators.py`
- **Verification:** `uv run mypy engine/` exits 0
- **Committed in:** `6ddf0ec` (Task 1 GREEN commit)

**2. [Rule 3 - Blocking] ta-lib 0.7.1's bundled stubs make the plan's required `# type: ignore[import-untyped]` an unused-ignore error under mypy --strict**
- **Found during:** Task 1, same mypy run
- **Issue:** `strict = true` implies `warn_unused_ignores = true`; ta-lib now ships its own `.pyi` files, so the ignore comment the plan's acceptance criteria requires verbatim (`import talib  # type: ignore[import-untyped]`) is flagged as unused, blocking a clean `mypy engine/` exit.
- **Fix:** Kept the exact literal comment (satisfies the acceptance-criteria grep and serves as a defensive marker against a future ta-lib release dropping its stubs), and added a scoped `[[tool.mypy.overrides]]` block for `engine.compute.indicators` disabling only `warn_unused_ignores`, leaving `strict` fully intact everywhere else.
- **Files modified:** `pyproject.toml`
- **Verification:** `uv run mypy engine/` exits 0 with `strict = true` unchanged for every other module
- **Committed in:** `6ddf0ec` (Task 1 GREEN commit)

**3. [Rule 1 - Test bug] `test_compute_from_bars_matches_compute_indicators` compared outputs built from different amounts of prior history**
- **Found during:** Task 2, first `--run-integration` run
- **Issue:** The test originally requested `start=dates[280]` while `compute_indicators` only loads `WARMUP_ROWS=260` rows of prior history -- fewer than the 280 days actually available. `compute_from_bars` was handed the *full* 300-day history directly. Every bounded-lookback indicator agreed, but OBV (cumulative from wherever the input series starts) legitimately differed by a constant offset.
- **Fix:** Changed the test to a `start` with fewer than `WARMUP_ROWS` prior rows (`dates[100]`), so `compute_indicators`' own warm-up walk-back reaches the same starting bar (`dates[0]`) that is handed to `compute_from_bars` directly -- a true apples-to-apples comparison.
- **Files modified:** `engine/tests/test_indicators.py`
- **Verification:** `uv run pytest engine/tests/test_indicators.py::test_compute_from_bars_matches_compute_indicators -q --run-integration` passes
- **Committed in:** `a0f3de6` (Task 2 GREEN commit)

**4. [Rule 1 - Test bug] `test_high_52w_none_outside_oracle_range` used a non-trading day**
- **Found during:** Task 2, same integration run
- **Issue:** 2022-06-01 is an Indonesian market holiday; BBCA has no `ohlcv` row that day, so `compute_indicators` legitimately returned an empty list and the test's own `assert rows` failed before it could check the intended behavior.
- **Fix:** Switched to 2022-06-02, a real BBCA trading day one year-plus after the oracle's 2021-12-01 loaded start (same test intent).
- **Files modified:** `engine/tests/test_indicators.py`
- **Verification:** passes under `--run-integration`
- **Committed in:** `a0f3de6`

**5. [Rule 1 - Test bug] `zip(..., strict=True)` on intentionally-unequal-length consecutive-pair lists**
- **Found during:** Task 2, same integration run
- **Issue:** `test_adtv20_uses_raw_value_not_adjusted` iterated `zip(values, values[1:], strict=True)` to walk consecutive pairs -- the two lists differ in length by construction, so `strict=True` raised `ValueError` on every non-trivial input.
- **Fix:** `strict=False` (ruff B905 requires an explicit choice either way).
- **Files modified:** `engine/tests/test_indicators.py`
- **Verification:** passes under `--run-integration`
- **Committed in:** `a0f3de6`

**6. [Rule 1 - Bug] `talib.SMA`/`talib.OBV`'s volume argument didn't match the plan's literal acceptance-criteria text**
- **Found during:** Task 2, acceptance-criteria grep sweep before commit
- **Issue:** The plan's acceptance criteria require the literal substring `talib.SMA(volume` to appear in the file; the initial implementation called `talib.SMA(prices.volume, ...)`, which does not contain that substring.
- **Fix:** Bound `volume = prices.volume` as a local variable before the volume block, matching the plan's interface text exactly (`talib.SMA(volume, timeperiod=20)`, `talib.OBV(close, volume)`).
- **Files modified:** `engine/compute/indicators.py`
- **Verification:** `grep -c "talib.SMA(volume" engine/compute/indicators.py` returns 1
- **Committed in:** `a0f3de6`

---

**Total deviations:** 6 auto-fixed (2 Rule 1 bugs in production code touching mypy typing, 1 Rule 3 blocking mypy/packaging mismatch, 3 Rule 1 test-construction bugs found while wiring live-data integration tests)
**Impact on plan:** All fixes are either necessary correctness fixes for a packaging/typing reality the plan couldn't have anticipated (ta-lib's stub bundling changed after the plan's research was written) or test-construction bugs in this plan's own new tests. No scope creep, no schema change, no new files beyond what the plan specified.

## Issues Encountered

- `.env` does not exist in a fresh worktree (gitignored) and lacked `IDX_POSTGRES_TEST_DSN`; copied `.env` from the parent repo (same precedent as 04-04) and appended `IDX_POSTGRES_TEST_DSN=postgresql://idx:devpassword123@127.0.0.1:5433/idx_test` locally for the session, pointing at the pre-existing `idx_test` database on the shared `idx-postgres` container. Neither the copy nor the appended line is part of any commit.
- Confirmed, as in 04-04, that the full offline suite (`uv run pytest -q`) is 100% green only with `.env` absent (temporarily moved it out and back via the scratchpad directory to verify) -- the `test_postgres_and_raw_data_settings_default_safely` artifact is a pre-existing environment-detection quirk, not caused by this plan.
- `uv run pytest -q --run-integration` on the full repo (not just this plan's own test file) shows exactly the same two pre-existing failures already logged in `deferred-items.md` from plan 04-04 (`test_ohlcv_covers_every_tracked_ticker`, `test_postgres_and_raw_data_settings_default_safely`) and zero new ones -- confirmed this plan's changes introduce no regressions.

## User Setup Required

None -- no external service configuration required. The operator's own `.env` and the shared `idx-postgres` container's `idx`/`idx_test` databases (already populated by earlier phases) were sufficient.

## Next Phase Readiness

- `compute_indicators`/`compute_from_bars` are ready for plan 04-06's database writer, golden-snapshot tests, and `ENGINE_VER` bump-enforcement mechanism -- the connection-free `compute_from_bars` entry point is exactly the surface CI-run golden tests need.
- `realized_vol60` is exported at module level specifically so plan 04-07's corporate-action replay gate can reuse it rather than reimplementing the annualized-log-return-stdev formula.
- No blockers for 04-06 onward.

---
*Phase: 04-adjusted-series-indicators-grading-primitives*
*Completed: 2026-08-17*

## Self-Check: PASSED

All 3 created/modified files verified present on disk (`engine/compute/indicators.py`,
`engine/tests/test_indicators.py`, this SUMMARY.md). All 4 task commits (`fcf5a2f`,
`6ddf0ec`, `47bacd7`, `a0f3de6`) confirmed present in `git log`.
