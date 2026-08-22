---
phase: 06-daily-brief-ledger-automation
plan: 10
subsystem: daily-orchestrator
tags: [daily-engine, dry-run, brief, ledger, gap-closure]
dependency-graph:
  requires: []
  provides:
    - "scripts/daily_engine.py::run_date dry_run no-write guarantee"
    - "scripts/daily_engine.py::run_date degraded-brief fallback for render/load failures"
  affects:
    - "scripts/daily_engine.py"
    - "engine/tests/test_daily_engine.py"
tech-stack:
  added: []
  patterns:
    - "step()-wrapped closures for failure containment, extended to load_brief_inputs/render_brief/scorecard"
    - "dry_run-conditional evaluate_date/write_date dispatch"
key-files:
  created: []
  modified:
    - scripts/daily_engine.py
    - engine/tests/test_daily_engine.py
    - .planning/phases/06-daily-brief-ledger-automation/deferred-items.md
decisions:
  - "Kept the scope strictly to the two BLOCKER gaps (#2/#3) plus the co-located WR-03 finding; did not touch the pre-existing main()-level repo_root wiring bug or the two unrelated pre-existing test failures discovered during verification."
metrics:
  duration: "~35m"
  completed: "2026-08-22"
---

# Phase 06 Plan 10: --dry-run write gate and degraded-brief fallback Summary

One-liner: `--dry-run` now dispatches to each Phase 5 engine's read-only `evaluate_date` instead
of `write_date`, and `load_brief_inputs`/`render_brief`/scorecard rendering are now `step()`-wrapped
with a committed `BRIEF UNAVAILABLE` fallback so a rendering failure can never suppress the day's
brief.

## What was built

Two BLOCKER-severity gaps in `scripts/daily_engine.py::run_date` (06-VERIFICATION.md gaps #2/#3,
06-REVIEW.md WR-02/WR-03/WR-05) are closed:

1. **`--dry-run` no longer writes to Postgres.** `run_date`'s trigger/risk steps now call
   `evaluate_triggers`/`evaluate_risk` (the Phase 5 engines' pre-existing read-only siblings to
   `write_date`) when `dry_run` is set, instead of unconditionally calling
   `write_triggers`/`write_risk`. Verified directly against the database: a `--dry-run` run
   against a seeded date leaves zero rows in `triggers`, `trigger_runs`, and `risk_verdicts`.

2. **A render/scorecard-side exception can no longer suppress the day's brief.**
   `load_brief_inputs`, `render_brief`, and the `compute_scorecard`/`render_scorecard` chain are
   now wrapped in the same `step()` failure-containment closure that already protected
   triggers/risk/grading. A new `_degraded_brief_markdown()` helper produces a committed
   `# {date} — BRIEF UNAVAILABLE` markdown file (with a valid `model_version: deterministic`
   header and the recorded errors listed) whenever `load_brief_inputs` or `render_brief` raises.
   `reports/scorecard.md` is only written and `git add`-ed when the scorecard render actually
   succeeded (`scorecard_md` non-empty) — a scorecard failure never clobbers a pre-existing
   scorecard file.

3. **`store.write_graded_fields` always resolves against `repo_root`.** The `ledger_path =
   repo_root / store.LEDGER_PATH` assignment was moved up to immediately before the grading
   block (previously computed much later, right before the `git add` path-list construction) and
   is now the single source of truth used both by `write_graded_fields` and the later `git add`
   path list — closing WR-03's silent-desync risk whenever `repo_root != cwd`.

## Task commits

| Task | Name | Commit | Files |
|------|------|--------|-------|
| 1 | `--dry-run` must not write; ledger path repo_root-joined | `27b29af` | `scripts/daily_engine.py`, `engine/tests/test_daily_engine.py` |
| 2 | step()-wrap render/scorecard calls with a degraded-brief fallback | `4986f48` | `scripts/daily_engine.py`, `engine/tests/test_daily_engine.py`, `.planning/phases/06-daily-brief-ledger-automation/deferred-items.md` |

## Tests added

- `test_dry_run_writes_no_trigger_or_risk_rows_to_postgres` — asserts zero rows in
  `triggers`/`trigger_runs`/`risk_verdicts` for the evaluated date after a `--dry-run` call.
- `test_a_broken_render_step_still_writes_a_degraded_brief` — `render_brief` raises; asserts
  `outcome.committed is True`, `reports/daily/{date}.md` exists, contains `model_version:
  deterministic` and `BRIEF UNAVAILABLE`, and the error is recorded.
- `test_a_broken_load_brief_inputs_step_still_writes_a_degraded_brief` — same assertions for a
  `load_brief_inputs` exception.
- `test_a_broken_scorecard_step_does_not_suppress_the_brief_or_clobber_existing_scorecard` —
  seeds a real scorecard from a prior run, then breaks `render_scorecard`; asserts the brief is
  still written, the error is recorded, and `reports/scorecard.md`'s content is byte-identical to
  the pre-existing content.

All four pre-existing tests named in the plan's `<behavior>` (`test_quiet_day_writes_...`,
`test_rerun_overwrites_...`, `test_a_broken_risk_step_...`,
`test_ledger04_grades_a_matured_prediction_...`) were run unmodified; three pass. The fourth
(`test_ledger04_grades_a_matured_prediction_and_the_scorecard_reflects_it`) fails, but — see
Deviations below — this failure is pre-existing and reproduces identically against the
unmodified base commit, not introduced by this plan.

## Verification performed

- `uv run ruff check scripts/daily_engine.py engine/tests/test_daily_engine.py` — clean.
- `uv run pytest engine/tests/test_daily_engine.py -q` (no DB) — 3 unit tests pass, integration
  tests collect and skip cleanly (no collection/import errors).
- Brought up the project's local Docker Postgres (`docker compose`-managed `idx-postgres`
  container, already provisioned on this host) and ran the integration suite with
  `IDX_POSTGRES_TEST_DSN` against a real database:
  - `-k "dry_run or ledger04"` (the plan's Task 1 verify command) — the new DB-level dry-run
    test and the pre-existing dry-run test both pass; `test_ledger04_grades_...` fails
    (pre-existing, see Deviations).
  - `-k "broken_render or broken_load_brief_inputs or broken_scorecard or quiet_day or rerun"` —
    all 6 tests pass, including the three new Task 2 regression tests and the unmodified
    happy-path/rerun tests.
- Acceptance-criteria greps for both tasks confirmed the required call sites (`evaluate_triggers`,
  `evaluate_risk`, `store.write_graded_fields(ledger_path`, the three `step()` names,
  `_degraded_brief_markdown`) are present exactly as specified.

## Deviations from Plan

### Auto-fixed Issues

None beyond what the plan specified — both tasks were implemented as written in `<action>`.

### Out-of-scope discoveries (logged, not fixed — SCOPE BOUNDARY)

While verifying against a live database, three issues were discovered that are unrelated to this
plan's files/behavior and reproduce identically against the unmodified base commit
(`bb124a680fd5854d1ca8495a1882956a33f08428`), confirmed via `git stash` + re-run:

1. **`test_ledger04_grades_a_matured_prediction_and_the_scorecard_reflects_it` fails** with
   `outcome.graded == 0` instead of `1` in this environment. Likely
   `_close_on_or_before` in `engine/ledger/grading.py` failing to resolve a benchmark/close
   price. Pre-existing; logged to `deferred-items.md`.
2. **`test_non_trading_date_is_a_clean_skip` fails when run as part of the full suite** (passes
   in isolation) — order-dependent, likely shared `pg_conn`/calendar-cache state leaking between
   tests. Pre-existing; logged to `deferred-items.md`.
3. **`test_main_with_start_end_iterates_and_continues_past_a_failing_date` pollutes the real
   worktree repo.** `main()` calls `run_date(conn, day=day, dry_run=args.dry_run)` without
   passing `repo_root`, so it defaults to the module-level `REPO_ROOT` constant — the actual
   script's real repo location, not any test-scratch directory. Running this test with
   `--run-integration` outside a fully sandboxed CI environment writes and commits real files
   (`reports/daily/2026-06-15.md`, `reports/scorecard.md`) directly into the executing repo. This
   was discovered mid-verification when it silently added two unwanted commits to this worktree;
   they were removed via `git stash` + `git reset --hard` back to the plan's correct base commit
   before re-verifying. This test was intentionally excluded from all subsequent verification
   runs in this session to avoid repeating the pollution. Logged to `deferred-items.md` as a
   pre-existing CLI-wiring bug (`main()` needs a `--repo-root` override or dependency injection)
   for a future plan to address — out of scope for 06-10, which only touches `run_date`'s
   dry_run/render paths.

## Known Stubs

None.

## Threat Flags

None — the threat model's three `mitigate` dispositions (T-06-10-01/02/03) are exactly what
Tasks 1 and 2 implement; no new network endpoints, auth paths, or trust-boundary surface was
introduced.

## Self-Check: PASSED

- `scripts/daily_engine.py` — FOUND, modified as described.
- `engine/tests/test_daily_engine.py` — FOUND, modified as described.
- `.planning/phases/06-daily-brief-ledger-automation/deferred-items.md` — FOUND, appended.
- Commit `27b29af` — FOUND in `git log`.
- Commit `4986f48` — FOUND in `git log`.
