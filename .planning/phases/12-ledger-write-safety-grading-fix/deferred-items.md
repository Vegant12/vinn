# Phase 12 Deferred Items

Out-of-scope discoveries logged during execution, per the executor's scope-boundary rule
(only auto-fix issues directly caused by the current task's changes).

## `engine/tests/test_brief_load.py` -- two pre-existing failures, unrelated to Phase 12

**Found during:** Plan 12-03, Task 3's CI `daily-engine` job command-set sweep.

**Symptom:**

```
FAILED engine/tests/test_brief_load.py::test_market_context_computes_ihsg_change_pct
FAILED engine/tests/test_brief_load.py::test_load_brief_inputs_raises_on_non_trading_day
engine.etl.calendar.CalendarRangeError: 2026-06-15 is outside the loaded range 2025-11-28..2026-06-14
```

Both tests seed `index_daily` via this file's own `_calendar_dates(DAY, 200)` helper (DAY =
2026-06-15, inclusive), then query `engine.etl.calendar.loaded_range`/`is_trading_day` (a plain
view `trading_days AS SELECT ts FROM index_daily WHERE index_code = 'COMPOSITE'`), which reports
a loaded range ending one day short of the seeded data (`...2026-06-14` instead of
`...2026-06-15`).

**Confirmed pre-existing, not caused by this plan:**

- `engine/tests/test_brief_load.py` is byte-identical to the plan-12-03 base commit
  (`02cbc32bee85afc7047fd0448b2e06c1b4739dab`) -- `git diff` against that commit for this file
  is empty. Neither plan 12-01 nor 12-02 (the only earlier Phase 12 work) touched it either --
  their own file lists are `test_journal_lock_retrofit.py`/`scripts/daily_engine.py`/
  `test_phase8_coverage.py` (12-01) and `test_daily_engine.py` (12-02).
- Reproduces with these two tests run in complete isolation from the rest of the file and from
  every other test file (`pytest engine/tests/test_brief_load.py::test_market_context_computes_ihsg_change_pct engine/tests/test_brief_load.py::test_load_brief_inputs_raises_on_non_trading_day --run-integration`
  fails the same way with nothing else selected).
- The bug lives entirely in `engine/etl/calendar.py`/`engine/tests/test_brief_load.py`'s own
  seeding helper interaction -- neither file is in this plan's `files_modified` list
  (`engine/schema/run_log.py`, `engine/ledger/run_log_store.py`,
  `engine/tests/test_run_log_store.py`, `scripts/daily_engine.py`,
  `engine/tests/test_daily_engine.py`), and neither was read or edited by any of this plan's
  three tasks.
- With these two tests excluded, the rest of the CI `daily-engine` job command set (the other 8
  files named in `.github/workflows/ci.yml` lines 248-256) passes clean: 239 passed, 0 failed.

**Not fixed** -- per the executor's scope boundary, a pre-existing failure in a file this plan
never touches is logged here rather than fixed. Root cause is not yet diagnosed beyond "the
`trading_days` view reports one fewer day than `_calendar_dates(DAY, 200)`'s helper seeds";
worth a `/gsd-debug` session before the next phase that touches `engine/etl/calendar.py` or
`engine/brief/load.py`.

**Status:** Open, deferred.
