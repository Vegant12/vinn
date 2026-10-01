---
phase: 16-idx-journal-to-cloud-run-graphqlbackend-cutover
plan: 02
subsystem: journal
tags: [idempotency, git-blob-sha, path-validation, frontmatter, ledger]
requires: []
provides:
  - "engine.journal.paths: validate_repo_path, git_blob_sha"
  - "engine.journal.message: IDEM_RE, new_idem_token, build_message, split_message, extract_idem_token, require_idem_token"
  - "engine.journal.frontmatter_io: parse_thesis_bytes, render_thesis_bytes"
  - "engine.ledger.store: render_appended_prediction, parse_conviction_scale"
affects: [16-05, 16-06, 16-09, 16-10, 16-11]
key-files:
  created:
    - engine/journal/paths.py
    - engine/journal/message.py
    - engine/tests/test_journal_paths.py
    - engine/tests/test_journal_message.py
    - engine/tests/test_frontmatter_bytes.py
  modified:
    - engine/journal/frontmatter_io.py
    - engine/ledger/store.py
    - engine/tests/test_ledger_store.py
key-decisions:
  - "append_prediction now renders in memory and rewrites the file (old text + one line) instead of opening in append mode; prefix stays byte-identical"
requirements-completed: [JRNL-11, JRNL-12]
duration: 15min
completed: 2026-10-01
---

# Phase 16 Plan 02: Pure journal cores Summary

Filesystem-free path guard, git blob hash, `[idem:<uuid4>]` message builder, and bytes/text-level thesis and ledger renderers, with the existing file writers delegating to them.

## Tasks
1. paths.py + message.py with tests (commit f0eded0). git blob sha verified against `git hash-object --stdin`.
2. frontmatter_io / store bytes-level cores with tests (commit f739c19). A no-op thesis round trip is byte-identical on position_valid.md; one-field change yields a 1-line diff; `frontmatter.dumps` appears once.

## Deviations from Plan
- Worktree HEAD was not at 5e77bc4; ran `git reset --hard 5e77bc4` as the startup check directs.
- Nothing else; plan executed as written.

## Verification
- New and existing ledger/frontmatter tests pass; ruff and mypy clean on all touched files.
- Out of scope, pre-existing: `engine/tests/test_phase9_coverage.py` fails (the worktree lacks `.planning/phases/09-*/09-VALIDATION.md`); ruff errors in `test_cloud_run_deploy_scripts.py`; repo-wide mypy errors in untouched test files. A full-suite run did not complete within the timeout, so no full-suite regression claim is made.

## Known Stubs
None.

## Self-Check: PASSED
Files and commits f0eded0, f739c19 exist.
