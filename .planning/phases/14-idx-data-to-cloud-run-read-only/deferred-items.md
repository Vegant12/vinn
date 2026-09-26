# Phase 14 -- Deferred Items

Items found during plan execution that are out of scope for the current task (SCOPE BOUNDARY:
only auto-fix issues directly caused by the current task's changes). Logged rather than fixed.

## 14-01

- **375 pre-existing `mypy --strict` errors across 13 files**, confirmed present *before* the
  fastmcp 3.4.7 -> 4.0.10 upgrade (verified by temporarily reverting `pyproject.toml`/`uv.lock`
  to the pre-plan commit and re-running `uv run mypy`: identical 375 errors in the same 13
  files). Not introduced by this plan's dependency upgrade or by the new `auth.py`/
  `client_storage.py` modules (both of which are added in Task 2 and pass mypy clean on their
  own). Examples: `engine/tests/test_phase9_coverage.py` (`AnalysisArtifact(**dict[str,
  object])` kwarg-unpacking type errors), `mcp_servers/idx_data/tools/peers.py:123`
  (`str | None` vs `str` for `PeerSet.sector`), `engine/tests/test_agent_definitions.py` (`object`
  has no attribute `replace`/`strip`). Plan 14-01's acceptance criteria call for `uv run mypy`
  to exit 0; that gate was already failing at the pre-plan baseline and is not achievable
  without touching files this plan does not own. Interpreted the mypy gate as "no new errors
  introduced by this plan's changes" (parity with the pre-plan baseline), matching the explicit
  pytest pass-count-parity gate the plan already specifies for the same reason.
- **3 pre-existing pytest failures**, confirmed present at baseline before any change in this
  plan: `test_phase9_coverage.py::test_every_pipe_requirement_is_claimed_by_a_plan`,
  `test_phase9_coverage.py::test_every_validation_md_test_file_exists`,
  `test_spike_idx_access.py::test_main_resume_skips_already_ok_dates`. Unrelated to fastmcp,
  auth.py or client_storage.py. Left untouched; pass-count parity (2041 passed / 241 skipped /
  3 failed, both before and after the upgrade) is the gate this plan actually specifies.

## 14-02

Logged during plan 14-02 execution. Out of scope for this plan (not caused by Dockerfile,
.dockerignore, .gcloudignore, or the two verify_* scripts added here) -- not fixed.

### Pre-existing full-suite failures, unrelated to 14-02's changes

`uv run pytest -q` (whole suite) shows 3 pre-existing failures, confirmed via
`git diff 737877d HEAD --stat` to be outside every file this plan touched:

- `engine/tests/test_phase9_coverage.py::test_every_pipe_requirement_is_claimed_by_a_plan`
- `engine/tests/test_phase9_coverage.py::test_every_validation_md_test_file_exists`
- `engine/tests/test_spike_idx_access.py::test_main_resume_skips_already_ok_dates`

Plus "1 snapshot failed. 13 snapshots passed." in the syrupy summary (belongs to one of the
three failures above, not a separate 4th failure).

`uv run pytest engine/tests/test_cloud_run_container.py engine/tests/test_verify_cloud_run_scripts.py -q`
(this plan's own `<verification>` scope) is green: 36 passed, 1 skipped (the optional docker-build
test, skipped because no docker daemon is available in this environment).

## 14-03

Out-of-scope discoveries found while executing plan 14-03. Not fixed here (scope boundary:
only issues directly caused by 14-03's own changes are in scope). Logged, not silently dropped.

### Pre-existing full-suite failures (unrelated to 14-03)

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
