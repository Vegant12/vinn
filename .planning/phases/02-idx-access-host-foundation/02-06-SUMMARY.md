---
phase: 02-idx-access-host-foundation
plan: 06
subsystem: data
tags: [curl_cffi, remarks-decode, idx-notasi-khusus, spike-2, listing-board-fallback]

# Dependency graph
requires:
  - phase: 02-05
    provides: CurlCffiFetcher, fetch_with_retry, pace, NOTASI_KHUSUS_PATH, STOCK_SUMMARY_PATH/REFERER (the warmed Fetcher abstraction Spike 2 reuses)
provides:
  - "engine/ingest/remarks.py: decode_remarks (total, pure Remarks decoder) and flags_from_listing_board (the Spike-2-FAIL fallback, working code)"
  - "scripts/spike_remarks_decode.py: Spike 2 cross-validation harness, run live 2026-08-11"
  - "Spike 2 verdict: FAIL, recorded with full evidence for 02-07 Task 1 to transcribe into 02-SPIKE-2-RECORD.md"
  - "Phase 3 flag-source decision locked: ListingBoard=='Watchlist' (flags_from_listing_board) + GetAnnouncement filtering on JenisPengumuman/PerihalPengumuman for UMA/suspension"
affects: [phase-03-data-plane, DATA-09, DATA-10, T_FLAG]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Spike verdicts are operator-judged, not pytest-asserted: automated harness produces evidence (comparison table + structural probe), a human reads the live official page in a browser and renders VERDICT"
    - "A byte-presence heuristic (on_notasi_page, regex ticker search in raw HTML) is not a substitute for a rendered-page comparison when the target page is a JS-rendered SPA"

key-files:
  created:
    - .planning/phases/02-idx-access-host-foundation/spike2-comparison.md
    - engine/tests/fixtures/notasi_khusus_page.html
  modified: []

key-decisions:
  - "Spike 2 verdict is FAIL: decode_remarks's 17-letter SPECIAL_NOTATION_CODES hypothesis does not reliably match what the official notasi khusus page displays per ticker -- roughly 0-3 of 12 tickers had fully accurate decoded codes, the large majority disagreed (missing tickers not actually on the page despite on_notasi_page=YES, and/or extra decoded codes beyond what the page shows)."
  - "Phase 3's flag source is confirmed as the fallback: ListingBoard == 'Watchlist' (flags_from_listing_board, already implemented in engine/ingest/remarks.py) plus GetAnnouncement filtering on JenisPengumuman/PerihalPengumuman for UMA and suspension. This is Phase 3 scope, not Phase 2's -- nothing new was written in this plan, the point is the decision is locked and no longer open."
  - "The on_notasi_page column in spike2-comparison.md cannot be trusted as an agreement signal: it is a byte-presence heuristic (does the ticker's 4-letter code appear anywhere in the raw HTML the Fetcher pulled), and it reported YES for all 12 tickers regardless of whether the decoded letters actually matched. The structural probe (notasi_table_count: 0, notasi_tr_count: 0) strongly suggests the official page is a JS-rendered SPA whose real notation display never lands in the raw HTML curl_cffi fetched -- the ticker code text is likely present only in embedded hydration JSON, which is presence-only evidence, not agreement evidence. Only the operator's own browser-rendered comparison could judge agreement, exactly as the plan anticipated."

patterns-established:
  - "Pattern: cross-validate a decode hypothesis against a live-fetched official source page via a harness that surfaces raw structural facts (byte length, table/tr counts) alongside the decode comparison, so a false-positive presence heuristic (on_notasi_page) does not get mistaken for the actual judged agreement signal."

requirements-completed: [ACCESS-01, ACCESS-03]

# Metrics
duration: 15min
completed: 2026-08-11
---

# Phase 02 Plan 06: Remarks Decoder, ListingBoard Fallback, and Spike 2 (FAIL) Summary

**IDX `Remarks` notation decoder built and cross-validated live against the official notasi khusus page — verdict FAIL; Phase 3's flag source is locked to the `ListingBoard=="Watchlist"` + announcement-filtering fallback, which was built unconditionally in this same plan and needs no new code.**

## Performance

- **Duration:** ~15 min (this task only; Tasks 1-2 were executed and committed in a prior session)
- **Started:** 2026-08-11 (Task 3 continuation)
- **Completed:** 2026-08-11
- **Tasks:** 3 (Tasks 1-2 committed previously as e7a1a8e, f1e3a0d; Task 3 — the checkpoint — completed in this session)
- **Files modified:** 2 (both newly created evidence files)

## Accomplishments

- `engine/ingest/remarks.py` (Task 1, prior commit e7a1a8e): total, pure `decode_remarks` function and `flags_from_listing_board` fallback, both fully tested against the real captured `GetStockSummary` payload from plan 02-05.
- `scripts/spike_remarks_decode.py` (Task 2, prior commit f1e3a0d): Spike 2 cross-validation harness built on the plan 02-03/02-05 `Fetcher` abstraction.
- **Task 3 (this session):** operator ran the harness live (`uv run python scripts/spike_remarks_decode.py --limit 12`) from their own machine, judged agreement against the official page in a browser, and reported **VERDICT: FAIL**. Evidence files committed. Fallback confirmed as Phase 3's flag source.

## Task Commits

1. **Task 1: Remarks decoder and the ListingBoard fallback** — `e7a1a8e` (feat) — completed in a prior session, not part of this execution.
2. **Task 2: Spike 2 cross-validation harness** — `f1e3a0d` (feat) — completed in a prior session, not part of this execution.
3. **Task 3: OPERATOR RUNS SPIKE 2 (checkpoint)** — `ddad167` (docs) — this session: committed the two live evidence files generated by the operator's run.

**Plan metadata:** (this SUMMARY's own commit, made immediately after this file)

## Files Created/Modified

- `.planning/phases/02-idx-access-host-foundation/spike2-comparison.md` — the 12-row live comparison table generated by `scripts/spike_remarks_decode.py --limit 12`, run 2026-08-11T06:41:37Z from `egress_label=operator-macbook-home`. `notasi_fetch_outcome=ok`, `notasi_page_bytes=264011`. Contains the seven-column table (ticker, remarks_raw, decoded_codes, unmapped, listing_board, board_flags, on_notasi_page) for ANTM, HKMU, ICBP, UNTR, BOSS, BUMI, COWL, DEAL, ETWA, INDF, LMAS, MTRA.
- `engine/tests/fixtures/notasi_khusus_page.html` — the captured official notasi khusus page body, 200000 bytes (truncated to `NOTASI_FIXTURE_MAX_CHARS = 300_000`; the underlying fetch was 264011 bytes but the redaction/truncation pipeline wrote 200000 bytes to disk), well under the 1 MiB GOV-02 cap. `grep -c 'cf_clearance=\|__cf_bm='` returns 0 — no Cloudflare tokens present in this fetch, nothing needed redacting.

## Decisions Made

**1. Spike 2 verdict: FAIL.**

The operator ran the harness live, then opened `https://www.idx.co.id/id/perusahaan-tercatat/notasi-khusus` in a normal browser and manually compared each of the 12 tickers in `spike2-comparison.md` against what the official page actually shows. Findings, carried verbatim from the operator's report:

- Some tickers in the comparison table do **not appear on the official notasi khusus page at all**, despite the automated `on_notasi_page` column reporting `YES` for all 12 tickers. That column only reflects whether the ticker's 4-letter code was found somewhere in the raw page bytes — **not** that the decoded codes match what the page displays for that ticker. See the `on_notasi_page` caveat below for why this diverged.
- Some tickers had **extra decoded codes** beyond what the official page shows for them — the 17-letter `SPECIAL_NOTATION_CODES` hypothesis over-decodes, flagging codes as present when the official page does not show them for that company.
- Some tickers **were accurate** (decode matched the page).
- **Roughly 0-3 of the 12 tickers had fully accurate/matching decoded codes** — the large majority disagreed in some way (missing-from-page and/or extra-codes).
- No specific individual ticker-by-ticker or letter-by-letter breakdown beyond the above was provided by the operator (the report characterizes the disagreement pattern class-by-class — missing tickers, extra codes — rather than naming every discordant ticker/letter pair). **02-07 Task 1 should transcribe this at the same level of granularity: the pattern classes (missing-from-page, extra-codes) and the 0-3/12 accuracy estimate, not invented per-ticker detail that was not reported.**

Per the plan's Task 3 pass/fail bar (`.planning/research/SUMMARY.md` Part 5): PASS requires the decoded letters to agree for all twelve tickers AND no unaccounted-for letters in `unmapped`. The operator's judgment — disagreement for the majority of tickers, both missing and extra codes — is unambiguously a FAIL under that bar.

**2. The `on_notasi_page` caveat — why the automated column could not be trusted as the agreement signal.**

The harness's structural probe of the notasi khusus page recorded in `spike2-comparison.md`'s metadata block: `notasi_table_count: 0`, `notasi_tr_count: 0`. Zero `<table>` and zero `<tr>` elements in a page whose entire purpose is to display a notation table strongly indicates the page is a **JS-rendered SPA** whose actual notation display is not present in the raw HTML `curl_cffi` fetched (a client-side-rendering page, consistent with `02-RESEARCH.md` Open Question 2, which flagged the page's HTML structure as unknown and something that "must be inspected, not assumed" before Spike 2 execution).

This explains the divergence directly: `tickers_on_page()` (the `on_notasi_page` computation) is a regex-and-intersection byte-presence heuristic — `set(re.findall(r"\b[A-Z]{4}\b", page_text)) & known_codes` — that reports `YES` if the ticker's 4-letter code appears **anywhere** in the raw response bytes. On a hydration-based SPA, the ticker code text can appear inside embedded hydration JSON (e.g. a full company list shipped to the client for search/filter UI) without that being evidence the page's *rendered notation display* shows any particular code for that ticker, or shows the ticker under the notasi khusus list at all. That is exactly why `on_notasi_page` reported `YES` for all 12 tickers uniformly, regardless of whether the decode was actually correct — it was answering "is this ticker's text present somewhere in the payload," not "does the page currently list this ticker under this notation." Only the operator's own browser-rendered reading of the page — where the SPA's JS actually executes and renders the real table — could judge true agreement, exactly as the plan's `<what-built>` block anticipated: *"What cannot be automated is judging agreement."*

**3. Fallback confirmed as Phase 3's flag source (operator explicitly confirmed, per the plan's Task 3 requirement).**

On FAIL, the plan requires explicit operator confirmation of the fallback before the plan can finish. The operator's report states this directly: **"Fallback confirmed: YES — Phase 3 will use `ListingBoard == 'Watchlist'` (already implemented as `flags_from_listing_board` in `engine/ingest/remarks.py`) plus `GetAnnouncement` filtering on `JenisPengumuman`/`PerihalPengumuman` for UMA/suspension, as the flag source."**

`flags_from_listing_board` is not hypothetical — it was built unconditionally in Task 1 (commit `e7a1a8e`) precisely so that a FAIL verdict here requires zero new implementation. `decode_remarks` is not discarded either: it remains available (with its `unmapped` field surfacing anything the 17-letter hypothesis cannot explain) as a secondary/exploratory signal, but it is **not** the authoritative flag source for Phase 3 — the `ListingBoard` + announcement-filtering combination is.

The announcement-filtering half (`GetAnnouncement` filtering on `JenisPengumuman`/`PerihalPengumuman` for UMA and suspension) is explicitly **Phase 3 work, not this phase's** — nothing new needs to be written in Phase 2; the point of this plan is that the decision itself is now locked rather than open, satisfying roadmap success criterion 2 ("either way the flag story for Phase 3 is settled, not open").

## Deviations from Plan

None — plan executed exactly as written. Task 3 is a `checkpoint:human-action` gate; the operator ran the harness live and reported the verdict per the plan's `<resume-signal>` spec. This SUMMARY carries that verdict, the evidence, and the fallback confirmation forward per the plan's Task 3 `<action>` instruction, so that plan 02-07 Task 1 can write `02-SPIKE-2-RECORD.md` without re-deriving or re-asking the operator anything.

## Issues Encountered

None. The evidence files were already sitting untracked in the working tree (generated by the operator's live run) and were committed as-is; the pre-commit `end-of-file-fixer` hook made one whitespace-only normalization to `notasi_khusus_page.html` (added a trailing newline) on the first commit attempt, which was re-staged and included in the successful commit.

## Acceptance Criteria Check (from the plan's Task 3)

- The operator reported a verdict of exactly `FAIL`. ✓
- `spike2-comparison.md` exists and contains 12 table data rows (matches `candidate_count: 12`, `requested_limit: 12` in its own metadata). ✓
- `notasi_khusus_page.html` exists and is 200000 bytes, under the 1048576-byte GOV-02 cap. ✓
- `grep -cE '__cf_bm=[^R]|cf_clearance=[^R]' engine/tests/fixtures/notasi_khusus_page.html` returns 0. ✓ (verified directly: `grep -c 'cf_clearance=\|__cf_bm='` also returns 0 — no tokens present at all)
- On FAIL, the operator explicitly confirmed the `ListingBoard` + announcement-filtering fallback as Phase 3's flag source. ✓

## Verification Run (this session)

- `uv run pytest -q` — **312 passed, 2 skipped**, full suite green.
- `uv run python -m engine.checks.repo_hygiene` — `GOV-02 OK: 199 tracked blobs clean.` (exit 0, no fixture exceeds 1 MiB, including the newly committed 200000-byte `notasi_khusus_page.html`).
- `gitleaks git . --no-banner --redact --exit-code 1` — `no leaks found` (exit 0), scanned across 105 commits including the two new evidence files.

## Known Stubs

None introduced by this plan. `decode_remarks` remains a total, pure function exactly as built in Task 1; its known-unreliable status against the official page (this plan's FAIL finding) is a documented empirical result, not a code stub — the function itself works as specified, it is simply not the authoritative flag source Phase 3 will use.

## Threat Flags

None. This plan introduced no new network endpoints, auth paths, or schema changes beyond what the plan's own `<threat_model>` already covers (T-02-30 through T-02-34) — Task 3 only consumed the harness Task 2 built and committed its output; no new surface was added.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- **Roadmap success criterion 2 is satisfied**: the flag story for Phase 3 is settled (FAIL + confirmed fallback), not open.
- **Plan 02-07 Task 1** can write `.planning/phases/02-idx-access-host-foundation/02-SPIKE-2-RECORD.md` directly from this SUMMARY's "Decisions Made" section — verdict (FAIL), agreement estimate (~0-3/12), disagreement pattern classes (missing-from-page tickers despite `on_notasi_page=YES`; extra decoded codes beyond the page), the `on_notasi_page`/SPA caveat, and the confirmed fallback — without needing to re-contact the operator.
- **Phase 3's DATA-09/DATA-10 and `T_FLAG` implementation** should use `flags_from_listing_board(listing_board)` (from `engine/ingest/remarks.py`, already merged) plus new `GetAnnouncement`-based UMA/suspension filtering (not yet built — Phase 3 scope) as the authoritative flag source. `decode_remarks` should not be treated as authoritative for notasi khusus codes given this plan's FAIL finding, though it remains available as a secondary signal if a future revisit narrows the hypothesis.
- No blockers for Phase 2 continuing to its remaining plans (02-07 and any others in the wave).

---
*Phase: 02-idx-access-host-foundation*
*Completed: 2026-08-11*

## Self-Check: PASSED

- FOUND: `.planning/phases/02-idx-access-host-foundation/spike2-comparison.md`
- FOUND: `engine/tests/fixtures/notasi_khusus_page.html`
- FOUND: `.planning/phases/02-idx-access-host-foundation/02-06-SUMMARY.md`
- FOUND commit: `ddad167` (evidence files)
- FOUND commit: `e7a1a8e` (Task 1)
- FOUND commit: `f1e3a0d` (Task 2)
