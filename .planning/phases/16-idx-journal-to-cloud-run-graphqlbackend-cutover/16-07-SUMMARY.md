---
phase: 16-idx-journal-to-cloud-run-graphqlbackend-cutover
plan: 07
subsystem: mcp_servers/idx_journal
tags: [mcp, backend-seam, oauth, health, graphql]
requires: [16-03, 16-05, 16-06]
provides: [get_backend seam, http auth branch for idx-journal, backend-aware journal health]
affects: [16-09, 16-10, 16-11, 16-12]
key-files:
  created:
    - mcp_servers/idx_journal/backends.py
    - engine/tests/test_idx_journal_backends.py
  modified:
    - mcp_servers/idx_journal/server.py
    - mcp_servers/idx_journal/health.py
    - engine/journal/graphql_backend.py
    - engine/tests/test_idx_journal_server_startup.py
    - engine/tests/test_journal_health.py
requirements: [JRNL-11]
metrics:
  completed: 2026-10-01
---

# Phase 16 Plan 07: idx-journal backend seam, http auth, GraphQL health Summary

idx-journal now picks LocalCloneBackend (stdio) or GraphQLBackend (http) through one seam, fails closed under http without the PAT/OAuth/allowlist, and reports GraphQL-aware health through a probe that never mutates.

## Tasks

| Task | Commit | Result |
|------|--------|--------|
| 1. backends.py + server.py transport/auth branch | f2b79fb | `get_backend` returns a fresh backend per call; http shares one `httpx.Client`; `set_backend_factory` is the test seam; server.py mirrors idx-data with `service_label="idx-journal"`, calls `validate_http_settings` first, uses `serve(mcp, _TRANSPORT)`; D-11 docstring replaces the "NO database connection" paragraph |
| 2. Backend-aware health | see git log (second 16-07 feat commit) | `JournalHealth` extended (extra="forbid" kept); `check_journal_graphql`, `check_journal_backend`, `assert_journal_writable(Path \| JournalBackend)`; write path does one JournalProbe query (`full=False`), `journal_health` does the full probe |

## Verification run

- `pytest` on test_idx_journal_backends, test_idx_journal_server_startup, test_idx_journal_reads, test_idx_journal_writes, test_journal_health, test_commit_decision, test_graphql_backend: all pass.
- `ruff check` on mcp_servers/idx_journal, touched tests and graphql_backend.py: clean.
- `mypy` on the touched files individually: clean.
- Not run: the full-suite `pytest -x -q`, repo-wide `ruff`/`mypy` (known unrelated pre-existing failures per the orchestrator instruction).

## Deviations from Plan

**1. [Rule 3 - Blocking] GraphQLBackend had no public `branch` attribute**
- Plan interfaces list `GraphQLBackend.branch`, but 16-06 only stored `_branch`/`_repo`. Health needs both (branch field, permission reason text).
- Fix: added read-only `branch` and `repo` properties in engine/journal/graphql_backend.py (no behavior change; 16-08 does not touch this file).

**2. [Decision] `viewerPermission is None` only warns**
- Probe result A6 showed viewerPermission IS populated for fine-grained PATs (ADMIN), so None is anomalous; per plan it is a warning, not a reason, so a missing field cannot lock the write path.

**3. Worktree base reset**
- Worktree merge-base was not e07d0d2; ran `git reset --hard e07d0d2` as instructed before starting.

## Notes

- Existing tool modules still use REPO_ROOT directly; migration to `get_backend()` / `assert_journal_writable(backend)` belongs to 16-09..11.
- The http fail-closed subprocess test confirms stderr names IDX_GITHUB_TOKEN with no .env available.
- No live GitHub calls, no credentials touched.

## Known Stubs

None.

## Threat Flags

None beyond the plan's threat model (T-16-31..36 mitigations implemented as specified; mutation_count == 0 asserted after probes).

## Self-Check: PASSED
