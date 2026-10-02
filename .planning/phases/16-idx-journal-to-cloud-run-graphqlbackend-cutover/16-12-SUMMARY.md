---
phase: 16-idx-journal-to-cloud-run-graphqlbackend-cutover
plan: 12
subsystem: infra
tags: [cloud-run, oauth, secret-manager, fastmcp, deny-all]
requires: [16-03, 16-04, 16-07, 16-08, 16-11]
provides:
  - idx-journal live on Cloud Run (us-west1, vinn-idx) in deny-all mode, revision idx-journal-00002-zj4
  - idx-journal github_oauth_client_id recorded in infra/cloud_run.json
affects: [16-13]
key-files:
  modified: [infra/cloud_run.json, infra/SECRETS.md, .dockerignore, .gcloudignore, engine/tests/test_cloud_run_container.py]
requirements: [JRNL-11]
completed: 2026-10-02
---

# Phase 16 Plan 12: idx-journal deny-all deploy Summary

idx-journal deployed to Cloud Run with all five credentials as Secret Manager references, OAuth gate proven, and the allowlist proven to deny the operator's own valid token (deny-all), with OAuth state in Neon and production main unchanged.

## Tasks

| Task | Commit |
|---|---|
| 1 Operator OAuth App (client id Ov23liHoe3s6bCH3e0nV, secret in Secret Manager) | operator |
| 2 Record client id, secrets, KV provision, deny-all deploy, gates | 4203bed, dc47578, 45bccfe |
| 3 Operator connects connector; deny-all proof | operator + checks below |

## Evidence

- verify_oauth_gate idx-journal: PASS (401 no-auth, resource_metadata, invalid bearer 401).
- verify_no_plaintext_secrets --service idx-journal: PASS (5 secrets all secretKeyRefs).
- provision --check: exit 0 ("idx_data_ro is read-only"). idx_data_ro password rotated; idx-data restarted (revision idx-data-00002-g8v), verify_oauth_gate idx-data PASS.
- Logs for idx-journal-00002-zj4: "Application startup complete."
- Service env: IDX_MCP_ALLOWED_GITHUB_IDS=1, IDX_MCP_OAUTH_KV_TABLE=mcp_oauth_kv_journal.
- Task 3: operator connected "VINN journal"; authentication succeeded but no tools were listed (deny-all denies tools/list too). Treated as "denied as expected".
- Denial log (gcloud logging read): `idx-journal authz denied: github sub='135119143' login='Vegant12'` (repeated).
- KV rows in mcp_oauth_kv_journal: `[('mcp-jti-mappings', 1), ('mcp-upstream-tokens', 1)]`.
- Production head Vegant12/vinn before and after: 2e03bba47a168d177a2adf50e13b79cc548f4fe7 (unchanged; nothing committed).

## Deviations from Plan

**1. [Rule 3 - Blocking] Build context excluded engine/ledger and engine/analysis**
- Found during: Task 2 first deploy (revision idx-journal-00001-qdl failed: `ModuleNotFoundError: No module named 'engine.ledger'`; never served traffic, left in place).
- Cause: unanchored `ledger/` and `analysis/` in .dockerignore/.gcloudignore matched engine subpackages.
- Fix: anchored to `/ledger/` and `/analysis/`; updated REQUIRED_IGNORE_ENTRIES in the container test (passes with docker build). Commit 4203bed.

## Notes

- `deploy_cloud_run.py url idx-journal` prints the harmless URL-form warning: computed `idx-journal-323878773208.us-west1.run.app` vs actual `idx-journal-ep4hgyotxa-uw.a.run.app` (same as Phase 14).
- Local helper artifacts (not committed): worktree `.env` symlink to the main checkout's `.env` (gitignored; needed by provision script), and `/private/tmp/vinn16venv` symlink to the scratchpad venv.
- No secret values were printed or written anywhere.

## Next
16-13 sets the real operator allowlist and proves writes.

## Self-Check: PASSED
Commits 4203bed, dc47578, 45bccfe exist; live checks above executed.
