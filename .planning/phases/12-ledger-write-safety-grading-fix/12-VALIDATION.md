---
phase: 12
slug: ledger-write-safety-grading-fix
status: planned
nyquist_compliant: true
wave_0_complete: false
created: 2026-09-10
---

# Phase 12 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 9.1.1, with a custom `--run-integration` marker gating live-Postgres tests |
| **Config file** | `pyproject.toml` `[tool.pytest.ini_options]` (`testpaths = ["engine/tests"]`, `markers = ["integration: requires a live PostgreSQL; run with --run-integration"]`) |
| **Quick run command** | `uv run pytest engine/tests/test_daily_engine.py -q` (non-integration only — the four failing tests are all `@pytest.mark.integration` and are silently skipped without `--run-integration`) |
| **Full suite command** | `set -a && source .env && set +a && uv run pytest engine/tests/test_daily_engine.py engine/tests/test_journal_lock_retrofit.py engine/tests/test_phase8_coverage.py -q --run-integration` |
| **Estimated runtime** | ~30-60s (live Postgres container `idx-postgres` required) |

---

## Sampling Rate

- **After every task commit:** Run the specific test(s) the task targets, with `--run-integration` and the live Postgres container up (see Per-Task map below).
- **After every plan wave:** `uv run pytest engine/tests/test_daily_engine.py engine/tests/test_journal_lock_retrofit.py engine/tests/test_phase8_coverage.py engine/tests/test_daily_grading.py engine/tests/test_ledger_store.py -q --run-integration`
- **Before `/gsd-verify-work`:** Full suite (above) must be green, plus the exact CI `daily-engine` and `mcp-servers` job command sets (`.github/workflows/ci.yml` lines 248-256, 264+) passing locally.
- **Max feedback latency:** ~60 seconds (live integration suite).

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| 12-01-T1 | 01 | 1 | JRNL-02 | T-12-01, T-12-02 | Wave-0 gap closed in-plan: new `test_grading_write_takes_the_lock` proves `write_graded_fields` is refused while `journal_lock` is externally held — `ledger-write:` error in `outcome.errors`, `graded_at` stays `None`, ledger file byte-identical, no crash. Must fail RED at this task's commit. | integration | `uv run pytest "engine/tests/test_journal_lock_retrofit.py::test_grading_write_takes_the_lock" -q --run-integration` | ❌ test — created by this task | ⬜ pending |
| 12-01-T2 | 01 | 1 | JRNL-02 | T-12-01, T-12-04 | `store.write_graded_fields` call site wrapped in `with journal_lock(repo_root):` inside `_write_graded`; static invariant split to 2 commit call sites / 3 lock blocks in the same commit | integration + unit | `uv run pytest engine/tests/test_journal_lock_retrofit.py engine/tests/test_phase8_coverage.py -q --run-integration` | ✅ file exists | ⬜ pending |
| 12-02-T1 | 02 | 1 | LEDGER-04, LEDGER-05 | T-12-05, T-12-06 | Matured prediction is graded, only the six graded fields change, and `reports/scorecard.md` renders `\| Graded (matured) \| 1 \|` — `made_at` moved inside the fixture's seeded window, fixture NOT widened, `grading.py` NOT touched | integration | `uv run pytest "engine/tests/test_daily_engine.py::test_ledger04_grades_a_matured_prediction_and_the_scorecard_reflects_it" -q --run-integration` | ✅ exists, currently red | ⬜ pending |
| 12-02-T2 | 02 | 1 | *(none — scope-adjacent, 12-RESEARCH.md OQ2)* | — | `test_quiet_day_...` asserts the real two-commit contract (brief then ops(OPS-02), brief at `HEAD~1`); `test_non_trading_date_...` punches a real calendar hole by deleting the interior `COMPOSITE` row and asserts the skip still commits its SKIPPED row | integration | `uv run pytest "engine/tests/test_daily_engine.py::test_quiet_day_writes_brief_and_scorecard_and_makes_one_commit" "engine/tests/test_daily_engine.py::test_non_trading_date_is_a_clean_skip" -q --run-integration` | ✅ exists, currently red | ⬜ pending |
| 12-03-T1 | 03 | 2 | OPS-03 | T-12-10 | `RUN_LOG_TIMING_FIELDS`/`RUN_LOG_BUSINESS_FIELDS` partition `RunLogRow` exactly and disjointly; `upsert_run_row` carries `committed`/`commit_sha` forward on a no-commit rerun but still lets a real new sha overwrite | unit | `uv run pytest engine/tests/test_run_log_store.py engine/tests/test_run_log_schema.py engine/tests/test_heartbeat.py -q` | ❌ 4 tests — created by this task | ⬜ pending |
| 12-03-T2 | 03 | 2 | OPS-03 | T-12-08, T-12-09 | Same-date rerun with unchanged non-timing fields makes no commit (HEAD-anchored comparison, `git add` skipped entirely); first run and lock-refused-then-retried run still commit | integration | `uv run pytest "engine/tests/test_daily_engine.py::test_rerun_with_identical_content_makes_no_commit" engine/tests/test_daily_engine_idempotent.py engine/tests/test_phase8_coverage.py -q --run-integration` | ✅ exists, currently red | ⬜ pending |
| 12-03-T3 | 03 | 2 | OPS-03 (record) | T-12-08 | Corrected diagnosis recorded in the test's own docstring with no assertion weakened; full phase surface + CI `daily-engine` job command set green locally | integration | `uv run pytest engine/tests/test_daily_engine.py engine/tests/test_journal_lock_retrofit.py engine/tests/test_phase8_coverage.py engine/tests/test_daily_engine_idempotent.py engine/tests/test_run_log_store.py engine/tests/test_heartbeat.py -q --run-integration` | ✅ file exists | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

*Every command is prefixed in the plans with `set -a && source .env && set +a` for the integration
rows. Requires the `idx-postgres` docker container up on port 5433.*

*Requirement coverage: JRNL-02 → 12-01-T1/T2 · LEDGER-04 + LEDGER-05 → 12-02-T1 · OPS-03 →
12-03-T1/T2/T3. All four Phase-12 requirement IDs have at least one automated command. 12-02-T2 is
deliberately mapped to no requirement ID (see plan 12-02 frontmatter `scope_adjacent`).*

---

## Wave 0 Requirements

- [x] **Assigned to plan 12-01 Task 1** (test-first within the plan; RED result is the task's deliverable). New concurrency test proving JRNL-02's success criterion 1 directly — hold `journal_lock` externally (mirroring `engine/tests/test_journal_lock_retrofit.py`'s `_FastLockSettings` + `journal_lock(daily_repo, timeout=5.0)` pattern), seed a matured prediction, call `run_date`, and assert: `JournalLockUnavailable` surfaces in `outcome.errors` (not a crash), `graded_at` stays `None`, and the ledger file on disk is byte-identical to its pre-run content. Home: `engine/tests/test_journal_lock_retrofit.py` or a new `test_grading_lock_retrofit.py`.
- [x] **Assigned to plan 12-02 Task 1.** `test_ledger04_grades_a_matured_prediction_and_the_scorecard_reflects_it`'s `made_at` needs changing to a value inside the fixture's seeded window (e.g. `DAY - dt.timedelta(days=180)`) — one-line test fix, not new infrastructure.
- [x] **RESOLVED at planning time as plan 12-03 D-01** (adopted from RESEARCH.md Open Question 1 recommendation (a), extended to cover the coupled `committed`/`commit_sha` nulling defect). The existing `test_rerun_with_identical_content_makes_no_commit` needs no shape change; plan 12-03 Task 1 adds four unit tests for the new schema partition and carry-forward.
- [x] **Assigned to plan 12-01 Task 2**, same commit as the production fix. `test_daily_engine_has_no_unlocked_git_commit`'s two-part assertion needs updating to `2` commits / `3` lock blocks, in the same commit as the JRNL-02 code fix.

*No framework install needed — pytest, the integration marker, and the live Postgres container all already exist and work, confirmed live during research.*

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Real production grading event | LEDGER-05 | No real matured prediction exists in production today (earliest `matures_at` is 2026-12-19) — "live" verification is capped at integration-test-live against real Postgres, not an actual production grading run, per RESEARCH.md Open Question 3 | N/A this phase — integration suite substitutes; revisit near 2026-12-19 if a genuine production proof-of-life is wanted |

---

## Validation Sign-Off

- [x] All tasks have `<automated>` verify or Wave 0 dependencies — all 7 tasks across the 3 plans
- [x] Sampling continuity: every task has its own automated command; zero consecutive gaps
- [x] Wave 0 covers all MISSING references — the one missing test (JRNL-02 concurrency proof) is
      plan 12-01 Task 1, written and proven RED before Task 2's production fix
- [x] No watch-mode flags
- [x] Feedback latency < 60s (live integration suite, local Postgres)
- [x] `nyquist_compliant: true` set in frontmatter

**Approval:** planner-signed 2026-09-10 (plans 12-01, 12-02, 12-03)
