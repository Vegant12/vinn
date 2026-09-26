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
