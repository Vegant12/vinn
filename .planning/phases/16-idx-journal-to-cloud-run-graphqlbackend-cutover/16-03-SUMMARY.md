---
phase: 16-idx-journal-to-cloud-run-graphqlbackend-cutover
plan: 03
subsystem: auth
tags: [fastmcp, oauth, github, allowlist, refactor]
requires: []
provides:
  - "mcp_servers/_common/auth.py with service_label-parameterized build_auth/build_middleware/operator_only"
  - "mcp_servers/_common/client_storage.py (Neon-backed Fernet OAuth store)"
affects: [idx-journal server (later Phase 16 plans)]
tech-stack:
  added: []
  patterns: ["re-export shims keep legacy import paths", "keyword-only service_label default preserves idx-data behavior"]
key-files:
  created:
    - mcp_servers/_common/__init__.py
    - engine/tests/test_idx_journal_auth.py
  modified:
    - mcp_servers/_common/auth.py
    - mcp_servers/_common/client_storage.py
    - mcp_servers/idx_data/auth.py
    - mcp_servers/idx_data/client_storage.py
    - engine/tests/test_idx_data_auth.py
key-decisions:
  - "Moved via git mv to preserve history; idx_data modules are shims"
  - "Shim imports get_settings from engine.config (mypy no-implicit-reexport)"
metrics:
  tasks: 2
  completed: 2026-10-01
---

# Phase 16 Plan 03: Shared MCP auth layer Summary

Phase 14's GitHub OAuth + numeric-id allowlist now lives in `mcp_servers/_common/` with a `service_label` parameter, so idx-journal reuses the deployed implementation; idx-data imports go through re-export shims and behave identically.

## Commits
- 4940cef: refactor(16-03): move auth/client_storage to _common, add service_label, shims
- second commit: test(16-03): 8 journal-labelled auth tests

## Verification
- 36 tests pass (28 existing idx-data + 8 journal); ruff clean; stdio import of idx_data.server and _oauth_spike.server OK.
- Only change to the existing test file: get_settings monkeypatch target now `mcp_servers._common.auth.get_settings`.

## Deviations from Plan

**1. [Rule 3 - Blocking] Shim imports get_settings from engine.config**
- mypy rejected re-exporting `get_settings` via `mcp_servers._common.auth`; shim imports it from `engine.config` (same object).

**2. [Rule 1 - Test] Redirect-URI assertion uses `_allowed_client_redirect_uris`**
- The plan's public `allowed_client_redirect_uris` attribute does not exist on fastmcp's GitHubProvider; test reads the private attribute via getattr.

## Deferred Issues
- Pre-existing mypy error in `mcp_servers/idx_data/tools/peers.py:123` (PeerSet sector `str | None`); out of scope, untouched.

## Known Stubs
None.

## Self-Check: PASSED
