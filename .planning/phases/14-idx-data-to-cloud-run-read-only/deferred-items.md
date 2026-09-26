# Deferred Items -- Phase 14

Logged during plan 14-02 execution. Out of scope for this plan (not caused by Dockerfile,
.dockerignore, .gcloudignore, or the two verify_* scripts added here) -- not fixed.

## Pre-existing full-suite failures, unrelated to 14-02's changes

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
