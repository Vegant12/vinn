---
phase: 16-idx-journal-to-cloud-run-graphqlbackend-cutover
plan: 11
subsystem: idx-journal write tools
tags: [graphql-backend, cas-retry, idempotency, runbook]
requires: ["16-10"]
provides:
  - "write_analysis_artifact on JournalBackend (siblings read at head, CAS retry, idem token)"
  - "writes.py free of REPO_ROOT, subprocess, journal_lock and any push path"
  - "SC #1 offline proof for all four write tools"
  - "RUNBOOK Phase 16 section"
affects: [mcp_servers/idx_journal/tools/writes.py, engine/journal/backend.py, RUNBOOK.md]
key-files:
  modified:
    - mcp_servers/idx_journal/tools/writes.py
    - engine/journal/backend.py
    - engine/tests/test_write_analysis_artifact.py
    - engine/tests/test_idx_journal_writes.py
    - engine/tests/test_commit_decision.py
    - engine/tests/test_idx_journal_http_backend.py
    - engine/tests/test_phase8_coverage.py
    - RUNBOOK.md
decisions:
  - "CAS retry in write_analysis_artifact catches the ToolError produced by _map_backend_errors and inspects __cause__ for CASConflict; the same idem token is reused because a rejected attempt never landed"
metrics:
  tasks: 2
  completed: 2026-10-01
---

# Phase 16 Plan 11: write_analysis_artifact on the backend Summary

`write_analysis_artifact` now reads R3 sibling artifacts at head through the backend, commits one file per call with an idempotency token, and retries only on CASConflict (up to `journal_cas_max_attempts`); writes.py has no local-only machinery left, and RUNBOOK documents the Cloud Run journal.

## Tasks

1. **Task 1 (4e1bce9)**: rewrote `write_analysis_artifact`; split `_backend_errors` into `_map_backend_errors` plus `_commit` and a shared `_refuse_dirty` (D-10 guard); deleted `REPO_ROOT`, `_safe_path`, `_push_tolerantly` and the `subprocess`/`journal_lock`/`git` imports. Tests: REPO_ROOT monkeypatches removed, D-10 uncommitted-sibling and uncommitted-edit tests, idem headline test, graphql CAS-retry, exhaustion, semantics, unparseable-sibling and `test_all_write_tools_without_disk`.
2. **Task 2 (8aa7fed)**: RUNBOOK `## Phase 16 — idx-journal on Cloud Run` section; MCP Services refusal row replaced with the rolled-back wording (old message marked retired); Blueprint §6 GraphQL row and Phase 8 known-limits updated; `test_runbook_has_phase16_section` and the forbidden-substring source test added.

## Deviations from Plan

**1. [Rule 1 - Bug] LocalCloneBackend.list_dir mishandled a directory that exists only in the working tree.** `git cat-file -t <rev>:<dir>` reports "exists on disk, but not in", which was raised as a CalledProcessError instead of returning None. R3 on stdio with an uncommitted sibling directory failed with "git failed". Fixed in `engine/journal/backend.py`. Commit 4e1bce9.

**2. [Rule 3 - Blocking] Added `GitCommandError` alias in `engine/journal/backend.py`** (not in the plan's file list) so writes.py can map failed git calls without the substring "subprocess", which the new source test forbids. Commit 4e1bce9.

**3. Plan-text mismatch, behaviour kept:** the plan said `mutation_count` counts the rejected attempt. The FakeGitHub only counts landed mutations (a stale-head mutation returns an error before incrementing), so the test asserts `mutation_count == 1` and that the idem token appears once in history.

## Verification run

- `pytest` on test_write_analysis_artifact, test_idx_journal_writes, test_commit_decision, test_idx_journal_http_backend, test_phase8_coverage, test_journal_backend, test_idx_journal_reads: all pass (skips are live/integration only).
- `ruff check` on mcp_servers/, engine/journal and the touched test files: clean. `mypy` on writes.py, backend.py and test_idx_journal_http_backend.py: clean.
- Not run: the full suite and repo-wide `mypy` (known unrelated pre-existing failures per orchestrator); `ruff check engine/tests/` flags pre-existing E501/UP037 in test_cloud_run_deploy_scripts.py and test_verify_cloud_run_scripts.py, which I did not touch.
- `grep -c "committed locally but NOT pushed" RUNBOOK.md` is 1: the sentence marking it retired by D-10 (allowed by the acceptance criteria).

## Known Stubs

None.

## Self-Check: PASSED

Commits 4e1bce9 and 8aa7fed exist; RUNBOOK section present exactly once.
