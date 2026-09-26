---
phase: 14
slug: idx-data-to-cloud-run-read-only
status: draft
nyquist_compliant: true
wave_0_complete: false
created: 2026-09-26
---

# Phase 14 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest (existing project convention) |
| **Config file** | existing `pyproject.toml`/`pytest.ini` |
| **Quick run command** | `uv run pytest engine/tests/test_idx_data_auth.py engine/tests/test_idx_data_http_transport.py engine/tests/test_verify_cloud_run_scripts.py engine/tests/test_cloud_run_deploy_scripts.py engine/tests/test_cloud_run_container.py -x -q` (note: pytest testpaths is `engine/tests`, not `mcp_servers/`) |
| **Full suite command** | `uv run pytest -x` |
| **Estimated runtime** | ~30-60 seconds (quick), several minutes (full) |

---

## Sampling Rate

- **After every task commit:** Run the quick command above plus `uv run ruff check engine/ mcp_servers/ && uv run mypy` (local stdio regression — mandatory after the fastmcp upgrade and after any `auth.py`/`client_storage.py` addition)
- **After every plan wave:** Run `uv run pytest -x` plus the curl-based smoke script against whichever Cloud Run service (spike or real) is currently deployed
- **Before `/gsd-verify-work`:** Full suite must be green, plus all five success criteria observed live (not just code-reviewed) — this project's evidence bar is live-observed proof over architectural inference
- **Max feedback latency:** 60 seconds

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| 14-01-T1 | 01 | 1 | CLOUD-01 | T-14-08 | fastmcp >=4.0.8, suite pass-count parity | regression | `uv run pytest -q && uv run mypy` | ✅ existing suite | ⬜ pending |
| 14-01-T2 | 01 | 1 | CLOUD-02, CLOUD-06 | T-14-01..07 | persistent encrypted client_storage; numeric-id allowlist; fail-loud config | unit | `uv run pytest engine/tests/test_idx_data_auth.py -q` | ❌ created by task | ⬜ pending |
| 14-02-T1 | 02 | 1 | CLOUD-01 | T-14-09..11 | no secrets/theses in build context; non-root image | static | `uv run pytest engine/tests/test_cloud_run_container.py -q` | ❌ created by task | ⬜ pending |
| 14-02-T2 | 02 | 1 | CLOUD-02, CLOUD-06 | T-14-12, T-14-13 | gate script (401 + resource_metadata); plaintext-secret script | unit (MockTransport) | `uv run pytest engine/tests/test_verify_cloud_run_scripts.py -q` | ❌ created by task | ⬜ pending |
| 14-03-T1 | 03 | 1 | CLOUD-01, CLOUD-06 | T-14-14, T-14-17, T-14-18 | fixed non-secret env set; secrets as refs only | unit | `uv run pytest engine/tests/test_cloud_run_deploy_scripts.py -q` | ❌ created by task | ⬜ pending |
| 14-03-T2 | 03 | 1 | CLOUD-06 | T-14-15, T-14-16 | read-only Neon role; DSN via stdin only | unit | `uv run pytest engine/tests/test_cloud_run_deploy_scripts.py -q` | ❌ created by task | ⬜ pending |
| 14-04-T1 | 04 | 2 | CLOUD-01 | T-14-22, T-14-24 | env-branched transport; stdio unchanged | regression | `uv run pytest engine/tests/test_idx_data_cold_start.py engine/tests/test_phase8_coverage.py -q` | ✅ | ⬜ pending |
| 14-04-T2 | 04 | 2 | CLOUD-01, CLOUD-02 | T-14-20, T-14-21 | local 401 via gate script; allowlist over real HTTP | integration (loopback) | `uv run pytest engine/tests/test_idx_data_http_transport.py -q` | ❌ created by task | ⬜ pending |
| 14-05-T1 | 05 | 2 | CLOUD-06 | T-14-25..27, T-14-30 | secrets piped, per-secret IAM, RO role live-checked | live | `provision_cloud_run_db_role.py --check` + `gcloud secrets list` | — | ⬜ pending |
| 14-05-T2 | 05 | 2 | CLOUD-02 | T-14-28 | two OAuth Apps; secrets via pbpaste | human-action | `gcloud secrets describe` x2 | — | ⬜ pending |
| 14-05-T3 | 05 | 2 | CLOUD-06 | T-14-29 | 7-secret inventory, config committed | live | `gcloud secrets list` count == 7 | — | ⬜ pending |
| 14-06-T1 | 06 | 3 | CLOUD-02, CLOUD-06 | T-14-31, T-14-32 | spike: app-layer 401; no plaintext secrets | scripted smoke (live) | `verify_oauth_gate.py` + `verify_no_plaintext_secrets.py` | ✅ (from 14-02) | ⬜ pending |
| 14-06-T2 | 06 | 3 | CLOUD-02 | T-14-33, T-14-35 | real Claude OAuth round trip on spike | manual + log check | `gcloud logging read ... status=200` | — | ⬜ pending |
| 14-07-T1 | 07 | 4 | CLOUD-02 | T-14-36 | state in Neon; fresh revision with wrong allowlist | live | jq check on IDX_MCP_ALLOWED_GITHUB_IDS | — | ⬜ pending |
| 14-07-T2 | 07 | 4 | CLOUD-02 | T-14-36, T-14-37 | persistence across restart + allowlist denial | manual + log check | `gcloud logging read ... "idx-data authz denied"` | — | ⬜ pending |
| 14-07-T3 | 07 | 4 | CLOUD-02 | T-14-38, T-14-39 | spike teardown (D-07) | live | service describe fails; 0 spike secrets | — | ⬜ pending |
| 14-08-T1 | 08 | 5 | CLOUD-01, CLOUD-06 | T-14-40..42 | real idx-data gate, secrets, RO DB | scripted smoke (live) | `verify_oauth_gate.py` + `verify_no_plaintext_secrets.py` + `--check` | ✅ | ⬜ pending |
| 14-08-T2 | 08 | 5 | CLOUD-03 | T-14-43 | desktop + mobile get_quote | manual + log check | `gcloud logging read ... status=200` >= 2 | — | ⬜ pending |
| 14-08-T3 | 08 | 5 | CLOUD-06 | T-14-44..46 | runbook + rotation inventory | static | `grep` checks + `test_gitleaks.py` | ✅ | ⬜ pending |
| 14-09-T1 | 09 | 6 | CLOUD-07 | T-14-47, T-14-48 | precondition gate; outage verified | scripted smoke (live) | `verify_oauth_gate.py --expect-unreachable` | ✅ | ⬜ pending |
| 14-09-T2 | 09 | 6 | CLOUD-07 | T-14-50 | unattended window passes | manual | run_log tail | — | ⬜ pending |
| 14-09-T3 | 09 | 6 | CLOUD-07 | T-14-48, T-14-49 | OK row during outage; service restored | live | `verify_oauth_gate.py` + RUNBOOK grep | ✅ | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*
*Task IDs assigned by planner 2026-09-26 (plans 14-01..14-09).*

---

## Wave 0 Requirements

- [ ] `scripts/verify_oauth_gate.py` (Python, not .sh -- testable offline with httpx.MockTransport; plan 14-02) — curl-based 401 + `WWW-Authenticate: Bearer resource_metadata="..."` (RFC 9728) check, reusable across the spike and the real deploy (CLOUD-02)
- [ ] `scripts/verify_no_plaintext_secrets.py` (plan 14-02) — `gcloud run services describe` + `jq` check asserting no sensitive env var is a plaintext literal (CLOUD-06)
- [ ] fastmcp upgrade regression run — re-run the existing local stdio test suite after upgrading `fastmcp` from `3.4.7` to `>=4.0.8` (required for persistent `GitHubProvider`/`OAuthProxy` client storage to survive Cloud Run's `min-instances=0` cold starts); not a new file, but a required Wave 0 gate before any Cloud Run/auth code is written

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Real Claude client (mobile + desktop) completes GitHub OAuth as a custom connector and successfully calls a read tool | CLOUD-03 | No automated Claude-client harness exists to script the connector-add + OAuth-consent flow | Operator adds the deployed Cloud Run URL as a custom connector in Claude mobile and Claude desktop, completes GitHub OAuth, and calls a read tool (e.g. `get_quote`); confirm a real result is returned, not an auth error |
| Daily pipeline (`daily_engine.py`) completes to an `OK` `run_log` row during a real overnight `launchd` fire window while Cloud Run is scaled to zero / unreachable | CLOUD-07 | Requires a live, timed outage window aligned with the 20:00/22:00 WIB fallback schedule — not something a test suite can simulate in CI | Scale the deployed `idx-data` Cloud Run service to zero (or otherwise make it unreachable) before a scheduled `launchd` fire window; after the window, confirm `run_log` shows a normal `OK` row with no Cloud Run dependency in the write path |

---

## Validation Sign-Off

- [x] All tasks have `<automated>` verify or Wave 0 dependencies
- [x] Sampling continuity: no 3 consecutive tasks without automated verify
- [x] Wave 0 covers all MISSING references
- [x] No watch-mode flags
- [ ] Feedback latency < 60s
- [x] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
