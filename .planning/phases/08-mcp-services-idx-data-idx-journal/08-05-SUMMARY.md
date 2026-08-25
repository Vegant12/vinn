---
phase: 08-mcp-services-idx-data-idx-journal
plan: 05
subsystem: journal
tags: [git-cas, filelock, concurrency, health-check, idx-journal]

# Dependency graph
requires: ["08-03"]
provides:
  - "scripts/daily_engine.py: brief/ledger commit staged and committed inside journal_lock(repo_root); push stays outside the lock"
  - "scripts/record_override.py::commit_entry: commits inside journal_lock(repo_root); main() reports a held lock as a non-zero exit naming the lock path"
  - "mcp_servers/idx_journal/health.py: JournalUnavailable, JournalHealth, check_journal, assert_journal_writable"
affects: [08-07, 08-08, phase-9-PIPE-17]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Every writer of the idx-journal working tree (daily_engine.py, record_override.py,
      engine/journal/cas.py::write_with_cas) now serialises its git add/commit critical
      section behind the SAME engine.journal.cas.journal_lock(repo_root) -- neither script
      constructs its own FileLock, closing RESEARCH.md assumption A3"
    - "A lock timeout is recorded, never crashed on: daily_engine.py's commit step runs
      through the existing step() error-collection wrapper (JournalLockUnavailable lands in
      DailyRunOutcome.errors), and record_override.py's main() catches it explicitly, prints
      the lock path and 'recorded ... but NOT committed', and exits 1"
    - "Health probe pattern (JRNL-07): check_journal() accumulates every reason a journal
      cannot persist (not a git repo, unresolvable HEAD, detached HEAD, lock contention,
      missing positions/, malformed ledger.jsonl) rather than short-circuiting, using a
      probe_timeout independent of Settings.journal_lock_timeout_seconds so a health check
      itself cannot become an outage. assert_journal_writable() raises JournalUnavailable
      rather than returning a value -- a caller can never mistake a refusal for a completed
      write."

key-files:
  created:
    - mcp_servers/idx_journal/health.py
    - engine/tests/test_journal_lock_retrofit.py
    - engine/tests/test_journal_health.py
  modified:
    - scripts/daily_engine.py
    - scripts/record_override.py
    - engine/tests/test_daily_engine.py
    - engine/tests/test_daily_engine_idempotent.py
    - engine/tests/test_record_override.py

key-decisions:
  - "RESEARCH.md's Open Question 1 resolved per the plan's decision_record: yes, retrofit
    both daily_engine.py and record_override.py to take idx-journal's lock, rather than
    accepting the race with a documented note. Both writers genuinely collide on
    ledger/predictions.jsonl, and roadmap success criterion 3 ('two writers racing on the
    same position produce one commit and one loud failure') is only half-covered otherwise."
  - "Rule 3 (auto-fix blocking issue): journal_lock(repo_root) with no explicit timeout
    falls back to get_settings().journal_lock_timeout_seconds, and this repo ships no
    committed .env (OPS-08/D-06) -- so every pre-existing test that exercises either
    script's commit path needs Settings.egress_label stubbed or it fails on a pydantic
    ValidationError before ever touching git. Added a small scoped autouse fixture
    (monkeypatch IDX_EGRESS_LABEL + get_settings.cache_clear(), mirroring
    test_idx_journal_cas.py's existing pattern) to test_daily_engine.py,
    test_daily_engine_idempotent.py and test_record_override.py. No assertion or test body
    changed -- this only makes Settings resolvable in-process, which the retrofit newly
    requires."
  - "daily_engine.py's _commit_brief() catches JournalLockUnavailable and re-raises with the
    trading day attached, so a run's recorded error names which day's commit was refused
    rather than a bare 'lock timed out'. This also gives the JournalLockUnavailable import
    a real use (avoiding an unused-import lint failure) while directly serving OPS-05's 'a
    partial run is surfaced as loudly as a failed one'."
  - "JRNL-07's caller-side half -- an orchestrator calling journal_health() before
    dispatching analysis and aborting on a false result -- is intentionally NOT built here.
    There is no orchestrator yet to enforce it against; that is Phase 9's PIPE-17 contract.
    This plan delivers only the half idx-journal itself can guarantee: the probe, and the
    raise-not-return contract on assert_journal_writable()."

requirements-completed: [JRNL-02, JRNL-07]

# Metrics
duration: ~45min
completed: 2026-08-25
---

# Phase 08 Plan 05: shared journal lock retrofit + idx-journal health probe Summary

**Closed RESEARCH.md's highest-risk open assumption (A3): every writer of the idx-journal working tree -- `daily_engine.py`, `record_override.py`, and `engine/journal/cas.py::write_with_cas` -- now serialises behind the SAME advisory `flock`, and a journal that cannot persist (`mcp_servers/idx_journal/health.py`) reports every reason it can't, in well under a second, without ever writing.**

## What was built

**Task 1 -- shared journal lock retrofit (JRNL-02).** Before this plan, `engine/journal/cas.py::journal_lock` existed (08-03) but only `idx-journal`'s own write path used it. `scripts/daily_engine.py` (the unattended cron job) and `scripts/record_override.py` (the interactive CLI) both commit to the SAME working tree D-02 puts `idx-journal` on -- and `daily_engine.py` specifically stages `ledger/predictions.jsonl`, exactly the file `commit_decision()` appends to. Two processes staging that file between `git add` and `git commit` is not theoretical; it is the race roadmap success criterion 3 names.

- `daily_engine.py`'s existing add/diff/commit block now runs inside `with journal_lock(repo_root):`, wrapped in a local `_commit_brief()` closure called through the existing `step()` error-collection wrapper -- a lock timeout becomes a normal entry in `DailyRunOutcome.errors`, not a crash, and still leaves a committed (if degraded) brief on every other path. `_push()` stays explicitly OUTSIDE the lock (proved by a static test), since a hung `git push` must never block an interactive `commit_decision()` call for the duration of a TCP timeout.
- `record_override.py::commit_entry` now commits inside `journal_lock(repo_root)`. `main()` catches `JournalLockUnavailable`, prints the lock path and an explicit "the override was recorded in ledger/overrides.jsonl but NOT committed" message to stderr, and returns exit code 1 -- the operator is never left guessing whether their entry survived.
- Neither script constructs its own `FileLock` -- both call the one shared `journal_lock` / `lock_path_for` from `engine/journal/cas.py`. Asserted by a grep in both the acceptance criteria and `test_all_three_writers_use_one_lock_path`.

**Task 2 -- `mcp_servers/idx_journal/health.py` (JRNL-07).** PROJECT.md's Availability constraint ("If the journal MCP is unreachable, LLM pipelines abort rather than produce analysis they cannot persist") now has a concrete, testable mechanism on the journal side. `check_journal(repo, probe_timeout=0.25)` probes -- git working tree, HEAD resolution, detached-HEAD, lock contention (via a SHORT probe timeout independent of the write-path's `Settings.journal_lock_timeout_seconds`), `positions/` presence, and `ledger/predictions.jsonl`'s JSONL format contract -- accumulating every failure reason rather than stopping at the first, and never issuing an `add`, `commit`, or `push`. `assert_journal_writable(repo)` raises `JournalUnavailable` naming every reason when unhealthy, and returns `None` (never a success-shaped value) when healthy, so a caller cannot mistake a refusal for a completed write.

The caller-side half of JRNL-07 -- an orchestrator that calls this before dispatching analysis and aborts on a false result -- is deliberately not built here; there is no orchestrator yet. That is Phase 9's PIPE-17 contract, as the plan's `<output>` instructions specify.

## Verification

- `uv run pytest engine/tests/test_journal_lock_retrofit.py engine/tests/test_journal_health.py -q` -- all pass (2 integration tests skip without a live Postgres, matching the rest of the suite's convention)
- `uv run pytest engine/tests/test_daily_engine.py engine/tests/test_daily_engine_idempotent.py engine/tests/test_record_override.py engine/tests/test_heartbeat.py -q` -- all pass, no pre-existing test's assertions changed
- `uv run pytest -q` -- full suite passes (exit 0); the "1 snapshot failed" summary line is `test_indicators.py::test_formula_change_without_version_bump_is_caught`'s own documented, intentional syrupy artifact, confirmed identical on the pre-retrofit commit (not introduced by this plan)
- `grep -n "FileLock(" scripts/daily_engine.py scripts/record_override.py` -- no match; one lock path
- `uv run ruff check engine/ mcp_servers/ scripts/` and `uv run mypy` -- the only findings are pre-existing (confirmed identical against the pre-retrofit commit via `git stash`), all outside this plan's `files_modified` scope

## TDD Gate Compliance

Both tasks followed RED -> GREEN:
- Task 1: `test(08-05): add failing test for shared journal lock retrofit (JRNL-02)` (RED, confirmed failing on missing `journal_lock` import) -> `feat(08-05): retrofit shared journal lock into daily_engine.py and record_override.py (JRNL-02)` (GREEN)
- Task 2: `test(08-05): add failing test for idx-journal health probe (JRNL-07)` (RED, confirmed failing on `ModuleNotFoundError`) -> `feat(08-05): mcp_servers/idx_journal/health.py -- an unreachable journal aborts the caller (JRNL-07)` (GREEN)

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking issue] Settings.egress_label unresolvable in three pre-existing test files**
- **Found during:** Task 1, first full-suite run after the retrofit
- **Issue:** `journal_lock(repo_root)` with no explicit timeout resolves its default via `get_settings().journal_lock_timeout_seconds`. This repo ships no committed `.env` (OPS-08/D-06 by design), so any test exercising either script's commit path now fails on a pydantic `ValidationError` for the required `egress_label` field before ever reaching git -- a regression the retrofit itself introduces into previously-passing tests.
- **Fix:** Added a small scoped `autouse` fixture (`monkeypatch.setenv("IDX_EGRESS_LABEL", "test")` + `get_settings.cache_clear()`) to `test_daily_engine.py`, `test_daily_engine_idempotent.py`, and `test_record_override.py`, mirroring the identical pattern already used by `test_idx_journal_cas.py`. No test body, assertion, or behavior was changed -- only Settings resolution.
- **Files modified:** `engine/tests/test_daily_engine.py`, `engine/tests/test_daily_engine_idempotent.py`, `engine/tests/test_record_override.py`
- **Commit:** `3988137`

**2. [Rule 1 - Bug] `JournalLockUnavailable` import would be unused, tripping ruff's `F401`**
- **Found during:** Task 1 implementation
- **Issue:** The plan's action block lists `JournalLockUnavailable` in `daily_engine.py`'s import line, but the surrounding `step()` wrapper catches generic `Exception` -- leaving no code path that references the name, which `ruff check` (select includes `F`) would reject.
- **Fix:** `_commit_brief()` now explicitly catches `JournalLockUnavailable` and re-raises with the trading day prefixed onto the message, before letting `step()` record it. This both uses the import meaningfully and gives a clearer per-day error message in `DailyRunOutcome.errors`.
- **Files modified:** `scripts/daily_engine.py`
- **Commit:** `3988137`

No other deviations. Both tasks otherwise match the plan's `<action>` blocks verbatim.

## Known Stubs

None. No hardcoded empty values, placeholder text, or unwired data sources were introduced by this plan.

## Threat Flags

None. This plan's changes are exactly the mitigations the plan's own `<threat_model>` (T-08-03, T-08-04, T-08-04b, T-08-17, T-08-19) specified in advance -- no new, unmodeled surface was introduced.

## Self-Check: PASSED

- All 6 created/modified key files confirmed present on disk (`ls -la`)
- All 4 task commit hashes (`d39c087`, `3988137`, `16251e3`, `696fb57`) confirmed present in `git log --oneline`
