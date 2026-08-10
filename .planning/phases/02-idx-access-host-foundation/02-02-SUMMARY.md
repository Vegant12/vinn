---
phase: 02-idx-access-host-foundation
plan: 02
subsystem: data
tags: [pydantic, cli, git, jsonl, disclosures]

# Dependency graph
requires: []
provides:
  - "ManualDisclosureEntry Pydantic v2 model (engine/schema/disclosure.py) — frozen, extra=forbid,
    self-contained disclosure record with no dependency on Phase 3's announcements schema"
  - "scripts/manual_disclosure_entry.py — operator-facing CLI: prompt -> validate -> append ->
    git commit, the ACCESS-06 escape hatch for a Cloudflare-blocked disclosure feed"
  - "ledger/manual_disclosures.jsonl — tracked, empty, append-only store, documented in
    ledger/README.md as out of scope for validate_ledger"
affects: [phase-3-data-ingestion]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "importlib.util.spec_from_file_location to test a scripts/*.py module without adding
      scripts/__init__.py (scripts/ stays a non-package)"

key-files:
  created:
    - engine/schema/disclosure.py
    - scripts/manual_disclosure_entry.py
    - engine/tests/test_manual_disclosure_entry.py
    - ledger/manual_disclosures.jsonl
  modified:
    - ledger/README.md

key-decisions:
  - "manual_disclosures.jsonl lives in ledger/, not a new disclosures/ directory — avoids a
    blueprint §4 layout divergence and reuses the existing append-only-JSONL convention;
    confirmed no collision with validate_ledger (predictions.jsonl-only by exact path)"
  - "announcement_type stays free text, not an enum — IDX's JenisPengumuman taxonomy is Phase
    3/DATA-14's to define, not this phase's to guess (Pitfall 5)"
  - "is_duplicate is an operator-typo guard on (ticker, date, title) only — explicitly NOT
    DATA-14 content-hash dedup, stated in both the schema docstring and the script docstring"

patterns-established:
  - "CLI scripts that mutate the repo (prompt -> validate -> append -> commit) mirror
    scripts/build_ledger.py's git()-subprocess-helper, REPO_ROOT idiom, and
    main(argv)->int / raise SystemExit(main(sys.argv)) entrypoint shape"

requirements-completed: [ACCESS-06]

duration: ~35min
completed: 2026-08-10
---

# Phase 2 Plan 2: Manual Disclosure Entry (ACCESS-06) Summary

**A CLI script that asks five questions, validates through a frozen Pydantic v2 model, appends one JSONL record, and commits it — the working escape hatch for a Cloudflare-blocked IDX disclosure feed.**

## Performance

- **Duration:** ~35 min
- **Tasks:** 2 completed
- **Files modified:** 5 (4 created, 1 modified)

## Accomplishments

- `ManualDisclosureEntry` (engine/schema/disclosure.py): frozen, `extra="forbid"` Pydantic v2
  model enforcing ticker pattern, non-empty title/type, http(s)-only URL, not-in-the-future
  date, and a pinned `schema_version: Literal[1]`. `ManualDisclosureAdapter` exported as a
  `TypeAdapter`, mirroring `PositionAdapter`'s convention in `engine/schema/position.py`.
- `scripts/manual_disclosure_entry.py`: full prompt -> validate -> dedup-check -> append ->
  commit pipeline, with `--help` support and a readable refusal (not a traceback) on invalid
  input or on an operator-typo duplicate.
- `ledger/manual_disclosures.jsonl`: created as a tracked, zero-byte store; `ledger/README.md`
  extended with a section explaining its scope, its writer, and why `validate_ledger` does not
  touch it.
- 22 tests in `engine/tests/test_manual_disclosure_entry.py`: 13 schema-level, 9 script-level
  (prompt behavior, append/newline discipline, duplicate detection, a real git commit against
  the `scratch_repo` fixture, and `--help`).

## Task Commits

Each task followed the RED -> GREEN TDD cycle and was committed atomically:

1. **Task 1: ManualDisclosureEntry schema and the manual-entry store**
   - `6a7930f` (test) — failing schema tests (module doesn't exist yet — RED)
   - `e13d955` (feat) — schema, store file, README section (GREEN — all 13 tests pass)
2. **Task 2: The manual-entry CLI script — prompt, validate, append, commit**
   - `d1b72d8` (test) — failing CLI-script tests (script doesn't exist yet — RED)
   - `372ef5c` (feat) — the script itself (GREEN — all 22 tests pass)

**Plan metadata:** committed together with this SUMMARY.md (worktree mode — orchestrator handles
STATE.md/ROADMAP.md centrally).

## Files Created/Modified

- `engine/schema/disclosure.py` — `ManualDisclosureEntry` model + `ManualDisclosureAdapter`
- `scripts/manual_disclosure_entry.py` — the CLI script (`git`, `prompt_entry`, `is_duplicate`,
  `append_entry`, `commit_entry`, `main`)
- `engine/tests/test_manual_disclosure_entry.py` — 22 tests covering both files above
- `ledger/manual_disclosures.jsonl` — tracked, empty store file
- `ledger/README.md` — new `## manual_disclosures.jsonl (ACCESS-06)` section

## Decisions Made

- `manual_disclosures.jsonl` placed in `ledger/` rather than a new top-level `disclosures/`
  directory — no blueprint §4 layout divergence, and the file does not collide with
  `validate_ledger`'s exact-path scoping (`ledger/predictions.jsonl` only).
- `announcement_type` kept as free text per Pitfall 5 — no `JenisPengumuman` enumeration was
  invented, and no `announcements` table shape was guessed.
- `is_duplicate` scoped explicitly to an operator-typo guard, not content-hash dedup — that
  boundary is stated in both the schema module docstring and the script module docstring so a
  future reader (Phase 3) doesn't mistake it for DATA-14's job already being done.

## Deviations from Plan

None — plan executed exactly as written. The TDD gate sequence (test commit before feat commit,
per task) was followed for both tasks, matching the plan's `tdd="true"` attribute.

## Issues Encountered

- The plan's Task 2 `<behavior>` example listed 5 fake-reader answers for `prompt_entry`, but the
  script prompts for 6 fields in sequence (ticker, date, title, type, URL, reason). Test answer
  lists were written with 6 elements to match the actual prompt sequence; behavior asserted
  (`url is None`, `entered_at` matches, default reason applied) is unchanged from the plan's
  intent.
- Worktree base mismatch at startup: this worktree's branch had been created from an older
  ancestor (`2a1405d`, itself an ancestor of the intended base) rather than the phase-plan commit.
  The full hash given in the prompt (`193615a088b01d35c1d0848b859b197553b42e8f`) did not resolve
  to any object — two hex digits were transposed relative to the real commit. Resolved the
  correct object via `git show --no-patch --format=%H 193615a` (the short hash, unambiguous),
  which matched `193615a088b01d35d1c0848b859b197553b42e8f` and its commit message ("docs(02):
  create phase plan"), then `git reset --hard` to that commit per the
  `<worktree_branch_check>` protocol.

## Deferred Items

- `scripts/lookup_ref_price.py` fails `ruff check` (I001, unsorted import block) — confirmed
  pre-existing (present before this plan's changes, in a file this plan does not touch). Logged
  in `.planning/phases/02-idx-access-host-foundation/deferred-items.md`, not fixed here per the
  scope-boundary rule.

## User Setup Required

None — no external service configuration required. The script commits directly to the local
git repository; no credentials or accounts are involved.

## Next Phase Readiness

- ACCESS-06 is fully satisfied: an operator can run `uv run python
  scripts/manual_disclosure_entry.py`, answer five prompts, and end with a committed,
  schema-valid disclosure record — verified end-to-end via the `scratch_repo`-backed
  `commit_entry` test.
- `ledger/manual_disclosures.jsonl` is a clean interface for Phase 3 (DATA-14) to migrate from:
  self-contained schema, no premature `announcements` design, no content-hash dedup logic to
  unwind.
- No blockers for Phase 2's other plans — this plan touched no file shared with 02-01 or any
  other wave-1/wave-2+ plan.

---
*Phase: 02-idx-access-host-foundation*
*Completed: 2026-08-10*

## Self-Check: PASSED

All created files verified present on disk:
- FOUND: engine/schema/disclosure.py
- FOUND: scripts/manual_disclosure_entry.py
- FOUND: engine/tests/test_manual_disclosure_entry.py
- FOUND: ledger/manual_disclosures.jsonl
- FOUND: .planning/phases/02-idx-access-host-foundation/02-02-SUMMARY.md

All commits verified present in `git log --oneline`:
- FOUND: 6a7930f (test — schema, RED)
- FOUND: e13d955 (feat — schema, GREEN)
- FOUND: d1b72d8 (test — CLI script, RED)
- FOUND: 372ef5c (feat — CLI script, GREEN)
