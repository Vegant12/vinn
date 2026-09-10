---
phase: 12
slug: ledger-write-safety-grading-fix
status: draft
nyquist_compliant: false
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
| 12-01-xx | 01 | 0 | JRNL-02 | — | New concurrency proof: `write_graded_fields` refuses to write while `journal_lock` is externally held — `JournalLockUnavailable` surfaces in `outcome.errors`, `graded_at` stays `None`, file on disk is byte-identical to pre-run | integration | `uv run pytest engine/tests/test_journal_lock_retrofit.py -q --run-integration -k grading` (or new `test_grading_lock_retrofit.py`) | ❌ test — Wave 0 | ⬜ pending |
| 12-0x-xx | 0x | 1 | JRNL-02 | — | `write_graded_fields` call site in `scripts/daily_engine.py` wrapped in the same `journal_lock` used by `_commit_brief`/`_persist_run_log` | integration | `uv run pytest engine/tests/test_journal_lock_retrofit.py -q --run-integration` | ✅ file exists | ⬜ pending |
| 12-0x-xx | 0x | 1 | JRNL-02 (coverage) | — | `test_daily_engine_has_no_unlocked_git_commit` invariant updated to 2 commits / 3 lock blocks | unit | `uv run pytest engine/tests/test_phase8_coverage.py -q` | ✅ file exists | ⬜ pending |
| 12-0x-xx | 0x | 1 | LEDGER-04 | — | Matured prediction is graded; ledger row's graded-only fields populated | integration | `uv run pytest engine/tests/test_daily_engine.py::test_ledger04_grades_a_matured_prediction_and_the_scorecard_reflects_it -q --run-integration` | ✅ exists, currently red | ⬜ pending |
| 12-0x-xx | 0x | 1 | LEDGER-05 | — | `reports/scorecard.md` shows the graded count | integration | Same command as LEDGER-04 (final assertion: `"| Graded (matured) | 1 |"`) | ✅ exists, currently red | ⬜ pending |
| 12-0x-xx | 0x | 1/2 | OPS-03 | — | Same-day rerun with unchanged business-relevant fields produces no new commit | integration | `uv run pytest engine/tests/test_daily_engine.py::test_rerun_with_identical_content_makes_no_commit -q --run-integration` | ✅ exists, currently red | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

*Exact task IDs to be finalized by the planner; this table anchors each phase requirement to its concrete automated command.*

---

## Wave 0 Requirements

- [ ] New concurrency test proving JRNL-02's success criterion 1 directly — hold `journal_lock` externally (mirroring `engine/tests/test_journal_lock_retrofit.py`'s `_FastLockSettings` + `journal_lock(daily_repo, timeout=5.0)` pattern), seed a matured prediction, call `run_date`, and assert: `JournalLockUnavailable` surfaces in `outcome.errors` (not a crash), `graded_at` stays `None`, and the ledger file on disk is byte-identical to its pre-run content. Home: `engine/tests/test_journal_lock_retrofit.py` or a new `test_grading_lock_retrofit.py`.
- [ ] `test_ledger04_grades_a_matured_prediction_and_the_scorecard_reflects_it`'s `made_at` needs changing to a value inside the fixture's seeded window (e.g. `DAY - dt.timedelta(days=180)`) — one-line test fix, not new infrastructure.
- [ ] `_persist_run_log`'s no-op detection needs a design decision (see RESEARCH.md Open Question 1) before a test can assert corrected OPS-03 behavior — write the test after the decision is made.
- [ ] `test_daily_engine_has_no_unlocked_git_commit`'s two-part assertion needs updating to `2` commits / `3` lock blocks, in the same commit as the JRNL-02 code fix.

*No framework install needed — pytest, the integration marker, and the live Postgres container all already exist and work, confirmed live during research.*

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Real production grading event | LEDGER-05 | No real matured prediction exists in production today (earliest `matures_at` is 2026-12-19) — "live" verification is capped at integration-test-live against real Postgres, not an actual production grading run, per RESEARCH.md Open Question 3 | N/A this phase — integration suite substitutes; revisit near 2026-12-19 if a genuine production proof-of-life is wanted |

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 60s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
