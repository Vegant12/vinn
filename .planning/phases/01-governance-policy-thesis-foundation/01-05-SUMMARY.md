---
phase: 01-governance-policy-thesis-foundation
plan: 05
subsystem: database
tags: [pydantic, jsonl, ledger, prediction, git-blob-sha]

# Dependency graph
requires:
  - phase: 01-governance-policy-thesis-foundation
    provides: "engine/tests/conftest.py git fixtures (plan 01-01)"
provides:
  - "PredictionRow Pydantic schema (LEDGER-02) modelling every blueprint §5.1 predictions column plus five honesty/provenance fields"
  - "engine/checks/validate_ledger.py — CI-callable JSONL validator with unique-id, sort-order, trailing-newline, and ticker<->security_id checks"
  - "ledger/README.md — format, immutability rule, exact thesis_hash computation, backdating honesty resolution, when-a-row-is-created rule, promotion-hash semantics, SOLD-keeps-judgment-fields rule, Phase 3 hand-off"
  - "Four ledger fixtures (one valid, three invalid) and a 12-test negative suite"
affects: [phase-01-plan-11-ledger-rows, phase-03-postgres-import, phase-09-ci-wiring]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Honesty/provenance fields (recorded_at, backdated, thesis_hash_commit) make 'honestly backdated' machine-checkable via a model_validator cross-field check"
    - "CI-callable validator module with a main(argv) -> int entrypoint, mirroring the shape other engine/checks/ validators will use"
    - "security_id (not file path) is the ledger join key, so a watchlist/ -> positions/ promotion requires zero ledger migration"

key-files:
  created:
    - engine/schema/prediction.py
    - engine/checks/validate_ledger.py
    - ledger/README.md
    - engine/tests/fixtures/ledger_valid.jsonl
    - engine/tests/fixtures/ledger_invalid_missing_thesis_hash.jsonl
    - engine/tests/fixtures/ledger_invalid_bad_maturity.jsonl
    - engine/tests/fixtures/ledger_invalid_dishonest_backdating.jsonl
    - engine/tests/test_prediction_schema.py
  modified: []

key-decisions:
  - "A ledger row is created only at transition to HOLDING; a watchlist/ entry gets no ledger row (D-27) — documented in ledger/README.md's new '## When a row is created' section"
  - "security_id, not file path, is the row's join key, so promotion (watchlist/ -> positions/) needs no ledger migration even though it produces a new thesis_hash (RESEARCH §L.6 row H)"
  - "A SOLD position keeps rating/conviction (D-29) — documented so the grading join survives an exit"

patterns-established:
  - "Fixtures built from one well-formed base row, each invalid fixture differing in exactly one respect, to keep negative tests unambiguous about what they're proving"

requirements-completed: [LEDGER-02]

# Metrics
duration: 35min
completed: 2026-08-08
---

# Phase 1 Plan 05: Prediction Ledger Schema and Validator Summary

**LEDGER-02 `PredictionRow` Pydantic schema with honesty/provenance fields, a JSONL ledger validator, and `ledger/README.md` documenting the two-directory-aware promotion and grading rules — no ledger rows yet (that's plan 01-11).**

## Performance

- **Duration:** 35 min
- **Started:** 2026-08-08T01:50:00Z
- **Completed:** 2026-08-08T02:03:00Z
- **Tasks:** 2 completed
- **Files modified:** 8 created

## Accomplishments
- `PredictionRow` models every blueprint §5.1 `predictions` column plus `schema_version`, `security_id`, `recorded_at`, `backdated`, `thesis_hash_commit`, `ref_price_source` — the honesty/provenance fields that convert LEDGER-01's "honestly backdated" from an adverb into a `model_validator`-enforced, machine-checkable property
- `engine/checks/validate_ledger.py` validates `ledger/predictions.jsonl` line by line (JSON parse, schema, unique ids, sort order, trailing-newline hygiene, ticker↔security_id consistency) and exits 0 with `LEDGER-02 OK: no ledger file yet.` in the current (empty) state
- `ledger/README.md` documents the format, immutability rule, the exact `thesis_hash` computation (`git rev-parse <commit>:<path>`, never `git hash-object`), the backdating honesty resolution, and — per the two-directory watchlist delta — when a row is created (never for a `watchlist/` entry), what a promotion does to an existing hash (new blob, new hash, no ledger migration because the join key is `security_id`), and that a `SOLD` position keeps its judgment fields
- Eight negative schema tests plus four validator-level tests (12 total), each confirmed to actually detect its defect (verified error output against every invalid fixture, not just trusted at the pytest-green level)

## Task Commits

Each task was committed atomically:

1. **Task 1: PredictionRow schema and ledger/README.md** - `3bee038` (feat)
2. **Task 2: The ledger validator and its negative tests** - `faf08ec` (test)

_Note: SUMMARY.md commit is metadata-only per worktree execution mode; STATE.md/ROADMAP.md are not touched by this agent._

## Files Created/Modified
- `engine/schema/prediction.py` - `PredictionRow` Pydantic model (24 fields) and `Rating` literal, with a `model_validator` enforcing `matures_at` arithmetic, `backdated`/`recorded_at` coherence, and ascending `targets`
- `engine/checks/validate_ledger.py` - CI-callable JSONL validator, `main(argv) -> int`
- `ledger/README.md` - format, immutability, `thesis_hash` computation, backdating resolution, when-a-row-is-created, promotion-hash semantics, SOLD-keeps-judgment-fields, Phase 3 hand-off, future migration note
- `engine/tests/fixtures/ledger_valid.jsonl` - two well-formed rows (BBCA, BBRI), correctly sorted, distinct ids
- `engine/tests/fixtures/ledger_invalid_missing_thesis_hash.jsonl` - `thesis_hash` key removed
- `engine/tests/fixtures/ledger_invalid_bad_maturity.jsonl` - `matures_at` off by one day vs `made_at + horizon_days`
- `engine/tests/fixtures/ledger_invalid_dishonest_backdating.jsonl` - `backdated: false` while `made_at` precedes `recorded_at`
- `engine/tests/test_prediction_schema.py` - 12 test functions (8 negative schema tests, 4 validator-level tests)

## Decisions Made
- Followed the plan's exact schema and validator specification (verbatim from RESEARCH §G.3, matching the superseded 01-06-PLAN.md's verified prior version for Task A). No schema-shape deviations.
- Chose deterministic placeholder UUIDs (`00000000-...-0000000000a1` style) and repeated-character 40-hex placeholder hashes (`"a"*40`, etc.) for fixtures, generated programmatically to eliminate hex-character-count transcription risk — these fixtures never touch git, so any valid-shaped hex string satisfies the schema's `^[0-9a-f]{40}$` pattern.

## Deviations from Plan

None — plan executed exactly as written. One wording adjustment, documented below as it is worth flagging:

### Auto-fixed Issues

**1. [Rule 1 - Bug] Docstring wording accidentally matched validate_ledger.py's own "no cross-artifact check" acceptance criterion**
- **Found during:** Task 2, acceptance-criteria verification
- **Issue:** The initial module docstring explaining *why* `validate_ledger.py` deliberately does not check `positions/<T>.md` existence used the literal substring `positions/` to make that point — which caused `grep -q 'positions/' engine/checks/validate_ledger.py` to (incorrectly) exit 0, failing the acceptance criterion that guards against a cross-artifact check being added here.
- **Fix:** Reworded the docstring to describe the deferred check ("a corresponding holding file elsewhere in the repo") without using the literal `positions/` substring, preserving the same explanation.
- **Files modified:** `engine/checks/validate_ledger.py`
- **Verification:** `grep -q 'positions/' engine/checks/validate_ledger.py` now exits 1; `mypy` and the full test suite re-run clean after the edit.
- **Committed in:** `faf08ec` (Task 2 commit — fixed before the commit was made)

---

**Total deviations:** 1 auto-fixed (1 bug)
**Impact on plan:** Wording-only fix inside the plan's own acceptance-criteria guard rail. No scope creep, no behavior change.

## Issues Encountered

- `uv run python -m engine.checks.repo_hygiene` (one of the plan's own acceptance criteria, "still exits 0") could not be verified in this worktree: `engine/checks/repo_hygiene.py` is created by a different, parallel wave-2 plan (GOV-02, likely 01-02) running in a separate git worktree and is not yet present here. This is expected under parallel execution — this plan's `files_modified` list does not include `repo_hygiene.py`, and the criterion will hold once all wave-2 worktrees merge (the `.jsonl` fixtures added here have no extension-denylist conflict, since `.jsonl` is explicitly excluded from GOV-02's denylist per RESEARCH §L.6 row B). No action taken; flagging for the orchestrator/verifier to re-check post-merge.
- `uv run pytest engine/tests -q` (full suite, not scoped to this plan's own test file) shows 3 pre-existing, out-of-scope failures in `engine/tests/test_repo_layout.py` (`policy`, `policy/rubrics`, `universe` directories missing) — confirmed present before this plan's changes (these directories belong to other parallel wave-2/wave-1 plans, e.g. 01-02/01-03, not yet merged into this worktree). Not fixed, per the Scope Boundary rule; not this plan's files.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- `PredictionRow` and `validate_ledger.py` are a stable, tested contract. Plan 01-11 can author the three real prediction rows (BBCA, BBRI, CBDK) against this schema directly, including computing real `thesis_hash`/`thesis_hash_commit` values via `git rev-parse <commit>:positions/<T>.md` once those position files are committed.
- Plan 01-09 (CI wiring) can add `uv run python -m engine.checks.validate_ledger` as a CI step exactly as specified in the interface contract.
- Phase 3's Postgres import can use the `jsonb_populate_record` statement documented verbatim in `ledger/README.md`.
- No blockers for this plan's own scope. The one open item is the `repo_hygiene` cross-worktree verification noted above, which is an orchestration/merge-order concern, not a defect in this plan's deliverables.

## Self-Check: PASSED

All 8 created files verified present on disk; both task commits (`3bee038`, `faf08ec`) verified present in git log.

---
*Phase: 01-governance-policy-thesis-foundation*
*Completed: 2026-08-08*
