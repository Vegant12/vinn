# Deferred Items -- Phase 05

Out-of-scope discoveries logged during plan execution, per the executor's scope-boundary rule.
Not fixed here; listed for awareness only.

## 05-02

- `uv run pytest` prints `--------------------------- snapshot report summary ----------------------------`
  / `1 snapshot failed. 8 snapshots passed.` from `engine/tests/test_indicators.py` (syrupy
  golden-file snapshots, introduced in Phase 04 plan 04-06, commit `6301059`). The overall run
  still exits `0` and no individual test is marked `F` -- this is a pre-existing syrupy reporting
  quirk unrelated to any file this plan (05-02) touched. Not fixed here; out of scope for RISK-02/
  RISK-04.

## 05-03

- Same pre-existing syrupy `test_indicators.py` snapshot-report quirk noted above under 05-02
  reproduces after plan 05-03's changes (`engine/schema/mute.py`, `engine/triggers/mutes.py`,
  `engine/tests/test_mutes.py`, `policy/muted_triggers.yml`). Confirmed unrelated: isolating
  `uv run pytest engine/tests/test_indicators.py -q -rf` reproduces it in isolation with exit
  code `0` and no files this plan touches are imported by `test_indicators.py`. Not fixed here;
  out of scope for TRIG-07.

## 05-04

- `uv run pytest -q --run-integration` (against the shared local `idx-postgres` container also
  used by other parallel worktree agents) fails several pre-existing tests unrelated to any file
  this plan touched: `engine/tests/test_indicators.py::test_window_52w_is_not_252[*]`,
  `test_twenty_row_window_spans_more_than_twenty_weekdays`,
  `test_lebaran_closure_has_no_trading_days` all fail with
  `engine.etl.calendar.CalendarRangeError: no IHSG rows loaded -- trading_days is empty` -- a
  data-seeding gap in the shared test database (the `trading_days`/`index_daily` tables were
  empty at the time this plan ran its integration pass), not a code defect in
  `engine/etl/calendar.py`. Not fixed here; out of scope for TRIG-04. This plan's own integration
  tests (`engine/tests/test_trigger_floors.py`) do not depend on `trading_days` and pass cleanly
  against the same container.
