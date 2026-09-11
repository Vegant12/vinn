---
phase: 12-ledger-write-safety-grading-fix
verified: 2026-09-11T11:45:00+07:00
status: passed
score: 11/11 must-haves verified
overrides_applied: 0
re_verification:
  previous_status: gaps_found
  previous_score: 10/11
  gaps_closed:
    - "A same-date rerun's persisted run-log row is internally coherent (status is never FAILED while committed/commit_sha claim a successful brief commit)"
    - "Running the phase's own documented full-test-surface regression sweep does not write to, or commit into, the live production repository"
  gaps_remaining: []
  regressions: []
deferred: []
---

# Phase 12: Ledger Write Safety & Grading Fix Verification Report

**Phase Goal:** Automatic prediction grading actually works against a real matured prediction, and every writer of `ledger/predictions.jsonl` — including the grading step — goes through the same lock as `commit_decision`.
**Verified:** 2026-09-11T11:45:00+07:00
**Status:** passed
**Re-verification:** Yes — third pass, after the orchestrator's out-of-band root-cause fix (commit `5aae22f`) for the corruption finding surfaced during pass 2

## Summary

Pass 1 found and closed 9/10 truths (plan 12-04 closed the 10th — FAILED-rerun carry-forward incoherence). Pass 2 confirmed that closure but discovered, live and reproducibly, that this phase's own documented regression-sweep command corrupted the real production `ledger/run_log.jsonl` 2026-06-15 row and derived reports four times, because `scripts/daily_engine.py::main()` never threaded a `repo_root` argument through to `run_date()` — so the one test in the suite that calls `de.main(argv)` end-to-end (`test_main_with_start_end_iterates_and_continues_past_a_failing_date`) always wrote into the live checkout regardless of its own scratch-repo fixture.

Since pass 2, the orchestrator has: (1) restored the real 2026-06-15 data a second time via `git reset --hard e7d715d` + cherry-pick, cleanly discarding 8 synthetic commits that were never pushed; (2) fixed the cross-phase `test_notify_daily.py` regression from 12-04's new schema invariant; (3) implemented the actual root-cause fix — a `--repo-root` CLI flag on `scripts/daily_engine.py`, defaulting to `REPO_ROOT` (production behavior byte-for-byte unchanged) and threaded into `run_date()`; (4) updated the offending test to pass `--repo-root` pointed at its scratch fixture.

This verification independently confirmed all of the above by direct source reading and live re-execution, not by trusting the orchestrator's narrative.

## Goal Achievement

### Observable Truths

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | `store.write_graded_fields()` runs inside the same `journal_lock` every other writer of `ledger/predictions.jsonl` uses; a concurrent `commit_decision()` call fails loudly instead of losing either writer's change (ROADMAP SC1, JRNL-02) | ✓ VERIFIED | `scripts/daily_engine.py:894` `with journal_lock(repo_root):` wraps `store.write_graded_fields`; `test_grading_write_takes_the_lock` passes live in this session's `mcp-servers`-env sweep (120 passed). |
| 2 | `daily_engine.py` reaches mutual exclusion only through `engine.journal.cas.journal_lock` — no second lock primitive | ✓ VERIFIED | `grep -c 'with journal_lock(repo_root):' scripts/daily_engine.py` = 3 (unchanged by the `--repo-root` fix, which only threads the existing parameter); no `FileLock(` in the file. |
| 3 | `test_ledger04_grades_a_matured_prediction_and_the_scorecard_reflects_it` passes live against a real matured prediction (ROADMAP SC2, LEDGER-04) | ✓ VERIFIED | Passes in this session's `daily-engine`-env sweep of `engine/tests/test_daily_engine.py` (34/34 passed, isolated run). |
| 4 | `reports/scorecard.md` reflects a real graded row after a live run (ROADMAP SC4, LEDGER-05) | ✓ VERIFIED | Same test's scorecard assertion (`\| Graded (matured) \| 1 \|`) passes live in this session. |
| 5 | `test_rerun_with_identical_content_makes_no_commit` passes live (ROADMAP SC3, OPS-03) | ✓ VERIFIED | Passes in this session's sweep. |
| 6 | A same-date rerun whose business-relevant fields are unchanged adds no new commit; a rerun whose status/errors/decisions/graded/tokens/ack DOES change still commits | ✓ VERIFIED | Unchanged since pass 2; `_same_run_row_ignoring_timing` untouched by the `--repo-root` fix (`git diff --stat 1d4fe88..5aae22f -- scripts/daily_engine.py` shows only the two hunks quoted below). |
| 7 | A same-date rerun that made no new brief commit does not erase the day's existing `commit_sha` from the run-log row | ✓ VERIFIED | `test_upsert_preserves_existing_commit_sha_when_rerun_made_no_commit` and `test_upsert_still_carries_commit_forward_onto_a_partial_rerun` both pass in this session's `mcp-servers`-env sweep. |
| 8 | The persisted run-log row is never internally incoherent (a `FAILED`-status row never simultaneously claims `committed=True` with a stale `commit_sha`) | ✓ VERIFIED (closed by 12-04, confirmed stable) | `upsert_run_row`'s carry-forward gated on `row.status != "FAILED"` (`engine/ledger/run_log_store.py:107`); `RunLogRow._coherent` rejects the incoherent combination at validation time (`engine/schema/run_log.py:69`). `test_upsert_does_not_carry_commit_forward_onto_a_failed_rerun` and `test_failed_with_committed_true_rejected` both pass live this session. |
| 9 | The first run for a date always commits, including when a previous invocation's commit was refused by a held lock | ✓ VERIFIED | `test_daily_engine_idempotent.py` full suite passes live in this session's `mcp-servers`-env sweep. |
| 10 | `engine/ledger/store.py` is unchanged by this phase (fix stays caller-side only, per plan 12-01) | ✓ VERIFIED | `git diff --stat -- engine/ledger/store.py` across all Phase 12 commits (12-01 through the `5aae22f` root-cause fix) still produces no output. |
| 11 | Running the phase's own documented full-test-surface regression sweep does not write to, or commit into, the live production repository | ✓ VERIFIED (closed this pass) | See "Root-cause fix verification" below. Reproduced the exact failure mode was structural (missing `repo_root` plumbing); fix (`5aae22f`) verified by direct source read and by re-running the same sweep twice in this session with `git status -- ledger/ reports/` checked immediately after each run — both times clean, HEAD unchanged, zero new commits. |

**Score:** 11/11 truths verified.

### Root-Cause Fix Verification (Truth #11)

**Read `scripts/daily_engine.py` directly** (not trusting the commit message):

- `_parse_args` (lines 1165-1173) adds `--repo-root`, `type=str`, `default=None`.
- `main()` (line 1241): `repo_root = Path(args.repo_root) if args.repo_root else REPO_ROOT` — default is byte-for-byte the pre-fix behavior.
- `main()` (line 1275): `run_date(conn, day=day, dry_run=..., notify=..., ingest=..., skip_if_complete=skip_if_complete, repo_root=repo_root)` — the previously-missing argument is now threaded through.
- The early-return path (`if not args.date and not (args.start and args.end): return 1`, line 1237-1239) fires **before** `repo_root` is even computed, confirming the other `de.main(["daily_engine.py"])` caller in the suite (`test_main_with_no_date_and_no_range_prints_usage_and_returns_1`) never touches the repo and needed no change.
- `grep` confirms `test_main_with_start_end_iterates_and_continues_past_a_failing_date` (the one test that calls `de.main(argv)` end-to-end) now passes `"--repo-root", str(daily_repo)` in its `argv` list — the only other `main()` caller in the entire test suite (`test_manual_disclosure_entry.py`) is an unrelated script.

**Live re-execution (this session, independent of the orchestrator's own reported runs):**

1. Ran the `daily-engine` CI job's exact test file list (`test_brief_render.py test_brief_gaps.py test_brief_load.py test_scorecard.py test_ledger_store.py test_daily_grading.py test_ledger_coverage.py test_record_override.py test_daily_engine.py -q --run-integration`) with only `IDX_POSTGRES_TEST_DSN` set (matching `.github/workflows/ci.yml`'s `daily-engine` job env exactly, via `env -i`). Result: only the two pre-existing, documented `test_brief_load.py` failures (`CalendarRangeError`, unrelated to Phase 12 — see `deferred-items.md`); every other test including the fixed `test_main_with_start_end_...` passed.
2. **Immediately** ran `git status -- ledger/ reports/` — clean, no new commits, HEAD still `5aae22f`.
3. Ran the `mcp-servers` CI job's Phase-12 file set (`test_journal_lock_retrofit.py test_phase8_coverage.py test_run_log_store.py test_daily_engine_idempotent.py test_run_log_schema.py test_heartbeat.py test_notify_daily.py --run-integration`) with `IDX_POSTGRES_TEST_DSN` + `IDX_EGRESS_LABEL=ci-mcp-servers` set (matching that job's env exactly). Result: 120 passed, 0 failed.
4. **Immediately** ran `git status -- ledger/ reports/` again — clean.
5. Confirmed `40be190` (the corrupted commit from pass 2) is not an ancestor of HEAD (`git merge-base --is-ancestor 40be190 HEAD` → false) — cleanly discarded, never pushed to `origin/main`.
6. Confirmed `git diff e7d715d HEAD -- ledger/ reports/` is empty — the restored 2026-06-15 row (6 decisions, 1,232,291 tokens, `commit_sha=9b50445`, `committed=true`) is byte-identical to the known-good restoration, and remains so after every test run in this session.

This directly disproves the corruption class rather than merely trusting that it "should" be fixed — the exact reproduction steps from pass 2 were re-run against the current HEAD and produced no corruption.

### Required Artifacts

| Artifact | Expected | Status | Details |
|----------|----------|--------|---------|
| `engine/ledger/run_log_store.py::upsert_run_row` | Carry-forward gated on `row.status != "FAILED"` | ✓ VERIFIED | Unchanged since pass 2; confirmed present. |
| `engine/schema/run_log.py::RunLogRow._coherent` | Rejects `status=="FAILED" and committed==True` | ✓ VERIFIED | Unchanged since pass 2; confirmed present. |
| `scripts/daily_engine.py::_parse_args` / `main()` | `--repo-root` flag threaded into `run_date()` | ✓ VERIFIED | Read directly this session; lines 1165-1173 (flag) and 1241, 1275 (threading). Default preserves production behavior. |
| `engine/tests/test_daily_engine.py::test_main_with_start_end_iterates_and_continues_past_a_failing_date` | Passes `--repo-root` pointed at `daily_repo` scratch fixture | ✓ VERIFIED | Read directly this session; `"--repo-root", str(daily_repo)` present in `argv`. |
| `ledger/run_log.jsonl` (production data) | Real 2026-06-15 row intact, matching `e7d715d`'s restoration | ✓ VERIFIED | Read directly: `status=OK`, `decisions=6`, `token_usage=1232291`, `committed=true`, `commit_sha=9b50445`. `git diff e7d715d HEAD` empty. `git status -- ledger/ reports/` clean before and after two full regression-sweep re-runs in this session. |

### Key Link Verification

| From | To | Via | Status | Details |
|------|-----|-----|--------|---------|
| `engine/ledger/run_log_store.py::upsert_run_row` | `RunLogRow.status` | `row.status != "FAILED"` gate | ✓ WIRED | Unchanged since pass 2. |
| `engine/schema/run_log.py::RunLogRow._coherent` | `engine/schema/run_log.py::run_status` | Validator encodes `run_status()`'s own rule | ✓ WIRED | Unchanged since pass 2. |
| `scripts/daily_engine.py::main` | `scripts/daily_engine.py::run_date`'s `repo_root` parameter | `--repo-root` CLI flag, threaded at call site | ✓ WIRED (fixed this pass) | Previously `NOT_WIRED` (pass 2 finding). Now: `repo_root=repo_root` passed at the `run_date(...)` call inside `main()`'s per-date loop (line 1275). |

### Behavioral Spot-Checks

| Behavior | Command | Result | Status |
|----------|---------|--------|--------|
| `daily-engine` CI job scope, exact env | `env -i ... IDX_POSTGRES_TEST_DSN=... uv run pytest <9 files> -q --run-integration` | 2 pre-existing unrelated failures (`test_brief_load.py`), all else passed | ✓ PASS |
| `mcp-servers` CI job Phase-12 scope, exact env | `env -i ... IDX_POSTGRES_TEST_DSN=... IDX_EGRESS_LABEL=ci-mcp-servers uv run pytest <7 files> --run-integration` | `120 passed in 9.86s` | ✓ PASS |
| Repo integrity immediately after each sweep | `git status -- ledger/ reports/` (run twice, once per sweep above) | `nothing to commit, working tree clean` both times | ✓ PASS |
| Corrupted commit discarded, not merely hidden | `git merge-base --is-ancestor 40be190 HEAD` | exit 1 (not an ancestor) | ✓ PASS |
| Restored row matches known-good state | `git diff e7d715d HEAD -- ledger/ reports/` | empty | ✓ PASS |
| ruff clean on touched files | `uv run ruff check scripts/daily_engine.py engine/tests/test_daily_engine.py` | `All checks passed!` | ✓ PASS |
| mypy strict clean | `uv run mypy scripts/daily_engine.py` | `Success: no issues found in 1 source file` | ✓ PASS |
| No other unguarded `de.main()` callers | `grep -rn "de\.main(\|daily_engine\.main("  engine/tests/*.py` | Only 2 callers: the no-args early-return test (never reaches `repo_root`) and the now-fixed end-to-end test | ✓ PASS |

### Requirements Coverage

| Requirement | Source Plan | Description | Status | Evidence |
|-------------|-------------|--------------|--------|----------|
| JRNL-02 | 12-01 | Writes use compare-and-swap against the expected commit, so a concurrent write fails loudly instead of clobbering | ✓ SATISFIED | Grading write is lock-guarded; `test_grading_write_takes_the_lock` passes live this session. |
| LEDGER-04 | 12-02 | Grading runs automatically in the daily engine when a prediction matures | ✓ SATISFIED | `test_ledger04_...` passes live this session (isolated `test_daily_engine.py` run, 34/34). |
| LEDGER-05 | 12-02 | `reports/scorecard.md` regenerates daily with raw counts and no interpretation | ✓ SATISFIED | Same test's scorecard assertion passes; production `reports/scorecard.md` reflects the restored, intact ledger data (no longer showing the pass-2 corruption's stale "0 predictions"). |
| OPS-03 | 12-03, 12-04 | Pipelines are keyed so that a rerun for the same date produces the same result | ✓ SATISFIED | All rerun-idempotency and FAILED-coherence tests pass; the corruption-class defect (truth #11) that threatened this requirement's spirit is now closed. |

**REQUIREMENTS.md documentation-sync note (carried forward, still unresolved, non-functional):** `LEDGER-04`, `LEDGER-05`, and `JRNL-02` still show `[ ]`/"Pending" in `.planning/REQUIREMENTS.md`'s checklist and traceability table (lines 55-56, 156, 318-319, 388); `OPS-03` already shows `[x]`/"Complete" (line 139, 377). This has been flagged in both prior verification passes and remains true as of this pass — the "evolve REQUIREMENTS.md after phase completion" step has still not run for Phase 12. This is a documentation-lag issue, not a functional gap: all four requirements are demonstrably satisfied in the codebase and by live test evidence above. Flagged again for the orchestrator to close out, but does not block `passed` status for this phase's actual deliverable.

### Anti-Patterns Found

| File | Line | Pattern | Severity | Impact |
|------|------|---------|----------|--------|
| `scripts/daily_engine.py` (pre-existing, carried forward, unchanged) | ~906, 966 | `graded_count`/brief's matured-prediction section render from in-memory `grading_outcome` regardless of whether `_write_graded` actually persisted | ⚠️ Warning — same finding as prior verification, still out of scope for JRNL-02's literal text | Unchanged; carried forward for visibility only. |
| `scripts/daily_engine.py::_persist_run_log` (pre-existing) | — | Commit-suppression compares only `RunLogRow` fields; `reports/status.md` also depends on the separately-passed `escalation` argument | ℹ️ Info — same finding as prior verification, unchanged, self-healing | Carried forward for visibility only. |
| `.planning/REQUIREMENTS.md` | 55-56, 156 | Three of four Phase 12 requirement IDs still marked `[ ]`/Pending despite being satisfied | ℹ️ Info — documentation lag, not a functional defect | See Requirements Coverage note above. |

No blocker-severity anti-patterns found. The truth-#11 corruption class (previously the sole blocker) is closed and independently re-verified in this session.

### Human Verification Required

None. Every truth was verified programmatically this session: live pytest runs matched exactly to their real CI job's environment, direct source reading of the fix, `git log`/`git diff`/`git merge-base` inspection of repository history, and immediate `git status` checks after every test run that exercises `main()` end-to-end.

### Gaps Summary

No gaps remain. Both items that blocked `passed` status in prior passes are closed:

1. **Truth #8** (FAILED-rerun run-log incoherence) — closed by plan 12-04, re-confirmed stable in this pass.
2. **Truth #11** (regression-sweep corrupting the live repo) — closed by the orchestrator's out-of-band root-cause fix (`5aae22f`), independently verified in this pass by direct source reading of the fix, live re-execution of both CI jobs' exact test scopes with matching environments, and `git status`/`git diff`/`git merge-base` checks confirming zero repo mutation and a byte-identical restoration of the real 2026-06-15 production data.

Phase 12's goal — automatic prediction grading working against a real matured prediction, with every writer of `ledger/predictions.jsonl` going through the same lock as `commit_decision` — is achieved and verified. The phase is also, as a side effect of the pass-2 discovery and this pass's closure, now safe to re-run its own regression suite without risk to production data.

---

*Verified: 2026-09-11T11:45:00+07:00*
*Verifier: Claude (gsd-verifier)*
