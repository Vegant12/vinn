---
phase: 03-market-data-ingestion
plan: 15
subsystem: infra
tags: [postgres, etl, backfill, idx, resumability]

requires:
  - phase: 03-market-data-ingestion
    provides: all nine per-source ETL modules (ohlcv_flow, ihsg, ticker_flags, announcements, ownership, macro, financials, corporate_actions, reconcile), each independently resumable via etl_run_log
provides:
  - scripts/backfill_phase3.py -- single resumable command running every Phase 3 ETL stage in dependency order, plus a coverage report against the trading_days oracle
  - RUNBOOK.md operating procedure and Known Data Gaps register
  - A live-populated database: 5 years OHLCV/flow/flags/ownership/macro for 7 tracked tickers, financials, corporate actions (incl. 2 manually-entered pre-retention rights issues), 116 real announcements
  - Two retroactive fixes to engine/etl/announcements.py (03-08) that were blocking DATA-14 in production
affects: [phase-04-indicators, phase-05-triggers]

tech-stack:
  added: []
  patterns:
    - "Live-backfill-as-integration-test: running the real orchestrator against production data surfaced two defects (lang param, pengumuman nesting) that offline unit tests, built against hand-constructed fixtures, could not catch. No fixture on disk was ever derived from a captured real response for this endpoint."
    - "already_done() gates strictly on status='OK' -- PARTIAL/STALE rows auto-retry on the next invocation with no manual reset needed, except genuinely terminal below-retention-floor STALE rows which correctly re-mark STALE every time (by design, not a bug)."

key-files:
  created:
    - scripts/backfill_phase3.py
    - engine/tests/test_backfill_phase3.py
    - engine/tests/test_phase3_coverage.py
  modified:
    - RUNBOOK.md
    - engine/etl/announcements.py
    - engine/tests/test_announcements_etl.py
    - scripts/capture_phase3_fixtures.py

key-decisions:
  - "GetAnnouncement's real Reply shape nests everything except attachments under a pengumuman sub-object -- confirmed via a live diagnostic fetch during this plan's Task 3, not assumed."
  - "lang=en is the only tested language parameter (03-RESEARCH.md); lang=id was an untested transcription error in 03-08-PLAN.md's <interfaces> spec."
  - "corporate_actions.py's rights-issue cross-check needed no code fix -- it reads from the announcements table, which was simply empty. Rerunning it after the announcements fix was sufficient."

patterns-established:
  - "Structural gap vs failure: STAGE TALLY intentionally reports PARTIAL whenever any window is STALE, even a permanent by-design below-retention-floor STALE -- never let an aggregate label imply full coverage when a structural gap exists (T-03-71)."

requirements-completed: [DATA-01, DATA-16, DATA-17]

duration: multi-session (Tasks 1-2 autonomous; Task 3 spanned an operator-run live backfill, a bug hunt, two fix-and-rerun cycles)
completed: 2026-08-16
---

# Phase 3: Market Data Ingestion Summary

**`scripts/backfill_phase3.py` orchestrator ran the real five-year backfill against production IDX/BI/KSEI/yfinance data, surfacing and fixing two real defects in `engine/etl/announcements.py` that had shipped silently broken since 03-08**

## Performance

- **Tasks:** 3/3 (Task 1: orchestrator + coverage report; Task 2: RUNBOOK + gap register; Task 3: live backfill, verified)
- **Files modified:** 7 (3 created for 03-15 itself, 4 touched fixing the announcements defect)

## Accomplishments

- `scripts/backfill_phase3.py` runs all nine ETL stages in dependency order (`ihsg` → `ohlcv_flow`/`announcements` → `ticker_flags`/`ownership`/`macro`/`financials`/`corporate_actions` → `reconcile`), resumable via each module's own `etl_run_log` gate, survives a dead feed without killing independent stages, prints a coverage report against the `trading_days` oracle.
- `RUNBOOK.md` documents the full operating procedure plus a "Known data gaps (Phase 3)" register.
- The operator ran the real backfill on their own machine (per Phase 2's Spike 1 finding — this sandbox is not the validated egress host). Final coverage: 5 years OHLCV/flow/ticker_flags for all 7 tracked tickers with **zero missing trading days**; ownership, macro (BI rate + USD/IDR), and financials all populated; corporate actions include the two manually-entered pre-retention rights issues (BBRI 2021, PANI 2022) plus real dividends/splits picked up automatically.
- **Found and fixed two real production defects in `engine/etl/announcements.py`** during Task 3's live-data verification (see Issues Encountered) — DATA-14 went from 0 real rows to 116 correctly-parsed rows across all 7 tickers, spot-checked against real IDX disclosure titles/dates.
- Reran `corporate_actions` after the fix; its automated rights-issue cross-check (D-06) is now actually functional against real announcement data for the first time — it correctly did *not* flag PANI's June 2026 "Capital Increase without Preemptive Rights" (a private placement, not HMETD) as a rights-issue candidate, and no ambiguous candidates landed in `ledger/pending_corporate_actions.jsonl`.

## Task Commits

1. **Task 1: scripts/backfill_phase3.py — ordered orchestrator and coverage report** - `3778914` (feat)
2. **Task 2: RUNBOOK operating procedure and the declared data-gap register** - `6edebd6` (docs)
3. **Task 3 (live run + defect fixes):**
   - `4faf8e3` (fix) — `lang=id` → `lang=en`, the value 03-RESEARCH.md actually live-tested
   - `2ec0685` (fix) — unwrap the `pengumuman` sub-object; real root cause of the empty `announcements` table; rewrote `test_announcements_etl.py`'s fixture to match the real nested shape
   - addendum note appended to `03-08-SUMMARY.md` documenting the retroactive correction

## Files Created/Modified

- `scripts/backfill_phase3.py` — 9-stage resumable orchestrator, `STAGES`/`run_stage`/`coverage_report`/`main`
- `engine/tests/test_backfill_phase3.py`, `engine/tests/test_phase3_coverage.py` — offline unit tests + 8 live-DB coverage assertions (skip cleanly without `--run-integration`)
- `RUNBOOK.md` — operating procedure, Known Data Gaps register
- `engine/etl/announcements.py` — `lang=en` fix; `to_announcement_rows()`/`_fallback_url()` now correctly unwrap `pengumuman`
- `engine/tests/test_announcements_etl.py` — `_reply()` fixture rewritten to the real nested shape; added a "missing `pengumuman`" coverage case
- `scripts/capture_phase3_fixtures.py` — same `lang=id`→`lang=en` fix in `_announcement_search_path` (its `step_ca_ratio` already unwrapped `pengumuman` correctly, unlike `announcements.py`)

## Decisions Made

- Merged Tasks 1–2's worktree into `main` immediately rather than holding it pending Task 3, since Task 3 required a genuinely multi-hour real-world action (the live backfill) that could span sessions — not something to leave uncommitted in a worktree.
- Diagnosed the announcements defect via a live raw-fetch diagnostic (bypassing the module entirely) rather than guessing from code review alone, after the `lang` fix alone didn't produce real rows. This caught the actual root cause (`pengumuman` nesting) that static analysis of the retry/pagination/dedup logic had missed.
- Did not touch `ticker_flags.py` — its row counts (1826/ticker) were healthy throughout and derive primarily from `ListingBoard`, not from parsing `announcements` content directly, so it wasn't meaningfully affected by the same bug.

## Deviations from Plan

### Auto-fixed Issues

**1. [Correctness — DATA-14 was non-functional] `lang=id` → `lang=en` in `GetAnnouncement` requests**
- **Found during:** Task 3 live backfill verification (coverage report showed `announcements: rows=0` despite 3+ years of history for 7 tickers)
- **Issue:** `03-08-PLAN.md`'s `<interfaces>` spec transcribed `lang=en` (the value `03-RESEARCH.md` actually live-tested against the retention-floor bisection) as `lang=id`, which was never tested
- **Fix:** Changed the query parameter; same fix applied to `scripts/capture_phase3_fixtures.py`'s parallel announcement path
- **Files modified:** `engine/etl/announcements.py`, `scripts/capture_phase3_fixtures.py`
- **Verification:** No test asserted on the `lang` value; full suite stayed green
- **Committed in:** `4faf8e3`

**2. [Correctness — the real root cause] `to_announcement_rows()` read fields off the wrong nesting level**
- **Found during:** Task 3, after the `lang` fix alone still produced `rows=0` on rerun — a live diagnostic fetch showed every real Reply nests `JudulPengumuman`/`TglPengumuman`/`Kode_Emiten`/`JenisPengumuman`/`NoPengumuman` under a `pengumuman` sub-object, with only `attachments` at the top level
- **Issue:** Every record silently failed the "missing title" guard and was dropped — 100% data loss, regardless of language, since the first version of this code shipped in 03-08
- **Fix:** Unwrap `record.get("pengumuman")` before extracting fields; `_fallback_url()` now takes the `pengumuman` mapping directly
- **Files modified:** `engine/etl/announcements.py`, `engine/tests/test_announcements_etl.py` (fixture helper rewritten to the real shape; added a no-`pengumuman` coverage case)
- **Verification:** Reran the live backfill after the fix — 116 real rows landed across all 7 tickers; spot-checked titles ("Monthly Report of Securities Holders Registration", "Capital Increase without Preemptive Rights", etc.), dates, and tickers against what's plausible for real IDX-listed companies. `uv run pytest engine/tests/test_announcements_etl.py -q` — 24/24 pass. `mypy`/`ruff` clean.
- **Committed in:** `2ec0685`

---

**Total deviations:** 2 auto-fixed (both correctness fixes to already-merged Phase 3 code, discovered only because Task 3 required running against real production data rather than offline fixtures)
**Impact on plan:** Both fixes were necessary — DATA-14 and D-06's automated rights-issue cross-check were silently non-functional without them. No scope creep beyond the two files each fix actually touched.

## Issues Encountered

- The operator's first live backfill run (all 9 stages) completed with a plausible-looking coverage report except `announcements: rows=0` — implausible for 7 tickers including BBCA/BBRI over 3+ years, but not an obvious crash or error either. Diagnosing it required: inspecting `etl_run_log` status/detail breakdowns, comparing the plan's `<interfaces>` spec against `03-RESEARCH.md`'s actual live-tested URL, and finally a live one-off diagnostic fetch to see the real response shape directly, since this sandbox cannot reach IDX or the operator's database itself.
- A `--force`-equivalent for single-stage reruns doesn't exist as a CLI flag on `backfill_phase3.py`; worked around it by having the operator `DELETE FROM etl_run_log WHERE source='announcements'` directly, then relying on `already_done()`'s OK-only semantics so the second fix's rerun needed no further manual reset.
- 30 of 61 announcement windows hit `http_error` (non-retriable HTTP 4xx/5xx) on the run immediately following the first 9-stage backfill — most likely Cloudflare pushing back after a large burst of requests in quick succession. A short pause before the retry resolved it; no code change was needed for that part.

## User Setup Required

None beyond what RUNBOOK.md already documents for running the backfill itself (`.env`, Docker Postgres, `infra/schema.sql`).

## Next Phase Readiness

- **Phase 3 is complete.** All 15 plans merged, live database populated and spot-verified against real IDX data, `scripts/backfill_phase3.py --coverage-only` is the durable way to re-check state going forward.
- **Open item carried into Phase 4:** IND-05's corporate-action replay gate needs at least 3 real historical rights issues to test against. This phase delivers 2 (BBRI 2021, PANI 2022), both pre-retention and manually entered. The live backfill's automated cross-check (now functional) did not surface a third post-2023-07 rights issue for any of the 7 tracked tickers — PANI's 2026 capital increase is a private placement, not HMETD. Phase 4 either needs a third operator-identified historical case, or the gate's threshold needs revisiting.
- **Worth a second look before Phase 4 fully trusts corporate_actions data:** this plan's fix means D-06's cross-check ran against real announcement data for the first time ever, on the same day this summary was written. It found nothing new to flag, which is a reasonable outcome but has exactly one data point of confidence behind it.

---
*Phase: 03-market-data-ingestion*
*Completed: 2026-08-16*
