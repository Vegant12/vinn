---
phase: 03-market-data-ingestion
plan: 12
subsystem: data
tags: [pydantic, pymupdf, regex, cli, corporate-actions, redos]

# Dependency graph
requires:
  - phase: 03-market-data-ingestion
    provides: "CorporateAction schema (03-02) and manual_disclosure_entry.py CLI shape (03-03)"
provides:
  - "engine/ingest/ca_ratio.py -- confidence-gated (high/medium/None) extraction of rights-issue ratios from disclosure text/PDF"
  - "scripts/manual_ca_entry.py -- D-08 manual corporate-action entry CLI, evidence-file handoff from ca_ratio.py"
affects: [03-13, phase-04-ind-05-ca-replay-gate]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Confidence-gated extraction returning None on any ambiguity (mirrors engine/ingest/remarks.py's total-decode-with-ambiguity-bucket pattern)"
    - "Manual-entry CLI shape: injected read callable, prompt_entry/is_duplicate/append_entry/commit_entry/main, importlib.util.spec_from_file_location test loader for a non-package script"

key-files:
  created:
    - engine/ingest/ca_ratio.py
    - scripts/manual_ca_entry.py
    - engine/tests/test_ca_ratio.py
    - engine/tests/test_manual_ca_entry.py
    - engine/tests/fixtures/ca_ratio_ambiguous.txt
    - engine/tests/fixtures/ca_ratio_no_match.txt
  modified: []

key-decisions:
  - "Task 1 (ca_ratio.py) was already implemented, tested, and committed by an earlier interrupted parallel-executor run; verified its 17 tests pass, mypy is clean, and all acceptance-criteria greps succeed before treating it as done -- not redone."
  - "The high-confidence NARRATIVE_RATIO path remains UNVALIDATED against a real filed disclosure (plan 03-03 searched and found none reachable -- outcome: not_found, operator-approved gap). This is recorded honestly in ca_ratio.py's module docstring with a TODO(D-07). Plan 03-13 and Phase 4's IND-05 replay gate should treat any 'high'-confidence automated result with the same suspicion the module's own docstring does, until a real filing validates it."
  - "manual_ca_entry.py always sets ratio_confidence='manual' on the validated record regardless of action type (including DIVIDEND, which carries no ratio at all) -- matches the plan's literal instruction and the schema's coherence validator, which only requires non-empty evidence when confidence='manual', not that a ratio be present."
  - "main() takes an optional keyword-only `read` parameter (default None -> input) so tests can inject a scripted reader through main() itself, not just through prompt_entry() -- needed to test the --evidence-file-before-first-output ordering and the duplicate-refusal/blank-ratio paths end-to-end without touching real stdin or the real ledger/repo."
  - "CLI flags (--evidence-file, --prefill-*) are hand-parsed rather than via argparse, because argparse's --help/error paths call sys.exit() directly, which would make main() unusable as a plain function returning an int under test."

patterns-established:
  - "Manual-entry CLI script: copy scripts/manual_disclosure_entry.py's five-function shape (prompt_entry/is_duplicate/append_entry/commit_entry/main) for any future D-08-style human fallback, with an injectable `read` callable and importlib-based test loading since scripts/ is deliberately not a package."

requirements-completed: [DATA-05]

# Metrics
duration: ~35min (Task 2 only -- Task 1 was pre-existing from an earlier interrupted run)
completed: 2026-08-15
---

# Phase 03 Plan 12: D-07/D-08 Corporate-Action Ratio Extraction + Manual Entry Summary

**Confidence-gated regex/PyMuPDF ratio parser (engine/ingest/ca_ratio.py) that speaks only when certain, paired with the validated, committed manual-entry CLI (scripts/manual_ca_entry.py) it hands off to otherwise -- the automated path remains honestly unvalidated against real filed text.**

## Performance

- **Duration:** ~35 min (this session; Task 1 was completed in an earlier, interrupted parallel-executor run and merged into this worktree's base commit before this session started)
- **Tasks:** 2/2 complete (Task 1 verified already-correct and not redone; Task 2 implemented fresh)
- **Files modified:** 6 (2 created this session: `scripts/manual_ca_entry.py`, `engine/tests/test_manual_ca_entry.py`; 4 pre-existing from Task 1: `engine/ingest/ca_ratio.py`, `engine/tests/test_ca_ratio.py`, and the two `ca_ratio_*.txt` fixtures)

## Accomplishments

- Verified Task 1 (`engine/ingest/ca_ratio.py`) is complete and correct: 17/17 tests pass, `mypy` clean, every acceptance-criteria grep (bounded quantifiers only, `MAX_EVIDENCE_CHARS`, shared `MAX_RATIO_SIDE` import, "low confidence" docstring language, both fixtures present) succeeds. Not redone.
- Built `scripts/manual_ca_entry.py`, the D-08 fallback: same five-function shape as `scripts/manual_disclosure_entry.py`, validated through `CorporateActionAdapter`, with a duplicate guard on `(ticker, action_type, ex_date)` and a `data(DATA-05):` commit message carrying the ratio or cash amount.
- Wired the `--evidence-file` handoff: when invoked with a file, the CLI prints `ca_ratio.py`'s candidate text under "The automated parser saw this and could not decide:" before the first prompt, so the operator adjudicates from the parser's own evidence.
- Added `--prefill-ticker/--prefill-ex-date/--prefill-old/--prefill-new` so plan 03-13's automated handoff can seed prompt defaults without bypassing operator confirmation.
- 10 new tests covering RIGHTS ratio persistence (as integers, `ratio_confidence="manual"`), DIVIDEND cash-only validation, blank-ratio and zero-ratio rejection, duplicate refusal via `main()`, evidence-file print ordering, commit message shape, and `--help`.

## Task Commits

1. **Task 1: engine/ingest/ca_ratio.py — confidence-gated extraction** — `a3029fe` (test, RED) / `19af382` (feat, GREEN) — pre-existing, from an earlier interrupted parallel-executor run; verified in this session, not recommitted
2. **Task 2: scripts/manual_ca_entry.py — the D-08 fallback CLI** — `aadee4b` (feat)

**Plan metadata:** (this SUMMARY's commit, made immediately after this file)

## Files Created/Modified

- `engine/ingest/ca_ratio.py` — (pre-existing, Task 1) `RatioCandidate`, `find_ratio_candidates`, `resolve`, `extract_pdf_text`; bounded-quantifier regexes only, `MAX_TEXT_CHARS` guard, total `extract_pdf_text` (never raises)
- `engine/tests/test_ca_ratio.py` — (pre-existing, Task 1) 17 tests, one per `<behavior>` bullet including a `perf_counter`-bounded ReDoS timing test
- `engine/tests/fixtures/ca_ratio_ambiguous.txt`, `ca_ratio_no_match.txt` — (pre-existing, Task 1) synthetic fixtures for the disagreement and no-match paths
- `scripts/manual_ca_entry.py` — (this session, Task 2) D-08 CLI: `prompt_entry`, `is_duplicate`, `append_entry`, `commit_entry`, `_commit_subject`, `_parse_argv`, `main`
- `engine/tests/test_manual_ca_entry.py` — (this session, Task 2) 10 tests using the `importlib.util.spec_from_file_location` loader and the `scratch_repo` fixture from `conftest.py`

## Decisions Made

- Task 1 was verified rather than re-executed: its tests, mypy status, and every literal acceptance-criteria grep were independently re-run and confirmed passing in this session before proceeding to Task 2, per the resume instructions.
- `ratio_confidence="manual"` is set unconditionally on every `manual_ca_entry.py` record, including DIVIDEND entries with no ratio at all — this matches the plan's literal wording ("with source='MANUAL', ratio_confidence='manual', schema_version=1, as_of=now.date()") and is schema-legal since `CorporateAction`'s coherence validator only requires non-empty `evidence` when `ratio_confidence == "manual"`, which the CLI always collects.
- `main()` gained an optional `read` keyword parameter (not present on `manual_disclosure_entry.py`'s `main`) specifically so the `--evidence-file`-print-before-first-prompt ordering, blank-ratio rejection, and duplicate-refusal paths could be tested end-to-end through `main()` itself without touching real stdin, the real ledger file, or the real repo — `REPO_ROOT`/`STORE_PATH` are monkeypatched to a `scratch_repo` fixture in those tests instead.
- CLI argument parsing is hand-rolled rather than `argparse`, because `argparse`'s default `--help`/error handling calls `sys.exit()` directly, which is incompatible with `main(argv)` being called as a plain function under test and asserted on its returned int (same reasoning `manual_disclosure_entry.py` already applies for `--help`).

## Deviations from Plan

None — plan executed exactly as written for Task 2. Task 1 required no changes; it was independently verified to already satisfy every `<behavior>` bullet and acceptance criterion.

## Issues Encountered

None.

## Known Stubs

None. Both modules are fully wired: `ca_ratio.py`'s `resolve()` is called nowhere yet within this plan (that integration is plan 03-13's `engine/etl/corporate_actions.py`), which is expected — this plan's scope is the parser and the fallback CLI in isolation, both independently tested and functional.

## Threat Flags

None. Both new/verified files' surface is exactly what the plan's `<threat_model>` anticipated (T-03-53 through T-03-57): no new network endpoints, no new auth paths, no new file-access patterns or schema changes beyond what the threat register already covers.

## User Setup Required

None — no external service configuration required. `scripts/manual_ca_entry.py` is an interactive local CLI, same operational shape as `scripts/manual_disclosure_entry.py`.

## Next Phase Readiness

- `engine/ingest/ca_ratio.py` is ready for plan 03-13 (`engine/etl/corporate_actions.py`) to call `resolve()` and route ambiguous/absent results to `scripts/manual_ca_entry.py --evidence-file ... --prefill-*`.
- The high-confidence narrative-ratio path is explicitly flagged as unvalidated against a real filed disclosure (`# TODO(D-07)` in `ca_ratio.py`). Phase 4's IND-05 corporate-action replay gate should not treat a "high" automated result as more trustworthy than "medium" until that validation happens — both currently rest on the same evidentiary footing (search-sourced phrasing, not a filed disclosure).
- `scripts/manual_ca_entry.py` is fully functional standalone (`--help` exits 0, ruff/mypy clean, 10/10 tests pass) and does not block any downstream plan.

---
*Phase: 03-market-data-ingestion*
*Completed: 2026-08-15*

## Self-Check: PASSED

All claimed files exist on disk (`engine/ingest/ca_ratio.py`, `scripts/manual_ca_entry.py`,
`engine/tests/test_ca_ratio.py`, `engine/tests/test_manual_ca_entry.py`,
`engine/tests/fixtures/ca_ratio_ambiguous.txt`, `engine/tests/fixtures/ca_ratio_no_match.txt`,
this SUMMARY.md) and all three referenced commit hashes (`a3029fe`, `19af382`, `aadee4b`) are
present in git history.

## Addendum: retroactive fix, 2026-08-16

Discovered by an independent code-review pass over the whole phase after 03-15's live
backfill, and fixed in `b7a8857`: `COLON_RATIO`'s separator was written as a character class,
`[:banding]{1,7}`, instead of an alternation. A character class matches ANY run of the
individual letters `{:, b, a, n, d, i, g}` — e.g. "12 dan 5" — not literally ":" or the word
"banding". Inside a keyword-gated document this could resolve an unrelated digit pair as a
fabricated medium-confidence corporate-action ratio, exactly the "worse than asking one more
question" failure this module's own docstring says it must never allow. Fixed to a proper
`(?::|banding)` alternation. This plan's original test suite never exercised the
character-class-vs-alternation distinction; regression tests now cover both the false
positives the old pattern accepted and the real "banding" separator it must still match. See
`03-15-SUMMARY.md` for the fuller account of the review that found this alongside two other
Phase 3 correctness bugs.
