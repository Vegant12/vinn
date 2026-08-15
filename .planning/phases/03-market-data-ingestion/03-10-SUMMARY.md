---
phase: 03-market-data-ingestion
plan: 10
subsystem: data
tags: [bi-go-id, httpx, lxml, xml, asp-net, macro, xxe]

# Dependency graph
requires:
  - phase: 03-market-data-ingestion
    plan: 03
    provides: "engine/ingest/httpx_fetch.py (HttpxFetcher, BROWSER_UA, pace_httpx), real captured bi_usdidr_sample.xml/bi_rate_page.html fixtures"
  - phase: 03-market-data-ingestion
    plan: 04
    provides: "engine/etl/db.py (upsert_many), engine/etl/run_log.py ((source, run_key) idempotency gate)"
provides:
  - "engine/etl/macro.py -- BI Kurs Transaksi USD/IDR (single-request 5-year pull) and BI-Rate (VIEWSTATE-preserving ASP.NET pagination) macro ETL"
  - "macro table rows for series_id in {USDIDR_BUY, USDIDR_SELL, BI_RATE}"
affects: [06, 07]

# Tech tracking
tech-stack:
  added: [lxml-stubs (dev-only, satisfies strict mypy on lxml.etree/lxml.html usage)]
  patterns:
    - "Locally-defined FormPoster Protocol + FORM_POSTER_FACTORY module seam for a one-caller POST need, rather than reopening the already-merged, GET-only engine/ingest/httpx_fetch.py"
    - "Re-scrape ASP.NET __doPostBack control ids fresh from every response instead of caching/hardcoding them (03-RESEARCH.md Assumption A5)"
    - "PARTIAL run status (not a bare failure) when a paginated walk is cut short by either a mid-walk StaleData or the MAX_PAGES safety cap -- whatever was collected is still upserted, with pages_completed/page_cap_reached recorded in etl_run_log.detail"
    - "_xpath() cast-narrowing helper centralizes the lxml stub's broad XPathObject return type instead of scattering type: ignore across every .xpath() call site"

key-files:
  created:
    - engine/etl/macro.py
    - engine/tests/test_macro_etl.py
  modified:
    - pyproject.toml
    - uv.lock

key-decisions:
  - "No derived USD/IDR mid-rate is stored anywhere (DATA-16) -- only BI's own published beli_subkurslokal/jual_subkurslokal as two distinct macro rows (USDIDR_BUY/USDIDR_SELL)"
  - "etl_run_log.source is the constant 'macro' (ETL_SOURCE) for both USD/IDR and BI-Rate runs, distinct from macro.source (the per-row provenance value BI_KURS_TRANSAKSI/BI_7DRR) -- conflating these would have broken the (source, run_key) idempotency gate's intended per-job granularity"
  - "A walk that hits MAX_PAGES while the pager still offers a next target is recorded PARTIAL, not OK -- treated the same as a mid-walk StaleData, since in both cases the actual BI-Rate history available is larger than what was collected"
  - "Added lxml-stubs as a dev dependency (Rule 3 -- blocking issue): this is the first module in the repo to use lxml, and strict mypy fails outright on lxml.etree/lxml.html without stub coverage"

requirements-completed: [DATA-15, DATA-16]

# Metrics
duration: ~70min (across a session interruption; work resumed from an untracked in-progress file with no loss)
completed: 2026-08-15
---

# Phase 3 Plan 10: BI Macro ETL (BI-Rate + USD/IDR) Summary

**Two independent Bank Indonesia pulls in one module -- a single-request 5-year USD/IDR XML fetch and a bounded, freshly-re-scraped ASP.NET `__doPostBack` pagination walk for BI-Rate -- both degrading to STALE/PARTIAL rather than crashing or silently truncating.**

## Performance

- **Duration:** ~70 min total (session was interrupted by an account limit mid-task and resumed from the untracked in-progress file; no work was lost or redone)
- **Tasks:** 2 (both `tdd="true"`, auto)
- **Files modified:** 4 (2 new: `engine/etl/macro.py`, `engine/tests/test_macro_etl.py`; 2 modified: `pyproject.toml`, `uv.lock`)

## Accomplishments

- `parse_usdidr()` decodes BI's `DataSet/diffgr:diffgram/NewDataSet/Table[]` XML with an
  XXE-hardened `lxml.etree.XMLParser` (`resolve_entities=False`, `no_network=True`,
  `huge_tree=False`), verified against the real captured 5-year fixture (38 `Table` rows) and
  against a hand-crafted XXE payload that confirms the entity is never expanded.
- `usdidr_rows()` emits `USDIDR_BUY`/`USDIDR_SELL` as two distinct measured rows per date --
  no derived mid-rate is computed or stored anywhere (DATA-16).
- `postback_fields()`/`next_event_target()` re-scrape the ASP.NET hidden VIEWSTATE fields and
  the exact `__doPostBack` control id from every page's own markup (never a hardcoded id),
  verified against the real captured `bi_rate_page.html` fixture -- the scraped target for
  page 2 (`...DataPagerBI7DRR$ctl01$ctl01`) matches the page's own pagination links exactly.
- `run_bi_rate()` walks pages bounded by `MAX_PAGES=12` (03-RESEARCH.md Assumption A5
  predicted ~6 pages for ~60 rows at 10/page over 5 years; a real multi-page BI-Rate capture
  was out of Wave 0's scope, so the walk logic is verified against scripted synthetic pages
  rather than a live multi-page fixture), dedupes `(date, rate)` pairs across pages, and
  records `PARTIAL` -- not a bare failure -- when a walk is cut short by either a mid-walk
  `StaleData` or the page-cap safety guard, with whatever was already collected still
  upserted.
- 39 tests total (17 for Task 1, 22 additional for Task 2), all offline, no network and no
  real Postgres -- a `FakeConn` combining `run_log`'s `execute()`-based access with
  `db.upsert_many`'s `cursor()`-based access exercises both idempotency-gate and upsert paths
  through the same connection double.

## Task Commits

Each task was committed atomically:

1. **Task 1: USD/IDR -- single-request pull and XML parsing** - `c5fa60e` (feat)
2. **Task 2: BI-Rate -- VIEWSTATE-preserving pagination and table parsing** - `b13898c` (feat)

**Plan metadata:** (this commit) `docs(03-10): complete BI macro ETL plan`

## Files Created/Modified

- `engine/etl/macro.py` -- `fetch_usdidr`/`parse_usdidr`/`usdidr_rows`/`run_usdidr` (Task 1);
  `postback_fields`/`next_event_target`/`parse_bi_rate_table`/`fetch_bi_rate_page`/
  `run_bi_rate`/`main` (Task 2); shared `RunOutcome`, `XML_PARSER`, `MACRO_COLUMNS`,
  `_xpath()` helper
- `engine/tests/test_macro_etl.py` -- 39 tests: real-fixture parsing (USD/IDR XML, BI-Rate
  HTML), XXE/security assertions, synthetic multi-page pagination walks (GET-then-POST
  sequencing, event-target propagation from the previous page, page-cap and stale-mid-walk
  degradation, duplicate-row collapse across pages), CLI `--help`/argument-validation
- `pyproject.toml` / `uv.lock` -- added `lxml-stubs` (dev dependency)

## Decisions Made

- **`etl_run_log.source` is always `"macro"` (`ETL_SOURCE`), never `SOURCE_KURS`/`SOURCE_RATE`.**
  These are two different concepts: the idempotency-gate source (one value shared by every
  job in this module, matching the `'macro'` enum-ish value documented in `infra/schema.sql`'s
  `etl_run_log` comment) versus the per-row data-provenance value written into `macro.source`.
  Conflating them would have made `run_usdidr` and `run_bi_rate` collide on the same
  `(source, run_key)` gate the moment their `run_key`s happened to coincide.
- **A page-cap-reached walk is `PARTIAL`, not `OK`.** The threat register (T-03-46) names
  `PARTIAL status ... and page_cap_reached recorded` for "Repudiation | Partial rate history."
  Both stopping causes (a mid-walk `StaleData` and hitting `MAX_PAGES` while the pager still
  offers a next target) leave the walk short of what BI's own pagination indicates is
  available, so both are treated identically.
- **`FormPoster` is a locally-defined Protocol in `macro.py`, not an addition to
  `engine/ingest/httpx_fetch.py`.** That module is already-merged Phase 3 plan 03-03 surface
  and exposes GET only; a POST helper needed by exactly one caller in one later plan does not
  earn a place there. `FORM_POSTER_FACTORY` follows the same module-level-seam convention as
  `FETCHER_FACTORY`/`SLEEP` already established in `scripts/spike_idx_access.py`.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking issue] Added `lxml-stubs` dev dependency**
- **Found during:** Task 1, `uv run mypy` (required by this task's own acceptance criteria)
- **Issue:** `engine/etl/macro.py` is the first module in this repo to import `lxml` (`etree`
  and, in Task 2, `html`). Strict mypy fails immediately with `Library stubs not installed for
  "lxml" [import-untyped]` -- a hard blocker for a plan whose acceptance criteria require a
  clean `uv run mypy` run.
- **Fix:** `uv add --group dev lxml-stubs` (0.5.1). Also added a small `_xpath()` cast-narrowing
  helper (`cast(list[Any], node.xpath(expression))`) to centralize the remaining mypy friction
  from `lxml.html`'s broad `XPathObject` return type, rather than scattering `# type: ignore`
  across every call site in `postback_fields`/`next_event_target`/`parse_bi_rate_table`.
- **Files modified:** `pyproject.toml`, `uv.lock`, `engine/etl/macro.py`
- **Verification:** `uv run mypy` clean (63 source files); `uv run ruff check engine/` clean.
- **Committed in:** `c5fa60e` (Task 1)

**2. [Rule 1 - Bug] Removed the literal string `curl_cffi` from the module docstring**
- **Found during:** Task 2, running this plan's own acceptance-criteria grep
  (`grep -q 'curl_cffi' engine/etl/macro.py` must FAIL)
- **Issue:** The module docstring originally explained the fetch-adapter choice by name
  ("reaching for `curl_cffi`/TLS impersonation would encode a threat model..."), which
  satisfied the intent but literally violated the acceptance criterion that the substring must
  not appear anywhere in the file, including comments.
- **Fix:** Reworded to "the TLS-fingerprint-impersonating client used for idx.co.id" --
  same meaning, no literal match.
- **Files modified:** `engine/etl/macro.py`
- **Verification:** `grep -q 'curl_cffi' engine/etl/macro.py` now fails (not found) as required.
- **Committed in:** `b13898c` (Task 2)

---

**Total deviations:** 2 auto-fixed (1 blocking-dependency fix, 1 acceptance-criteria wording fix).
**Impact on plan:** Both necessary for the plan's own stated acceptance criteria to pass. No scope creep.

## Issues Encountered

- **Pre-existing, unrelated test failure:** `engine/tests/test_spike_idx_access.py::test_main_resume_skips_already_ok_dates`
  fails on this worktree's base commit (`0288411`) as well as after this plan's changes --
  confirmed identical by stashing this plan's changes and re-running the test in isolation.
  It is a date-dependent test in a Phase 2 file this plan does not touch (unrelated to
  `engine/etl/macro.py`). Per the executor's scope-boundary rule, it was left unfixed and is
  noted here rather than in `deferred-items.md` (that file is a shared, non-`files_modified`
  artifact touched by sibling parallel-wave agents; editing it here risked an unnecessary merge
  conflict). The full suite is otherwise green:
  `uv run pytest engine/tests/ -q --deselect engine/tests/test_spike_idx_access.py::test_main_resume_skips_already_ok_dates`
  passes with zero failures.
- **No real multi-page BI-Rate fixture exists.** Wave 0 (plan 03-03) captured only page 1 of
  `bi-rate.aspx` (145 KB, confirmed 10 rows, a working `__doPostBack` link to page 2). The
  pagination-walk behavior (Task 2's `run_bi_rate` loop, event-target propagation, page-cap
  and stale-mid-walk handling) is therefore verified against small synthetic HTML pages
  scripted to match the real page's exact shape (same hidden-field names, same
  `page-link--custom active` pagination markup, same `table-striped` results table class),
  not a second real captured page. The parsing functions themselves (`postback_fields`,
  `next_event_target`, `parse_bi_rate_table`) are verified against the one real fixture that
  does exist.
- **Live end-to-end CLI runs not executed in this environment.** The plan's `<verification>`
  section 2/3 (`uv run python -m engine.etl.macro --usdidr ...` / `--bi-rate` writing real
  rows to Postgres) require a provisioned local Postgres and live network access to
  `bi.go.id`, neither of which is available in this execution sandbox. `--help` was verified
  to exit 0 and list all three action flags; the full offline test suite exercises every
  branch of `run_usdidr`/`run_bi_rate` against fixture/scripted data instead.

## User Setup Required

None -- no external service configuration required beyond what prior Phase 3 plans (03-01
Postgres provisioning, 03-04 `IDX_POSTGRES_DSN`) already documented. Running this module's CLI
for real against live Postgres and bi.go.id is an operator action outside this plan's scope.

## Next Phase Readiness

- `engine.etl.macro.run_usdidr`/`run_bi_rate` are ready to be wired into whatever
  orchestration plan 03-13+ (or a later scheduling phase) assembles for the daily/backfill
  job set alongside `ohlcv_flow`, `ihsg`, `ticker_flags`, `announcements`, `ownership`.
- `BI_RATE`, `USDIDR_BUY`, `USDIDR_SELL` are stored in `macro` with `source`/`as_of` on every
  row, satisfying DATA-16's "every row carries source and as-of" requirement for this plan's
  two series (schema-level `NOT NULL` enforcement itself is validated separately in
  `test_schema_sql.py`, not part of this plan).
- No blockers for downstream plans. The one open risk (no real second BI-Rate page to
  validate the pagination walk against) is documented above and does not block correctness of
  the shipped logic, which mirrors the real page's exact markup shape.

---
*Phase: 03-market-data-ingestion*
*Completed: 2026-08-15*

## Self-Check: PASSED

Verified `engine/etl/macro.py` and `engine/tests/test_macro_etl.py` present on disk. Verified
commit hashes `c5fa60e` and `b13898c` present in `git log --oneline`. Re-ran
`uv run pytest engine/tests/test_macro_etl.py -q` (39 passed), `uv run ruff check engine/`
(all checks passed), and `uv run mypy` (no issues, 63 source files) immediately before writing
this summary.
