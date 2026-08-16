---
phase: 03-market-data-ingestion
plan: 09
subsystem: data
tags: [ksei, ownership, zip-parsing, etl, postgres, upsert]

# Dependency graph
requires:
  - phase: 03-market-data-ingestion
    plan: 03
    provides: "engine/ingest/httpx_fetch.py (HttpxFetcher, BytesOk, fetch_bytes with a max_bytes cap, pace_httpx) -- the fetch path for KSEI (not Cloudflare-gated, no curl_cffi needed)"
  - phase: 03-market-data-ingestion
    plan: 04
    provides: "engine/etl/db.py (upsert_many), engine/etl/run_log.py ((source, run_key) idempotency gate)"
provides:
  - "engine/etl/ownership.py -- KSEI BalanceposEfek ZIP -> ownership rows, monthly, resumable, positional duplicate-Total-column parsing, bounded/traversal-safe zip handling"
affects: [08-mcp-services, 09-agents-flow-analyst]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Positional (not name-keyed) column resolution for a pipe-delimited file whose header repeats a column name -- KSEI's two 'Total' columns are resolved by fixed index, documented at every call site that touches them"
    - "Total, non-raising parse with a visible skipped-line bucket (RemarksDecode spirit): parse_balancepos never raises on a malformed line, it records (line_index, reason) and continues"
    - "Declared-subtotal-vs-summed-categories consistency check folded into a boolean field (total_mismatch), stored inside the breakdown JSONB rather than requiring a schema migration"
    - "Small bounded calendar probe (month_end_candidates: 5 dates, newest first) instead of crawling an index page to resolve an unknown true month-end trading date"
    - "FakeOwnershipConn test double satisfies both run_log.py's conn.execute()/.fetchone() calls and db.py's conn.cursor().executemany() call in one object, so a job combining both modules is testable fully offline"

key-files:
  created:
    - engine/etl/ownership.py
    - engine/tests/test_ownership_etl.py
  modified:
    - .planning/phases/03-market-data-ingestion/deferred-items.md

key-decisions:
  - "local_shares/foreign_shares store the file's OWN declared subtotals (columns 14/24), never a recomputed value -- total_mismatch flags a declared-vs-summed-category disagreement (>1 share) without silently correcting it, matching the project's total-non-raising-parse discipline"
  - "total_mismatch is folded into the breakdown JSONB column (schema.sql's ownership table has no dedicated column for it) rather than requiring a migration -- visible and queryable without a schema change"
  - "local_pct/foreign_pct are stored as percentages (0-100, 4dp Decimal), not fractions (0-1) -- NUMERIC(9,4) comfortably covers either but percentage matches the field name's plain-English reading"
  - "Tasks 1 and 2 were implemented and committed as a single pass against one file -- the plan's own Task 2 action extends the exact same module Task 1 creates, so splitting the diff into two commits would have required rewriting one version of the file solely for commit granularity"

requirements-completed: [DATA-04, DATA-16]

duration: ~50min
completed: 2026-08-15
---

# Phase 03 Plan 09: KSEI Monthly Ownership ETL Summary

**Built `engine/etl/ownership.py`: a resumable monthly job that downloads KSEI's BalanceposEfek ZIP, resolves its two identically-named "Total" columns positionally, preserves the full 18-category local/foreign breakdown, and upserts into `ownership` keyed `(ticker, period)` with missing months and missing tickers recorded as explicit gaps, never zeros.**

## Performance

- **Duration:** ~50 min (continued across a session-limit interruption; git-committed work resumed cleanly)
- **Tasks:** 2 (both implemented in a single combined pass, see Deviations)
- **Files modified:** 3 (2 created, 1 tracking doc updated)

## Accomplishments
- `parse_balancepos` is a total, non-raising parser for KSEI's pipe-delimited `BalanceposEfek*.txt`: it resolves the file's two literally-identically-named `Total` columns POSITIONALLY (index 14 = local subtotal, index 24 = foreign subtotal) rather than by name, verified against the real captured fixture where BBCA's two totals (16,303,936,654 vs 36,149,754,466) are provably different values that a name-keyed parser would have collided.
- All 18 KSEI investor-category counts (`local_IS`..`local_OT`, `foreign_IS`..`foreign_OT`) are preserved in a `breakdown` dict, never flattened away, and a declared-subtotal-vs-summed-category mismatch is recorded as `total_mismatch` (folded into the same JSONB column) rather than silently corrected.
- `extract_single_txt` is a bounded, traversal-safe zip handler: every member is checked for zip-slip (`..`/leading `/`) and zip-bomb (`ZipInfo.file_size > MAX_MEMBER_BYTES`) BEFORE any read, and the function raises a clear, name-carrying `ValueError` for zero or multiple `.txt` members.
- `run_for_month`/`backfill`/`main` implement the DATA-17 `(source, run_key='YYYY-MM')` idempotency gate via `engine.etl.run_log.run()`, probe `month_end_candidates` (calendar month-end plus 4 preceding days, newest first) to find KSEI's true trading-date file name, and upsert via `engine.etl.db.upsert_many` with `conflict_key=("ticker", "period")`. A month with no downloadable file anywhere in the probe window is recorded `PARTIAL` with `reason: "no_file_for_month"` and the tried dates, and a tracked ticker legitimately absent from a downloaded file is listed in `detail["missing_tickers"]` rather than written as a zero row.
- Downloaded archives are written under an operator-supplied `raw_dir` (default `var/raw`, already gitignored) and never enter the tracked repo tree — confirmed via `git status --porcelain` and `engine/checks/repo_hygiene.py` (GOV-02) both clean after the full test run.

## Task Commits

1. **Tasks 1+2 (combined): `engine/etl/ownership.py` -- KSEI monthly ownership ETL** - `8e552c6` (feat)
2. **Deferred-items tracking update** - `4d53a05` (docs)

**Plan metadata:** (this commit) `docs(03-09): complete KSEI monthly ownership ETL plan`

_Note: Tasks 1 and 2 share one file per the plan's own action instructions (Task 2 literally says "Add to `engine/etl/ownership.py`") and were written in one pass; see Deviations for why they are committed together rather than split._

## Files Created/Modified
- `engine/etl/ownership.py` -- `OwnershipRecord`, `ParseResult`, `parse_balancepos`, `extract_single_txt`, `RunOutcome`, `month_end_candidates`, `run_for_month`, `backfill`, `main`; `MAX_ARCHIVE_BYTES`/`MAX_MEMBER_BYTES` safety caps; `OWNERSHIP_COLUMNS`/`ETL_SOURCE`/`SOURCE` constants
- `engine/tests/test_ownership_etl.py` -- 26 tests: 15 for Task 1 (real-fixture-backed positional resolution, mismatch flagging, pct precision/None-on-zero, skip-not-raise on blank/repeated-header/wrong-column-count lines, thousands-separator parsing, zip-slip/zip-bomb/multi-member guards), 11 for Task 2 (successful upsert, period-as-DATE, 404-then-success candidate probing, all-candidates-404 gap recording, non-404 stop-after-one-attempt, missing-ticker recording, already-OK zero-fetch skip, raw_dir-only archive placement, backfill month-range walk + pacing)
- `.planning/phases/03-market-data-ingestion/deferred-items.md` -- logged one pre-existing, unrelated test failure found during the full-suite verification pass (see Issues Encountered)

## Decisions Made
See `key-decisions` in frontmatter. Most load-bearing: `local_shares`/`foreign_shares` always reflect the file's own declared subtotals (never a recomputed "corrected" value), with `total_mismatch` as a visible, non-silent flag when the declared subtotal disagrees with the sum of that side's own category columns by more than 1 share — this mirrors the project-wide "total, non-raising parse with a visible unmapped/ambiguous bucket" pattern already established in `engine/ingest/remarks.py`.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] mypy strict-mode error on `dict[str, object]` value passed to `len()`**
- **Found during:** Task 2 verification (`uv run mypy`)
- **Issue:** A test asserted `len(outcome.detail["tried"]) == 5`; since `RunOutcome.detail` is typed `dict[str, object]`, mypy strict correctly flagged the value as not `Sized`.
- **Fix:** Added an explicit `cast("list[str]", ...)` at the test call site.
- **Files modified:** `engine/tests/test_ownership_etl.py`
- **Verification:** `uv run mypy` clean (63 source files).
- **Committed in:** `8e552c6`

**2. [Rule 1 - Bug] `zf.writestr(info, data)` silently overwrites a manually-set `ZipInfo.file_size`**
- **Found during:** Task 1 test-writing (`test_extract_rejects_oversized_member` first attempt)
- **Issue:** The naive approach (set `ZipInfo.file_size` to an oversized value, then `zf.writestr(info, small_payload)`) fails because `zipfile.ZipFile.writestr` recomputes and overwrites `file_size` from the actual data length before writing — the test's crafted "declared size lies about actual size" scenario never reached `extract_single_txt` as intended.
- **Fix:** Built a real small zip, then directly patched the 4-byte uncompressed-size field in the raw central-directory bytes via `struct.pack_into`, leaving the local file header and actual member data untouched — this reproduces exactly the "declared central-directory size disagrees with real content" scenario the zip-bomb guard is designed to catch before any decompression.
- **Files modified:** `engine/tests/test_ownership_etl.py`
- **Verification:** `test_extract_rejects_oversized_member` passes; full suite green.
- **Committed in:** `8e552c6`

**3. [Rule 1 - Style] ruff SIM108 on an if/else that could be a ternary**
- **Found during:** Task 2 verification (`uv run ruff check engine/`)
- **Issue:** `month_end_candidates`'s December-rollover branch used an explicit `if/else` where ruff's `SIM108` prefers a ternary.
- **Fix:** Collapsed to a single ternary assignment.
- **Files modified:** `engine/etl/ownership.py`
- **Verification:** `uv run ruff check engine/` — All checks passed.
- **Committed in:** `8e552c6`

---

**Total deviations:** 3 auto-fixed (2 test-correctness bugs found while writing the test suite itself, 1 style fix). No scope creep — all three surfaced from this plan's own verification requirements.

## Issues Encountered
- `engine/tests/test_spike_idx_access.py::test_main_resume_skips_already_ok_dates` fails on a clean full-suite run (`assert rc != 0` gets `0 != 0`). Confirmed via `git stash` that this fails identically on the unmodified worktree base, before either of this plan's files existed — pre-existing, unrelated to `engine/etl/ownership.py`, out of scope per the deviation rules' scope boundary. Logged in `deferred-items.md`, not fixed here.
- This execution session was interrupted mid-task by an account session-limit error (not a real failure) and resumed as a continuation; work already committed was verified intact via `git log`/`git status` before continuing, per the continuation-handling protocol.

## User Setup Required

None — no external service configuration required. KSEI (`web.ksei.co.id`) needs no credentials, and this plan adds no new settings fields (reuses `Settings.raw_data_dir` from plan 03-03 and `Settings.postgres_dsn` from plan 03-04).

## Next Phase Readiness
- `engine/etl/ownership.py`'s `run_for_month`/`backfill` are ready for a scheduling wrapper (Phase 6/7's daily-brief pipeline) to invoke directly, or for `uv run python -m engine.etl.ownership` to run standalone/cron.
- Phase 8's `get_ownership` MCP tool and Phase 9's flow analyst can read the `ownership` table directly once a live Postgres is provisioned and this job has run — no code changes needed on their side beyond a `SELECT` against `(ticker, period)`.
- All acceptance-criteria greps (`MAX_MEMBER_BYTES`, `file_size`, `total_mismatch`, `positional`, `no_file_for_month`, `missing_tickers`, `conflict_key=("ticker", "period")`) confirmed present; `uv run python -m engine.etl.ownership --help` exits 0; `git status --porcelain` and `engine/checks/repo_hygiene.py` (GOV-02) both clean of `.zip` artifacts after the full test run.
- No blockers for downstream Wave 3/4 plans. Live integration testing against a real Postgres + a real KSEI download was not performed this session (offline/fixture-based only, per the plan's own test design) — first real end-to-end run should happen once `docker compose up -d postgres` is exercised for this table specifically.

---
*Phase: 03-market-data-ingestion*
*Completed: 2026-08-15*

## Self-Check: PASSED

All created files (`engine/etl/ownership.py`, `engine/tests/test_ownership_etl.py`,
`.planning/phases/03-market-data-ingestion/03-09-SUMMARY.md`) confirmed present on disk. Both
task commit hashes (`8e552c6`, `4d53a05`) confirmed present in `git log --oneline --all`. Full
verification suite re-confirmed clean: `uv run pytest engine/tests/test_ownership_etl.py -q`
(26 passed), `uv run pytest engine/tests/ -q` (all green except the pre-existing, unrelated
`test_main_resume_skips_already_ok_dates` failure logged in `deferred-items.md`), `uv run ruff
check engine/` (all checks passed), `uv run mypy` (63 source files, no issues), `uv run python
-m engine.etl.ownership --help` (exit 0), `engine/checks/repo_hygiene.py` (GOV-02 clean).

## Addendum: retroactive fix, 2026-08-16

Discovered by an independent code-review pass over the whole phase after 03-15's live
backfill, and fixed in `b7a8857`: `_default_start_end` subtracted 60 months before its
`divmod` instead of 59, producing a 61-month default backfill window instead of the
documented "60 months back through the current month" (today=2026-08-16 gave
start=2021-08 instead of 2021-09). Inconsistent with `engine/etl/ihsg.py`'s already-correct
sibling formula, `_shift_month(end, -(DEFAULT_BACKFILL_MONTHS - 1))`, which this now mirrors.
`_default_start_end` had no test coverage at all before this fix; a regression test now
asserts the window spans exactly 60 months. See `03-15-SUMMARY.md` for the fuller account.
