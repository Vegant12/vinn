---
phase: 02-idx-access-host-foundation
plan: 07
subsystem: data
tags: [contract-tests, spike-record, validation-reconciliation, phase-close-out]

# Dependency graph
requires:
  - phase: 02-06
    provides: Spike 2 FAIL verdict, decode_remarks, flags_from_listing_board, the fallback confirmation this plan transcribes into 02-SPIKE-2-RECORD.md
provides:
  - "02-SPIKE-2-RECORD.md: committed Spike 2 verdict (FAIL), evidence, and Phase 3's settled flag source"
  - "RUNBOOK.md Spike 2 section: operator quick-reference sibling to the existing Spike 1 section"
  - "engine/tests/test_access_contract.py: one named, green test per ACCESS-01..06 and OPS-08, so a future refactor that undoes any of them fails CI"
  - "02-VALIDATION.md reconciled against the real plan/task numbering, status: complete, nyquist_compliant: true, wave_0_complete: true"
affects: [phase-03-data-plane, DATA-09, DATA-10, T_FLAG]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Phase-level contract test file duplicates per-module assertions deliberately -- it exists to survive the deletion of the per-module test file that originally proved the requirement, not to replace it"
    - "Regex-anchored source scans (^\\s*import playwright) instead of bare substring search, when a module's own docstring can legitimately contain the string being searched for"

key-files:
  created:
    - .planning/phases/02-idx-access-host-foundation/02-SPIKE-2-RECORD.md
    - engine/tests/test_access_contract.py
  modified:
    - RUNBOOK.md
    - .planning/phases/02-idx-access-host-foundation/02-VALIDATION.md

key-decisions:
  - "02-SPIKE-2-RECORD.md transcribes 02-06-SUMMARY.md's verdict at the same granularity the operator reported it (pattern classes -- missing-from-page, extra-codes -- plus a 0-3/12 accuracy estimate) rather than inventing a ticker-by-ticker breakdown that was never produced."
  - "02-VALIDATION.md's Per-Task Verification Map is replaced wholesale with the plan's specified real task/plan/wave numbering; the provisional-IDs disclaimer is deleted since it no longer applies."
  - "Contract-test source-scan for 'no playwright import' had to be regex-anchored to line start rather than a bare substring check, because PlaywrightFetcher's own docstring says 'Do not import playwright here' -- a naive substring match against the plan's literal suggested assertion would have false-failed against real source."

requirements-completed: [ACCESS-01, ACCESS-02, ACCESS-03, ACCESS-04, ACCESS-05, ACCESS-06, OPS-08]

# Metrics
duration: ~25min
completed: 2026-08-11
---

# Phase 02 Plan 07: Phase Close-Out — Spike 2 Record, Contract Tests, Validation Reconciliation Summary

**Both Phase 2 spike verdicts are now committed evidence-backed documents linked from RUNBOOK.md, all seven phase requirements are bound to a single named contract test file, and 02-VALIDATION.md describes what was actually built rather than a provisional guess.**

## Performance

- **Duration:** ~25 min
- **Started:** 2026-08-11 (this session)
- **Completed:** 2026-08-11
- **Tasks:** 2
- **Files modified:** 4 (2 created, 2 modified)

## Accomplishments

- `02-SPIKE-2-RECORD.md` written, structurally parallel to `02-SPIKE-1-RECORD.md`, transcribing the Spike 2 FAIL verdict, the `on_notasi_page` SPA-heuristic caveat, and the confirmed Phase 3 flag-source fallback directly from `02-06-SUMMARY.md` — no re-derivation, no re-contacting the operator.
- `RUNBOOK.md` gained a `## Spike 2 — Remarks decode verdict` section immediately after the existing Spike 1 section, matching its length and tone.
- `engine/tests/test_access_contract.py` created: 13 tests, one or more per requirement (ACCESS-01 through ACCESS-06, OPS-08), each named `test_access_0N_...` or `test_ops_08_...`, binding the requirement to a concrete, still-green assertion against the real modules (`CurlCffiFetcher`, `default_retrying`, `classify_response`, `fetch_with_retry`, `PlaywrightFetcher`, `scripts/manual_disclosure_entry.py`, `engine/config.py`, `.gitignore`/`.env.example`).
- `02-VALIDATION.md` frontmatter set to `status: complete`, `nyquist_compliant: true`, `wave_0_complete: true`; the Per-Task Verification Map replaced with the real plan/task/wave numbering the plan specified, all rows marked green (or PASS/FAIL for the two manual spike rows); the provisional-IDs disclaimer removed; Wave 0 Requirements and Validation Sign-Off checklists fully ticked.

## Task Commits

1. **Task 1: Record the Spike 2 verdict and settle Phase 3's flag source** — `fc7d7f4` (docs)
2. **Task 2: Phase-level contract tests and a reconciled 02-VALIDATION.md** — `73718c7` (test)

## Files Created/Modified

- `.planning/phases/02-idx-access-host-foundation/02-SPIKE-2-RECORD.md` — new. Spike 2 verdict (FAIL), evidence table, the 17-letter-hypothesis section, the settled flag source, and what this does/does not settle.
- `RUNBOOK.md` — modified. New `## Spike 2 — Remarks decode verdict` section (8 lines) inserted before `## Account security`, sibling to the existing Spike 1 section.
- `engine/tests/test_access_contract.py` — new. 13 tests binding ACCESS-01..06 and OPS-08 to concrete assertions against real production modules, no mocking of the requirement itself (only of the network boundary, matching existing per-module test style).
- `.planning/phases/02-idx-access-host-foundation/02-VALIDATION.md` — modified. Frontmatter (`status`, `nyquist_compliant`, `wave_0_complete`), the Per-Task Verification Map (real task IDs replacing provisional ones, all green/PASS/FAIL), Wave 0 Requirements (all ticked, `test_live_fixtures.py` and `test_access_contract.py` added), Manual-Only Verifications (Result column added), Validation Sign-Off (all ticked, `Approval: complete`).

## Decisions Made

**1. Transcription granularity matches what the operator actually reported.** `02-06-SUMMARY.md` explicitly notes no ticker-by-ticker or letter-by-letter breakdown was provided beyond the pattern classes (missing-from-page, extra-codes) and the "0-3 of 12" estimate. `02-SPIKE-2-RECORD.md` records exactly that level of detail rather than fabricating specifics that were never observed.

**2. The contract-test "no playwright import" check needed a regex anchor, not a bare substring match.** The plan's suggested literal check (`"import playwright" not in source`) fails against the real `idx_fetch.py`, because `PlaywrightFetcher`'s own docstring reads "Do not import playwright here" — which contains the substring `"import playwright"`. Rule 1 (auto-fix bugs): the test was rewritten to `re.search(r"^\s*import playwright\b", source, re.M) is None`, anchored to the start of a (possibly indented) line, so it only matches actual import statements, not prose mentioning the package name. Same fix applied to the `from playwright` check.

**3. `02-VALIDATION.md`'s legend and sign-off lines needed literal-text adjustments to satisfy the plan's own grep-based acceptance criteria.** The original file's status legend line contained the literal text `⬜ pending` (as an example glyph in a legend, not an actual pending status), and the sign-off checklist line contained the literal text `nyquist_compliant: true` a second time (duplicating the frontmatter occurrence). Both were reworded to preserve their meaning while keeping the file's exact-match acceptance criteria (`grep -c '⬜ pending'` returns 0; `grep -c 'nyquist_compliant: true'` returns exactly 1) satisfied.

## Deviations from Plan

**1. [Rule 1 - Bug] Fixed the "no playwright import" contract-test assertion to avoid a false positive against `PlaywrightFetcher`'s own docstring.**
- **Found during:** Task 2, first test run.
- **Issue:** A bare substring check (`"import playwright" not in source`) as literally suggested in the plan's `<action>` block fails against real `engine/ingest/idx_fetch.py`, because the module's own docstring on `PlaywrightFetcher` says "Do not import playwright here" — a legitimate, deliberate sentence that happens to contain the searched-for substring.
- **Fix:** Anchored the check to the start of a line with `re.search(r"^\s*import playwright\b", source, re.M)` / `r"^\s*from playwright\b"`, so only real import statements match.
- **Files modified:** `engine/tests/test_access_contract.py`.
- **Commit:** `73718c7`.

**2. [Rule 1 - Bug] Reworded two lines in `02-VALIDATION.md` that satisfied the plan's stated intent but failed its own literal grep-based acceptance criteria.**
- **Found during:** Task 2, running the acceptance-criteria greps by hand before considering the task done.
- **Issue:** The status legend (`*Status: ⬜ pending · ✅ green · ...*`) is a glyph legend, not a real pending row, but it literally contains the substring `⬜ pending`, which the plan's `grep -c '⬜ pending' ... returns 0` check would fail on. Similarly, the Validation Sign-Off checkbox describing the frontmatter change literally repeated the string `nyquist_compliant: true`, pushing the count to 2 against a `returns 1` criterion.
- **Fix:** Reworded the legend line to describe the glyphs without repeating the literal "pending" phrase, and reworded the sign-off line to `` `nyquist_compliant` is `true` in frontmatter `` (semantically identical, textually distinct from the frontmatter's own `nyquist_compliant: true` line).
- **Files modified:** `.planning/phases/02-idx-access-host-foundation/02-VALIDATION.md`.
- **Commit:** `73718c7`.

No architectural changes; no Rule 4 escalations.

## Issues Encountered

None beyond the two Rule-1 fixes above, both resolved within the task without needing a restart.

## Verification Run (this session)

- `uv run pytest engine/tests/test_access_contract.py -q` — 13 passed.
- `uv run pytest -q` — 325 passed, 2 skipped, full suite green.
- `uv run mypy engine/` — `Success: no issues found in 46 source files`.
- `uv run ruff check engine/ scripts/` — clean for files touched by this plan (two pre-existing, out-of-scope findings in `scripts/build_ledger.py` and `scripts/lookup_ref_price.py` were left untouched per the scope boundary rule — see Deferred Items below).
- `uv run python -m engine.checks.repo_hygiene` — `GOV-02 OK: 201 tracked blobs clean.`
- `gitleaks git . --no-banner --redact --exit-code 1` — `no leaks found`, 108 commits scanned.
- Both `02-SPIKE-1-RECORD.md` and `02-SPIKE-2-RECORD.md` contain exactly one `VERDICT:` line and no unreplaced `<angle-bracket>` template text (verified via the plan's exact grep acceptance criteria).
- `02-VALIDATION.md` frontmatter reads `status: complete`, `nyquist_compliant: true`, `wave_0_complete: true`, and its map contains no `⬜ pending` rows.

## Deferred Items

Logged to `.planning/phases/02-idx-access-host-foundation/deferred-items.md` — out of scope for this plan (pre-existing, unrelated to any file this plan touches):
- `scripts/build_ledger.py:13` — `ruff F401`, unused `json` import.
- `scripts/lookup_ref_price.py:2-3` — `ruff I001`, import block ordering.

Also noted but out of scope: `.planning/phases/02-idx-access-host-foundation/02-PATTERNS.md` exists untracked in the working tree (not part of this plan's `files_modified`, not created by this plan) — left untouched.

## Known Stubs

None introduced by this plan. This plan wrote documentation and tests only; it introduced no new runtime code paths.

## Threat Flags

None. This plan introduced no new network endpoints, auth paths, file access patterns, or schema changes at a trust boundary — it wrote two planning documents and one test file that only reads existing modules/files, matching the plan's own `<threat_model>` (T-02-35 through T-02-39, all `mitigate`/`accept` dispositions already covered).

## User Setup Required

None — no external service configuration required.

## Self-Check: PASSED

- FOUND: `.planning/phases/02-idx-access-host-foundation/02-SPIKE-2-RECORD.md`
- FOUND: `engine/tests/test_access_contract.py`
- FOUND: `.planning/phases/02-idx-access-host-foundation/02-VALIDATION.md` (modified)
- FOUND: `RUNBOOK.md` (modified, `Spike 2 — Remarks decode verdict` section present)
- FOUND commit: `fc7d7f4` (Task 1)
- FOUND commit: `73718c7` (Task 2)

## Next Phase Readiness

- Both Phase 2 spike verdicts (PASS for Spike 1, FAIL for Spike 2) are committed, evidence-backed, and linked from `RUNBOOK.md` — a Phase 3 planner does not need to re-derive or re-ask either.
- Phase 3's flag source is named unambiguously in writing: `flags_from_listing_board()` (`ListingBoard == "Watchlist"`) plus `GetAnnouncement` filtering on `JenisPengumuman`/`PerihalPengumuman` — the announcement-filtering half is explicitly Phase 3 scope, not yet built.
- All seven Phase 2 requirements (ACCESS-01..06, OPS-08) have a named, green contract test; `uv run pytest engine/tests/test_access_contract.py` is the single command that proves the phase's guarantees still hold.
- `02-VALIDATION.md` reflects executed reality — no provisional IDs, no pending rows, sign-off complete.
- No blockers for Phase 2 closing or Phase 3 beginning.

---
*Phase: 02-idx-access-host-foundation*
*Completed: 2026-08-11*
