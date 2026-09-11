---
phase: 12-ledger-write-safety-grading-fix
plan: 04
subsystem: run-log-write-safety
tags: [run-log, ops-03, gap-closure, pydantic-validator, tdd]

# Dependency graph
requires:
  - phase: 12-ledger-write-safety-grading-fix
    provides: "12-03's committed/commit_sha carry-forward (D-01), whose call-site guard this plan narrows -- 12-VERIFICATION.md's own re-verification found the single remaining gap this plan closes"
provides:
  - "upsert_run_row's carry-forward now gated on `row.status != \"FAILED\"`, closing 12-VERIFICATION.md truth #8"
  - "RunLogRow._coherent's `FAILED implies not committed` invariant -- makes the incoherent (status='FAILED', committed=True) combination unconstructible at any call site, not just upsert_run_row"
  - "Reproduction unit test test_upsert_does_not_carry_commit_forward_onto_a_failed_rerun plus its PARTIAL-rerun narrowness guard"
  - "Schema-level reproduction test_failed_with_committed_true_rejected plus its PARTIAL-with-committed narrowness guard"
affects: [ops-03, ops-04-watchdog, reports-status-md, daily-brief-pipeline]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Status-gated carry-forward: a no-op-rerun carry-forward rule must additionally check the incoming row's own status, not just its committed/commit_sha fields, when 'no commit' can mean either 'nothing changed' or 'this invocation failed' -- those are not the same fact"
    - "model_copy(update=...) does not re-run pydantic v2 validators -- a schema invariant added to _coherent is defence-in-depth for every OTHER constructor path, never a substitute for fixing the call site that uses model_copy"

key-files:
  created: []
  modified:
    - engine/ledger/run_log_store.py
    - engine/schema/run_log.py
    - engine/tests/test_run_log_store.py
    - engine/tests/test_run_log_schema.py

key-decisions:
  - "D-02 (this plan): gate the carry-forward on the incoming row's status rather than reconciling status upward to PARTIAL. A FAILED rerun of a day with an earlier commit now reports committed=False/commit_sha=None -- the earlier commit is not lost (it's in git log) and alert_gate.py's ALERT_STATUSES=(PARTIAL, FAILED) still fires regardless. Preserving the loud FAILED signal was judged more valuable than silently downgrading it to PARTIAL."
  - "D-03 (this plan): add the FAILED-implies-not-committed invariant to RunLogRow._coherent as well as the call-site gate. The call-site gate is the actual fix (pydantic v2's model_copy(update=...) does not re-validate); the schema invariant is defence-in-depth for every other RunLogRow constructor path, e.g. scripts/daily_engine.py::_build_run_log_row, which was NOT touched by this plan."

requirements-completed: [OPS-03]

# Metrics
duration: ~25min
completed: 2026-09-11
---

# Phase 12 Plan 04: Ledger Write Safety, Gap Closure (OPS-03) Summary

**A same-date rerun whose own status is FAILED can no longer inherit a stale `committed=True`/`commit_sha` from an earlier invocation and have that lie committed to git history -- closed by a status-gated carry-forward guard plus a schema-level invariant making the incoherent combination unconstructible anywhere.**

## Performance

- **Duration:** ~25 min
- **Completed:** 2026-09-11
- **Tasks:** 3 completed
- **Files modified:** 4 (2 production, 2 test)

## Accomplishments

- `engine/ledger/run_log_store.py::upsert_run_row`'s no-commit carry-forward guard now additionally requires `row.status != "FAILED"`. A rerun that made no commit because it FAILED (e.g. a journal-lock refusal inside `_commit_brief` on the 22:00 WIB fallback fire) no longer inherits an earlier invocation's `committed=True`/stale `commit_sha`.
- `engine/schema/run_log.py::RunLogRow._coherent` gained a new clause rejecting `status == "FAILED" and committed == True` at validation time, matching `run_status()`'s own rule (`errors and not committed -> FAILED`; committed with errors is PARTIAL). This is defence-in-depth beyond the call-site fix -- `model_copy(update=...)` does not re-run pydantic validators, so the schema invariant alone would not have caught the original bug inside `upsert_run_row`, but it now blocks every *other* path that constructs a `RunLogRow` directly (e.g. `scripts/daily_engine.py::_build_run_log_row`).
- Four tests added, following RED -> GREEN:
  - `test_upsert_does_not_carry_commit_forward_onto_a_failed_rerun` -- the reproduction test for 12-VERIFICATION.md truth #8
  - `test_upsert_still_carries_commit_forward_onto_a_partial_rerun` -- narrowness guard proving 12-03's PARTIAL/OK carry-forward survives unchanged
  - `test_failed_with_committed_true_rejected` -- schema-level reproduction, proves the invariant
  - `test_partial_with_committed_true_accepted` -- narrowness guard proving the invariant does not over-reach onto PARTIAL

## Task Commits

Each task was committed atomically:

1. **Task 1: Pre-flight the live ledger, then write the two failing tests (RED)** - `779ef1c` (test)
2. **Task 2: Gate the carry-forward on status and make the incoherent row unconstructible (GREEN)** - `218d698` (fix)
3. **Task 3: Regression sweep, ruff, mypy strict** - this summary (verification-only, no source edits)

## RED Evidence (Task 1)

Pre-flight scan of `ledger/run_log.jsonl` (working tree AND git HEAD) before adding the schema invariant:

```
working-tree rows= 6 violations= 0
HEAD rows= 6 violations= 0
pre-flight OK
```

Zero existing `FAILED`+`committed=True` rows -- safe to add the validator without breaking `read_run_log` on the live file.

RED run (`-k "failed_rerun or partial_rerun or committed_true"`, before any production edit):

```
F.F.
FAILED engine/tests/test_run_log_store.py::test_upsert_does_not_carry_commit_forward_onto_a_failed_rerun
    assert rows[0].committed is False
    AssertionError: assert True is False
FAILED engine/tests/test_run_log_schema.py::test_failed_with_committed_true_rejected
    with pytest.raises(ValidationError):
    Failed: DID NOT RAISE ValidationError
```

Exactly the two documented RED failures; the two narrowness guards (`test_upsert_still_carries_commit_forward_onto_a_partial_rerun`, `test_partial_with_committed_true_accepted`) passed both before and after the fix, confirming they test 12-03's unrelated, still-intact behavior.

## GREEN Evidence (Task 2)

```
uv run pytest engine/tests/test_run_log_store.py engine/tests/test_run_log_schema.py -q
........................................                                 [100%]
```

Verifier's exact standalone reproduction, re-run after the fix:

```
FAILED False None
```

(Previously: `status='FAILED' committed=True commit_sha='Y...Y'` -- the exact incoherent combination 12-VERIFICATION.md's live repro produced.)

## Full Regression Sweep (Task 3)

12-VERIFICATION.md's exact full-surface command (with `IDX_POSTGRES_TEST_DSN` exported from `.env`, required for the Postgres-backed tests to run rather than skip):

```
uv run pytest engine/tests/test_journal_lock_retrofit.py engine/tests/test_phase8_coverage.py \
  engine/tests/test_daily_engine.py engine/tests/test_run_log_store.py \
  engine/tests/test_daily_engine_idempotent.py engine/tests/test_run_log_schema.py \
  engine/tests/test_heartbeat.py --run-integration
133 passed in 20.52s
```

Exactly 129 (12-VERIFICATION.md's baseline) + 4 (this plan's new tests) = 133, zero failures.

Consumer-suite check (schema invariant does not reject any existing FAILED-row fixture):

```
uv run pytest engine/tests/test_watchdog_logic.py engine/tests/test_alert_gate.py \
  engine/tests/test_daily_pipeline_steps.py -q
.........................................                                [100%]
```

All three suites exist and pass; `test_alert_gate.py` was present so no fallback list-drop was needed.

Lint/type check on the two production files:

```
uv run ruff check engine/ledger/run_log_store.py engine/schema/run_log.py engine/tests/
All checks passed!

uv run mypy engine/ledger/run_log_store.py engine/schema/run_log.py
Success: no issues found in 2 source files
```

Live run log still parses under the new validator:

```
uv run python -c "from engine.ledger.run_log_store import read_run_log; ..."
rows 6 statuses ['OK', 'SKIPPED']
```

## Files Created/Modified

- `engine/ledger/run_log_store.py` - `upsert_run_row`'s carry-forward guard extended with `row.status != "FAILED"`; docstring updated to state the narrowing; a new comment block above the guard documents the D-02 reasoning and the accepted trade-off
- `engine/schema/run_log.py` - `RunLogRow._coherent` gained a new clause immediately after the existing PARTIAL/FAILED-requires-errors check, rejecting `status == "FAILED" and committed == True`
- `engine/tests/test_run_log_store.py` - Two new tests added inside the `# --- upsert_run_row ---` block, immediately after `test_upsert_has_nothing_to_carry_forward_on_a_first_run`: `test_upsert_does_not_carry_commit_forward_onto_a_failed_rerun`, `test_upsert_still_carries_commit_forward_onto_a_partial_rerun`
- `engine/tests/test_run_log_schema.py` - New `# --- FAILED implies not committed ---` section added immediately after `test_failed_without_errors_rejected`, containing `test_failed_with_committed_true_rejected` and `test_partial_with_committed_true_accepted`

## Decisions Made

- **D-02** (plan-level, adopted as written): gate the carry-forward on `row.status`, do NOT reconcile `status` upward to PARTIAL. The accepted trade-off is stated plainly in the plan and confirmed unchanged during execution: a FAILED rerun's row now reports `committed=False`/`commit_sha=None` even though the day's earlier commit still exists in `git log`. `engine/checks/alert_gate.py::ALERT_STATUSES = ("PARTIAL", "FAILED")` (confirmed via read) still fires on the FAILED status regardless of what `committed` says, so no alerting coverage is lost.
- **D-03** (plan-level, adopted as written): add the invariant to `RunLogRow._coherent` in addition to the call-site gate. Confirmed live during Task 2 that `model_copy(update=...)` does not re-run validators (this is *why* the schema invariant alone could not have caught the original bug at the `upsert_run_row` call site -- it would only have surfaced later, as a `RunLogFormatError` on the next `read_run_log`). The call-site gate (Task 2a) is the actual fix; the validator (Task 2b) is defence-in-depth for every other `RunLogRow` constructor path, most notably `scripts/daily_engine.py::_build_run_log_row`, which uses `RunLogRow(...)` directly and therefore does validate.

## Deviations from Plan

### Auto-fixed Issues

None -- plan executed exactly as written for Tasks 1 and 2.

### Environment Notes (non-functional)

**1. [Environment] `IDX_POSTGRES_TEST_DSN` must be exported from `.env` before running the full-surface sweep**
- **Found during:** Task 3, Step 1's regression sweep.
- **Issue:** Running the exact command from 12-VERIFICATION.md without first exporting the shell environment variable produced `98 passed, 35 skipped` rather than `133 passed` -- the Postgres-backed tests in `test_journal_lock_retrofit.py`/`test_daily_engine.py` call `pytest.skip("IDX_POSTGRES_TEST_DSN unset")` (via `engine/tests/conftest.py`) rather than reading `.env` themselves. `.env` itself was present and correct (Docker container `idx-postgres` confirmed healthy via `docker ps`); the variable simply was not exported into the shell's environment.
- **Fix:** `set -a && source .env && set +a` before invoking pytest. No code change -- this is a shell-invocation detail, not a defect.
- **Files modified:** None.

**2. [Environment] Two expected non-plan commits appeared during the Task 3 integration sweep: `ops(OPS-02): 2026-06-15 run OK` and `brief(BRIEF-01): 2026-06-15 NO CHANGE`**
- **Found during:** Task 3, Step 1's `--run-integration` sweep.
- **Issue:** `test_daily_engine.py`'s integration tests run the real `daily_engine.run_date()` against the actual worktree for the fixed test date 2026-06-15, and its own git-committing code path (`_persist_run_log`/`_commit_brief`) creates real commits when `generated_at` (captured fresh per invocation) differs from the previously committed value. This is the exact, already-documented pattern noted in `12-03-SUMMARY.md`'s "Recurring stray modifications" item, and predates this plan (visible in the git log at session start: `69670dd ops(OPS-02)`, `1d82d72 brief(BRIEF-01)`, `069259e ops(OPS-02)`, etc., none of which are this plan's commits).
- **Confirmed unrelated to this plan's changes:** `git show --stat` on both of this plan's task commits (`779ef1c`, `218d698`) touches only `engine/tests/test_run_log_*.py`, `engine/ledger/run_log_store.py`, and `engine/schema/run_log.py` -- never `ledger/run_log.jsonl`, `reports/status.md`, `reports/daily/2026-06-15.md`, or `reports/scorecard.md`.
- **Action:** None needed -- the two commits are the test suite's own intended behavior (idempotent content, `generated_at` timestamp only differs), not a regression introduced by this plan. Left as-is per the existing precedent; not reverted.
- **Files modified:** None by this plan.

### Out of Scope (carried forward, not resolved by this plan)

Per the plan's explicit scope statement, the following two findings from `12-VERIFICATION.md`'s Gaps Summary remain open and were NOT touched:

- **Finding #2** -- the brief can narrate an unwritten grade. Touches Phase 6/9 rendering code, out of scope for this ledger/schema-only plan.
- **Finding #3** -- `_same_run_row_ignoring_timing` does not include `escalation` in its no-op comparison. Needs a design decision about comparing a non-`RunLogRow` argument; the verifier judged it low-likelihood and self-healing.

The orchestrator should carry both forward rather than assume they were swept up here.

## Issues Encountered

None blocking. Two environment notes recorded above, both non-functional and matching established precedent from plan 12-03.

## User Setup Required

None -- no external service configuration required.

## Threat Flags

None -- this plan operates entirely within the previously-declared trust boundary (`ledger/run_log.jsonl` <-> git history <-> `read_run_log`) and introduces no new external input, network call, or user-supplied data. See the plan's own `<threat_model>` for the full STRIDE register (all five threats already dispositioned `mitigate`/`accept` at plan-authoring time; none required revision during execution).

## Known Stubs

None. No hardcoded empty values, placeholder text, or unwired data sources were introduced by this plan's changes.

## Next Phase Readiness

- 12-VERIFICATION.md truth #8 is now verifiable: no persisted run-log row can carry `status="FAILED"` together with `committed=True` or a stale `commit_sha`, proven both by the live standalone reproduction (`FAILED False None`) and by two independent unit tests (call-site + schema level).
- Both items in 12-VERIFICATION.md's `missing:` list are delivered: the status-gated carry-forward (Task 2a) and the reproduction unit test (Task 1).
- 12-03's truth-#7 behavior is unchanged for OK/PARTIAL/SKIPPED reruns -- proven by the pre-existing `test_upsert_preserves_existing_commit_sha_when_rerun_made_no_commit` plus this plan's new PARTIAL narrowness guard, both passing.
- No regression: 133 tests pass on the full Phase 12 surface (129 previously-passing + 4 new), ruff and mypy strict are clean on both production files, and the live `ledger/run_log.jsonl` still parses.
- **OPS-03 moves from PARTIALLY SATISFIED to SATISFIED.**
- Findings #2 and #3 from 12-VERIFICATION.md's Gaps Summary remain open, out of scope, and unresolved -- explicitly carried forward for the orchestrator, not silently dropped.

---
*Phase: 12-ledger-write-safety-grading-fix*
*Completed: 2026-09-11*

## Self-Check: PASSED

- FOUND: engine/ledger/run_log_store.py
- FOUND: engine/schema/run_log.py
- FOUND: engine/tests/test_run_log_store.py
- FOUND: engine/tests/test_run_log_schema.py
- FOUND: .planning/phases/12-ledger-write-safety-grading-fix/12-04-SUMMARY.md
- FOUND: 779ef1c (Task 1 commit, in git log)
- FOUND: 218d698 (Task 2 commit, in git log)
