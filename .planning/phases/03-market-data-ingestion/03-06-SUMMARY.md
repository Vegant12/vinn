---
phase: 03-market-data-ingestion
plan: 06
subsystem: etl
tags: [ihsg, composite-index, trading-day-oracle, postgres, httpx, data-08]

# Dependency graph
requires:
  - phase: 03-market-data-ingestion
    plan: 01
    provides: "infra/schema.sql (index_daily table, trading_days view)"
  - phase: 03-market-data-ingestion
    plan: 03
    provides: "engine/ingest/httpx_fetch.py (HttpxFetcher, default_httpx_retrying, pace_httpx), real captured IHSG fixtures"
  - phase: 03-market-data-ingestion
    plan: 04
    provides: "engine/etl/db.py (upsert_many), engine/etl/run_log.py ((source, run_key) idempotency gate)"
provides:
  - "engine/etl/ihsg.py -- DigitalStatistic month backfill + GetIndexChart trailing top-up into index_daily"
  - "engine/etl/calendar.py -- the trading-day oracle read side (is_trading_day/trading_days_between/previous_trading_day/count_trading_days/CalendarRangeError)"
affects: [04, 06, 07]  # Phase 4 IND-06 rolling windows, Phase 6/7 daily brief and P0 job

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "HttpxFetcher + default_httpx_retrying (not CurlCffiFetcher) for IHSG's two undocumented DigitalStatistic/GetIndexChart endpoints -- neither sits behind Cloudflare bot management (03-RESEARCH.md, confirmed live)"
    - "fetch_chart raises ValueError for any GetIndexChart period outside {1D,1W,1M,1Q,1Y} rather than silently returning empty ChartData -- 03-RESEARCH Pitfall 5's trailing-window trap made loud instead of silent"
    - "run_for_month/top_up: run_log.run() gate -> fetch -> parse -> upsert, with a zero-row parse recorded as PARTIAL/no_rows_parsed rather than a silent OK (an empty IDX trading month is never legitimate)"
    - "calendar.py answers every trading-day question from index_daily row presence alone -- no weekday()/isoweekday() call and no hardcoded exchange-closure list anywhere in the module, enforced by a negative grep in the plan's own acceptance criteria"
    - "CalendarRangeError distinguishes 'not yet ingested' from 'market was closed' -- a query outside the loaded IHSG range raises rather than returning a confident False"

key-files:
  created:
    - engine/etl/ihsg.py
    - engine/etl/calendar.py
    - engine/tests/test_ihsg_etl.py
  modified:
    - .planning/phases/03-market-data-ingestion/deferred-items.md

key-decisions:
  - "RunOutcome is a fresh, ihsg.py-local frozen dataclass (run_key/status/rows_written/source/reason) rather than an import from a sibling plan's module -- 03-05 (ohlcv_flow.py, running in parallel in this wave) defines its own equivalently-shaped RunOutcome; the two ETL jobs are independent and neither should import the other's job-specific type."
  - "GetIndexChart's Date field is an epoch-millisecond integer, not the 'YYYY-MM-DD' string the plan's interface block described -- confirmed against the real captured fixture (idx_index_chart_composite.json) and implemented as such (_parse_epoch_millis), with a docstring note that the two IHSG endpoints do not share a date encoding."
  - "Fixed a real parsing bug found via live-Postgres integration testing (Rule 1): DigitalStatistic/GetApiData's `data` list is one entry PER IDX INDEX (Composite, LQ45, every sector index -- 38 entries for a single month request), not one entry for the whole request. parse_month originally flattened every entry's `months` array together, multiplying 22 real IHSG trading days into 836 phantom rows. Fixed by filtering on entry['Name'] == 'Composite Index' (MONTH_INDEX_NAME). This was invisible to offline fixture-shape tests (which only checked non-emptiness and date-range membership) and only surfaced once calendar.py's integration tests seeded real fixture data and asserted an exact trading-day count."

requirements-completed: [DATA-08]

duration: ~70min (across a session-limit interruption and resumption)
completed: 2026-08-15
---

# Phase 3 Plan 06: IHSG Ingestion and the Trading-Day Oracle Summary

**Built `engine/etl/ihsg.py` (DigitalStatistic month backfill + GetIndexChart trailing top-up into `index_daily`) and `engine/etl/calendar.py` (the DATA-08 trading-day oracle, answered from row presence alone, never weekday arithmetic) — and caught a real multi-index payload-flattening bug via live-Postgres integration testing that offline fixture tests had missed.**

## Performance

- **Tasks:** 3 (all `type="auto"`, one `tdd="true"`)
- **Files created:** 3 (`engine/etl/ihsg.py`, `engine/etl/calendar.py`, `engine/tests/test_ihsg_etl.py`)
- **Files modified:** 1 (`deferred-items.md`, out-of-scope discovery log)

## Accomplishments

- `engine/etl/ihsg.py` ingests IHSG (the IDX Composite) via two previously-undocumented endpoints discovered in 03-RESEARCH.md: `DigitalStatistic/GetApiData` (historical month backfill, one call per month, 60 calls for 5 years) and `helper/GetIndexChart` (trailing-window daily top-up, `period` restricted to `{1D,1W,1M,1Q,1Y}` with a loud `ValueError` for anything else — the 03-RESEARCH Pitfall 5 trap that would otherwise silently return `ChartData: null` and read as "the market was closed all year").
- `run_for_month`/`top_up` follow the gate → fetch → parse → upsert shape established in 03-04/03-05: a `StaleData` fetch degrades to a `STALE` run_log row with zero writes (never a crash, never partial truth), and a month that parses to zero rows is recorded `PARTIAL`/`no_rows_parsed` rather than a silent `OK` — IDX has no calendar month with zero trading days, so an empty parse is always suspicious.
- `engine/etl/calendar.py` is the DATA-08 trading-day oracle: `is_trading_day`/`trading_days_between`/`previous_trading_day`/`count_trading_days` all read `index_daily` row presence and nothing else. `CalendarRangeError` keeps "not yet ingested" and "market was closed" distinguishable — a query outside the loaded range raises rather than returning a confident `False`. The module contains no `weekday()`/`isoweekday()` call and no hardcoded exchange-closure list, verified both by direct inspection and by the plan's own negative-match grep acceptance criterion.
- **Caught and fixed a real bug via live-Postgres integration testing, not offline fixtures.** The real `DigitalStatistic/GetApiData` payload's top-level `data` list carries one entry **per IDX index** (Composite, LQ45, IDX30, every sector index — 38 entries for a single month request), each with its own `months` array — not one entry for the whole month as the plan's interface block implied. `parse_month` originally iterated every entry and flattened all their `months` together, which silently multiplied 22 real September-2021 IHSG trading days into 836 phantom rows. Offline tests (which only asserted non-emptiness and date-range membership) did not catch this; it surfaced only when `calendar.py`'s live-Postgres integration tests seeded the real fixture and asserted an exact trading-day count (`test_count_trading_days_matches_seeded_count` failed 22 != 836). Fixed by filtering `data` entries on `entry["Name"] == "Composite Index"` before reading their `months`, with both a regression test (`test_parse_month_ignores_non_composite_index_entries`) and a real-fixture row-count pin (`test_parse_month_over_real_fixture_returns_exactly_22_trading_days`) added to guard against recurrence.

## Task Commits

Each task was committed atomically:

1. **Task 1+2: `engine/etl/ihsg.py`** — fetch/parse (month_query, fetch_month, fetch_chart, parse_month, parse_chart) plus the job layer (run_for_month, top_up, backfill, main CLI) — `a0b73be` (feat). Tasks 1 and 2 build the same file incrementally with a shared `RunOutcome` type and were committed together rather than split mid-file.
2. **Task 3: `engine/etl/calendar.py`** — the trading-day oracle read side — `91a097d` (feat)
3. **Tests (Tasks 1-3): `engine/tests/test_ihsg_etl.py`** — offline fetch/parse/job coverage plus live-Postgres calendar integration tests, including the multi-index-payload bug fix and its regression tests — `8216b24` (test)
4. **Out-of-scope discovery log** — `864e199` (docs)

**Plan metadata:** (this commit) `docs(03-06): complete IHSG ingestion and trading-day oracle plan`

## Files Created/Modified

- `engine/etl/ihsg.py` (471 lines) — `INDEX_CODE`, `SOURCE_MONTH`, `SOURCE_CHART`, `ETL_SOURCE`, `MONTH_INDEX_NAME`, `VALID_CHART_PERIODS`, `month_query`, `fetch_month`, `fetch_chart`, `parse_month`, `parse_chart`, `RunOutcome`, `run_for_month`, `top_up`, `backfill`, `main`, `FETCHER_FACTORY`/`SLEEP` module seams
- `engine/etl/calendar.py` (89 lines) — `CalendarRangeError`, `loaded_range`, `is_trading_day`, `trading_days_between`, `previous_trading_day`, `count_trading_days`
- `engine/tests/test_ihsg_etl.py` (504 lines) — 25 offline tests (`ScriptedFetcher`/`FakeConn` doubles, real fixture-backed and synthetic-shape coverage) + 8 `@pytest.mark.integration` tests against the live `pg_conn` fixture
- `.planning/phases/03-market-data-ingestion/deferred-items.md` — logged one pre-existing, out-of-scope test failure discovered during the full-suite verification pass

## Verification Evidence

- `uv run pytest engine/tests/test_ihsg_etl.py -q` → 25 passed, 8 skipped (skipped tests require `--run-integration` and a live Postgres)
- `uv run pytest engine/tests/test_ihsg_etl.py -q --run-integration` against a real `postgres:18` container (`docker compose up -d postgres`, then torn down with `docker compose down -v` afterward — no residual `.env`/container/volume left) → **33 passed**, 0 failed
- `uv run mypy` → `Success: no issues found in 64 source files`
- `uv run ruff check engine/etl/ihsg.py engine/etl/calendar.py engine/tests/test_ihsg_etl.py` → All checks passed
- `uv run python -c "from engine.etl.ihsg import month_query; ..."` (exact base64/JSON round-trip assertion from the plan's acceptance criteria) → exits 0
- `grep -q 'VALID_CHART_PERIODS' engine/etl/ihsg.py`, `grep -q 'LINK_DAILY_IDX_INDICES'`, `grep -q 'HttpxFetcher\|Fetcher'`, `grep -q "conflict_key=(\"index_code\", \"ts\")"`, `grep -q 'no_rows_parsed'` → all match
- `uv run python -m engine.etl.ihsg --help` → exits 0, lists `--start`, `--end`, `--force`, `--top-up`, `--period`, `--dsn`
- `grep -qE 'weekday\(\)|isoweekday\(\)|MONDAY|holiday' engine/etl/calendar.py` → **fails to match** (required — no calendar arithmetic anywhere in the module; the docstring was worded to avoid the literal substring "holiday" while still explaining the Lebaran-closure rationale)
- `grep -q 'class CalendarRangeError'`, `grep -q 'FROM trading_days'` on `calendar.py` → both match
- Full-suite regression check: `uv run pytest engine/tests/ -q --run-integration` → 2 unrelated failures found and logged to `deferred-items.md` (see Issues Encountered below), zero failures in any file this plan touched

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] `parse_month` flattened all 38 IDX indices' months together instead of filtering to the Composite Index**
- **Found during:** Task 3 live-Postgres verification (`calendar.py`'s integration tests, specifically `test_count_trading_days_matches_seeded_count` — expected 22, got 836)
- **Issue:** The real `DigitalStatistic/GetApiData` payload's `data` list has one entry per IDX index (`Composite Index`, `LQ45`, `Indeks IDX30`, every sector index — 38 total for a single month request in the real fixture), each carrying its own `months` array of daily closes. `parse_month` iterated every `data` entry unconditionally, so it summed IHSG's real 22 September-2021 trading days across all 38 indices, producing 836 rows instead of 22 — a silent, wrong-by-38x row count that offline tests (checking only non-emptiness and date-range membership) never caught.
- **Fix:** Added `MONTH_INDEX_NAME = "Composite Index"` and a filter (`if entry.get("Name") != MONTH_INDEX_NAME: continue`) before reading an entry's `months`. Documented the finding directly in `parse_month`'s docstring as a "LIVE-VERIFIED CORRECTION" so a future reader does not reintroduce the same assumption.
- **Files modified:** `engine/etl/ihsg.py`, `engine/tests/test_ihsg_etl.py` (added `test_parse_month_ignores_non_composite_index_entries` regression test and `test_parse_month_over_real_fixture_returns_exactly_22_trading_days` real-fixture pin; updated the existing synthetic drop-test payload to include `"Name": "Composite Index"`)
- **Verification:** `uv run pytest engine/tests/test_ihsg_etl.py -q --run-integration` — all 33 tests pass, including the previously-failing calendar integration tests, against a real `postgres:18` container.
- **Committed in:** `a0b73be` (the fix, baked into `ihsg.py` before its first commit) and `8216b24` (the regression tests)

---

**Total deviations:** 1 auto-fixed (1 real bug caught by integration testing, not present in any offline-only verification path)
**Impact on plan:** This is exactly the class of bug DATA-08's own success criterion exists to prevent — an IHSG row-count error would have silently corrupted every downstream "was this a trading day?" answer and every Phase 4 rolling-window calculation that depends on it. Caught before merge, not after.

## Issues Encountered

- **Pre-existing, out-of-scope test failure logged, not fixed:** `engine/tests/test_spike_idx_access.py::test_main_resume_skips_already_ok_dates` fails on a clean `uv run pytest engine/tests/ -q` run (`assert rc != 0` — got `0`; the underlying script prints `VERDICT: PASS`). Reproduced independent of any Postgres/DSN state, and the file (`scripts/spike_idx_access.py`, a Phase 2 spike script) is untouched by this plan. Logged to `.planning/phases/03-market-data-ingestion/deferred-items.md` per the scope-boundary rule rather than fixed here.
- One transient environment artifact during verification only (not a code issue): `engine/tests/test_settings.py::test_postgres_and_raw_data_settings_default_safely` failed once because my own shell had `IDX_POSTGRES_TEST_DSN` exported for the live-Postgres verification run, which `Settings()` picked up from the environment. Confirmed it passes cleanly with that variable unset — no code change needed, and the variable was never persisted to a `.env` file or left in any commit.

## User Setup Required

None — no external service configuration required. `engine/etl/ihsg.py`'s CLI (`python -m engine.etl.ihsg`) needs `IDX_POSTGRES_DSN`/`IDX_EGRESS_LABEL` set for a real run (same `.env` convention as every other Phase 3 ETL job; unchanged from 03-01/03-04), but `--help` and the full offline test suite require no configuration.

## Next Phase Readiness

- `engine.etl.calendar` is ready for Phase 4's IND-06 rolling-window calculations and Phase 6/7's per-trading-day daily brief to import directly — `is_trading_day`/`trading_days_between`/`previous_trading_day` are the only sanctioned way to ask "did the market trade on this date?" anywhere downstream in the project.
- `engine.etl.ihsg.backfill`/`top_up` are ready for the operator to run a real 5-year IHSG backfill (`uv run python -m engine.etl.ihsg`) once Postgres is provisioned for real use; the CLI's default range (60 months ending this month) matches the roadmap's stated backfill scale.
- No blockers for other Wave 3 plans in this phase — `engine/etl/ihsg.py` and `engine/etl/calendar.py` do not import from or export to any sibling wave-3 plan's files (`ohlcv_flow.py`, `ticker_flags.py`, etc.), consistent with `files_modified` scoping in the plan frontmatter.

---
*Phase: 03-market-data-ingestion*
*Completed: 2026-08-15*

## Self-Check: PASSED

All 3 created files (`engine/etl/ihsg.py`, `engine/etl/calendar.py`, `engine/tests/test_ihsg_etl.py`) confirmed present on disk. The 1 modified file (`deferred-items.md`) confirmed present with the expected new row. All 4 task commit hashes (`a0b73be`, `91a097d`, `8216b24`, `864e199`) confirmed present in `git log --oneline`. Full verification suite re-run clean at completion: `uv run pytest engine/tests/test_ihsg_etl.py -q` (25 passed, 8 skipped offline), `uv run pytest engine/tests/test_ihsg_etl.py -q --run-integration` (33 passed against a real, subsequently torn-down `postgres:18` container), `uv run mypy` (0 issues, 64 files), `uv run ruff check engine/etl/ihsg.py engine/etl/calendar.py engine/tests/test_ihsg_etl.py` (all checks passed).
