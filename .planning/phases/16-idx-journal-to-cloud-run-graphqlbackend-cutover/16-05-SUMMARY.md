---
phase: 16-idx-journal-to-cloud-run-graphqlbackend-cutover
plan: 05
subsystem: journal
tags: [journal, backend, protocol, git]
requires: [16-02]
provides:
  - "JournalBackend Protocol read contract (head, read_files, list_dir, last_commit_date, last_commit_oid)"
  - "BackendUnavailable error"
  - "LocalCloneBackend lock-free offline reads, dirty_paths"
affects: [16-06, 16-07, 16-08, 16-09, 16-10, 16-11]
key-files:
  modified:
    - engine/journal/backend.py
    - engine/tests/test_journal_backend.py
decisions:
  - "D-10 recorded in backend.py docstring: stdio write tools are push-strict through the backend"
  - "last_commit_date pinned to Asia/Jakarta (A8: GraphQL committedDate is UTC 'Z')"
metrics:
  tasks: 2
  files: 2
  completed: 2026-10-01
requirements: [JRNL-11]
---

# Phase 16 Plan 05: JournalBackend read contract Summary

Extended the `JournalBackend` Protocol with the read-side contract (head, read_files, list_dir, last_commit_date, last_commit_oid) and implemented it on `LocalCloneBackend` as offline, lock-free git-at-a-rev reads.

## What changed
- `engine/journal/backend.py`: added `BackendUnavailable`; Protocol extended; D-02 docstring promise replaced with the D-10 push-strict text; `_validate_paths` and all read methods use `validate_repo_path`; `last_commit_oid` set to the full oid on success (including the lost-response-but-landed path) and None on no-op/exception; new `head`, `read_files`, `list_dir` (blobs only, None for non-tree), `last_commit_date` (UTC converted to Asia/Jakarta per probe A8), and local-only `dirty_paths`.
- `engine/tests/test_journal_backend.py`: tests R1-R8 plus `test_l_dirty_paths`. R3, R4, R6, R7, R8 use `backend_factory` so 16-08 can reuse them for the graphql param; R1, R2, R5 are local-specific.

## Deviations from Plan
- Both tasks were committed together (single commit a0ecaf7), as the plan itself permits, because Task 1's mypy check requires Task 2's methods.
- `dirty_paths` calls `subprocess.run` directly instead of `cas.git`, because `git()` strips stdout and would corrupt the leading-space porcelain status of the first record.
- The worktree was initially based on the wrong commit and was reset to de7ce60 as instructed.

## Verification
- `pytest engine/tests/test_journal_backend.py`: 34 passed.
- `pytest engine/tests/test_daily_engine.py engine/tests/test_record_override.py`: passed.
- `ruff check` on engine/journal and the test file: clean.
- `mypy`: not clean repo-wide (378 pre-existing errors in 15 unrelated files); zero errors in backend.py, test_journal_backend.py, daily_engine, record_override.
- NOT run: full `pytest -x -q` (known unrelated failures/timeouts) and `ruff check mcp_servers/`.

## Known Stubs
None.

## Self-Check: PASSED
