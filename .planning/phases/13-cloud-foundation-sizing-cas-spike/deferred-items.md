# Deferred Items -- Phase 13

Out-of-scope discoveries logged per the executor's Scope Boundary rule. Not fixed here.

## 2026-09-14 -- plan 13-03: unrelated failures observed when running the full `engine/tests/`
suite with `--run-integration`, not caused by this plan's files

**Context:** Plan 13-03's own required verification (`uv run pytest
engine/tests/test_measure_wan_write.py -q` and `uv run ruff check scripts/measure_wan_write.py`)
passes cleanly with zero failures. As an extra scope check (beyond what the plan requires of an
individual task), the full `engine/tests/ -q --run-integration` suite was run twice against the
shared local docker-compose Postgres (`idx`/`idx_test` on port 5433, shared across parallel
worktree agents in this wave). Neither run's failures involve `scripts/measure_wan_write.py` or
`engine/tests/test_measure_wan_write.py`.

**Observed failures (two separate runs, different failure sets each time -- consistent with
either concurrent-agent interference on a shared docker Postgres instance, or pre-existing
calendar-oracle staleness now that real wall-clock time (2026-09-14) has moved past the
previously-loaded IHSG calendar window referenced in `STATE.md`'s known issues):**

- `test_brief_load.py::test_market_context_computes_ihsg_change_pct`
- `test_brief_load.py::test_load_brief_inputs_raises_on_non_trading_day`
- `test_indicators.py::test_window_52w_is_not_252[*]` (3 cases), `test_twenty_row_window_spans_more_than_twenty_weekdays`, `test_lebaran_closure_has_no_trading_days`
- `test_journal_lock_retrofit.py::test_daily_engine_commit_succeeds_when_lock_is_free`
- `test_miscalibration.py::test_load_escalation_stats_against_seeded_tables`
- `test_phase6_coverage.py::test_criterion_1_every_brief_filename_is_a_real_trading_day`
- `test_phase999_1_coverage.py` (4 cases)
- `test_phase3_coverage.py::test_ohlcv_covers_every_tracked_ticker`
- `test_settings.py::test_postgres_and_raw_data_settings_default_safely` -- this one specifically
  is confirmed self-inflicted by the verification invocation, not a code defect:
  `IDX_POSTGRES_DSN`/`IDX_POSTGRES_TEST_DSN` were exported as shell environment variables to run
  the full suite manually, and `Settings(_env_file=None, ...)` still reads `os.environ` (env-file
  suppression does not suppress real process env vars) -- the test's "bare defaults" assumption
  breaks under that invocation shape only. Passes normally without those exports.

**Why out of scope for 13-03:** None of these tests touch `scripts/measure_wan_write.py`,
`engine/tests/test_measure_wan_write.py`, or any table this plan's harness writes to beyond its
own `ZZWAN*`/`wan_measure`-tagged, fully-cleaned-up rows (verified zero leftover both by the
harness's own count and an independent `psql` query, both runs). `engine/tests/conftest.py`'s
`pg_conn` fixture -- used by this plan's own integration test -- targets only the disposable
`idx_test` database and never touches `IDX_POSTGRES_DSN`'s `idx` database, which is what the
failing `live_conn`-style tests (`test_phase999_1_coverage.py`, `test_phase3_coverage.py`, etc.)
read from. Per the Scope Boundary rule: not fixed, not re-run repeatedly hoping for a different
result, logged here for whichever phase/plan owns the calendar-oracle-staleness or
parallel-worktree-shared-database concerns to pick up.

## 2026-09-15 -- plan 13-05 Task 2/3: local Postgres container was stopped at session start;
`test_phase9_coverage.py` fails against a deleted phase-09 planning directory

**Context 1 (fixed inline under Rule 3, not deferred):** `idx-postgres`'s docker container had
exited 17 hours prior to this session (unrelated to this plan). It was `docker start`ed to unblock
Task 2's pre-cutover `--verify-only` baseline capture; this is noted here only for the record, not
as a deferred item -- it was a blocking issue directly preventing this plan's own task and was
fixed per Rule 3.

**Deferred (out of scope):** the plan's own final verification step
(`uv run pytest engine/tests/ -q`) was run to confirm the suite is "still green" as the plan's
`<verification>` item 7 requires. Two failures were observed, both in
`engine/tests/test_phase9_coverage.py`:

- `test_every_pipe_requirement_is_claimed_by_a_plan`
- `test_every_validation_md_test_file_exists`

Root cause: both raise `FileNotFoundError` on
`.planning/phases/09-analysis-pipeline/09-VALIDATION.md` -- the entire
`.planning/phases/09-analysis-pipeline/` directory no longer exists on disk (confirmed via `ls`
and `git log`; the directory was evidently pruned/renumbered at some point after Phase 9 closed,
per `git log -- .planning/phases/09-analysis-pipeline/` showing only historical commits, none
recent). This is unrelated to any file this plan (13-05) creates or modifies
(`scripts/migrate_to_neon.py`, `13-neon-reconciliation.txt`, `13-NEON-SIZING.md`, `RUNBOOK.md`) and
predates this session. Per the Scope Boundary rule: not fixed here, logged for whichever
phase/plan owns Phase 9's planning-directory layout (or the `.planning` pruning process) to
reconcile `test_phase9_coverage.py`'s expectations with the directory's current, renumbered state.
