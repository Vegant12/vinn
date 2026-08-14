---
phase: 03-market-data-ingestion
plan: 04
subsystem: etl-foundation
tags: [postgres, psycopg, idempotency, sql-injection, idx-fetch]

# Dependency graph
requires:
  - phase: 03-market-data-ingestion
    plan: 01
    provides: "infra/schema.sql (etl_run_log table), Settings.postgres_dsn/postgres_test_dsn, pg_conn pytest fixture"
provides:
  - "engine/etl/db.py -- connect/apply_schema/upsert_many, the only parameterized-SQL execution path for Phase 3"
  - "engine/etl/run_log.py -- already_done/start_run/finish_run/run(), the DATA-17 (source, run_key) idempotency gate"
  - "engine/etl/idx_sources.py -- fetch_stock_summary/fetch_securities_stock/summary_records/rows_for_tickers, the shared IDX list-data accessor"
affects: [03-05, 03-06, 03-07, 03-08, 03-09, 03-10, 03-11, 03-12, 03-13]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Identifier whitelisting by regex (_IDENT_RE) for table/column names, since SQL identifiers cannot be bound parameters; row values are always psycopg bound parameters, never string-formatted"
    - "start_run writes FAILED up front so a crashed process leaves evidence, not a missing row; only status='OK' short-circuits already_done"
    - "Module-level FETCHER_FACTORY/SLEEP monkeypatch seams for offline-testable network code (matches scripts/spike_idx_access.py's existing pattern)"

key-files:
  created:
    - engine/etl/__init__.py
    - engine/etl/db.py
    - engine/etl/run_log.py
    - engine/etl/idx_sources.py
    - engine/tests/test_etl_db.py
    - engine/tests/test_etl_run_log.py
    - engine/tests/test_idx_sources.py
  modified:
    - engine/config.py
    - .env.example

key-decisions:
  - "Fixed a pre-existing duplicate `raw_data_dir` field in Settings (a 03-01/03-03 worktree-merge artifact) that broke `mypy` -- kept the `var/raw` default since that's what engine/tests/test_settings.py and 03-01's own summary already assert"
  - "Added Settings.postgres_password (SecretStr | None) so an operator's real local .env -- which must set IDX_POSTGRES_PASSWORD for docker-compose per .env.example's own instructions -- doesn't trip Settings' extra=\"forbid\" the moment Postgres is actually configured; this field is read by docker compose only, never by Python code"

requirements-completed: [DATA-16, DATA-17]

duration: 55min
completed: 2026-08-14
---

# Phase 3 Plan 04: engine/etl Foundation Summary

**Built the three modules every wave-3 ETL job imports: a whitelisted-identifier parameterized-SQL upsert helper, a (source, run_key) idempotency gate that treats a crash as FAILED not silence, and a shared GetStockSummary/GetSecuritiesStock accessor tested against the real captured fixture.**

## What Was Built

**Task 1 -- `engine/etl/db.py`.** `resolve_dsn`/`connect`/`apply_schema`/`upsert_many` -- the
only place SQL text is ever built in this project. Table/column/conflict-key identifiers are
validated against `_IDENT_RE = re.compile(r"^[a-z_][a-z0-9_]*$")` and raise `ValueError`
otherwise; row values always reach `cursor.executemany` as bound parameters, never interpolated
into the SQL text. `update_columns=[]` produces `ON CONFLICT ... DO NOTHING` (for
`announcements`, DATA-14, in a later plan). A dedicated test asserts the built SQL text never
contains a literal row value (e.g. `"BBCA"`), only `%(col)s` placeholders.

**Task 2 -- `engine/etl/run_log.py`.** `already_done`/`start_run`/`finish_run`/`run()` over the
`etl_run_log` table from 03-01. `already_done` is `True` only for `status='OK'` --
PARTIAL/FAILED/STALE all return `False` so a rerun retries them. `start_run` upserts a `FAILED`
row before any work starts, so a crashed process leaves evidence rather than a missing row. The
`run()` context manager wraps this into `start_run -> yield handle -> finish_run`, records
`FAILED` with the exception type/message in `detail` on an exception and re-raises, and skips
entirely (no writes) when `already_done()` is already true.

**Task 3 -- `engine/etl/idx_sources.py`.** `fetch_stock_summary`/`fetch_securities_stock` wrap
the existing `Fetcher`/`fetch_with_retry` path from `engine/ingest/idx_fetch.py` unchanged -- no
new HTTP client is introduced for IDX. `summary_records` unwraps the `{"data": [...]}` envelope
defensively (a non-mapping payload or missing `data` key returns `[]`, never raises).
`rows_for_tickers` indexes by uppercased/stripped `StockCode` and simply omits a tracked ticker
absent from the response, so callers can tell "missing" from "zero". Tested against the real
captured `engine/tests/fixtures/idx_stock_summary_sample.json`.

## Verification Evidence

- `uv run pytest engine/tests/test_etl_db.py engine/tests/test_etl_run_log.py engine/tests/test_idx_sources.py -q` -> all green (offline; integration tests skip without `--run-integration`)
- `docker compose up -d postgres` + `IDX_POSTGRES_TEST_DSN` set + `uv run pytest engine/tests/ -q --run-integration` -> all green, including all 5 integration tests across `test_etl_db.py`/`test_etl_run_log.py` (idempotent upsert, gate skip/retry semantics, failure recording, skip-when-done) -- verified live against a real `postgres:18` container, then the container/volume/`.env` removed afterward so the repo is back to its clean, unconfigured state
- `uv run pytest engine/tests/ -q` (full suite, clean state, no `.env`) -> all green
- `uv run ruff check engine/` -> All checks passed
- `uv run mypy` -> Success: no issues found in 61 source files
- `grep -q '_IDENT_RE' engine/etl/db.py`, `grep -q 'executemany'`, `grep -q 'ON CONFLICT'` -> all match
- `grep -q "RunStatus = Literal"`, `grep -q 'def run('`, `grep -q 'blueprint'` on `run_log.py` -> all match
- `grep -q 'FETCHER_FACTORY'`, `grep -q 'SLEEP'`, `grep -q 'fetch_with_retry'`, `grep -q 'length=-1&start=0&date='`, `grep -q 'GetSecuritiesStock'` on `idx_sources.py` -> all match

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Duplicate `raw_data_dir` field in `Settings` broke `mypy`**
- **Found during:** Task 1, `uv run mypy` (required by this task's own acceptance criteria)
- **Issue:** `engine/config.py` declared `raw_data_dir` twice (lines 48 and 56) with two
  different defaults (`.raw_data` vs `var/raw`) -- a merge artifact from plans 03-01 and 03-03,
  both independently adding the same field in their own worktrees. mypy: `Name "raw_data_dir"
  already defined on line 48 [no-redef]`. Pydantic silently used the second (last-wins)
  definition at runtime, so no test caught it -- `engine/tests/test_settings.py` already
  asserted `raw_data_dir == Path("var/raw")` and was passing.
- **Fix:** Removed the first (03-03-added) declaration, kept the second (`var/raw`, matching
  the existing test and 03-01's summary), and moved the 03-03 scratch-directory comment onto the
  surviving field. Also removed the now-duplicate `#IDX_RAW_DATA_DIR=.raw_data` line from
  `.env.example` (both lines were commented/harmless, but the duplication was the same root
  cause).
- **Files modified:** `engine/config.py`, `.env.example`
- **Verification:** `uv run mypy` clean; `uv run pytest engine/tests/ -q` still green.
- **Committed in:** `56686ab` (Task 1)

**2. [Rule 3 - Blocking issue] `Settings` had no field for docker-compose's `IDX_POSTGRES_PASSWORD`**
- **Found during:** Task 2, manual verification of the plan's own `--run-integration` step
  against a real `docker compose up -d postgres`
- **Issue:** `docker-compose.yml` requires `IDX_POSTGRES_PASSWORD` in `.env` (per D-03/D-04, and
  per `.env.example`'s own instruction to uncomment it). `Settings` has `env_prefix="IDX_"` and
  `extra="forbid"`, so the moment an operator follows that instruction and any code path
  constructs `Settings()` against that same `.env`, pydantic-settings raises
  `extra_forbidden` on `idx_postgres_password` -- the config system that Postgres access depends
  on would crash for its own intended configuration. This blocked completing this plan's own
  verification step 2 (live integration run against docker compose Postgres).
- **Fix:** Added `postgres_password: SecretStr | None = None  # IDX_POSTGRES_PASSWORD, docker
  compose only` to `Settings`, documented as compose-only (Python code never reads it; only the
  DSN fields are used at the call site).
- **Files modified:** `engine/config.py`
- **Verification:** With a real `.env` containing `IDX_POSTGRES_PASSWORD`, `IDX_POSTGRES_DSN`
  and `IDX_POSTGRES_TEST_DSN`, `uv run pytest engine/tests/ -q --run-integration` passed clean
  (11 integration tests total, all green). `.env` removed afterward; the clean-state suite was
  re-verified green with `.env` absent.
- **Committed in:** `d904972` (Task 2)

No other deviations. Both fixes were pre-existing issues from earlier plans/worktree merges,
surfaced only because this plan's acceptance criteria require a clean `mypy` run and a real
`--run-integration` pass -- neither is a new correctness gap introduced by this plan's own code.

## Issues Encountered

None beyond the two deviations above.

## User Setup Required

None -- no external service configuration required. (The operator will still need to create
their own `.env` with `IDX_POSTGRES_PASSWORD`/`IDX_POSTGRES_DSN`/`IDX_POSTGRES_TEST_DSN` per
`.env.example` before running `docker compose up -d postgres` for real local development or
`--run-integration` tests; that was already true from 03-01 and is unchanged here.)

## Next Phase Readiness

- `engine.etl.db.upsert_many` is ready for every wave-3 job's terminal write step
  (`ohlcv_flow.py`, `ihsg.py`, `ticker_flags.py`, `announcements.py`, `ownership.py`,
  `macro.py`, `financials.py`, `corporate_actions.py`, `reconcile.py`).
- `engine.etl.run_log.run()` is ready to wrap every wave-3 job's per-(source, run_key) execution.
- `engine.etl.idx_sources.fetch_stock_summary`/`fetch_securities_stock` are ready for 03-05
  (ohlcv_flow) and 03-07 (ticker_flags) to import directly rather than each re-implementing the
  GetStockSummary/GetSecuritiesStock fetch loop.
- No blockers for downstream Wave 3 plans.

---
*Phase: 03-market-data-ingestion*
*Completed: 2026-08-14*

## Self-Check: PASSED

All 7 created files (`engine/etl/__init__.py`, `engine/etl/db.py`, `engine/etl/run_log.py`,
`engine/etl/idx_sources.py`, `engine/tests/test_etl_db.py`, `engine/tests/test_etl_run_log.py`,
`engine/tests/test_idx_sources.py`) confirmed present on disk. Both modified files
(`engine/config.py`, `.env.example`) confirmed present with the expected changes. All 3 task
commit hashes (`56686ab`, `d904972`, `efd6b55`) confirmed present in `git log --oneline`.
