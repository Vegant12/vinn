## 07-01: pre-existing test failure (out of scope)

- `engine/tests/test_spike_idx_access.py::test_main_resume_skips_already_ok_dates` fails in this
  worktree (asserts `rc != 0` but gets `rc == 0`). Unrelated to plan 07-01's files
  (schema/run_log.py, ledger/run_log_store.py, checks/alert_gate.py) -- it tests IDX Cloudflare
  spike-access resume behavior. Not fixed per scope boundary rule (pre-existing, unrelated file).

## 07-02: pre-existing issues confirmed still present (out of scope)

- Same `test_spike_idx_access.py::test_main_resume_skips_already_ok_dates` failure reconfirmed
  during 07-02's full-suite verification run. Still unrelated to this plan's files
  (`scripts/daily_engine.py`, `engine/ops/heartbeat.py`, `launchd/`, `RUNBOOK.md`).
- `uv run mypy engine/` reports 4 pre-existing errors, none in files this plan touched:
  `engine/tests/test_record_override.py:275` (missing `__all__` export for
  `PORTFOLIO_WIDE_TRIGGERS`) and `engine/tests/test_daily_engine.py:322,324,326` (`Any | None`
  not indexable). Confirmed pre-existing via `git stash` diff — not introduced by 07-02.
- `uv run ruff check engine/ scripts/` reports 8 pre-existing errors in files 07-02 did not
  touch: `engine/tests/test_brief_render.py` (unsorted imports, unused import, one long line),
  `engine/tests/test_scorecard.py` (two unused imports, one ambiguous variable name `l`),
  `scripts/build_ledger.py` (unused `json` import), `scripts/lookup_ref_price.py` (unsorted
  imports). Not fixed per scope boundary rule.

## 07-04: pre-existing ruff findings (out of scope)

- `uv run ruff check engine/` reports 6 pre-existing errors, all in Phase 6 test files never
  touched by 07-04 (`engine/checks/watchdog_logic.py`, `.github/workflows/daily-watchdog.yml`,
  `engine/tests/test_watchdog_logic.py`): unsorted imports and an unused `TriggerRunRow` import in
  `engine/tests/test_brief_render.py`; unused `UNCALIBRATED_BANNER`/`ScorecardStats` imports and an
  ambiguous variable name `l` in `engine/tests/test_scorecard.py`. `ruff check` on 07-04's own
  files is clean. Not fixed per scope boundary rule.
