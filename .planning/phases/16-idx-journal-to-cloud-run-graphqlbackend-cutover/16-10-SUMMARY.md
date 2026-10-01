---
phase: 16-idx-journal-to-cloud-run-graphqlbackend-cutover
plan: 10
subsystem: idx-journal write tools
tags: [journal, graphql, idempotency, atomicity, JRNL-11, JRNL-12]
requires: [16-02, 16-05, 16-06, 16-07, 16-09]
provides:
  - render-then-commit update_position / append_event / commit_decision
  - per-call idem token in the commit headline on both backends
affects: [16-11, 16-12]
key-files:
  modified:
    - mcp_servers/idx_journal/tools/writes.py
    - engine/tests/test_idx_journal_writes.py
    - engine/tests/test_commit_decision.py
    - engine/tests/test_idx_journal_http_backend.py
    - engine/tests/test_phase8_coverage.py
decisions:
  - "_read_at_tokens raises CASConflict per the interface; tools wrap reads and commit in one _backend_errors() context manager that maps every backend exception to ToolError"
  - "Dirty-target guard (D-10) lives in _commit and applies only to LocalCloneBackend; it covers every path in the change set (thesis and ledger for commit_decision)"
metrics:
  tasks: 2
  files: 5
---

# Phase 16 Plan 10: Render-then-commit write tools Summary

update_position, append_event and commit_decision now read at the caller's CAS head, render bytes in memory, and land exactly one `backend.commit` carrying a per-call uuid4 idempotency token. commit_decision lands thesis + DECISION row + prediction row as one mutation or nothing (JRNL-12), proven offline.

## Commits
- b072162 feat(16-10): render-then-commit write tools with idempotency tokens (Task 1; also contains the Task 2 commit_decision implementation in writes.py)
- 8e86a3f test(16-10): commit_decision single-mutation, zero-side-effect and idempotency proofs (Task 2 tests)

## What changed
- `writes.py`: new `_read_at_tokens`, `_commit`, `_backend_errors`; `_build_transaction(backend, params)` returns a `_Transaction` NamedTuple and renders both thesis and ledger bytes before any commit. The byte-snapshot / `write_with_cas` / `append_prediction` restore block is gone. `_cas_error_to_tool_error` now notes tokens are head-wide. `_push_tolerantly`, `_safe_path`, `REPO_ROOT` remain only for `write_analysis_artifact` (16-11).
- Mac push failure: `restore_on_rollback=True`; push rejection raises ToolError "rolled back", HEAD and files unchanged (tested with a pre-receive reject hook).
- Dirty-file guard: a write refuses if the target file has uncommitted local edits.
- Tests: migrated the three existing suites; added idem headline, chaining, unrelated-file survival, dirty refusal, rollback; on FakeGitHub: `test_commit_decision_single_mutation`, 5-case `test_commit_decision_failures_leave_zero_commits`, lost-response idempotency, local-vs-graphql render parity, update/append chaining.

## Deviations from Plan
None of substance. Notes:
- The Task 1 commit already includes the commit_decision rewrite (same file, one module), so Task 2's commit is tests-only.
- Existing assertions on exact commit subjects were loosened to prefix checks because the headline now ends in ` [idem:<uuid>]`.
- `_seed_open_prediction` in test_commit_decision.py now commits and pushes the seeded row, since tools read at HEAD, not the working tree.

## Verification
- Targeted: test_idx_journal_writes, test_commit_decision, test_idx_journal_http_backend (13 tests), test_pending_decision, test_phase8_coverage, test_update_position_schema, test_frontmatter_diff: all pass. Wider `-k "journal or decision or phase8 or position or write or mcp"` sweep over engine/tests: all pass (some skips).
- ruff clean on all touched files; mypy clean on writes.py and the three touched test modules.
- Not run: repo-wide `uv run pytest -x -q` and repo-wide `uv run mypy` (known unrelated pre-existing failures). `ruff check engine/tests/` reports 6 errors in unrelated files (e.g. test_verify_cloud_run_scripts.py); not touched here.
- Acceptance: `new_idem_token()` appears 3 times in writes.py; `_push_tolerantly(` has one call site (write_analysis_artifact); one `_commit(backend` call in commit_decision; no `pos_before`/`ledger_before`/`apply_write` in writes.py.

## Known Stubs
None.

## Threat Flags
None.

## Self-Check: PASSED
Files and commits b072162, 8e86a3f present.
