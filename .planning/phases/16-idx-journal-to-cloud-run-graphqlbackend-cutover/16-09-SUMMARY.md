---
phase: 16-idx-journal-to-cloud-run-graphqlbackend-cutover
plan: 09
subsystem: idx-journal
tags: [mcp, journal-backend, graphql, read-tools]
requires: [16-05, 16-06, 16-07]
provides:
  - "Backend-agnostic idx-journal read tools (get_backend() + read-at-head)"
  - "Offline SC #1 proof (read half): reads over FakeGitHub, empty cwd, no clone"
affects: [16-10, 16-11]
tech-stack:
  added: []
  patterns: ["one head() snapshot per tool call", "BackendUnavailable -> ToolError('journal backend unavailable: ...')"]
key-files:
  created:
    - engine/tests/test_idx_journal_http_backend.py
  modified:
    - mcp_servers/idx_journal/tools/reads.py
    - engine/tests/test_idx_journal_reads.py
    - engine/tests/test_write_analysis_artifact.py
key-decisions:
  - "Stdio reads are at HEAD (D-10); uncommitted working-tree files are invisible, asserted by tests"
  - "get_position takes cas_head/cas_blob from one read_head call and reads content at that head"
requirements-completed: [JRNL-11]
duration: ~25min
completed: 2026-10-01
---

# Phase 16 Plan 09: Read tools via JournalBackend Summary

All seven idx-journal read tools now read through `get_backend()` at a single head snapshot, with payload models and error messages unchanged. The same code serves stdio and Cloud Run.

## Tasks

1. **Rewrite read tools** (7556bb9, fedc47a): `reads.py` no longer contains REPO_ROOT, subprocess, or filesystem paths. `_rel()` wraps `validate_repo_path` and keeps the "path escapes repository root" message. `read_policy` reads policy at HEAD (never the image-baked copy), with `as_of` from `backend.last_commit_date` (Asia/Jakarta). Tests migrated to patch `backends.REPO_ROOT` and use `wire_origin`. Added D-10 tests (uncommitted file invisible to `get_position` and `list_positions`), a policy `as_of` test, an artifacts-directory test, and a BackendUnavailable test.
2. **HTTP backend read tests** (5664618): `test_idx_journal_http_backend.py` runs every read tool over `GraphQLBackend` + `FakeGitHub` with cwd an empty directory and `REPO_ROOT` pointing at a nonexistent path. It asserts `os.listdir(".") == []`, `mutation_count == 0`, CAS tokens equal to the fake head and blob sha, and a local-vs-graphql payload parity test.

## Verification

- `pytest` on test_idx_journal_reads, test_write_analysis_artifact, test_idx_journal_writes, test_commit_decision, test_idx_journal_http_backend: 99 passed.
- `ruff check mcp_servers engine/tests/<touched files>`: clean. `mypy` on reads.py and the two touched test modules: clean.
- `grep -cE "REPO_ROOT|subprocess|read_thesis_file|read_cas_token|load_conviction_scale|read_predictions\(" reads.py`: 0.
- Not run: the full-suite `uv run pytest -x -q` and repo-wide `uv run mypy` (known unrelated pre-existing failures per the executor brief).

## Deviations from Plan

**[Rule 3 - Blocking] Settings stub in read tests.** `read_head` takes `journal_lock`, which reads `Settings`; `egress_label` is required and there is no committed `.env`, so `get_position` failed with a misleading "Invalid request parameters". Added the same autouse `IDX_EGRESS_LABEL` stub used in test_idx_journal_writes.py to test_idx_journal_reads.py and the new module. Included in 7556bb9.

## Known Stubs

None.

## Threat Flags

None. T-16-41 through T-16-45 mitigations are implemented as planned (validate_repo_path, fixed policy dict, backend-only policy reads, single read_head snapshot, redacted backend messages passed through).

## Self-Check: PASSED
