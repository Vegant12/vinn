# Deferred Items -- Phase 08

Out-of-scope issues discovered during execution but not fixed, per the executor's scope
boundary (only auto-fix issues directly caused by the current task's changes).

## From 08-01 (Task 1/2/3 verification)

Discovered while running the plan's `<verification>` block (`uv run ruff check engine/
mcp_servers/` and `uv run mypy`). All four pre-date this plan and are unrelated to
`mcp_servers/`, `engine/config.py`, or `engine/tests/test_repo_layout.py`/`test_settings.py`/
`test_idx_data_envelope.py`.

- `uv run ruff check engine/` (pre-existing, before any 08-01 change):
  - `engine/tests/test_scorecard.py:17` -- F401 `ScorecardStats` imported but unused
  - `engine/tests/test_scorecard.py:138` -- E741 ambiguous variable name `l`
- `uv run mypy` (pre-existing, before any 08-01 change):
  - `engine/tests/test_record_override.py:275` -- `engine.schema.override` does not explicitly
    export attribute `PORTFOLIO_WIDE_TRIGGERS` (`attr-defined`)
  - `engine/tests/test_daily_engine.py:334,336,338` -- `Value of type "Any | None" is not
    indexable` (`index`)

None of these block 08-01's success criteria (`uv run ruff check engine/ mcp_servers/` and
`uv run mypy` were already non-zero-exit on the pre-08-01 baseline; 08-01 introduced zero new
findings once its own new file, `mcp_servers/envelope.py`, was brought to a clean state).
