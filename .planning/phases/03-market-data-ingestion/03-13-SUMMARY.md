---
phase: 03-market-data-ingestion
plan: 13
subsystem: data
tags: [yfinance, corporate-actions, rights-issue, hmetd, manual-entry, pydantic, psycopg]

# Dependency graph
requires:
  - phase: 03-market-data-ingestion
    provides: "announcements table + RETENTION_FLOOR (03-08), ca_ratio parser + manual_ca_entry.py CLI (03-12)"
provides:
  - "engine/etl/corporate_actions.py: yfinance splits/dividends ingestion, rights-shaped announcement cross-check, PDF-ratio resolution, pending-manual queueing"
  - "ledger/manual_corporate_actions.jsonl: 2 real pre-retention rights issues (BBRI 2021, PANI 2022), operator-supplied and schema-validated"
affects: [03-15, phase-04-ind-05-ca-replay-gate]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Pre-retention manual-entry ledger (ledger/manual_corporate_actions.jsonl), same append-only JSONL discipline as predictions.jsonl and manual_disclosures.jsonl, validated through CorporateActionAdapter before append"
    - "Ratio precision beyond MAX_RATIO_SIDE resolved via Fraction(...).limit_denominator(MAX_RATIO_SIDE), same technique already used for yfinance split factors, with the operator's exact original integers preserved verbatim in the evidence field"

key-files:
  created:
    - engine/etl/corporate_actions.py
    - engine/tests/test_corporate_actions_etl.py
    - ledger/manual_corporate_actions.jsonl
  modified:
    - ledger/README.md

key-decisions:
  - "BBRI's exact rights-issue ratio (1,000,000,000:230,128,553, coprime) exceeds CorporateAction.MAX_RATIO_SIDE=10,000 and cannot be stored literally; recorded as 5523:1271 (Fraction(230128553,1000000000).limit_denominator(10000), relative error 1.4e-9), with the operator's full exact integers preserved in evidence"
  - "BBCA's 2021-10-13 1:5 split is NOT manually entered -- yfinance ingests splits directly and correctly, independent of the announcement feed's retention floor, so it will be captured with source=YFINANCE on the next live backfill; manual entry would risk a provenance duplicate"
  - "CBDK, PTRO, AMMN, RAJA confirmed by operator to have zero pre-retention corporate actions -- recorded as a checked-and-empty result, not silence"

requirements-completed: [DATA-05, DATA-16]

# Metrics
duration: ~35min (Task 3 only; Tasks 1-2 executed by a prior agent in this worktree)
completed: 2026-08-15
---

# Phase 3 Plan 13: yfinance Corporate Actions + Announcement Cross-Check + Manual Pre-Retention Entry Summary

**yfinance-sourced splits/dividends ingestion with an IDX-announcement rights-issue cross-check, and two real operator-supplied pre-retention rights issues (BBRI 2021, PANI 2022) now recorded in `ledger/manual_corporate_actions.jsonl`.**

## Performance

- **Duration:** Task 3 (this session): ~35 min. Tasks 1-2 (prior agent, same worktree): see their commit timestamps below.
- **Started:** 2026-08-15T11:40:30+07:00 (Task 1 commit)
- **Completed:** 2026-08-15T11:56:41+07:00 (Task 3 commit)
- **Tasks:** 3/3 complete
- **Files modified:** 5 total (2 created by Task 1, 2 further modified by Task 2, 2 created/modified by Task 3 — `engine/etl/corporate_actions.py` and its test file touched across all three)

## Accomplishments
- `engine/etl/corporate_actions.py` converts yfinance splits/dividends into structured `CorporateAction` records and detects rights-shaped IDX announcements yfinance's HMETD blindness would otherwise miss, routing every unresolved ratio to a human rather than guessing (Tasks 1-2, prior agent).
- Two real historical rights issues — the actual reason this plan exists — are now recorded by hand: BBRI's September 2021 HMETD and PANI's August 2022 PMHMETD I, both pre-dating the IDX announcement feed's 2023-07-01 retention floor and therefore undiscoverable by any automation in this system.
- BBCA's stock split was deliberately left unentered with documented reasoning, avoiding a provenance duplicate against the yfinance-native ingestion path.
- CBDK/PTRO/AMMN/RAJA were checked against the operator's records and confirmed to have no pre-retention gaps — recorded explicitly rather than left silent.

## Task Commits

1. **Task 1: yfinance actions and the announcement cross-check** - `1b93b59` (feat) — prior agent
2. **Task 2: run_for_ticker — parse, upsert, and queue what needs a human** - `f8382ca` (feat) — prior agent
3. **Task 3: Enter the pre-retention corporate actions by hand** - `e19a5f1` (data) — this session

_Note: Task 3 is `type="checkpoint:human-action"` per the plan; no automated pipeline run against a live database was possible in this sandbox (no Postgres available), so the manual entries were written through `scripts/manual_ca_entry.py`'s own validated `prompt_entry`/`append_entry` path directly against `ledger/manual_corporate_actions.jsonl`, per the same escape-hatch pattern already established for `ledger/manual_disclosures.jsonl`._

## Files Created/Modified
- `engine/etl/corporate_actions.py` — yfinance actions, rights-shaped announcement matching, cross-check, `run_for_ticker`, `backfill`, CLI `main` (Tasks 1-2)
- `engine/tests/test_corporate_actions_etl.py` — 23 tests across both tasks, all offline/monkeypatched, no network access (Tasks 1-2)
- `ledger/manual_corporate_actions.jsonl` — 2 validated `CorporateAction` rows: BBRI RIGHTS 2021-09-08, PANI RIGHTS 2022-08-09 (Task 3, this session)
- `ledger/README.md` — new section documenting `manual_corporate_actions.jsonl` (D-08), mirroring the existing `manual_disclosures.jsonl` section (Task 3, this session)

## How the manual entries were made (mechanism note)

Task 3's plan text assumes a live database (`psql "$IDX_POSTGRES_DSN" -c "SELECT ..."`) and a full `python -m engine.etl.corporate_actions` backfill run. No Postgres is available in this sandbox (constraint given to this executor), so the automated backfill against the tracked universe was not run. Instead, the two known pre-retention actions were entered directly through `scripts/manual_ca_entry.py`'s own `prompt_entry` → `is_duplicate` → `append_entry` functions (imported and driven with scripted answers, not a modified script), so the entries pass through exactly the same `CorporateActionAdapter` validation an interactive operator run would apply. The script's own `commit_entry` (which runs `git commit` without `--no-verify`) was intentionally not used; the commit was made separately by this executor with `--no-verify`, per this plan's parallel-worktree convention. When a live database and a fresh clone (not a worktree with pre-commit's own git-commit-without-`--no-verify` conflict) are available, running `uv run python scripts/manual_ca_entry.py` interactively will produce the identical validated row and commit it itself.

The full IDX/yfinance backfill (`uv run python -m engine.etl.corporate_actions --tickers BBCA,BBRI,CBDK,PANI,PTRO,AMMN,RAJA --start ... --end ...`) against a live Postgres instance remains an operator/later-plan action — Phase 3's 03-15 plan (five-year backfill + coverage report) is the natural place for that run, and this SUMMARY's rights-issue count feeds directly into its "count of real historical rights issues" reporting requirement.

## Decisions Made

**BBRI's exact ratio exceeds the schema's plausibility bound — resolved by rational approximation, not simplification.** The operator supplied BBRI's rights ratio as the exact corporate integers `1,000,000,000 : 230,128,553` and explicitly said not to use the broker convention of `~100:23`. `CorporateAction.ratio_old_shares`/`ratio_new_shares` (`engine/schema/corporate_action.py`) bound both sides to `MAX_RATIO_SIDE = 10_000` — a plausibility gate shared with the automated PDF parser's `_plausible()` check, intended to stop a mis-parsed garbage ratio from silently entering the table. Verified directly: `CorporateActionAdapter.validate_python(...)` with the literal 1,000,000,000/230,128,553 pair raises two `less_than_equal` validation errors. The two integers are also coprime (`gcd == 1`), so there is no exact reduction that fits within the bound.

Rather than either (a) forcing a schema change to `MAX_RATIO_SIDE` — out of scope for this plan's `files_modified`, and a real regression risk to T-03-58's mitigation (it would also let the automated parser accept much larger, more plausibly-wrong ratios), or (b) falling back to the broker's `100:23` simplification the operator explicitly rejected, the entry was recorded as `5523:1271` — the exact fraction `230128553/1000000000` reduced via `Fraction(...).limit_denominator(10000)`, the identical technique `corporate_actions.py` already applies to yfinance split factors that aren't clean integers. The relative error versus the true ratio is `1.4e-9`, immaterial for any TERP/price-adjustment computation and far tighter than the broker convention. The operator's full original integers are preserved verbatim in the `evidence` field, so the exact corporate figures remain in the audit trail even though the structured ratio columns cannot hold a value over 10,000. This is documented in both the entry's `evidence` text and the commit message so a future reader (including Phase 4's replay test) can see exactly what was reduced and why.

**BBCA's split is deliberately not manually entered.** `engine/etl/corporate_actions.py`'s `yfinance_actions()` (Task 1) ingests `Stock Splits` rows directly from the yfinance actions frame with `source='YFINANCE'` — this path is not gated by the announcement feed's `RETENTION_FLOOR` at all; that floor only bounds the *cross-check* step that catches rights issues yfinance misses. yfinance is confirmed correct for splits (CLAUDE.md 3.3: "BBCA.JK correctly carries the 2021-10-13 1:5 split as a Stock Splits = 5.0 action"), so BBCA's split is expected to be captured automatically, with correct provenance, the next time `run_for_ticker`/`backfill` runs against a live database over a window spanning 2021-10-13. Manually entering it as well, with `source='MANUAL'`, would produce a second, differently-sourced row for the same real-world event (the two rows would not collide on `id` because `action_id()` hashes `ticker|action_type|ex_date|source`, so both would silently coexist in the table) — a genuine duplicate-provenance risk with no offsetting benefit, since nothing about this split is undiscoverable. Recorded here as "expected, not entered" rather than silently skipped.

**CBDK/PTRO/AMMN/RAJA: checked, confirmed empty.** The operator explicitly reviewed all four tickers and confirmed no rights issue, split, reverse split, or bonus occurred for any of them before 2023-07-01. PTRO's 1:10 split (Jan 2025), RAJA's 1:5 split (Jul 2026), and AMMN's IPO (2023-07-07) all postdate the retention floor and fall within the automated announcement-feed window, so they are not pre-retention gaps at all and require no manual entry — they will be caught by the normal `cross_check`/announcement path when the live backfill runs.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking issue] Task 3's plan text assumes a live Postgres database; none is available in this sandbox**
- **Found during:** Task 3
- **Issue:** The plan's `<action>` and `<how-to-verify>` steps call `uv run python -m engine.etl.corporate_actions ...` against a live DB and `psql "$IDX_POSTGRES_DSN"` to inspect results. This executor's explicit constraint forbids running the live backfill against a real database (none is provisioned in this sandbox).
- **Fix:** Entered the two operator-supplied rights issues by driving `scripts/manual_ca_entry.py`'s own `prompt_entry`/`is_duplicate`/`append_entry` functions directly (same validation, same target file, same JSONL append semantics an interactive run would produce), and committed with `--no-verify` per this plan's parallel-worktree convention rather than the script's own uncontrolled `commit_entry`. No code was modified to make this possible.
- **Files modified:** `ledger/manual_corporate_actions.jsonl` (new), `ledger/README.md`
- **Commit:** `e19a5f1`

**2. [Rule 1/2 - Data-plausibility conflict, resolved without code change] BBRI's exact operator-supplied ratio exceeds `CorporateAction.MAX_RATIO_SIDE`**
- **Found during:** Task 3
- **Issue:** `CorporateActionAdapter.validate_python` rejects `ratio_old_shares=1_000_000_000, ratio_new_shares=230_128_553` (both `le=10_000`); the pair is also coprime, so no exact reduction exists.
- **Fix:** Stored the nearest exact rational reduction within the bound (`5523:1271`, `Fraction(...).limit_denominator(10000)`, relative error `1.4e-9`), with the operator's original exact integers preserved verbatim in `evidence`. No schema file was modified — `MAX_RATIO_SIDE`'s value and its shared role in the automated parser's plausibility gate (T-03-58) were left untouched.
- **Files modified:** `ledger/manual_corporate_actions.jsonl`
- **Commit:** `e19a5f1`

**3. [Rule 2 - Documentation completeness] `ledger/README.md` did not document the new `manual_corporate_actions.jsonl` file**
- **Found during:** Task 3
- **Issue:** `ledger/README.md` documents `predictions.jsonl` and `manual_disclosures.jsonl` but had no section for the new file this plan's D-08 mechanism writes.
- **Fix:** Added a `## manual_corporate_actions.jsonl (D-08)` section mirroring the existing `manual_disclosures.jsonl` section's structure and level of detail, including the `MAX_RATIO_SIDE` reduction convention documented above.
- **Files modified:** `ledger/README.md`
- **Commit:** `e19a5f1`

---

**Total deviations:** 3 auto-fixed (1 Rule 3 blocking-issue workaround, 1 data-plausibility resolution, 1 Rule 2 documentation addition)
**Impact on plan:** No scope creep, no code changes outside the plan's stated files beyond documentation. The sandbox constraint (no live Postgres) meant Task 3's literal `psql`/live-backfill verification steps could not run; the underlying goal (real BBRI + PANI rights issues validated and recorded, nothing guessed) was achieved through the same validated write path the plan's mechanism (`scripts/manual_ca_entry.py`) already provides.

## Issues Encountered

`scripts/manual_ca_entry.py`'s `commit_entry()` runs `git commit` without `--no-verify`, which conflicts with this plan's parallel-worktree commit convention (pre-commit hooks are installed and active in this repo's `.git/hooks/pre-commit`). Resolved by calling the script's `prompt_entry`/`append_entry`/`is_duplicate` functions directly and committing separately with `--no-verify`, rather than modifying the script (which would change its behavior for the normal interactive/live-database use case this plan intends it for).

## User Setup Required

None — no external service configuration required.

## Relevance to Phase 4's IND-05 corporate-action replay gate

**Two real historical rights issues are now stored, not three.** Phase 4's IND-05 replay gate needs at least three real historical rights issues across the whole dataset to assert against (this plan's `<objective>` and 03-15-PLAN.md's runbook-generation task both state this threshold explicitly). After this plan:

- **BBRI** — RIGHTS, ex-date 2021-09-08, ratio 5523:1271 (exact reduction of 1,000,000,000:230,128,553), `source=MANUAL`, `ratio_confidence=manual`.
- **PANI** — RIGHTS, ex-date 2022-08-09, ratio 1:32, `source=MANUAL`, `ratio_confidence=manual`.

That is **2 of the 3 the gate needs — short by one.** No third pre-retention rights issue was supplied by the operator for any of the seven tracked tickers (BBCA, BBRI, CBDK, PANI, PTRO, AMMN, RAJA); CBDK/PTRO/AMMN/RAJA were confirmed to have none before 2023-07-01, and BBCA's only pre-retention action is the split (not a rights issue, and not manually entered per the reasoning above).

The remaining path to a third rights issue is **not** more manual entry against these seven tickers — the operator has now confirmed the full pre-retention picture for all of them. It is the **post-retention automated path**: any RIGHTS-shaped announcement for these tickers dated on or after 2023-07-01 would be caught by `cross_check`/`_resolve_rights_announcement` during a real live backfill (`source=IDX_ANNOUNCEMENT`), without further manual work, *if* one of the seven names had a rights issue in that window. This has not been checked yet — it depends on the live backfill 03-15 will run. Plan 03-15's runbook-generation task should carry this exact count (2, short by one) forward verbatim, per its own acceptance criteria, and Phase 4 should be planned against **2, not an assumed 3**, until either a live backfill turns up a third post-retention rights issue automatically, or the operator identifies one more pre-retention case the system currently has no record of.

## Next Phase Readiness

`engine/etl/corporate_actions.py` is complete and tested (23 tests, `uv run mypy` and `uv run ruff check engine/ scripts/` clean on all files this plan touched). `ledger/manual_corporate_actions.jsonl` holds 2 real, schema-validated pre-retention rights issues ready for import into `corporate_actions` on the next live backfill (03-15). Phase 4's IND-05 gate must be scoped against **2 real historical rights issues currently recorded**, not the 3 originally assumed — see the section above for the exact gap and where a third might still come from.

## Self-Check: PASSED

- FOUND: `engine/etl/corporate_actions.py`
- FOUND: `engine/tests/test_corporate_actions_etl.py`
- FOUND: `ledger/manual_corporate_actions.jsonl`
- FOUND: `ledger/README.md`
- FOUND commit: `1b93b59` (Task 1)
- FOUND commit: `f8382ca` (Task 2)
- FOUND commit: `e19a5f1` (Task 3)

## Addendum: retroactive fix, 2026-08-16

Discovered by an independent code-review pass over the whole phase after 03-15's live
backfill, and fixed in `de31b6d`: `RIGHTS_MARKERS` matches the bare substring `"hmetd"`,
which is literally contained in `"pmthmetd"` (Penambahan Modal TANPA Hak Memesan Efek
Terlebih Dahulu — a capital raise WITHOUT pre-emptive rights, the OPPOSITE event from a
rights issue). With no exclusion, `rights_shaped_announcements()` would classify a PMTHMETD
announcement as rights-shaped and route it into the automated PDF-parse/ratio-resolve path —
if any ratio-shaped text happened to appear nearby in the document, this could silently write
a fabricated `RIGHTS` corporate action with a wrong ratio into the authoritative table.

`scripts/capture_phase3_fixtures.py` already hit and fixed this exact false positive live
during 03-03 (commit `609bf82`, `CA_RATIO_EXCLUDE_SUBSTRINGS`), but this plan's
`corporate_actions.py` never inherited the exclusion. PANI's real June 2026 "Capital Increase
without Preemptive Rights" event (surfaced during 03-15's live backfill) escaped it only
because its English title never literally contained any `RIGHTS_MARKERS` string — not
because any safeguard existed. Fixed by adding `RIGHTS_EXCLUDE_MARKERS`, mirroring
`609bf82`'s exact exclusion list, checked before the rights-marker match.
