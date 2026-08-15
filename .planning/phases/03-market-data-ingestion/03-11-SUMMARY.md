---
phase: 03-market-data-ingestion
plan: 11
subsystem: data
tags: [xbrl, lxml, financials, idx, postgres, etl]

# Dependency graph
requires:
  - phase: 03-market-data-ingestion
    provides: "engine/etl/db.py (upsert_many), engine/etl/run_log.py ((source, run_key) idempotency gate), engine/etl/idx_sources.py (fetch pattern precedent), engine/ingest/idx_fetch.py (CurlCffiFetcher, Fetcher protocol, fetch_with_retry, pace), engine/tests/fixtures/bbca_inline_xbrl_statement.html + cbdk_instance.xbrl (fixture captures from 03-03, recaptured this plan)"
provides:
  - "engine/ingest/xbrl.py -- format-detecting XBRL fact extractor (detect_format, extract_facts, normalize_value, XbrlFact, UnknownXbrlFormat)"
  - "engine/etl/financial_items.py -- sector-split D-09 core line-item mapping (COMMON_ITEMS, BANK_ITEMS, GENERAL_ITEMS, KNOWN_GAPS, items_for_ticker, statement_of)"
  - "engine/etl/financials.py -- GetFinancialReport -> zip -> facts -> financials rows (run_for_filing, backfill, main)"
  - "Corrected engine/tests/fixtures/bbca_inline_xbrl_statement.html and cbdk_instance.xbrl (03-03's originals lacked the real Assets/ProfitLoss/NPL/SalesAndRevenue/GrossProfit facts this and later plans need)"
affects: [03-14]

# Tech tracking
tech-stack:
  added: [lxml-stubs (dev-only, mypy strict coverage)]
  patterns:
    - "etree.XMLParser (not HTMLParser) for both XBRL shapes -- the real IDX inline-XBRL filings are well-formed XHTML with an XML declaration; HTMLParser silently lowercases tag AND attribute names (contextRef -> contextref), which would destroy every fact's context/unit reference"
    - "Match ix:nonFraction/nonNumeric by LOCAL tag name only, never a hardcoded namespace URI -- a live BBCA filing uses the 2008 inline-XBRL namespace, not the 2013 URI the plan's illustrative code cited"
    - "Sector-specific mapping for a shared concept under one stable item_key (e.g. cash_and_equivalents -> idx-cor:Cash for banks, idx-cor:CashAndCashEquivalents for general issuers) instead of forcing a single tag into COMMON_ITEMS"
    - "recover=True on the XML parser -- a malformed/truncated member yields the facts it could read plus a visible error, never a raise; only genuinely empty bytes raise, caught per-member in extract_facts"
    - "Reused capture_phase3_fixtures.py's _download_idx_binary pattern (getattr(fetcher, '_session'/'_url')) for the financials archive download, since the Fetcher protocol itself is JSON/text-shaped only"

key-files:
  created:
    - engine/ingest/xbrl.py
    - engine/etl/financial_items.py
    - engine/etl/financials.py
    - engine/tests/test_xbrl_extract.py
    - engine/tests/test_financials_etl.py
  modified:
    - scripts/capture_phase3_fixtures.py
    - engine/tests/test_capture_phase3_fixtures.py
    - engine/tests/fixtures/bbca_inline_xbrl_statement.html
    - engine/tests/fixtures/cbdk_instance.xbrl
    - pyproject.toml
    - uv.lock
    - .planning/phases/03-market-data-ingestion/deferred-items.md

key-decisions:
  - "Recaptured both real XBRL fixtures before writing any extraction code: 03-03's cbdk_instance.xbrl truncation kept document-order top-level elements, which for CBDK's real filing meant hundreds of <context> elements and ZERO facts survived the 900KB cap -- fixed the truncation to prioritize fact elements, then re-ran the live capture (487 unique idx-cor tags now present, including SalesAndRevenue/GrossProfit/RealEstateAssets/Land)."
  - "Rebuilt bbca_inline_xbrl_statement.html from 6 real members of the same live BBCA inlineXBRL.zip (balance sheet, income statement, NPL/current-accounts/savings/time-deposits notes) instead of the single equity-changes-statement member 03-03 had picked -- that member alone contained none of Assets/Liabilities/ProfitLoss/InterestIncome/NonPerformingFinancing, which this plan's own mapping needs verified against a real filing."
  - "XML parsing uses etree.XMLParser throughout, not HTMLParser as the plan's illustrative Pattern-4 code suggested -- HTMLParser lowercases tag and attribute names, discovered empirically while building the merged BBCA fixture, and would have silently broken contextRef/unitRef/scale/sign on every real fact."
  - "cash_and_equivalents lives in BOTH BANK_ITEMS (idx-cor:Cash) and GENERAL_ITEMS (idx-cor:CashAndCashEquivalents) under one item_key rather than COMMON_ITEMS, because the real tag differs by sector -- confirmed empirically, not assumed."
  - "financials.py's FINANCIAL_REPORT_REFERER uses the live-verified '/en/listed-companies/company-profiles' referer (already proven working in 03-03's capture script) rather than the plan's illustrative, unverified referer string."

requirements-completed: [DATA-12, DATA-13, DATA-16]

duration: ~110min
completed: 2026-08-15
---

# Phase 03 Plan 11: XBRL Financials Extraction Summary

**Format-detecting `lxml` XBRL extractor, sector-split D-09 line-item mapping, and the financials ETL job -- live-verified end-to-end against real BBCA/CBDK filings and a real Postgres, including the discovery that the SAME ticker (CBDK) files inline_html for its annual report and classic_instance for its Q3 quarterly.**

## Performance

- **Duration:** ~110 min (includes fixture-infrastructure repair before any plan code was written)
- **Tasks:** 3 (all `type="auto"`, `tdd="true"` on Tasks 1-2)
- **Files modified:** 12 (5 created, 7 modified)

## Accomplishments
- `engine/ingest/xbrl.py`: `detect_format`/`extract_facts` distinguish inline_html (BBCA-style) from classic_instance (CBDK-style) by ZIP contents, raise `UnknownXbrlFormat` on a third shape, and normalize every value through `Decimal` with `@scale`/`@sign` applied -- verified against real BBCA Assets (1,586,828,536 x 10^6 = ~Rp 1.587 quadrillion) and NonPerformingFinancingGross (0.01706), matching CLAUDE.md's documented figures exactly.
- `engine/etl/financial_items.py`: every mapped `@name` in `COMMON_ITEMS`/`BANK_ITEMS`/`GENERAL_ITEMS` is verified present in a real captured filing by a dedicated test that fails loudly if it isn't -- not a plausible-looking guess. `KNOWN_GAPS` names five D-09 candidates with no real filed fact (CBDK marketing sales, CBDK net gearing, NIM, CASA ratio, credit cost).
- `engine/etl/financials.py`: the full fetch -> download -> extract -> map -> upsert pipeline, live-verified against a real docker-compose Postgres and production IDX endpoints. BBCA audit+tw3 and CBDK audit+tw3 all wrote real rows on first run and reported `skipped` with zero fetches on rerun.
- **Repaired the fixture-capture infrastructure before writing any extraction code**, because both real XBRL fixtures captured in 03-03 turned out to be unusable for this plan's own acceptance criteria (see Deviations). This is the largest deviation in this plan and is documented in full below.

## Task Commits

Each task was committed atomically, plus two fixture-infrastructure fix commits before Task 1:

0. **Fixture fix: recapture BBCA/CBDK XBRL fixtures with real fact coverage** - `fb6b31b` (fix)
1. **Task 1: engine/ingest/xbrl.py** - `4cd7b6c` (feat)
0b. **Fixture fix: add SavingsDeposits member to the merged BBCA fixture** - `156d4ab` (fix)
2. **Task 2: engine/etl/financial_items.py** - `91fb502` (feat)
3. **Task 3: engine/etl/financials.py** - `a66d866` (feat)

**Plan metadata:** (this commit) `docs(03-11): complete XBRL financials extraction plan`

## Files Created/Modified
- `engine/ingest/xbrl.py` -- `detect_format`, `normalize_value`, `extract_inline_html`, `extract_classic_instance`, `extract_facts`, `XbrlFact`, `ExtractResult`, `UnknownXbrlFormat`
- `engine/etl/financial_items.py` -- `FinancialItem`, `COMMON_ITEMS`, `BANK_ITEMS`, `GENERAL_ITEMS`, `KNOWN_GAPS`, `BANK_TICKERS`, `items_for_ticker`, `statement_of`
- `engine/etl/financials.py` -- `fetch_filing_index`, `pick_xbrl_attachment`, `period_label`, `run_for_filing`, `backfill`, `main`, `RunOutcome`
- `engine/tests/test_xbrl_extract.py` -- 27 tests (23 defs) against the real fixtures: fact counts, magnitude normalization, sign negation, XXE non-resolution on both paths, malformed-member degrade
- `engine/tests/test_financials_etl.py` -- 42 tests total: Task 2's real-fixture tag-inventory verification (the load-bearing tests) plus Task 3's offline pipeline tests (`ScriptedFetcher` built on `CurlCffiFetcher`'s existing `session_factory` seam, a combined `FakeFinancialsConn` covering both `run_log`'s `execute()` and `db.upsert_many`'s `cursor()` access patterns)
- `scripts/capture_phase3_fixtures.py` -- fixed `_truncate_xbrl_instance` to prioritize fact elements over context/unit elements into the byte budget (see Deviations)
- `engine/tests/test_capture_phase3_fixtures.py` -- added a regression test for the truncation fix
- `engine/tests/fixtures/bbca_inline_xbrl_statement.html` -- rebuilt from 6 real filing members (764,430 bytes, still under the 1 MiB GOV-02 cap)
- `engine/tests/fixtures/cbdk_instance.xbrl` -- recaptured live with the fixed truncation (899,942 bytes, 487 unique real tags)
- `pyproject.toml` / `uv.lock` -- added `lxml-stubs` as a dev dependency for `mypy --strict` coverage of the new lxml-based module
- `.planning/phases/03-market-data-ingestion/deferred-items.md` -- logged a pre-existing, unrelated flaky live-network test (`test_spike_idx_access.py`)

## Decisions Made
See `key-decisions` in frontmatter. The headline decision: this plan discovered and fixed a real infrastructure gap in the previously-committed fixture files before it could honestly satisfy its own TDD acceptance criteria, rather than writing tests against whatever the fixtures happened to contain.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] `cbdk_instance.xbrl` fixture (from 03-03) contained zero XBRL facts**
- **Found during:** Task 1, before writing any extraction code -- inspecting the real captured fixture to derive the extraction contract
- **Issue:** `scripts/capture_phase3_fixtures.py`'s `_truncate_xbrl_instance` kept whole top-level elements in strict document order up to a 900KB budget. CBDK's real filing lists 1,838+ `<context>` elements before any `idx-cor:`/`idx-dei:` fact element, so the entire captured fixture consisted of `<context>` elements only -- well-formed XML, but silently useless for testing `extract_facts` (exactly the Pitfall-2 failure mode this project's own research document warns against).
- **Fix:** Rewrote the truncation to prioritize fact elements (any element whose local name is not `context`/`unit`) into the byte budget first, then fill remaining budget with structural elements. Re-ran the live capture step (`--only xbrl_cbdk`) against production IDX. New fixture: 899,942 bytes, 487 unique `idx-cor:` tags including `SalesAndRevenue`, `GrossProfit`, `RealEstateAssets`, `Land`.
- **Files modified:** `scripts/capture_phase3_fixtures.py`, `engine/tests/fixtures/cbdk_instance.xbrl`, `engine/tests/test_capture_phase3_fixtures.py` (new regression test)
- **Verification:** `uv run pytest engine/tests/test_capture_phase3_fixtures.py -q` green; `grep -o '<idx-cor:' cbdk_instance.xbrl | wc -l` = 4,539 occurrences post-fix (was 0 before)
- **Committed in:** `fb6b31b`

**2. [Rule 1 - Bug] `bbca_inline_xbrl_statement.html` fixture (from 03-03) lacked every tag this plan's own mapping needs**
- **Found during:** Task 1/2, deriving the D-09 mapping empirically per the plan's own instruction ("Derive the mapping empirically, do not guess it")
- **Issue:** 03-03's `_pick_best_inline_html_member` selected the single HTML member with the most `ix:nonFraction` elements under budget, which was the "statement of changes in equity" (945 facts) -- a member that contains none of `Assets`, `Liabilities`, `ProfitLoss`, `InterestIncome`/`InterestExpenses`, or `NonPerformingFinancing*`. The plan's own Task 1/2 behavior bullets require these exact tags present and verified against the real fixture.
- **Fix:** Re-downloaded the real BBCA `inlineXBRL.zip` live and inspected all 22 member files' tag inventories to identify which members actually carry each needed item (balance sheet `4220000.html`, income statement `4322000.html`, NPL note `4614100.html`, current-accounts note `4621100.html`, savings-deposits note `4622100.html`, time-deposits note `4623100.html`). Rebuilt the fixture by parsing each member with `etree.XMLParser` and re-serializing every `ix:nonFraction`/`nonNumeric` element individually (so each carries its own self-contained `xmlns:ix` declaration) into one merged file, 764,430 bytes -- well under the 1 MiB GOV-02 cap.
- **Files modified:** `engine/tests/fixtures/bbca_inline_xbrl_statement.html`
- **Verification:** Real values match CLAUDE.md's documented figures exactly (Assets 1,586,828,536 x scale 6, ProfitLoss 57,563,093 x scale 6, NonPerformingFinancingGross 0.01706); `uv run python engine/checks/repo_hygiene.py` clean.
- **Committed in:** `fb6b31b`, `156d4ab`

**3. [Rule 1 - Bug] The plan's illustrative extraction code (03-RESEARCH.md Pattern 4) used `etree.HTMLParser`, which is unsafe for this data**
- **Found during:** Task 1, while building the merged BBCA fixture (Task 1 predecessor)
- **Issue:** `etree.HTMLParser()` lowercases both element tag names AND attribute names (HTML is case-insensitive). Testing confirmed `contextRef` becomes `contextref`, `unitRef` becomes `unitref`, and `ix:nonFraction` becomes the non-namespace-resolvable string `ix:nonfraction` (breaking `etree.QName().localname`, which raised `ValueError: Invalid tag name`). The real IDX inline-XBRL documents are well-formed XHTML (they open with an XML declaration), so `etree.XMLParser` parses them correctly with case and namespaces preserved.
- **Fix:** `extract_inline_html`/`extract_classic_instance` both use `etree.XMLParser(resolve_entities=False, no_network=True, huge_tree=False, recover=True)`. Matching is by local tag name only (not a hardcoded IX_NS), since a live filing was also found using the 2008 inline-XBRL namespace rather than the 2013 URI the plan's illustrative code cited.
- **Files modified:** `engine/ingest/xbrl.py`
- **Verification:** `test_extract_inline_html_real_bbca_fixture_returns_over_100_facts_with_all_fields` and related tests pass against the real fixture with correct case-sensitive attribute values.
- **Committed in:** `4cd7b6c`

**4. [Rule 1 - Bug] `financials.py`'s illustrative referer string was unverified**
- **Found during:** Task 3, live end-to-end verification
- **Issue:** The plan's action block specified `FINANCIAL_REPORT_REFERER = "/id/perusahaan-tercatat/laporan-keuangan-dan-tahunan"`, an unverified guess. 03-03's already-committed, already-live-tested capture script uses `"/en/listed-companies/company-profiles"`.
- **Fix:** Used the already-verified referer instead, consistent with the rest of the codebase's GetFinancialReport calls.
- **Files modified:** `engine/etl/financials.py`
- **Verification:** Live end-to-end run against production IDX succeeded on the first live-network attempt after the fixture repair phase (a second attempt succeeded after a transient `http_error` on the first, consistent with the documented Cloudflare rate-sensitivity, not a code defect).
- **Committed in:** `a66d866`

---

**Total deviations:** 4 auto-fixed (3 bugs in pre-existing fixture-capture infrastructure and inherited plan code, 1 unverified-value correction). No architectural changes; no scope creep beyond what was required to make this plan's own acceptance criteria honestly satisfiable against real data.

## Issues Encountered
- A live `GetFinancialReport` request transiently failed with `http_error` on the first end-to-end verification attempt (likely Cloudflare rate-sensitivity from the session's earlier fixture-recapture requests, consistent with CLAUDE.md's documented ~15-rapid-request threshold); the retry immediately after succeeded. Not a code defect -- `ACCESS-04`'s degrade-to-`STALE_DATA` behavior worked exactly as designed (`RunOutcome(status='STALE', reason='http_error')`, no crash, safely re-runnable).
- Live verification revealed that CBDK's own **audit** (annual) filing is `inline_html`, while its **tw3** (Q3 quarterly) filing is `classic_instance` -- the same ticker uses both real shapes across different periods. This is a stronger confirmation of Pitfall 2 than the plan anticipated: format detection must happen per-filing, never cached per-ticker.

## User Setup Required

None -- no external service configuration required. Live end-to-end verification used a local docker-compose Postgres (started, verified, then `docker compose down -v` and `.env` removed) and the operator's own machine's egress, consistent with the Phase 2 Spike 1 hosting decision.

## Next Phase Readiness
- `engine/ingest/xbrl.py`, `engine/etl/financial_items.py`, and `engine/etl/financials.py` are ready for plan 03-14 (RUNBOOK.md) to read `KNOWN_GAPS` verbatim as the phase's declared data gaps.
- Both real fixture files now genuinely support format-detection testing for any future plan that needs additional XBRL coverage (e.g. more tickers, more sectors) -- the `_truncate_xbrl_instance` fix in `scripts/capture_phase3_fixtures.py` benefits every future classic-instance recapture, not just this plan's.
- `financials` table is confirmed live-writable end-to-end against the real schema from `infra/schema.sql` (03-01) with the exact conflict key (`ticker`, `period`, `statement`) this plan's threat model requires.
- No blockers for downstream plans. `BANK_TICKERS` currently covers only BBCA/BBRI; any future tracked ticker beyond BBCA/BBRI/CBDK will default to `GENERAL_ITEMS` until a plan captures and inspects its own real filing (documented in `financial_items.py`'s module docstring as a deliberate, not accidental, scope boundary).

---
*Phase: 03-market-data-ingestion*
*Completed: 2026-08-15*

## Self-Check: PASSED

All 12 files claimed as created/modified confirmed present on disk (5 created, 7
modified). All 5 task/fix commit hashes (`fb6b31b`, `4cd7b6c`, `156d4ab`, `91fb502`,
`a66d866`) confirmed present in `git log --oneline --all`. Full offline verification
suite re-run clean at completion: `uv run pytest engine/tests/test_xbrl_extract.py
engine/tests/test_financials_etl.py -q` (69 tests, all green), `uv run mypy` (66 source
files, no issues), `uv run ruff check engine/` (all checks passed), `uv run python
engine/checks/repo_hygiene.py` (GOV-02 OK, 261 tracked blobs clean). The one failure in
the full `engine/tests/` suite (`test_spike_idx_access.py::test_main_resume_skips_already_ok_dates`)
is a pre-existing, unrelated, live-network-dependent flaky test confirmed to fail
identically on the clean base commit via `git stash` -- logged in `deferred-items.md`,
not introduced by this plan.
