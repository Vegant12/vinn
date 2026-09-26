# Deferred Items -- Phase 14

Out-of-scope discoveries found while executing plan 14-03. Not fixed here (scope boundary:
only issues directly caused by 14-03's own changes are in scope). Logged, not silently dropped.

## Pre-existing full-suite failures (unrelated to 14-03)

Running `uv run pytest -q` on top of plan 14-03's changes surfaces 3 pre-existing failures, none
touching `scripts/deploy_cloud_run.py`, `scripts/provision_cloud_run_db_role.py`, or
`engine/tests/test_cloud_run_deploy_scripts.py`:

- `engine/tests/test_phase9_coverage.py::test_every_pipe_requirement_is_claimed_by_a_plan` --
  `FileNotFoundError` reading `.planning/phases/09-analysis-pipeline/09-VALIDATION.md`, which does
  not exist in this worktree (a planning-doc coverage check unrelated to this plan's scripts).
- `engine/tests/test_phase9_coverage.py::test_every_validation_md_test_file_exists` -- same root
  cause.
- `engine/tests/test_spike_idx_access.py::test_main_resume_skips_already_ok_dates` -- flaky on
  the current calendar date (`dt.date.today()`-dependent fixture), reproduced by re-running the
  same test in isolation; not something plan 14-03 touches or introduced.

`uv run pytest engine/tests/test_cloud_run_deploy_scripts.py -q` (this plan's own scope) is fully
green: 27 passed. `uv run ruff check scripts/deploy_cloud_run.py
scripts/provision_cloud_run_db_role.py` is clean.
