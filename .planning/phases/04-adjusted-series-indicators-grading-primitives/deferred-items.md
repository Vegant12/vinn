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
