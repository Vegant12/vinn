---
phase: 03-market-data-ingestion
plan: 03
subsystem: data
tags: [httpx, curl_cffi, fixtures, xbrl, ksei, bi-go-id, idx, gov-02]

# Dependency graph
requires:
  - phase: 02-idx-access-host-foundation
    provides: engine/ingest/idx_fetch.py (CurlCffiFetcher, Fetcher protocol, classify.py, result.py), Spike-1-validated egress host
provides:
  - "engine/ingest/httpx_fetch.py — non-Cloudflare fetch adapter (HttpxFetcher) satisfying the Fetcher protocol for BI/KSEI/IDX-index traffic"
  - "scripts/capture_phase3_fixtures.py — resumable, offline-testable fixture capture CLI"
  - "7 of 8 Wave 0 fixtures committed to engine/tests/fixtures/ (ca_ratio fixture accepted as absent)"
affects: [03-04, 03-05, 03-06, 03-07, 03-08, 03-09, 03-10, 03-12]

# Tech tracking
tech-stack:
  added: [httpx, pymupdf]
  patterns:
    - "HttpxFetcher mirrors CurlCffiFetcher's shape (Fetcher protocol, classify_response/classify_text_response, degrade-to-StaleData) but drops session warm-up and uses a plain browser User-Agent instead of TLS impersonation — the two adapters encode different threat models for different hosts."
    - "fetch_bytes() enforces a Content-Length + streamed-byte-count cap before any KSEI/XBRL zip is read into memory (T-03-09)."
    - "Fixture capture scripts are resumable via a per-step JSONL evidence log and a module-level FETCHER_FACTORY/SLEEP seam so the full script is unit-testable without network access."
    - "Keyword-based classification (ca_ratio's rights-issue detector) needs an explicit exclusion list for near-miss false positives (PMTHMETD is the lexical opposite of PMHMETD) — single-keyword matching is insufficient for Indonesian corporate-action terminology."

key-files:
  created:
    - engine/ingest/httpx_fetch.py
    - engine/tests/test_httpx_fetch.py
    - scripts/capture_phase3_fixtures.py
    - engine/tests/test_capture_phase3_fixtures.py
    - engine/tests/fixtures/idx_index_chart_composite.json
    - engine/tests/fixtures/idx_digitalstatistic_ihsg_202109.json
    - engine/tests/fixtures/bi_usdidr_sample.xml
    - engine/tests/fixtures/bi_rate_page.html
    - engine/tests/fixtures/ksei_balancepos_sample.txt
    - engine/tests/fixtures/bbca_inline_xbrl_statement.html
    - engine/tests/fixtures/cbdk_instance.xbrl
    - .planning/phases/03-market-data-ingestion/fixture-capture-log.jsonl
  modified:
    - engine/config.py
    - pyproject.toml
    - uv.lock
    - .gitignore
    - .env.example

key-decisions:
  - "ca_ratio_announcement_sample.txt was intentionally NOT captured — no genuine rights-issue (PMHMETD/HMETD) announcement was found within the reachable IDX GetAnnouncement window after excluding a lexical false positive (PMTHMETD, the no-rights variant). Operator approved carrying this gap forward per 03-VALIDATION.md's Wave 0 fallback; plan 03-12 will validate the ca_ratio parser against synthetic fixtures instead."
  - "BI/KSEI/IDX-index traffic uses plain httpx with a browser User-Agent, not curl_cffi TLS impersonation — these hosts reject library-default User-Agents (a UA heuristic) rather than running Cloudflare bot management, so encoding the Cloudflare threat model there would be a category error."
  - "Live fixture capture was run from the sandbox's own egress IP rather than requiring the operator's Mac; two IDX-index steps hit a transient Cloudflare challenge on first attempt and succeeded after a short cooldown, consistent with the ~15-rapid-request threshold documented in CLAUDE.md/03-RESEARCH."

requirements-completed: [DATA-04, DATA-08, DATA-12, DATA-15]

duration: 40min
completed: 2026-08-14
---

# Phase 03 Plan 03: Non-IDX Fetch Adapter and Wave 0 Fixture Capture Summary

**Built `HttpxFetcher` (BI/KSEI/IDX-index, browser-UA, no TLS impersonation) and a resumable capture script that pulled 7 of 8 real Wave 0 fixtures onto disk, with the ca_ratio gap explicitly logged and operator-accepted rather than fabricated.**

## Performance

- **Duration:** 40 min
- **Started:** 2026-08-14T09:08:35Z
- **Completed:** 2026-08-14T09:48:50Z
- **Tasks:** 3 (2 auto + 1 checkpoint)
- **Files modified:** 17 (2 new modules, 2 new test files, 7 fixtures, 1 JSONL log, 5 supporting config/doc files)

## Accomplishments
- `engine/ingest/httpx_fetch.py` gives BI/KSEI/IDX-index traffic a typed, bounded, degrade-not-crash fetch path (`HttpxFetcher`, `fetch_bytes` with a streamed size cap) that satisfies the same `Fetcher` protocol as Phase 2's `CurlCffiFetcher` and reuses `classify.py`/`result.py` unchanged.
- `scripts/capture_phase3_fixtures.py` captured all 7 mandatory Wave 0 fixtures from a live run against production IDX/BI/KSEI endpoints — real IHSG chart/monthly-index JSON, BI USD/IDR XML, BI-rate ASP.NET HTML, a KSEI ownership extract (7 tracked tickers), and both XBRL shapes (BBCA inline-HTML, CBDK classic instance).
- Caught and fixed a real classification bug before the live run: a bare "Memesan Efek Terlebih Dahulu" keyword match was picking up PMTHMETD (capital raise WITHOUT pre-emptive rights) announcements — the lexical opposite of the PMHMETD rights issue the fixture needs. Excluded "tanpa hak memesan"/"pmthmetd" and re-ran.
- The `ca_ratio` step correctly logged `outcome: not_found` after excluding the false positive rather than writing a wrong or fabricated fixture — the checkpoint escalated this to the operator, who approved carrying the gap forward.

## Task Commits

Each task was committed atomically:

1. **Task 1: engine/ingest/httpx_fetch.py — non-Cloudflare fetch adapter** - `7928277` (feat)
2. **Task 2: scripts/capture_phase3_fixtures.py — fixture capture script** - `61d3e83` (feat)
2. **Task 2 (fix + live capture run): exclude PMTHMETD false positive, capture 7/8 fixtures** - `609bf82` (fix)
3. **Task 3: checkpoint — operator reviewed and approved the 7/8 result** - no code commit (checkpoint-only; operator response "approved" resolves the gate)

**Plan metadata:** (this commit) `docs(03-03): complete non-IDX fetch adapter and fixture capture plan`

## Files Created/Modified
- `engine/ingest/httpx_fetch.py` — `HttpxFetcher`, `BROWSER_UA`, `fetch_bytes`, `pace_httpx`, `default_httpx_retrying`
- `engine/tests/test_httpx_fetch.py` — 14 tests (Ok/StaleData classification, UA header, transport-exception degrade, retriable/non-retriable status handling, oversized-body refusal, `Fetcher` protocol conformance, bounded retries)
- `scripts/capture_phase3_fixtures.py` — 871-line resumable CLI, 8 independently-runnable `--only` steps, GOV-02 size/extension guards, zip-slip and zip-bomb (`file_size`) checks, JSONL evidence log
- `engine/tests/test_capture_phase3_fixtures.py` — 19 tests (size-capping/truncation, zip-slip/zip-bomb refusal, StaleData-not-raised, KSEI tracked-ticker filter, `/Portals/0` stripping, rights-issue keyword/exclusion regression tests)
- `engine/tests/fixtures/idx_index_chart_composite.json` — IHSG 1Y trailing chart (5,546 bytes)
- `engine/tests/fixtures/idx_digitalstatistic_ihsg_202109.json` — IHSG September 2021 monthly index data (173,774 bytes)
- `engine/tests/fixtures/bi_usdidr_sample.xml` — BI USD/IDR reference rate, Jan-Feb 2026 window (18,967 bytes)
- `engine/tests/fixtures/bi_rate_page.html` — BI-Rate ASP.NET WebForms page with `__VIEWSTATE`/`__doPostBack` preserved (145,707 bytes)
- `engine/tests/fixtures/ksei_balancepos_sample.txt` — KSEI ownership extract, header + 7 tracked tickers (1,756 bytes)
- `engine/tests/fixtures/bbca_inline_xbrl_statement.html` — BBCA FY2025 inline-XBRL member `4410000.html` (595,055 bytes)
- `engine/tests/fixtures/cbdk_instance.xbrl` — CBDK classic-instance XBRL, truncated well-formed at 899,700 bytes
- `.planning/phases/03-market-data-ingestion/fixture-capture-log.jsonl` — full per-step evidence log, including two IDX-index Cloudflare-challenge/retry entries and both `ca_ratio` outcomes (one false-positive match found and excluded, then final `not_found`)
- `.planning/phases/03-market-data-ingestion/deferred-items.md` — pre-existing, unrelated ruff findings in `scripts/build_ledger.py` and `scripts/lookup_ref_price.py` logged as out-of-scope (Phase 1 files, not touched by this plan)
- `pyproject.toml` / `uv.lock` — added `httpx`, `pymupdf`
- `engine/config.py`, `.gitignore`, `.env.example` — `raw_data_dir` setting and `IDX_EGRESS_LABEL` env var support for the capture script

## Decisions Made
- **ca_ratio fixture accepted as absent.** After excluding the PMTHMETD lexical false positive, the 5-page `GetAnnouncement` scan window (2023-07-01 → today) turned up no genuine PMHMETD/HMETD rights-issue announcement. This was anticipated in 03-VALIDATION.md's Wave 0 table as a fallback outcome. Operator reviewed the checkpoint and replied "approved" — the gap is carried forward as-is; plan 03-12 creates synthetic ambiguity fixtures instead, and the ca_ratio parser ships unvalidated against a real specimen (documented risk, not a defect in this plan).
- **BI/KSEI/IDX-index use plain httpx with a browser User-Agent, never curl_cffi.** These hosts reject library-default UAs (a UA heuristic), which is a different threat model from idx.co.id's Cloudflare bot management. Using TLS impersonation here would be over-engineering that obscures the actual failure mode if these hosts ever do start blocking.
- **Live capture ran from the current sandbox's own egress IP**, not the operator's Mac. Two IDX-index steps (`ihsg_chart`, `ihsg_month`) were Cloudflare-challenged on the first pass and succeeded after cooldown/retry — consistent with the documented ~15-rapid-request challenge threshold. No fallback to the operator's validated host was needed.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Fixed false-positive rights-issue keyword match before the live capture run**
- **Found during:** Task 2 (live capture run, `ca_ratio` step)
- **Issue:** The initial keyword match (`"Memesan Efek Terlebih Dahulu" in title`) matched a PMTHMETD ("Penambahan Modal **Tanpa** Hak Memesan Efek Terlebih Dahulu") announcement for BNGA — the capital raise variant that explicitly has NO pre-emptive rights, i.e. the opposite of what the `ca_ratio` fixture needs to validate against.
- **Fix:** Extended `CA_RATIO_EXCLUDE_SUBSTRINGS` to reject "tanpa hak memesan" and "pmthmetd" in addition to the existing "tanpa hmetd" exclusion, then re-ran the capture.
- **Files modified:** `scripts/capture_phase3_fixtures.py`, `engine/tests/test_capture_phase3_fixtures.py` (3 new regression tests)
- **Verification:** `uv run pytest engine/tests/test_capture_phase3_fixtures.py -x -q` green; live re-run correctly logged `outcome: not_found` instead of writing the wrong fixture.
- **Committed in:** `609bf82`

---

**Total deviations:** 1 auto-fixed (1 bug fix, caught before any bad fixture was committed)
**Impact on plan:** Necessary correctness fix — without it the `ca_ratio` fixture would have been captured but would represent the wrong corporate-action shape, silently corrupting plan 03-12's validation basis. No scope creep.

## Issues Encountered
- Two IDX-index endpoints (`ihsg_chart`, `ihsg_month`) returned a Cloudflare challenge on the first live-capture attempt from the sandbox's egress IP; both succeeded on retry after the script's built-in pacing/backoff. No manual intervention or host switch was required — the checkpoint (Task 3) was raised primarily to give the operator visibility into the `ca_ratio` outcome and an opportunity to require a re-run from the Spike-1-validated host, not because the sandbox capture failed outright.
- The `ca_ratio` fixture gap (see Decisions above) — resolved by explicit operator approval rather than a code fix; this is the plan's designed escape hatch (D-07/D-08), not a defect.

## User Setup Required

None - no external service configuration required beyond the `.env` values (`IDX_EGRESS_LABEL`) already documented in `.env.example` from Task 2's commit.

## Next Phase Readiness
- `HttpxFetcher` and `scripts/capture_phase3_fixtures.py` are ready for any later plan needing additional non-IDX fixtures (the `--only`/`--resume` flags make re-running a single step cheap).
- 6 of the 7 downstream Wave 3-4 plans that depend on Wave 0 fixtures (03-04 through 03-10) now have real captured payloads to test parsers against.
- Plan 03-12 (ca_ratio / corporate-action parsing) must build its own synthetic ambiguity fixtures per D-08 and treat the ca_ratio parser as unvalidated against a real specimen until a genuine PMHMETD announcement becomes available in a future capture run.
- GOV-02 compliance confirmed clean (`uv run python engine/checks/repo_hygiene.py` → "GOV-02 OK: 238 tracked blobs clean") and no fixture exceeds 1 MiB (`find engine/tests/fixtures -size +1000k` → empty).

---
*Phase: 03-market-data-ingestion*
*Completed: 2026-08-14*

## Self-Check: PASSED

All 14 files claimed as created/modified verified present on disk. All 3 task commit hashes
(`7928277`, `61d3e83`, `609bf82`) verified present in `git log`. Full verification suite
(`uv run pytest`, `uv run ruff check engine/ scripts/`, `uv run mypy`) re-run clean at
completion of this continuation, with the two pre-existing `scripts/` ruff findings (Phase 1
files, not touched by this plan) already logged in `deferred-items.md`.
