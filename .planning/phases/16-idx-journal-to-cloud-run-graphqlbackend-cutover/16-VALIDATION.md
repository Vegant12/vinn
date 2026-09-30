---
phase: 16
slug: idx-journal-to-cloud-run-graphqlbackend-cutover
status: draft
nyquist_compliant: false
wave_0_complete: false
created: 2026-09-30
---

# Phase 16 — Validation Strategy

> Per-phase validation contract. Full requirement-to-test map lives in 16-RESEARCH.md § Validation Architecture.

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest >= 9.1.1 (`--strict-markers`, `testpaths=engine/tests`) |
| **Config file** | `pyproject.toml` `[tool.pytest.ini_options]` |
| **Quick run command** | `uv run pytest engine/tests/test_journal_backend.py engine/tests/test_graphql_backend.py engine/tests/test_idx_journal_writes.py engine/tests/test_idx_journal_reads.py engine/tests/test_idx_journal_auth.py engine/tests/test_idx_journal_server_startup.py -x -q` |
| **Full suite command** | `uv run pytest -x && uv run ruff check engine/ mcp_servers/ && uv run mypy` |
| **Estimated runtime** | ~60 seconds |

## Sampling Rate

- **After every task commit:** quick run command + ruff + mypy
- **After every plan wave:** full suite command
- **Before `/gsd-verify-work`:** full suite green plus live evidence
- **Max feedback latency:** 60 seconds

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|-----------------|-----------|-------------------|-------------|--------|
| 16-XX-XX | TBD | TBD | JRNL-11 | GraphQLBackend satisfies contract; idem token in every commit headline; ambiguous outcome resolved via history | unit + contract | `pytest engine/tests/test_graphql_backend.py engine/tests/test_journal_backend.py -k graphql` | ❌ W0 | ⬜ pending |
| 16-XX-XX | TBD | TBD | JRNL-12 | commit_decision issues exactly one mutation with both files | unit | `pytest engine/tests/test_idx_journal_writes.py -k commit_decision_single_mutation` | ❌ W0 | ⬜ pending |

*Planner fills task IDs. Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

## Wave 0 Requirements

- [ ] `engine/tests/test_graphql_backend.py` — classifier, token, ambiguous resolution, blob-hash parity
- [ ] `engine/tests/test_journal_backend.py` — add `graphql` backend param; register `live` marker
- [ ] `engine/tests/test_idx_journal_auth.py`, `test_idx_journal_http_backend.py`
- [ ] Reusable in-memory fake GitHub (validated against live contract test)
- [ ] Live probes settling research assumptions A1, A2, A3, A5, A6, A7

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| PAT and OAuth App creation | JRNL-11 | Browser-only GitHub steps | Operator creates fine-grained PAT (Contents RW, single repo) and OAuth App |
| Real write via remote connector; Mac clone fast-forwards | JRNL-11 | Needs live Cloud Run + connector | `append_event` REVIEW row, then confirm Mac clone fast-forward; run `verify_oauth_gate.py` |

## Validation Sign-Off

- [ ] All tasks have automated verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 60s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
