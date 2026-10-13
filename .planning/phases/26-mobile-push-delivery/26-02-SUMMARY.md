---
phase: 26-mobile-push-delivery
plan: 02
subsystem: mcp-services
tags: [fastmcp, read-only, allowlist, cloud-run]
requires: [26-01]
provides:
  - mcp_servers/idx_journal_ro (8 read tools, no write tools)
  - policy/mobile-tool-allowlist.yml + scripts/gen_tool_allowlist.py (--write/--check)
  - idx-journal-ro entry in infra/cloud_run.json; mcp_oauth_kv_journal_ro in KV_TABLES
affects: [26-03 CI gate, 26-07 deploy]
key-files:
  created: [mcp_servers/idx_journal_ro/__init__.py, mcp_servers/idx_journal_ro/server.py, scripts/gen_tool_allowlist.py, policy/mobile-tool-allowlist.yml, engine/tests/test_idx_journal_ro.py]
  modified: [mcp_servers/idx_data/server.py, infra/cloud_run.json, scripts/provision_cloud_run_db_role.py, engine/tests/test_cloud_run_deploy_scripts.py]
key-decisions:
  - "D-01: write tools absent from idx-journal-ro by construction (reads.register only)"
  - "Allowlist generated from registered tools; drift test fails on mismatch (8 + 18 + 5 forbidden)"
  - "One shared secret vinn-mcp-ci-token-sha256 for both gated services"
requirements-completed: [DELIV-08]
duration: 15min
completed: 2026-10-13
---

# Phase 26 Plan 02: Read-only journal service and allowlist Summary

Separate read-only idx-journal-ro module registering only the 8 journal read tools, a code-generated reviewed allowlist with drift tests, CI-token opt-in on idx-data, and deploy config (nothing deployed).

## Tasks
1. idx_journal_ro module + idx-data ci_gate opt-in: 443db0c
2. Allowlist generator, yml, drift tests: b40b1b9
3. cloud_run.json entry + KV table provisioning: b2a3e4d

## Verification
Plan 02/01 test files and test_cloud_run_deploy_scripts.py all pass; `gen_tool_allowlist.py --check` exits 0 with no database env.

## Deviations from Plan
**[Rule 3 - Blocking]** Existing `test_provisioning_statements_order_and_content` asserted the exact old KV_TABLES tuple; updated it to include `mcp_oauth_kv_journal_ro` (engine/tests/test_cloud_run_deploy_scripts.py, commit b2a3e4d).

## Operator follow-ups (Plan 07)
`github_oauth_client_id` for idx-journal-ro is empty until the third OAuth App exists (build_env fails closed on empty). Secrets vinn-idx-journal-ro-* and vinn-mcp-ci-token-sha256 must be created; PAT must be read-only.

## Known Stubs
None.

## Self-Check: PASSED
