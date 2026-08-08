---
phase: 01-governance-policy-thesis-foundation
plan: 07
subsystem: schema
tags: [pydantic, discriminated-union, watchlist, ci-validator, python-frontmatter]

# Dependency graph
requires:
  - phase: 01-governance-policy-thesis-foundation
    provides: "engine/journal/frontmatter_io.py (read_thesis_file/write_thesis_file), engine/tests/conftest.py git fixtures, the watchlist_valid.md golden fixture (plan 01-04)"
provides:
  - "engine/schema/watchlist.py -- the WATCHLIST|REJECTED Literal-discriminated union modelling watchlist/*.md frontmatter (STATE-09)"
  - "engine/checks/validate_watchlist.py -- CI-callable validator, hard-fails on a missing watchlist/ directory, passes on an empty one"
  - "Ten watchlist fixtures (one golden REJECTED, nine invalid) and 25 tests (test_watchlist_schema.py, test_validate_watchlist.py) covering all twelve STATE-09 VALIDATION.md rows"
affects: [01-08, 01-09]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Literal-discriminated Pydantic union for status-conditional frontmatter validation (WatchlistActive|WatchlistRejected), mirroring the same pattern plan 01-06 applies to positions/"
    - "Variant model_validator methods must never share the base class's method name (_coherent_base vs _coherent_rejected) -- a shared name silently shadows the base rule with no warning"
    - "CI directory-existence validators need a SEPARATE is_dir() assertion from the per-file glob loop -- glob() returns [] for both an empty and a missing directory"

key-files:
  created:
    - engine/schema/watchlist.py
    - engine/checks/validate_watchlist.py
    - engine/tests/test_validate_watchlist.py
    - engine/tests/test_watchlist_schema.py
    - engine/tests/fixtures/watchlist_valid_rejected.md
    - engine/tests/fixtures/watchlist_invalid_missing_field.md
    - engine/tests/fixtures/watchlist_invalid_rejected_no_date.md
    - engine/tests/fixtures/watchlist_invalid_rejected_no_reason.md
    - engine/tests/fixtures/watchlist_invalid_active_has_rejected_date.md
    - engine/tests/fixtures/watchlist_invalid_bad_priority.md
    - engine/tests/fixtures/watchlist_invalid_empty_invalidators.md
    - engine/tests/fixtures/watchlist_invalid_position_field.md
    - engine/tests/fixtures/watchlist_invalid_status_sold.md
    - engine/tests/fixtures/watchlist_invalid_has_event_log.md
  modified: []

key-decisions:
  - "watchlist.py written exactly per RESEARCH §L.4, with TypeAdapter[...] explicit annotations added so mypy --strict passes (the RESEARCH snippet omits them)"
  - "No import from engine.schema.position -- watchlist is a sibling schema per D-27, not a reuse"
  - "validate_watchlist.main(argv) treats argv[1] as an optional repo-root override (defaulting to '.'), so tests can pass a tmp_path root without monkeypatch.chdir where convenient, while still supporting the chdir + main([]) pattern"

patterns-established:
  - "Deliberate-regression observation as a required verification step: guards are proven by breaking them under a temporary edit, watching the target test fail, then restoring and re-verifying green -- done for both the is_dir() guard and the _coherent_rejected/_coherent_base shadowing footgun"

requirements-completed: [STATE-09]

# Metrics
duration: 10min
completed: 2026-08-08
---

# Phase 1 Plan 07: Watchlist Frontmatter Schema & Validator Summary

**`watchlist/*.md` modelled as a `WATCHLIST|REJECTED` Literal-discriminated Pydantic union, a CI validator that hard-fails on a missing directory and passes on an empty one, and 25 tests covering all twelve STATE-09 rows plus two deliberate-regression observations.**

## Performance

- **Duration:** ~10 min
- **Started:** 2026-08-08T10:38Z (worktree base)
- **Completed:** 2026-08-08T10:48Z
- **Tasks:** 3
- **Files modified:** 14 (2 source modules, 2 test modules, 10 fixtures)

## Accomplishments
- `engine/schema/watchlist.py`: `WatchlistBase`/`WatchlistActive`/`WatchlistRejected` union carrying exactly D-27's field list plus `model_version` (D-30), nullable valuation fields, `extra="forbid"`, `frozen=True`
- `engine/checks/validate_watchlist.py`: hard-fails on a missing `watchlist/` as a separate assertion (no `if not files` guard exists anywhere in the file), rejects a ticker/filename mismatch, a frontmatter comment line, an `## Event log` body section, and a duplicate `security_id`
- Ten fixtures (one golden `REJECTED`, nine invalid) and 25 tests across two test modules, all twelve STATE-09 VALIDATION.md rows named
- Two deliberate-regression observations performed and recorded (below)

## Task Commits

Each task was committed atomically:

1. **Task 1: engine/schema/watchlist.py** - `8d3f79a` (feat)
2. **Task 2: validate_watchlist.py and the two opposite-direction directory tests** - `5774e33` (feat)
3. **Task 3: the REJECTED golden fixture, nine invalid fixtures, and test_watchlist_schema.py** - `0f18050` (test)

_Task 2's commit also carries `engine/tests/fixtures/watchlist_valid_rejected.md`, written early because Task 2's own `test_passes_on_valid_entries` requires it -- see Deviations._

## Files Created/Modified
- `engine/schema/watchlist.py` - the WATCHLIST|REJECTED discriminated union
- `engine/checks/validate_watchlist.py` - STATE-09 CI validator
- `engine/tests/test_validate_watchlist.py` - 5 tests: the two opposite-direction directory tests, valid-entries, ticker/filename mismatch, real-repo guard
- `engine/tests/test_watchlist_schema.py` - 20 tests: 3 positive, 15 negative, 1 body-level, 1 parametrized footgun guard (2 cases)
- `engine/tests/fixtures/watchlist_valid_rejected.md` - golden `REJECTED` fixture (ticker `UNVR`)
- `engine/tests/fixtures/watchlist_invalid_*.md` (9 files) - one defect each, matching the RESEARCH §L.4 19-case matrix

## Decisions Made
- Kept the RESEARCH §L.4 model verbatim except for adding explicit `TypeAdapter[WatchlistEntry]` / `TypeAdapter[list[WatchlistEntry]]` return-type annotations, required for `mypy --strict` to pass (see Deviations)
- `validate_watchlist.main(argv)` accepts an optional repo-root override at `argv[1]`; with none, it resolves `watchlist/` relative to the current working directory, matching both the `monkeypatch.chdir` test pattern and direct root-path invocation

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Added explicit `TypeAdapter[...]` type annotations**
- **Found during:** Task 1 (`uv run mypy engine/schema/watchlist.py`)
- **Issue:** The RESEARCH §L.4 code, copied verbatim, left `WatchlistAdapter = TypeAdapter(WatchlistEntry)` unannotated. Under this repo's `mypy strict` config (`pyproject.toml`), this is a `var-annotated` error.
- **Fix:** Added `WatchlistAdapter: TypeAdapter[WatchlistEntry] = TypeAdapter(WatchlistEntry)` and the equivalent for `WatchlistListAdapter`.
- **Files modified:** `engine/schema/watchlist.py`
- **Verification:** `uv run mypy engine/schema/watchlist.py` → `Success: no issues found in 1 source file`
- **Committed in:** `8d3f79a` (Task 1 commit)

**2. [Rule 1 - Bug] `ruff --fix` on `engine/schema/watchlist.py` (quoted forward refs, `Union[...]`)**
- **Found during:** Task 2 (`uv run ruff check engine/checks/validate_watchlist.py engine/tests/test_validate_watchlist.py engine/schema/watchlist.py`)
- **Issue:** The RESEARCH §L.4 code, copied verbatim, used quoted forward-reference return types (`-> "WatchlistBase"`) and `Union[WatchlistActive, WatchlistRejected]`. This repo's ruff config selects the `UP` (pyupgrade) rule set, which flags both under Python 3.13 with `from __future__ import annotations` already in effect.
- **Fix:** `uv run ruff check --fix engine/schema/watchlist.py` — removed the quotes and converted `Union[...]` to `X | Y`. No behavioral change; re-verified against Task 1's exact grep-based acceptance criteria (all still pass) and the python/mypy checks.
- **Files modified:** `engine/schema/watchlist.py`
- **Verification:** `uv run ruff check engine/` → `All checks passed!`; `uv run mypy engine/schema/watchlist.py` → success; `uv run pytest engine/tests/test_validate_watchlist.py -q` → 5 passed
- **Committed in:** `5774e33` (Task 2 commit)

**3. [Rule 3 - Blocking] `watchlist_valid_rejected.md` written during Task 2, not Task 3**
- **Found during:** Task 2 (`test_passes_on_valid_entries` requires a golden `REJECTED` fixture that formally belongs to Task 3's file list)
- **Issue:** Task 2's own test suite exercises the positive path with both a `WATCHLIST` and a `REJECTED` file, but the plan assigns fixture authorship to Task 3. Without it, Task 2 cannot reach green.
- **Fix:** Wrote `engine/tests/fixtures/watchlist_valid_rejected.md` in full, to Task 3's exact spec (same key order, `status: REJECTED`, `rejected_date`/`rejection_reason` appended after `invalidators`, distinct `ticker`/`security_id` from `watchlist_valid.md`, no `## Event log`), during Task 2. Task 3 then used it as-is and only needed to add the nine invalid fixtures and the schema test module.
- **Files modified:** `engine/tests/fixtures/watchlist_valid_rejected.md`
- **Verification:** All of Task 3's fixture-specific acceptance criteria (key order, distinct `ticker`/`security_id`, no event log) re-checked and passed after Task 3 completed.
- **Committed in:** `5774e33` (Task 2 commit)

---

**Total deviations:** 3 auto-fixed (2 lint/type bugs, 1 blocking-dependency reorder)
**Impact on plan:** All three are mechanical correctness fixes required to satisfy this repo's own CI gates (`mypy --strict`, `ruff check`) and to make Task 2's own test suite pass; no scope creep, no architectural change, no field added or removed.

## Issues Encountered

None beyond the deviations above.

**Deliberate-regression observations (required by the plan's acceptance criteria):**
1. `is_dir()` guard removed (via `if False and not d.is_dir():`) → `test_fails_when_watchlist_dir_missing` failed with `assert 0 == 1` (the validator returned 0 vacuously instead of 1) → guard restored → test green again.
2. `_coherent_rejected` renamed to `_coherent_base` (reproducing the RESEARCH L.1.2 subclass-shadowing footgun) → `test_base_validator_runs_on_both_variants[watchlist_valid_rejected.md]` failed with `Failed: DID NOT RAISE ValidationError` (the base coherence rule silently stopped firing on `WatchlistRejected`) → renamed back → test green again.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- STATE-09 is fully delivered: schema, validator, and negative test suite, with zero real watchlist entries authored (D-28 honored).
- `engine/schema/watchlist.py` and `engine/checks/validate_watchlist.py` are ready for plan 01-09 to wire `validate_watchlist` into CI alongside the other schema checks.
- `security_id` uniqueness is enforced within `watchlist/` by this plan's validator; cross-directory (`watchlist/` <-> `positions/`) `security_id` continuity across a promotion is STATE-10's scope, handled by a separate plan (`engine/checks/security_identity.py`, per RESEARCH §L.2).
- No blockers identified for 01-08 or 01-09.

---
*Phase: 01-governance-policy-thesis-foundation*
*Completed: 2026-08-08*

## Self-Check: PASSED

All 14 created files verified present on disk (2 source modules, 2 test modules, 10 fixtures).
All 3 task commit hashes (`8d3f79a`, `5774e33`, `0f18050`) verified present in `git log --oneline --all`.
