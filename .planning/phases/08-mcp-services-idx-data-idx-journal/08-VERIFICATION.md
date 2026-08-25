---
phase: 08-mcp-services-idx-data-idx-journal
verified: 2026-08-25T12:05:00Z
status: passed
score: 5/5 must-haves verified (roadmap success criteria)
overrides_applied: 0
re_verification:
  previous_status: gaps_found
  previous_score: 4/5
  gaps_closed:
    - "Two writers racing on the same position produce one commit and one loud failure, never a silent overwrite (ROADMAP Success Criterion 3 / JRNL-02) -- scripts/daily_engine.py::_persist_run_log's OPS-02 commit path is now serialised behind engine/journal/cas.py::journal_lock, closing the second (previously unlocked) git-committing path"
  gaps_remaining: []
  regressions: []
---

# Phase 8: MCP Services (idx-data, idx-journal) Verification Report

**Phase Goal:** The system's state becomes interrogable in conversation and writable through a single doorway that fails loudly rather than silently overwriting.
**Verified:** 2026-08-25
**Status:** passed
**Re-verification:** Yes — after gap closure (plan 08-10)

## Gap Closure Confirmation (JRNL-02)

The prior verification (score 4/5) found that `scripts/daily_engine.py` had TWO independent
git-committing code paths, but plan 08-05 only wrapped one (`_commit_brief`) in
`engine/journal/cas.py::journal_lock`. The second path, `_persist_run_log` (the separate
`ops(OPS-02)` commit for `ledger/run_log.jsonl` and `reports/status.md`, called on both the
trading-day and market-holiday paths), committed with no lock at all — a real avenue for a
concurrent `idx-journal` writer's staged files to be swept into an unrelated commit, since `git
commit` with no pathspec commits the entire staged index.

Plan 08-10 (`gap_closure: true`) closed this. Verified directly against the actual code, not the
SUMMARY's claims:

- **Code inspection** (`scripts/daily_engine.py` lines 169–203): `_persist_run_log`'s `git add` →
  `git diff --cached` → `git commit` sequence now sits inside `with journal_lock(repo_root):`,
  structurally identical to `_commit_brief`'s existing pattern. `upsert_run_row` and the
  `status.md` render/write remain outside the lock (by design — a refused commit must still leave
  the run recorded on disk for the OPS-04 watchdog). On a `JournalLockUnavailable`, the exception
  is re-raised with the run date attached, matching `_commit_brief`'s loud-failure contract.
- **Static invariants confirmed by grep:** `grep -c "with journal_lock(repo_root):" scripts/daily_engine.py` → `2`. `grep -n "FileLock(" scripts/daily_engine.py` → no match (exit 1). Both are the plan's own acceptance gates, independently reproduced here.
- **Test suite run live** (Postgres test container `idx-postgres` on `127.0.0.1:5433`, `idx_test` DB):
  - `uv run pytest --run-integration engine/tests/test_journal_lock_retrofit.py -q` → **7 passed, 0 failed** (up from the prior verification's reproduced 3/5). Includes the new
    `test_held_lock_cannot_sweep_another_writers_staged_file` (the exact reproduction of the gap:
    with the lock held externally, a concurrent writer's staged `positions/<T>.md` edit survives a
    full `run_date()` call still staged-and-uncommitted, with a flat commit count) and
    `test_run_log_commit_takes_the_lock` (calling `_persist_run_log` directly with the lock held
    raises `JournalLockUnavailable`, makes no commit, and the run-log file still exists on disk).
  - `uv run pytest --run-integration engine/tests/test_record_override.py engine/tests/test_idx_journal_cas.py engine/tests/test_commit_decision.py engine/tests/test_phase8_coverage.py -q` → **97 passed, 0 failed** (no regression on the already-VERIFIED CAS/atomicity/override paths).
  - `engine/tests/test_phase8_coverage.py` → **15 passed** (14 + new
    `test_daily_engine_has_no_unlocked_git_commit`, a static invariant that the count of `git
    commit` call sites in `daily_engine.py` equals the count of `journal_lock` blocks, both = 2).
  - Full default suite `uv run pytest -q` → exit 0, same single pre-existing documented snapshot-report line as before ("1 snapshot failed. 10 snapshots passed." — a syrupy report line, not a pytest failure).
  - `uv run ruff check scripts/daily_engine.py engine/tests/test_journal_lock_retrofit.py engine/tests/test_phase8_coverage.py RUNBOOK.md` → all checks passed. `uv run mypy engine/journal/ scripts/daily_engine.py` → no issues.
- **Scope discipline confirmed:** `git show 3c5aceb --stat` and `git show 75fe17b --stat` (the two 08-10 commits) touch only `scripts/daily_engine.py`, `engine/tests/test_journal_lock_retrofit.py`, `engine/tests/test_phase8_coverage.py`, `RUNBOOK.md` — no file already marked VERIFIED in the prior report (`mcp_servers/**`, `engine/journal/cas.py`, `engine/ledger/store.py`, `scripts/record_override.py`) was touched.
- **RUNBOOK.md documentation:** `### Known limits (Phase 8)` gained a new bullet (confirmed present, placed after the existing T-08-34 bullet, which is byte-identical to before — `grep -c "T-08-34" RUNBOOK.md` unchanged at 4) naming the residual, accepted leftover-staged-index sweep window (a *previously*-staged, not concurrently-staged, file from an already-documented T-08-34-class failure) with its precondition, rationale, recovery, and revisit trigger.
- **No shortcut taken on the stale-premise test:** `test_daily_engine_commit_succeeds_when_lock_is_free`'s assertion was corrected from `before + 1` to `before + 2` with added subject/order assertions (`ops(OPS-02)` then `brief(BRIEF-01)` in `git log` newest-first order) — this is a legitimate correction (Phase 7's OPS-02 commit already made `run_date` a two-commit operation before Phase 8 began), not a loosened gate. Confirmed no `xfail`, `skip`, or `>= before` present via grep.

**Conclusion: the gap is closed.** `daily_engine.py` now has zero git-committing code paths that
run outside `journal_lock`, on either the trading-day or skipped-day path (the lock sits inside
`_persist_run_log`, which both call sites route through). A held lock produces zero new commits
from a full `run_date()` call, on both the flat-commit-count assertion and the direct
staged-file-survives-uncommitted proof.

## Goal Achievement

### Observable Truths (Success Criteria from ROADMAP.md)

| # | Truth | Status | Evidence |
|---|---|---|---|
| 1 | Ad-hoc question about a holding answered from stored thesis, live indicators, IPS limits together, every figure with as-of/source, nulls explicit | ✓ VERIFIED | Unchanged from prior verification — `Envelope[T]` model_validator, operator live sign-off (08-09-SUMMARY.md). Quick regression: `test_idx_data_no_general_query.py`, `test_idx_journal_reads.py` re-run clean. |
| 2 | Read-only service exposes named/typed tools per concern, no general query interface, survives cold start statelessly, requires authentication | ✓ VERIFIED | Unchanged — 14 tools, `test_idx_data_no_general_query.py`/`test_idx_data_cold_start.py` re-run clean (both pass). D-06 design decision for DSVC-05 unchanged. |
| 3 | Two writers racing on the same position produce one commit and one loud failure, never a silent overwrite | ✓ VERIFIED | **Gap closed this cycle.** idx-journal's own CAS+lock path unchanged and proven; `daily_engine.py`'s second commit path (`_persist_run_log`) is now locked and proven by direct reproduction (`test_held_lock_cannot_sweep_another_writers_staged_file`). `record_override.py` unchanged, still 38/38 (spot-checked via the combined 97-test run). |
| 4 | A rating/conviction change only through the single transactional call; plain update touching rating/conviction rejected; commit messages narrative | ✓ VERIFIED | Unchanged — `test_commit_decision.py` re-run clean (part of the 97-test regression run). |
| 5 | Decision reached interactively lands in both event log and prediction ledger; unreachable journal aborts caller | ✓ VERIFIED | Unchanged — `assert_journal_writable` unmodified; operator live sign-off (08-09-SUMMARY.md) still stands. |

**Score:** 5/5 truths verified

### Required Artifacts (delta from prior report — unchanged artifacts not re-listed in full)

| Artifact | Expected | Status | Details |
|---|---|---|---|
| `scripts/daily_engine.py` (retrofit) | Both commit paths (`_commit_brief`, `_persist_run_log`) serialized behind shared `journal_lock` | ✓ VERIFIED | Was ⚠️ PARTIAL — now both paths locked; code-inspected at lines 169–203 and 396–ish; grep confirms exactly 2 `journal_lock` blocks, 0 `FileLock(` |
| `engine/tests/test_journal_lock_retrofit.py` | Full retrofit proof, incl. staged-index sweep proof | ✓ VERIFIED | 7/7 pass live; contains `test_held_lock_cannot_sweep_another_writers_staged_file` |
| `engine/tests/test_phase8_coverage.py` | Static coverage assertion of no unlocked commit path | ✓ VERIFIED | 15/15 pass live; contains `test_daily_engine_has_no_unlocked_git_commit` |
| `RUNBOOK.md` | Phase 8 known-limits register documents the closed race + residual window | ✓ VERIFIED | New bullet present, T-08-34 bullet unchanged |

All other artifacts from the prior report (`mcp_servers/envelope.py`, `idx_data` server/tools,
`engine/journal/cas.py`, `engine/ledger/store.py`, `idx_journal` health/reads/writes,
`record_override.py`, `.github/workflows/ci.yml` mcp-servers job) are unchanged since the prior
verification and were spot-checked via the 97-test regression run above — no regression found.

### Key Link Verification (delta)

| From | To | Via | Status | Details |
|---|---|---|---|---|
| `scripts/daily_engine.py::_persist_run_log` | `engine/journal/cas.py::journal_lock` | shared advisory lock | ✓ WIRED | Was ✗ NOT WIRED — now confirmed in code and by 7/7 passing retrofit tests, incl. direct sweep-proof |

All other key links unchanged from the prior report and were not disturbed by plan 08-10's `files_modified` list.

### Behavioral Spot-Checks

| Behavior | Command | Result | Status |
|---|---|---|---|
| daily_engine.py + record_override.py lock retrofit | `uv run pytest --run-integration engine/tests/test_journal_lock_retrofit.py -q` | 7/7 passed | ✓ PASS (was ✗ FAIL — 3/5) |
| Sibling regression: CAS, commit_decision, record_override, phase8 coverage | `uv run pytest --run-integration engine/tests/test_record_override.py engine/tests/test_idx_journal_cas.py engine/tests/test_commit_decision.py engine/tests/test_phase8_coverage.py -q` | 97/97 passed | ✓ PASS |
| Full default suite | `uv run pytest -q` | exit 0, 1 pre-existing documented snapshot line | ✓ PASS |
| Static invariant: 2 locked blocks, 0 bare FileLock | `grep -c "with journal_lock(repo_root):"` / `grep -c "FileLock("` | `2` / `0` | ✓ PASS |
| Lint/type gates | `uv run ruff check ...`, `uv run mypy ...` | all clean | ✓ PASS |

### Requirements Coverage

| Requirement | Source Plan | Description | Status | Evidence |
|---|---|---|---|---|
| JRNL-02 | 08-03, 08-05, 08-10 | CAS at branch head, concurrent writers → one commit, one failure | ✓ SATISFIED | Gap closed this cycle — both `daily_engine.py` commit paths and `record_override.py` now serialize behind the one shared lock, proven by direct concurrent-writer reproduction |

All other 13 requirement IDs (DSVC-01..05, JRNL-01, JRNL-03..07, INT-01, INT-02) are unchanged
since the prior verification, where each was already marked ✓ SATISFIED with concrete evidence,
and no plan or file supporting them was touched by 08-10. No orphaned requirements.

**Note (documentation lag, not a functional gap):** `.planning/REQUIREMENTS.md`'s per-requirement
checkbox list still shows most Phase 8 IDs (JRNL-01, JRNL-03..07, DSVC-01, DSVC-04, DSVC-05,
INT-01, INT-02) as unchecked/"Pending" in its status table, even though this and the prior
verification found concrete functional evidence for all of them. Only DSVC-02, DSVC-03 (commit
`97ad8e5`) and now JRNL-02 (commit `9152222`) have had their checkboxes updated. This is a stale
tracking artifact — individual plans only updated the checkbox for their own primary requirement
— not a sign the underlying work is missing (functional evidence for each was independently
re-confirmed by the passing test suites above). Recommend a documentation-only follow-up to
reconcile `.planning/REQUIREMENTS.md`'s checkboxes with `08-VERIFICATION.md`'s Requirements
Coverage table, but this does not block Phase 8's goal.

### Anti-Patterns Found

None introduced by plan 08-10. `scripts/daily_engine.py`'s new lock block, the four new/modified
tests, and the RUNBOOK bullet contain no TODO/FIXME/placeholder patterns; ruff and mypy both pass
clean on the changed files.

Unrelated, pre-existing, out-of-Phase-8-scope items noted for completeness (unchanged from prior
verification, not touched by 08-10, not blocking this phase's goal):
- `scripts/daily_engine.py::main()`'s `repo_root`-threading bug and `test_daily_engine.py`'s
  `_seed_index_daily` seed-data bug (Phase 6/7 scope). 08-10-SUMMARY.md confirms the same 4-failed/
  11-passed baseline before and after this plan, and the known-dangerous
  `test_main_with_start_end_iterates_and_continues_past_a_failing_date` was deliberately deselected
  during local verification, per the plan's own instruction — consistent with what this
  verification pass observed.
- The prior verification's URGENT repo-integrity finding (four local-only commits —
  `562fcf0`/`ff33255`/`3282eb9`/`dd38300` — landed on `main` by the dangerous test above) has been
  remediated: `git merge-base --is-ancestor` confirms none of the four are ancestors of the current
  `HEAD`, meaning they were reset off the branch as the prior report recommended. A separate,
  earlier commit with similar synthetic content (`c985f50`, dated 2026-08-22, predating the prior
  verification pass) remains part of `main`'s history and its file (`reports/daily/2026-06-15.md`)
  is still tracked — this is a distinct, older incident outside this phase's `files_modified` and
  outside this re-verification's JRNL-02 scope; flagged here only for visibility, not as a Phase 8
  gap.
- Two files unrelated to Phase 8 (`reports/daily/2024-08-20.md`, `.planning/config.json`) are
  locally modified/untracked in the working tree at the time of this verification. Neither is
  named in any Phase 8 plan's `files_modified`, and neither was touched by this verification's own
  commands (confirmed by file mtimes predating this session's test runs). Not a Phase 8 concern.

### Human Verification Required

None. INT-01 and JRNL-07 were already confirmed live by the operator (08-09-SUMMARY.md, unchanged
this cycle). The JRNL-02 gap closure is fully verifiable programmatically (direct reproduction of
the concurrent-writer scenario via `test_held_lock_cannot_sweep_another_writers_staged_file`) and
was exercised live against a real Postgres test database and real scratch git repos in this
verification pass, not merely read from the SUMMARY.

### Gaps Summary

No gaps remain. The single gap from the prior verification — `scripts/daily_engine.py`'s second,
unlocked git-committing path (`_persist_run_log`, the OPS-02 run-log commit) — is closed. Verified
independently in this pass by: (1) direct code inspection confirming the `journal_lock` wrap
matches `_commit_brief`'s established pattern, (2) live execution of the full retrofit test suite
(7/7 pass, including a new test that reproduces the exact concurrent-writer sweep scenario the
prior verification demonstrated as broken), (3) a 97-test regression run across every previously-
VERIFIED sibling suite (CAS, commit_decision, record_override, phase8 coverage) showing zero
regressions, (4) static grep invariants matching the plan's own acceptance criteria, and (5)
confirmation that plan 08-10's two commits touched only the four files the plan declared, leaving
every already-VERIFIED artifact untouched.

Phase 8's goal — the system's state becomes interrogable in conversation and writable through a
single doorway that fails loudly rather than silently overwriting — is now fully achieved: all
three writers of the shared working tree (`idx-journal`'s own writes, `daily_engine.py`'s two
commit paths, and `record_override.py`) serialize behind the one shared `journal_lock`, and the
prior gap's exact failure mode is now covered by a passing regression test.

---

_Verified: 2026-08-25_
_Verifier: Claude (gsd-verifier)_
