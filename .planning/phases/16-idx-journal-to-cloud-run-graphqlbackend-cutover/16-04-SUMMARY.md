---
phase: 16-idx-journal-to-cloud-run-graphqlbackend-cutover
plan: 04
subsystem: infra
tags: [cloud-run, secret-manager, deploy-tooling, cloud-06]
requires: []
provides:
  - idx-journal service entry in infra/cloud_run.json with per-service extra_secrets
  - secrets_flag appends validated extra_secrets (IDX_GITHUB_TOKEN as Secret Manager reference)
  - per-service required-secret verification (REQUIRED_SECRET_ENV_BY_SERVICE)
  - mcp_oauth_kv_journal provisioning
affects: [16-12, 16-13]
key-files:
  modified:
    - infra/cloud_run.json
    - scripts/deploy_cloud_run.py
    - scripts/verify_no_plaintext_secrets.py
    - scripts/provision_cloud_run_db_role.py
    - infra/SECRETS.md
    - engine/tests/test_cloud_run_deploy_scripts.py
    - engine/tests/test_verify_cloud_run_scripts.py
key-decisions:
  - "extra_secrets is optional in the service schema, so idx-data output is byte-identical"
  - "github_oauth_client_id left empty for idx-journal; build_env refuses until plan 16-12 fills it"
requirements-completed: [JRNL-11]
duration: 15min
completed: 2026-10-01
---

# Phase 16 Plan 04: Deploy tooling for idx-journal Summary

Deploy tooling now expresses idx-journal with its GraphQL PAT as a Secret Manager reference only (`IDX_GITHUB_TOKEN=vinn-idx-journal-github-token:latest`), verifies it per service, provisions the journal OAuth KV table, and inventories all new credentials.

## Tasks
1. Config, extra_secrets, per-service verifier: commit 060f603
2. KV table provisioning and SECRETS.md: see second commit on the branch (feat(16-04) provision journal KV table)

## Deviations from Plan
- Worktree was based on an older commit; reset to 5e77bc4 per the startup check. No other deviations.
- Minor: the verifier's OK message now counts per-service extra secrets.

## Verification
`uv run pytest engine/tests/test_cloud_run_deploy_scripts.py engine/tests/test_verify_cloud_run_scripts.py` passes (63 tests); ruff clean on changed scripts. Nothing deployed.

## Known Stubs
None. SECRETS.md dates read "set in 16-12" by design.

## Self-Check: PASSED
