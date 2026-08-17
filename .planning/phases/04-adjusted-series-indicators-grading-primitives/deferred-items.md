# Deferred Items — Phase 04

Discoveries made during plan execution that are out of scope for the discovering plan
(per the executor's Scope Boundary rule: only auto-fix issues directly caused by the
current task's changes). Logged here, not fixed.

## From plan 04-04

### `test_ohlcv_covers_every_tracked_ticker` fails on CBDK/AMMN's short data span

- **Found during:** Task 3 full-suite `--run-integration` verification (not part of this
  plan's own `engine/tests/test_adjust.py` suite, which is 100% green).
- **What:** `engine/tests/test_phase3_coverage.py::test_ohlcv_covers_every_tracked_ticker`
  asserts every tracked ticker has >= 4.5 years of ohlcv span. CBDK (`578 days,
  2025-01-13..2026-08-14`) and AMMN (`1134 days, 2023-07-07..2026-08-14`) fall short.
- **Why out of scope:** This is a pre-existing Phase 3 fact about these two tickers'
  actual listing/backfill-start dates (CBDK IPO'd 2025-01-13; AMMN's earliest ingested
  bar is 2023-07-07) -- `engine/compute/adjust.py` never inserts or deletes `ohlcv` rows,
  it only writes the `adj_factor` column onto rows that already exist. This plan's changes
  cannot have caused or fixed this span gap either way.
- **Verification that it's unrelated:** `adjust.py`'s only DB write is
  `UPDATE ... adj_factor` semantics via `db.upsert_many` with
  `update_columns=("adj_factor",)`; no code path in this plan touches row count or ts
  range.

### `test_postgres_and_raw_data_settings_default_safely` fails whenever `.env` is present

- **Found during:** same full-suite run.
- **What:** `engine/tests/test_settings.py::test_postgres_and_raw_data_settings_default_safely`
  asserts `Settings(egress_label="t").postgres_dsn is None`, which fails whenever
  `IDX_POSTGRES_DSN`/`IDX_POSTGRES_TEST_DSN` are present in the environment (via `.env` or
  exported vars) because pydantic-settings picks them up from the environment regardless
  of the constructor call.
- **Why out of scope:** Already documented as a pre-existing artifact in
  `04-03-SUMMARY.md`, not a regression from any plan. Confirmed again here: the full
  offline suite (`uv run pytest -q`) is 100% green with `.env` absent and no DB env vars
  set; this plan's own changes do not touch `engine/config.py` or `Settings`.

## From plan 04-07

### `test_window_52w_is_not_252`, `test_twenty_row_window_spans_more_than_twenty_weekdays`,
### `test_lebaran_closure_has_no_trading_days` fail under `--run-integration` because the
### shared `idx_test` database's `index_daily` table is empty

- **Found during:** Task 2 full-suite `--run-integration` verification (not part of this
  plan's own `engine/tests/test_ca_replay.py` suite, which is 12/12 green, 0 skipped).
- **What:** `SELECT count(*) FROM index_daily` against the shared `idx_test` Postgres
  (`127.0.0.1:5433/idx_test`) returns 0. `engine/etl/calendar.loaded_range` raises
  `CalendarRangeError("no IHSG rows loaded -- trading_days is empty")` for any test that
  reads the calendar oracle's loaded range against this database.
- **Why out of scope:** Reproduced in isolation (`pytest
  engine/tests/test_indicators.py::test_window_52w_is_not_252 --run-integration`, this
  plan's `test_ca_replay.py` not even collected) -- the failure is entirely a pre-existing
  state of the shared `idx_test` instance (nobody has re-run the IHSG backfill against it
  since some earlier truncation), not caused by any file this plan touches.
  `engine/compute/adjust.py` and `engine/tests/test_ca_replay.py` never read
  `index_daily`/`trading_days` at all -- `adjust.cum_close_before` deliberately uses ohlcv
  row presence instead (see its own docstring), which is exactly why this plan's fixtures
  and gate are unaffected.
- **Fix (not applied here):** re-run the IHSG backfill against `idx_test`
  (`uv run python -m engine.etl.ihsg --dsn "$IDX_POSTGRES_TEST_DSN"` or equivalent), out of
  scope for a phase-gate plan that does not touch the calendar ETL.
