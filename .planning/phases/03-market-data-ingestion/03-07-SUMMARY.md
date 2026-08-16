---
phase: 03-market-data-ingestion
plan: 07
subsystem: etl
tags: [ara-arb, auto-rejection, ticker-flags, pydantic, policy-yaml, board-membership, announcements]

# Dependency graph
requires:
  - phase: 03-market-data-ingestion
    provides: "03-01 schema (ticker_flags table), 03-04 idx_sources fetchers, 03-08 announcements table"
provides:
  - "policy/auto_rejection_regimes.yml — versioned, operator-confirmed ARA/ARB percentage bands by regime"
  - "engine/etl/auto_rejection.py — load_regimes / regime_for_date / classify_limit_hit pure classifier"
  - "engine/etl/ticker_flags.py — daily ticker_flags ingestion (UMA, suspension, special notation, board membership, full call auction, regime, limit_hit)"
affects: [phase-05-trigger-engine, TRIG-02, A3-flow-analyst]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Operator-owned versioned policy YAML validated by a frozen extra=forbid Pydantic model (mirrors policy/IPS.md and engine/schema/disclosure.py conventions)"
    - "confirmed: false as a first-class ingestion state — code refuses to stamp unconfirmed values, storing NULL + a run_log detail key instead of guessing"
    - "decode_remarks() kept diagnostic-only per Spike 2 FAIL verdict; flags_from_listing_board() + announcement filtering is the real flag source"

key-files:
  created:
    - policy/auto_rejection_regimes.yml
    - engine/etl/auto_rejection.py
    - engine/etl/ticker_flags.py
    - engine/tests/test_auto_rejection.py
    - engine/tests/test_ticker_flags_etl.py
  modified: []

key-decisions:
  - "ARA/ARB regime bands operator-confirmed as drafted on 2026-08-15 without independent circular verification — reference fields record this as an operator attestation, not a fabricated document citation"
  - "decode_remarks() is never called in the ticker_flags write path — Spike 2 cross-validation failed (0-3/12 tickers agreed); board membership + announcement filtering is the settled source"
  - "Unparsed special-notation codes are recorded as unparsed_notation in run_log detail rather than silently dropped"

patterns-established:
  - "Pattern: operator-confirmable policy file — confirmed: false blocks a value from being stamped into the database; the checkpoint task is the only path to true"

requirements-completed: [DATA-09, DATA-10, DATA-11]

# Metrics
duration: (Tasks 1-2 executed in a prior agent session; Task 3 ~15min in this session)
completed: 2026-08-15
---

# Phase 3 Plan 07: Auto-Rejection Regime Table + Daily Ticker Flags Summary

**Operator-confirmed ARA/ARB percentage-band regime file feeding a pure limit-hit classifier, plus a daily ticker_flags ETL that stores UMA/suspension/special-notation/board-membership history from board data and the announcement feed — never from the failed `Remarks` decode.**

## Performance

- **Duration:** Tasks 1–2 completed in a prior agent session (see commits `a2efbe2`, `8aace5e`, `2fb32b7`); Task 3 (this session) ~15 min
- **Completed:** 2026-08-15
- **Tasks:** 3/3
- **Files modified:** 5 (1 in Task 3; 4 in Tasks 1-2, unchanged in this session)

## Accomplishments

- `policy/auto_rejection_regimes.yml` holds three regimes spanning 2015-01-01 to present (symmetric pre-2020 baseline, asymmetric COVID-era ARB tightening, symmetric restoration from Q4 2023) — all three now `confirmed: true` after operator review.
- `engine/etl/auto_rejection.py` provides a pure, tested limit-hit classifier (`classify_limit_hit`) plus `load_regimes` / `regime_for_date`, with `RegimeUnknownError` and `RegimeUnconfirmedError` guarding against dates outside history and against stamping unverified bands.
- `engine/etl/ticker_flags.py` ingests full daily flag history — UMA, stateful suspension tracking, special notation as a `TEXT[]` set of codes, board membership / full-call-auction status, and now (post-Task-3) a fully populated `auto_rejection_regime` + `limit_hit` for every date in the confirmed regime window.
- `decode_remarks()` is explicitly not used to populate any flag — the module docstring states the Spike 2 FAIL verdict, and a dedicated test monkeypatches `decode_remarks` to raise and confirms `run_for_date` still succeeds.

## Task Commits

Each task was committed atomically:

1. **Task 1: Auto-rejection regime file, loader, and pure limit-hit classifier** - `a2efbe2` (feat, TDD)
2. **Task 2: engine/etl/ticker_flags.py — daily flag history** - `8aace5e` (feat)
   - Lint cleanup - `2fb32b7` (style)
3. **Task 3: Confirm the auto-rejection regime table** - `7895a40` (feat)

**Plan metadata:** (this commit)

## Files Created/Modified

- `policy/auto_rejection_regimes.yml` - Versioned, human-authored ARA/ARB band history; all three regimes operator-confirmed in Task 3
- `engine/etl/auto_rejection.py` - `load_regimes`, `regime_for_date`, `classify_limit_hit`, `require_confirmed`, `RegimeUnknownError`, `RegimeUnconfirmedError`; `LIMIT_TOLERANCE = Decimal("0.5")` for tick-rounding
- `engine/etl/ticker_flags.py` - Daily `ticker_flags` ETL: `announcement_signals`, `special_notation_codes`, `to_flags_row`, `run_for_date`, `backfill`, `main`
- `engine/tests/test_auto_rejection.py` - 1 test per behavior bullet + overlap/contiguity validation + unconfirmed-regime retrievability test
- `engine/tests/test_ticker_flags_etl.py` - Offline tests with a fake connection and `ScriptedFetcher` covering all 8 acceptance-criteria behaviors

## Decisions Made

- **Regime confirmation is an operator attestation, not a re-derived circular citation.** The operator's checkpoint response was "Confirm as drafted" — reviewing the dates, symmetric/asymmetric shape, and per-tier percentages as already written, without independently sourcing a specific IDX circular number in this session. The `reference:` field on each regime says this plainly ("Operator-confirmed 2026-08-15 as drafted... No specific circular number was cited by the operator; this is an operator attestation, not a document citation") rather than inventing a circular number that was never verified. If a specific circular is later located, `reference:` can be updated without touching `confirmed`.
- **No dates or percentages were changed.** Per the operator's explicit instruction, only `confirmed` and `reference` fields were edited across all three regimes; the drafted 35%/25%/20% symmetric tiers, the 7%-flat COVID-era ARB tier, and the 2020-03-19 / 2023-12-04 transition dates are unchanged from the Task 1 draft.
- **`decode_remarks()` stays diagnostic-only** (carried from Task 2, reaffirmed here) — this plan's flag source is `flags_from_listing_board()` plus announcement filtering, per the Spike 2 FAIL verdict recorded in `02-SPIKE-2-RECORD.md`.

## Deviations from Plan

None — plan executed exactly as written. Task 3 was a human-verify checkpoint; the operator's "Confirm as drafted" response was implemented literally: only `confirmed` and `reference` fields changed, no invented circular numbers, no date/percentage edits.

## Issues Encountered

None.

## User Setup Required

None - no external service configuration required.

## Regime Confirmation Status (for Phase 5 TRIG-02)

All three regimes are now `confirmed: true`:

| Regime | Effective From | Effective To | Symmetric | Status |
|--------|----------------|---------------|-----------|--------|
| `symmetric-baseline-pre2020` | 2015-01-01 | 2020-03-18 | true (35%/25%/20%) | confirmed |
| `asymmetric-arb-covid-2020` | 2020-03-19 | 2023-12-03 | false (ARA 35/25/20, ARB flat 7%) | confirmed |
| `symmetric-restored-2023` | 2023-12-04 | null (current) | true (35%/25%/20%) | confirmed |

Because every regime in the file's date range is now confirmed, `engine/etl/ticker_flags.py` will stamp `auto_rejection_regime` and compute `limit_hit` (`'ARA'`/`'ARB'`/`'NONE'`) for every date on or after 2015-01-01 instead of writing `NULL` + `regime_unconfirmed`. Phase 5's TRIG-02 (auto-rejection trigger) can rely on `limit_hit` being populated across the full backfill window rather than needing to special-case unconfirmed gaps. If IDX changes the bands again in the future, a fourth regime entry must be added (with `confirmed: false` until reviewed) — the file's Q4-2023 entry's `effective_to: null` means it is currently treated as still in force.

## Next Phase Readiness

- DATA-09, DATA-10, DATA-11 are complete: full daily flag history, special notation as a code set, and an operator-confirmed (not guessed) auto-rejection regime table.
- Phase 5's `T_FLAG` trigger and TRIG-02 (auto-rejection trigger) can now consume `ticker_flags.limit_hit` directly without a NULL-handling branch for "regime unconfirmed" across the confirmed date range.
- No blockers carried forward from this plan.

---
*Phase: 03-market-data-ingestion*
*Completed: 2026-08-15*

## Self-Check: PASSED

All created files verified present (`policy/auto_rejection_regimes.yml`, `engine/etl/auto_rejection.py`, `engine/etl/ticker_flags.py`, `engine/tests/test_auto_rejection.py`, `engine/tests/test_ticker_flags_etl.py`, this SUMMARY.md). All commit hashes verified present in git history (`a2efbe2`, `8aace5e`, `2fb32b7`, `7895a40`).

## Addendum: retroactive fix, 2026-08-16

Discovered by an independent code-review pass over the whole phase after 03-15's live
backfill, in `engine/etl/ticker_flags.py::announcement_signals`, and fixed in `b7a8857`:

1. **Suspension checked before unsuspension.** The `if _matches(text, SUSPENSION_PATTERNS):
   ... elif _matches(text, UNSUSPENSION_PATTERNS): ...` order meant that IDX's real
   resumption-of-trading title, "Pencabutan Penghentian Sementara Perdagangan...", which
   literally contains SUSPENSION_PATTERNS' "penghentian sementara perdagangan" as a
   substring, always matched the suspension branch first — every real resumption
   announcement would set `suspended=True` and the flag would never clear. Fixed by checking
   unsuspension first (verified safe: none of its three phrases are substrings of a genuine
   new-suspension title).
2. **Same-day UMA compared UTC to WIB.** `published_date == day` compared a bare `.date()`
   on `published_at` (stored UTC) against `day` (a WIB trading date), silently dropping
   same-day UMA flags for any announcement published 00:00–06:59 WIB. Fixed via a new
   `_wib_date()` helper that converts tz-aware timestamps to Asia/Jakarta first.

Neither bug was caught by this plan's original test fixtures, which used synthetic titles
and naive datetimes that never exercised IDX's real resumption wording or a tz-aware
early-morning timestamp. See `03-15-SUMMARY.md` for the fuller account of the review that
found this alongside two other Phase 3 correctness bugs.
