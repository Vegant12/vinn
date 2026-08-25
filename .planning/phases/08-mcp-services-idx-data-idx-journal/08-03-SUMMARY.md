---
phase: 08-mcp-services-idx-data-idx-journal
plan: 03
subsystem: journal
tags: [git-cas, filelock, concurrency, ledger, idx-journal]

# Dependency graph
requires: ["08-01"]
provides:
  - "engine/journal/cas.py: CASConflict, JournalLockUnavailable, git, lock_path_for,
    read_cas_token, pre_edit_blob_sha, cas_check, journal_lock, write_with_cas"
  - "engine/ledger/store.py::append_prediction / open_predictions"
affects: [08-05, 08-06, 08-07, 08-08]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "git CAS tokens: (head_sha, blob_sha) from `git rev-parse HEAD` / `HEAD:<path>`,
      captured at READ time, re-checked INSIDE the lock immediately before commit"
    - "journal_lock: filelock.FileLock -> UnixFileLock -> fcntl.flock(2), JournalLockUnavailable
      as the one exception vocabulary for lock timeout (never filelock.Timeout leaking out)"
    - "write_with_cas bounded-retry driver: lock -> cas_check -> apply_write -> git add ->
      git diff --cached --quiet no-op guard -> git commit -> short sha, retry on CASConflict
      up to max_attempts, on_retry(new_head, new_blob) lets the caller rebuild its patch"

key-files:
  created:
    - engine/journal/cas.py
    - engine/tests/test_idx_journal_cas.py
  modified:
    - engine/ledger/store.py
    - engine/tests/test_ledger_store.py

key-decisions:
  - "Added an explicit PredictionRow.model_validate(row.model_dump(mode='json')) re-validation
    step inside append_prediction, beyond the plan's literal 3-line action snippet. The plan's
    own <behavior> block requires 'a row that fails PredictionRow validation raises before any
    byte is written' -- but model_dump_json() alone does not re-validate a
    model_construct-bypassed row (verified empirically: it serializes an invalid row without
    error). Re-validating through the full schema is the only way that specified behavior can
    actually hold, so this is the write path's own defense against an invalid row reaching
    disk, not scope creep."
  - "test_two_writers_one_commit's threading.Barrier synchronizes the two threads immediately
    BEFORE each calls write_with_cas (not inside apply_write, as an initial draft did) --
    apply_write executes while the advisory lock is held, so barrier.wait() inside it deadlocks
    (thread B can never reach the barrier because it is blocked acquiring the lock thread A
    already holds). Confirmed by reproducing the hang, then moving the synchronization point."

requirements-completed: [JRNL-02, JRNL-03]

# Metrics
duration: ~40min
completed: 2026-08-25
---

# Phase 08 Plan 03: git compare-and-swap primitive + append-only ledger write Summary

**Built `engine/journal/cas.py` (CAS tokens, advisory `flock`, bounded-retry `write_with_cas` driver) and `engine/ledger/store.py::append_prediction` -- the two primitives every later idx-journal write tool (08-05/08-07/08-08) calls, proven against a real scratch git repo including a genuine two-thread lock race.**

## Performance

- **Duration:** ~40 min
- **Tasks:** 3 completed (Task 1 and Task 2 share one file, `engine/journal/cas.py`, built and tested together across two RED/GREEN commit pairs; Task 3 is its own RED/GREEN pair)
- **Files modified:** 4 (2 created, 2 modified) across 4 commits

## Accomplishments

- `engine/journal/cas.py` reads CAS tokens from `git rev-parse HEAD` / `HEAD:<path>` at read time (never `hash-object` on a half-edited working file -- Pitfall 1), raises `CASConflict` with a distinct message for a moved HEAD vs. a moved blob, and treats a path missing at HEAD as a conflict rather than a crash
- `journal_lock` resolves to `filelock.UnixFileLock` -> `fcntl.flock(2)` (asserted directly in `test_lock_is_os_advisory_not_soft`, not just assumed), and a timeout raises `JournalLockUnavailable` rather than leaking `filelock.Timeout`
- `write_with_cas` acquires the lock FIRST and re-runs `cas_check` INSIDE it immediately before `git commit` (Pitfall 2), mirrors `daily_engine.py`'s `git diff --cached --quiet` no-op guard so an unchanged write commits nothing, and bounds its retry loop with an `on_retry` rebuild hook
- `test_two_writers_one_commit` proves the concurrency guarantee for real: two `threading.Thread`s released together by a `threading.Barrier`, both starting from the same stale CAS tokens, produce exactly one commit and exactly one `CASConflict` -- never two commits, never a silently clobbered edit
- `engine/ledger/store.py::append_prediction` appends a `PredictionRow` without rewriting or reordering any existing line (`after.startswith(before)`, asserted on real bytes), rejects a duplicate `id`, and refuses both an already-malformed ledger and a row that fails schema validation before a single byte is written
- `open_predictions` returns ungraded rows, newest `made_at` first, with an optional ticker filter

## Task Commits

Each task was committed atomically, as a RED/GREEN pair per the plan-level TDD gate:

1. **Task 1+2: engine/journal/cas.py (CAS tokens, lock, write_with_cas)** -- `bd43311` (test, RED) -> `a60f7ab` (feat, GREEN)
2. **Task 3: engine/ledger/store.py::append_prediction / open_predictions** -- `560e58b` (test, RED) -> `13a7544` (feat, GREEN)

Note: Tasks 1 and 2 both extend the same file (`engine/journal/cas.py`) per the plan's own instruction ("extend it, do not create a second module"), and their `<behavior>` tests were written and verified together in a single RED->GREEN cycle rather than two separate cycles, since splitting them would have required a synthetic intermediate state (CAS tokens with no lock, which no caller would ever use standalone). Both tasks' acceptance criteria are independently verified against the final file.

**Plan metadata:** SUMMARY commit (this plan's final commit, made by the executor after this file)

## Files Created/Modified

- `engine/journal/cas.py` -- `CASConflict`, `JournalLockUnavailable`, `git`, `lock_path_for`, `read_cas_token`, `pre_edit_blob_sha`, `cas_check`, `journal_lock`, `write_with_cas`
- `engine/tests/test_idx_journal_cas.py` -- 13 tests: 6 for CAS tokens/checks (Task 1), 7 for the lock and retry driver (Task 2), including the two-thread race proof
- `engine/ledger/store.py` -- added `append_prediction`, `open_predictions`; `write_graded_fields`/`read_predictions`/`load_conviction_scale`/`graded_count` untouched
- `engine/tests/test_ledger_store.py` -- 10 new tests: new-file creation, byte-identical existing-row preservation, duplicate-id rejection, invalid-row and malformed-ledger refusal-before-write, round-trip through `read_predictions`, and 3 `open_predictions` tests

## Decisions Made

- **Re-validation inside `append_prediction`.** The plan's literal action snippet was `line = row.model_dump_json()`, annotated "this is the validation step." Empirically, `model_dump_json()` does NOT re-validate a `PredictionRow` built via `model_construct()` (which bypasses `__init__` validators) -- it happily serializes an internally-inconsistent row. Since the plan's own `<behavior>` block requires "a row that fails PredictionRow validation raises before any byte is written," I added `PredictionRow.model_validate(row.model_dump(mode="json"))` before serializing. This is the only way that specified behavior can hold; without it, the acceptance criterion is unsatisfiable. Verified empirically in a scratch probe before writing the fix (see Deviations).
- **Where the `threading.Barrier` sits in `test_two_writers_one_commit`.** First draft put `barrier.wait()` inside `apply_write`, reasoning that this "makes the two writes race." That deadlocks: `apply_write` runs while the advisory lock is held, so the second thread can never reach the barrier (it's blocked acquiring a lock the first thread holds while waiting at the barrier). Moved the barrier to release both threads together immediately before each calls `write_with_cas`, which makes the *lock acquisition* itself the race -- the property the test is actually supposed to prove.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] `append_prediction`'s literal 3-line action snippet does not actually validate an invalid row**
- **Found during:** Task 3, writing the `test_append_prediction_invalid_row_raises_before_write` test from the plan's own `<behavior>` block
- **Issue:** The plan's action text says `model_dump_json()` "is the validation step," but Pydantic v2's `model_dump_json()` does not re-run validators on an already-constructed model. A row built via `PredictionRow.model_construct(...)` (bypassing `__init__`) with `targets` out of order and `matures_at` inconsistent with `made_at + horizon_days` serializes without error via `model_dump_json()`.
- **Fix:** Verified the gap in a scratch probe (`model_dump_json()` succeeds on the invalid row; `model_validate(model_dump(mode="json"))` raises `ValidationError`), then added the explicit re-validation call before serializing.
- **Files modified:** `engine/ledger/store.py`
- **Commit:** `13a7544`

**2. [Rule 1 - Bug] `threading.Barrier` placement inside `apply_write` deadlocked `test_two_writers_one_commit`**
- **Found during:** Task 2 verification (first `pytest` run of the new file hung past the 120s tool timeout)
- **Issue:** `apply_write()` runs inside the held advisory lock; putting `barrier.wait()` there requires the *other* thread to also reach the barrier before either can proceed, but the other thread is blocked acquiring the same lock and therefore never reaches its own `apply_write()` call.
- **Fix:** Killed the hung process, moved `barrier.wait()` to just before each thread calls `write_with_cas` (still inside the same thread function, before lock contention begins), re-ran -- all 13 tests pass in seconds.
- **Files modified:** `engine/tests/test_idx_journal_cas.py`
- **Commit:** `a60f7ab`

**3. [Rule 1 - Bug] ruff `SIM117` on the nested `journal_lock`/`pytest.raises` test**
- **Found during:** `uv run ruff check` on the new test file
- **Issue:** Nested `with` statements where a single combined `with` is possible.
- **Fix:** Combined into one `with (...)` statement (verified the merged form preserves `pytest.raises` semantics -- the inner `journal_lock` context manager's `__enter__` still raises inside the region `pytest.raises` covers).
- **Files modified:** `engine/tests/test_idx_journal_cas.py`
- **Commit:** `a60f7ab`

**4. [Rule 3 - Blocking] `journal_lock`/`write_with_cas` call `get_settings()` for unset `timeout`/`max_attempts`, which requires `IDX_EGRESS_LABEL` and this worktree has no `.env`**
- **Found during:** First test run after implementing `journal_lock`/`write_with_cas` (`pydantic_core.ValidationError: egress_label Field required`)
- **Issue:** Both functions correctly fall back to `Settings.journal_lock_timeout_seconds`/`journal_cas_max_attempts` per the plan, but `get_settings()` requires the one non-defaulted field (`egress_label`), which is unset in this test environment (matches the codebase-wide convention observed in `test_etl_db.py`/`test_backfill_phase3.py` of always passing an explicit `Settings(egress_label="test")` rather than touching the real `.env`).
- **Fix:** Added an autouse pytest fixture (matching `test_settings.py`'s own `_clear_settings_cache` pattern) that sets `IDX_EGRESS_LABEL=test` via `monkeypatch.setenv` and calls `get_settings.cache_clear()` before/after each test.
- **Files modified:** `engine/tests/test_idx_journal_cas.py`
- **Commit:** `a60f7ab`

**Total deviations:** 4 auto-fixed (2 Rule 1 bugs in this plan's own new test file, 1 Rule 1 lint fix, 1 Rule 3 blocking-issue fix), 0 Rule 4 (no architectural changes needed)
**Impact on plan:** No scope creep. All four fixes are confined to files this plan created; none change the public API signatures specified in the plan (`CASConflict`, `JournalLockUnavailable`, `read_cas_token`, `pre_edit_blob_sha`, `cas_check`, `lock_path_for`, `journal_lock`, `write_with_cas`, `append_prediction`, `open_predictions` all match the plan's exact names and signatures).

## Issues Encountered

The plan's `<verification>` block's `uv run mypy` surfaced 4 pre-existing errors in `engine/tests/test_record_override.py` and `engine/tests/test_daily_engine.py`, unrelated to any file this plan touches. Confirmed pre-existing via `git stash` against this plan's own commit baseline (identical 4 errors with and without this plan's changes) -- these were already logged in `deferred-items.md` by plan 08-01 and are out of scope here. Ruff similarly surfaced pre-existing findings in `engine/tests/test_scorecard.py` (also already logged in `deferred-items.md`), not touched by this plan.

A full `uv run pytest engine/tests -q` run (208 files, entire suite) exits 0 with no failures; syrupy's own summary line reports "1 snapshot failed, 10 snapshots passed" as pre-existing report noise from `test_brief_render.py`/`test_indicators.py` (Phase 4/6 territory, already documented in the 08-01 summary), unrelated to this plan.

## Known Stubs

None. Every function this plan adds is fully implemented and exercised by its own tests; nothing here is scaffolding for a later plan to fill in.

## Threat Flags

None. This plan implements exactly the mitigations its own `<threat_model>` calls for (T-08-03 lock-then-CAS ordering, T-08-04 OS-advisory-lock assertion, T-08-02 path-construction discipline documented for future callers, T-08-06/T-08-11/T-08-12 ledger and git-invocation safety) -- no new network endpoint, auth path, or trust boundary is introduced beyond what the register anticipates.

## User Setup Required

None -- no external service configuration required. `filelock` was already added as a runtime dependency by plan 08-01.

## Next Phase Readiness

- `write_with_cas(repo, rel_paths, *, cas_path, expected_head, expected_blob, apply_write, commit_subject, commit_body=None, max_attempts=None, on_retry=None) -> str | None` is the exact signature plans 08-05, 08-07 and 08-08 must call. `rel_paths` lets `commit_decision` (08-07) stage both `positions/<T>.md` and `ledger/predictions.jsonl` in one commit for JRNL-04 atomicity; `cas_path` names the single path the CAS tokens describe (the position file, not the ledger).
- `append_prediction(path, row)` is ready for `commit_decision` (08-07) to call as the ledger half of its atomic write, staged alongside the position-file half via the same `write_with_cas` call's `rel_paths`.
- `journal_lock`/`cas.py` deliberately live under `engine/`, not `mcp_servers/`, so plan 08-05 (retrofitting the same lock into `daily_engine.py`/`record_override.py`, per RESEARCH.md's flagged gap "none of them currently lock") can import it without an `engine/` -> `mcp_servers/` dependency inversion.
- No blockers for subsequent Wave 2/3 plans. The pre-existing ruff/mypy findings in `test_scorecard.py`/`test_record_override.py`/`test_daily_engine.py` remain logged in `deferred-items.md` and are unrelated to this plan's files.

---
*Phase: 08-mcp-services-idx-data-idx-journal*
*Completed: 2026-08-25*

## Self-Check: PASSED

All created files verified present on disk (`engine/journal/cas.py`,
`engine/tests/test_idx_journal_cas.py`, this SUMMARY.md). All 4 task commits
(`bd43311`, `a60f7ab`, `560e58b`, `13a7544`) confirmed present in `git log --oneline`.
