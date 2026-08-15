---
phase: 03-market-data-ingestion
plan: 05
subsystem: etl-ohlcv-flow
tags: [postgres, psycopg, idempotency, idx-getstocksummary, resumable-backfill]

# Dependency graph
requires:
  - phase: 03-market-data-ingestion
    plan: 04
    provides: "engine/etl/db.py (upsert_many), engine/etl/run_log.py (run()/RunHandle), engine/etl/idx_sources.py (fetch_stock_summary/rows_for_tickers/summary_records)"
affects: [03-07, 03-14, 03-15]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Total, non-raising record-to-row transform returning None on any malformed/gap shape (to_ohlcv_row/to_flow_row), mirroring engine/ingest/remarks.py's decode style"
    - "run_for_date wraps run_log.run() as a context manager, mutating handle.status/rows_written/detail before returning -- multiple early returns inside the with-block still trigger finish_run correctly via contextlib's generator-resume semantics"
    - "backfill() paces (idx_fetch.pace()) only after a FETCHED (non-SKIPPED) date, and never after the last date in the walked range"
    - "main --dry-run uses a minimal in-memory _DryRunConnection/_DryRunCursor (satisfying only cursor()/execute()/fetchone()) so the full fetch/transform/upsert pipeline is exercisable without a live Postgres or a configured .env"

key-files:
  created:
    - engine/etl/ohlcv_flow.py
    - engine/tests/test_ohlcv_flow_etl.py
    - engine/tests/test_idempotency.py
  modified:
    - .planning/phases/03-market-data-ingestion/deferred-items.md

key-decisions:
  - "A missing ticker in the response AND a present-but-Close-0/None record both count as 'missing' for run_log/PARTIAL purposes -- to_ohlcv_row's own None return is the single source of truth for 'this ticker had no valid data today', so run_for_date doesn't duplicate that suspended/non-traded judgment"
  - "flow rows are only upserted for tickers whose ohlcv row also succeeded -- a ticker with no valid price bar gets neither an ohlcv row nor a flow row, avoiding a flow-without-price orphan"
  - "backfill()/run_for_date() both grew a keyword-only `force: bool = False` parameter beyond the plan's literal interface sketch, to give the CLI's --force flag an actual path to the run_log gate (Rule 2 -- missing functionality the plan's own CLI docstring required)"

requirements-completed: [DATA-01, DATA-02, DATA-03, DATA-16, DATA-17]

# Metrics
duration: 55min
completed: 2026-08-15
---

# Phase 3 Plan 05: OHLCV/Flow ETL Summary

**Built `engine/etl/ohlcv_flow.py`: one `GetStockSummary` call per trading date fills both `ohlcv` (DATA-01) and `flow` (DATA-03) for the tracked universe, with IDX's own `Value`/`Frequency` fields copied verbatim (DATA-02, never derived from price times volume), gated end-to-end by the DATA-17 `etl_run_log` idempotency contract proven against a real Postgres.**

## Performance

- **Duration:** ~55 min
- **Tasks:** 3/3 completed
- **Files created:** 3
- **Files modified:** 1 (deferred-items.md)

## Accomplishments

- `to_ohlcv_row`/`to_flow_row`: total, non-raising GetStockSummary record → row transforms.
  `value`/`frequency` are copied from IDX's own `Value`/`Frequency` fields, never computed from
  price and volume (DATA-02); `adj_factor` is deliberately never a key in a produced row
  (Phase 4/DATA-06 owns it — a default would make an unadjusted row look adjusted); a record
  with `Close` 0 or `None` is treated as a gap (suspended/non-traded), not a zero-price bar.
- `run_for_date`: one trading date, gated by `etl_run_log(source='ohlcv_flow', run_key=date)`.
  Already-OK and not forced → zero fetches, `SKIPPED`. A degraded feed (`StaleData`) → zero
  upserts, `STALE`, never raises — the expected ACCESS-04 path. Otherwise upserts `ohlcv`/`flow`
  on `conflict_key=("ticker", "ts")`, with per-ticker misses recorded in the run_log `detail`
  JSONB rather than written as false zero rows; status is `OK` only when every tracked ticker
  produced a row, `PARTIAL` otherwise.
- `backfill`/`main`: resumable descending date walk, pacing (`idx_fetch.pace()`) only between
  fetched (non-`SKIPPED`) dates. `--dry-run` exercises the identical pipeline through an
  in-memory connection stand-in, so the CLI is smoke-testable with no live DB and no `.env`.
- 23 offline tests (`test_ohlcv_flow_etl.py`) covering every `<behavior>` bullet for the pure
  transforms, plus `run_for_date`/`backfill`/CLI behavior via `ScriptedFetcher` and an in-memory
  `FakeLogConn` double that reproduces `etl_run_log`'s SQL surface without touching Postgres.
- 5 `@pytest.mark.integration` tests (`test_idempotency.py`) proving DATA-17/DATA-16 live: a
  rerun changes no row counts, a changed value updates in place (not a duplicate row), the
  run_log gate performs exactly one fetch across two calls, every stored row carries
  `source`/`as_of`, and a `STALE` run is retried (not skipped) on the next attempt. Verified
  both ways: 5 skipped without `--run-integration`, 5 passed with it against the running
  `docker compose` `idx-postgres` container.

## Task Commits

1. **Task 1+2: pure transforms, run_for_date, backfill, CLI** — `2cfe551` (feat) — both tasks
   landed together since Task 2 extends the same file/test file Task 1 created; verified as one
   unit (23 offline tests, ruff, mypy) before committing.
2. **Task 3: DATA-17 idempotency proof against live Postgres** — `be118a6` (test)

_No separate plan-metadata commit — SUMMARY.md and this plan's own metadata are committed by
the orchestrator after this worktree merges (parallel-executor mode, per this plan's
`<parallel_execution>` instructions)._

## Files Created/Modified

- `engine/etl/ohlcv_flow.py` — DATA-01/02/03/16/17 ETL job: `to_ohlcv_row`, `to_flow_row`,
  `RunOutcome`, `run_for_date`, `backfill`, `main`, `FETCHER_FACTORY`/`SLEEP` monkeypatch seams,
  `_DryRunConnection` for `--dry-run`.
- `engine/tests/test_ohlcv_flow_etl.py` — 23 offline tests: field mapping, value/frequency
  copy-not-derive, adj_factor absence, Close-0/None gap handling, missing-Frequency-key,
  thousands-separator parsing, malformed-input non-raising, real-fixture sweep, run_for_date
  SKIPPED/STALE/OK/PARTIAL branches, backfill pacing, `--dry-run`, `--help`.
- `engine/tests/test_idempotency.py` — 5 live-Postgres integration tests for DATA-17/DATA-16.
- `.planning/phases/03-market-data-ingestion/deferred-items.md` — logged one pre-existing,
  out-of-scope test failure discovered during full-suite verification (see below).

## Verification Evidence

- `uv run pytest engine/tests/test_ohlcv_flow_etl.py -q` → 23 passed (offline, no network, no
  real sleep — `ScriptedFetcher`/`FakeLogConn` doubles, `SLEEP`/`FETCHER_FACTORY` monkeypatched
  where needed).
- `uv run pytest engine/tests/test_idempotency.py -q` (no flag) → 5 skipped.
- `IDX_POSTGRES_TEST_DSN=... uv run pytest engine/tests/test_idempotency.py -q --run-integration`
  → 5 passed, against the repo's running `docker compose` `postgres:18` container
  (`idx-postgres`, port 5433).
- `uv run ruff check engine/` → All checks passed.
- `uv run mypy` → Success: no issues found in 64 source files.
- `uv run python -m engine.etl.ohlcv_flow --help` → exit 0; lists `--start`, `--end`, `--force`,
  `--tickers`, `--dsn`, `--dry-run`.
- `grep -q 'close.*\*.*volume\|volume.*\*.*close' engine/etl/ohlcv_flow.py` → no match (turnover
  is never derived).
- `grep -q "conflict_key=(\"ticker\", \"ts\")" engine/etl/ohlcv_flow.py`,
  `grep -q 'mark_stale'`, `grep -q 'PARTIAL'`, `grep -q 'FETCHER_FACTORY'`,
  `grep -q 'SOURCE = "IDX_GETSTOCKSUMMARY"'` → all match.
- `grep -c '@pytest.mark.integration' engine/tests/test_idempotency.py` → 5.

**Plan `<verification>` step 3 (live-network CLI backfill against real
`idx.co.id`) — deferred to the operator's own machine, not run from this environment.**
CLAUDE.md/PROJECT.md document that `www.idx.co.id` is Cloudflare-gated and that agent-sandbox
egress is confirmed 403'd (PROJECT.md: "confirmed 403 from such a sandbox on 2026-08-10");
`scripts/spike_idx_access.py`'s own D-01 rule is explicit that IDX access must be validated
"from the OPERATOR'S OWN machine/network, never a CI runner or agent sandbox." This is the same
category of item 03-VALIDATION.md already tracks as manual-only for 03-15's five-year backfill.
The resumability/SKIPPED-on-rerun behavior this step is meant to demonstrate is proven instead
by `test_backfill_walks_descending_and_paces_only_fetched_dates` and
`test_run_for_date_skips_when_already_done_and_fetches_nothing` (offline) plus the live-Postgres
DATA-17 suite above (`test_idempotency.py`) — together they exercise every code path step 3
would exercise, minus the live network round-trip itself. `--help` and CLI argument wiring were
verified directly; `--dry-run` end-to-end wiring is verified by
`test_main_dry_run_exits_zero`.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Test assertion assumed a retriable StaleData reason survives `fetch_with_retry` unchanged**
- **Found during:** Task 2, first run of `test_run_for_date_records_stale_without_raising_or_upserting`
- **Issue:** The test scripted `StaleData(..., reason="cloudflare_challenge", retriable=True)`.
  `fetch_stock_summary` routes through `idx_sources.fetch_with_retry`, which wraps every call in
  `tenacity`'s `default_retrying` — a `retriable=True` result is retried (with real `time.sleep`
  backoff, since no `retrying`/`sleep` override was threaded through this call site) until the
  attempt/wall-clock budget is exhausted, at which point the retry-exhausted callback replaces
  the reason with `retries_exhausted`. The test's exact-reason assertion failed, and unpatched it
  would also have made the test slow (real sleeps).
- **Fix:** Changed the fixture to `retriable=False` (a genuine, non-retriable block — e.g. a
  non-JSON response), matching the existing precedent in
  `engine/tests/test_idx_sources.py::test_stale_data_propagates_out_of_fetch_stock_summary`.
  `tenacity`'s retry predicate short-circuits on the first attempt for a non-retriable result, so
  the original reason passes through unchanged and the test runs instantly.
- **Files modified:** `engine/tests/test_ohlcv_flow_etl.py`, `engine/tests/test_idempotency.py`
  (same pattern applied proactively in the STALE-retry integration test).
- **Verification:** Both test files pass; no real-time sleeps observed.
- **Committed in:** `2cfe551` (Task 1+2), `be118a6` (Task 3)

**2. [Rule 3 - Blocking issue] `mypy --strict` rejected `ohlcv_flow.db` attribute access from the test file**
- **Found during:** Task 1+2, `uv run mypy` verification pass
- **Issue:** `engine/etl/ohlcv_flow.py` imports `from engine.etl import db` and calls
  `db.upsert_many(...)` internally. The test file monkeypatched via `ohlcv_flow.db.upsert_many`,
  which mypy's strict mode (`--no-implicit-reexport`, implied by `[tool.mypy] strict = true`)
  rejects as accessing a non-explicitly-exported attribute of the `ohlcv_flow` module.
- **Fix:** Test file imports `from engine.etl import db as etl_db` directly and monkeypatches
  `etl_db.upsert_many` instead — the identical module object (Python caches modules in
  `sys.modules`), so the patch still intercepts the call `ohlcv_flow.py` makes at runtime.
- **Files modified:** `engine/tests/test_ohlcv_flow_etl.py`
- **Verification:** `uv run mypy` → Success: no issues found in 64 source files.
- **Committed in:** `2cfe551`

**3. [Rule 1 - Bug] `mypy` flagged `json.loads(...)` (returns `Any`) against a `dict[str, object]` return annotation**
- **Found during:** Task 1+2, `uv run mypy` verification pass
- **Issue:** `_fixture_payload()` was declared `-> dict[str, object]` but returned
  `json.loads(...)` directly, which mypy strict flags as `no-any-return`.
- **Fix:** Wrapped the return in `cast("dict[str, object]", json.loads(...))`, matching the
  existing `cast("psycopg.Connection[Any]", ...)` precedent in `engine/tests/test_etl_db.py`.
- **Files modified:** `engine/tests/test_ohlcv_flow_etl.py`, `engine/tests/test_idempotency.py`
- **Verification:** `uv run mypy` clean.
- **Committed in:** `2cfe551`, `be118a6`

**4. [Rule 3 - Blocking issue] `grep -c '@pytest.mark.integration'` counted the module docstring's own mention of the decorator, not just the 5 real decorators**
- **Found during:** Task 3, acceptance-criteria verification pass on `test_idempotency.py`
- **Issue:** The module docstring originally read `` Every test is `@pytest.mark.integration` and
  uses... ``, which is a literal string match for the plan's `grep -c` acceptance criterion
  (expects exactly 5), pushing the count to 6 and failing the check.
- **Fix:** Reworded the docstring to avoid the literal decorator string ("Every test here is
  marked integration (see the decorator on each test below)...").
- **Files modified:** `engine/tests/test_idempotency.py`
- **Verification:** `grep -c '@pytest.mark.integration' engine/tests/test_idempotency.py` → 5.
- **Committed in:** `be118a6`

### Out-of-Scope Discoveries (logged, not fixed)

**`engine/tests/test_spike_idx_access.py::test_main_resume_skips_already_ok_dates` fails on a
clean checkout, unrelated to this plan.** Found during the Task 1+2 full-suite verification pass
(`uv run pytest engine/tests/ -q`). Reproduced with `engine/etl/ohlcv_flow.py` and
`engine/tests/test_ohlcv_flow_etl.py` moved entirely out of the working tree — the failure is
identical, confirming it predates and is independent of this plan's changes. It lives in Phase
2's `scripts/spike_idx_access.py`, which this plan does not touch. Logged to
`.planning/phases/03-market-data-ingestion/deferred-items.md` per the scope-boundary rule
rather than fixed here.

## Issues Encountered

None beyond the deviations documented above.

## User Setup Required

None for this plan's own tests — `test_idempotency.py`'s integration tests reused the
already-running `docker compose` `idx-postgres` container (see 03-04-SUMMARY.md for the
original `docker compose up -d postgres` setup instructions; unchanged here). The five-year
live-network backfill itself (plan `<verification>` step 3) still requires the operator's own
machine per D-01/03-VALIDATION.md's existing manual-only pattern — see "Verification Evidence"
above.

## Next Phase Readiness

- `engine.etl.ohlcv_flow.run_for_date`/`backfill` are ready for `scripts/backfill_phase3.py`
  (plan 03-15) to compose alongside the other Wave-3 jobs (`ihsg.py`, `ticker_flags.py`,
  `announcements.py`, ...).
- `to_ohlcv_row`/`to_flow_row`'s "total, non-raising, gap-not-zero" transform style is now a
  second concrete example (after `engine/ingest/remarks.py`) of the project's shared
  degrade-not-crash parsing convention, available as a pattern reference for 03-06/03-07's
  similar `GetStockSummary`/`GetSecuritiesStock`-derived jobs.
- No blockers for downstream Wave 3 plans (03-06 ihsg, 03-08 announcements, 03-09 ownership,
  03-10 macro).

---
*Phase: 03-market-data-ingestion*
*Completed: 2026-08-15*

## Self-Check: PASSED

All 3 created files (`engine/etl/ohlcv_flow.py`, `engine/tests/test_ohlcv_flow_etl.py`,
`engine/tests/test_idempotency.py`) confirmed present on disk. The modified file
(`.planning/phases/03-market-data-ingestion/deferred-items.md`) confirmed present with the
expected new entry. Both task commit hashes (`2cfe551`, `be118a6`) confirmed present in
`git log --oneline`.
