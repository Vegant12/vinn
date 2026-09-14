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
