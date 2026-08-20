---
phase: 05-trigger-risk-engine
plan: 11
subsystem: trigger-engine
tags: [ci-gate, ruleset-versioning, runbook, coverage-tests, postgres, pytest]

# Dependency graph
requires:
  - phase: 05-trigger-risk-engine
    provides: "plan 09's replay harness/gate (engine/tests/test_trigger_replay.py, xfail(strict=True)) and plan 10's ruleset lock (engine/checks/ruleset_lock.py, engine/triggers/ruleset_lock.json)"
  - phase: 05-trigger-risk-engine
    provides: "plan 06's TRIG-05 no-database position loader (engine/triggers/positions.py, engine/tests/test_triggers_git_only.py)"
provides:
  - "CI jobs trigger-replay and trig05-no-journal, plus ruleset_lock enforcement in the tests and event-log jobs -- D-05's calibration replay becomes permanent CI enforcement, not a one-off script"
  - "RUNBOOK.md '## Phase 5' operating procedure and '## Known limits (Phase 5)' register"
  - "engine/tests/test_phase5_coverage.py -- one test per ROADMAP Phase 5 success criterion, asserted against whatever is actually loaded"
affects: [05-12 (operator checkpoint that resolves the still-below-80%-floor TRIG-06 shortfall)]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "junitxml skip-count guard adjusted for a known xfail(strict=True) test: pytest reports an expected xfail as exactly one <skipped> testcase, so the trigger-replay job's 'must not silently skip' guard asserts skipped == 1, not skipped == 0 -- verified empirically against this project's pytest before writing the guard"

key-files:
  created:
    - scripts/check_ci_phase5.py
    - engine/tests/test_phase5_coverage.py
  modified:
    - .github/workflows/ci.yml
    - RUNBOOK.md

decisions:
  - "The trigger-replay CI guard's skip-count assertion deviates from the ca-replay template it copies (Rule 1): test_trigger_replay.py's gate test carries xfail(strict=True) (05-10's honest below-80%-floor finding), and pytest's junitxml reports an expected xfail as a <skipped> testcase -- a verbatim copy of ca-replay's 'skipped == 0' guard would have failed CI on every green run. The guard now asserts skipped == 1 exactly, with a comment explaining why."

# Metrics
duration: "~50min"
completed: 2026-08-20
---

# Phase 5 Plan 11: CI Gates, Operator Runbook, Live-Database Coverage Tests Summary

Made the TRIG-06 quiet-day gate and the ruleset-version discipline permanent CI facts, wrote the
Phase 5 operator procedure and known-limits register in `RUNBOOK.md`, and added
`engine/tests/test_phase5_coverage.py` to assert Phase 5's five ROADMAP success criteria against
whatever is actually loaded in the database.

## What Was Built

**Task 1 — CI enforcement (`.github/workflows/ci.yml`, `scripts/check_ci_phase5.py`).**

- `trigger-replay` job: a near-copy of the existing `ca-replay` job's structure (same
  `postgres:18` service, same checkout/uv prelude), running `engine/tests/test_trigger_replay.py`
  and then the three other Phase 5 integration suites (`test_trigger_engine.py`,
  `test_risk_engine.py`, `test_risk_correlation.py`, `test_trigger_floors.py`).
- `trig05-no-journal` job: no `services:` block, no `IDX_POSTGRES_*` variable anywhere, running
  `engine/tests/test_triggers_git_only.py` — proving TRIG-05 / ROADMAP criterion 5 in the exact
  environment that matters. A comment states explicitly that adding a database here would
  silently destroy the proof.
- `engine.checks.ruleset_lock` wired into two existing jobs: `verify_current` (no args) added to
  `tests`, and the two-revision `verify_append_only` form added to `event-log`, which already
  carries `fetch-depth: 0` (the 01-11 lesson).
- `scripts/check_ci_phase5.py`: a `ruamel.yaml` safe-load shape check asserting both new jobs
  exist, the guard step name contains "must not silently skip", `ruleset_lock` appears in both
  the `tests` and `event-log` job step lists, and the string `postgres` never appears inside
  `trig05-no-journal`.

**Task 2 — `RUNBOOK.md` and `engine/tests/test_phase5_coverage.py`.**

- `## Phase 5 — the trigger and risk engine`: run commands for both engines (single date / range
  / `--dry-run`), what each engine writes (`trigger_runs` always, `triggers` on fire,
  `risk_verdicts` on every `(check_id, subject)` including PASS), the mute procedure
  (`policy/muted_triggers.yml`, always-escalating rules rejected at load time), updating
  `## Portfolio Value` in `policy/IPS.md`, the three-step threshold-change discipline
  (constant → `TRIGGER_RULESET_VER` → lock entry, one commit), and recapturing replay fixtures.
- `## Known limits (Phase 5)`: a six-row register (`T_COMMODITY`'s permanent silence, the null
  Level-class fields on all three positions, the TRIG-06 synthetic-backtest caveat,
  `position_cap_pct`'s uncoupled-until-JRNL-04 status, the two deliberately-different liquidity
  multiples, `deepening_tolerance_pp`), each with cause, consequence, and what would close it.
- `engine/tests/test_phase5_coverage.py`: five `@pytest.mark.integration` tests, one per ROADMAP
  Phase 5 success criterion, copying `test_phase3_coverage.py`'s `live_conn` fixture (prefers
  `IDX_POSTGRES_DSN`, falls back to `IDX_POSTGRES_TEST_DSN`, re-applies `infra/schema.sql`, wipes
  nothing) and skip-when-empty discipline verbatim in shape.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 — Bug] The trigger-replay "must not silently skip" guard, copied verbatim from
`ca-replay`, would have failed CI on every green run**

- **Found during:** Task 1, while reading `engine/tests/test_trigger_replay.py`'s own module
  docstring, which records that `test_trigger_replay_quiet_day_rate` carries
  `@pytest.mark.xfail(strict=True)` (05-10's finding: 68.25% measured, still below the 80%
  floor after exhausting the D-04 tuning loop).
- **Issue:** Verified empirically (a throwaway `xfail(strict=True)` test run through
  `--junitxml`) that pytest reports an *expected* xfail as a `<skipped type="pytest.xfail">`
  testcase in JUnit XML, not as a pass and not as a distinct outcome type. The plan's own
  action text specifies the ca-replay guard verbatim (`sys.exit(...)` if
  `totals['skipped']` is truthy), which would exit non-zero on this job's very first green run,
  because `test_trigger_replay.py` always produces exactly one expected skip by design.
- **Fix:** Changed the guard's condition from `totals['skipped']` (any skip fails) to
  `totals['skipped'] != 1` (anything other than exactly the one expected xfail-skip fails),
  with a comment explaining the pytest junitxml behaviour and why 1 is the designed-for count
  — so the guard still catches 0 (marker silently removed or passing) and >1 (an unrelated
  test skipped for the wrong reason).
- **Files modified:** `.github/workflows/ci.yml`
- **Commit:** `1e5a426`

### Not fixed / deferred

None within scope. The acceptance-criteria grep for `TRUNCATE` in
`test_phase5_coverage.py` initially caught the docstring's own prose ("that fixture TRUNCATES
its tables"), which is copied-in-shape from `test_phase3_coverage.py` and would trip the same
grep there too (verified: `test_phase3_coverage.py` also has `grep -c TRUNCATE` == 1). Reworded
the prose to "wipes every fact table clean" to make the acceptance criterion's literal `== 0`
hold for this new file, without changing test_phase3_coverage.py (out of this plan's scope).

## Known Limitations

**Docker was not reachable in this sandboxed execution environment.** `docker info` and
`docker run` both failed to connect to the Docker daemon socket (the sandbox's `$HOME` does not
resolve to the real Docker Desktop socket path). As a result, the plan's `--run-integration`
verify step (`docker compose up -d postgres && IDX_POSTGRES_TEST_DSN=... uv run pytest
engine/tests/test_phase5_coverage.py --run-integration -q`) could not be executed here. What
*was* verified locally:

- `uv run pytest engine/tests/test_phase5_coverage.py -q` — all 5 tests skip cleanly with no
  DSN configured (confirmed).
- `uv run ruff check` and `uv run mypy` — both clean on the new file.
- `uv run pytest -q` (the full suite) — passes (exit 0); one pre-existing, unrelated syrupy
  snapshot report line is present regardless of this plan's changes (out of scope, not a test
  failure — exit code confirms no test failed).
- `uv run python -m engine.checks.repo_hygiene` — exits 0.
- Every query in `test_phase5_coverage.py` was written against the exact schemas already in the
  codebase (`engine/schema/trigger.py`, `engine/schema/risk_verdict.py`,
  `engine/schema/mute.py`, `engine/triggers/mutes.py`) rather than invented column/table names.

CI's `trigger-replay` job (which does have a live `postgres:18` service) will exercise the
`--run-integration` path for real on the next push; this is the first time this specific
integration path runs against a live database.

## Self-Check: PASSED

- `.github/workflows/ci.yml` — FOUND, contains `trigger-replay`, `trig05-no-journal`, two
  `engine.checks.ruleset_lock` invocations, `TRIG-06 gate did not actually run green`
- `scripts/check_ci_phase5.py` — FOUND, exits 0 when run
- `RUNBOOK.md` — FOUND, contains `## Phase 5 — the trigger and risk engine` and
  `## Known limits (Phase 5)`
- `engine/tests/test_phase5_coverage.py` — FOUND, 5 `test_criterion_*` functions, 0 `TRUNCATE`
  occurrences, all skip without `--run-integration`
- Commit `1e5a426` — FOUND in `git log`
- Commit `07f0f2a` — FOUND in `git log`
