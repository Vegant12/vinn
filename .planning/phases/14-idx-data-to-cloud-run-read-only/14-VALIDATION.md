---
phase: 14
slug: idx-data-to-cloud-run-read-only
status: draft
nyquist_compliant: false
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
| **Quick run command** | `uv run pytest mcp_servers/idx_data/ -x` |
| **Full suite command** | `uv run pytest -x` |
| **Estimated runtime** | ~30-60 seconds (quick), several minutes (full) |

---

## Sampling Rate

- **After every task commit:** Run `uv run pytest mcp_servers/idx_data/ -x` (local stdio regression — mandatory after the fastmcp upgrade and after any `auth.py`/`client_storage.py` addition)
- **After every plan wave:** Run `uv run pytest -x` plus the curl-based smoke script against whichever Cloud Run service (spike or real) is currently deployed
- **Before `/gsd-verify-work`:** Full suite must be green, plus all five success criteria observed live (not just code-reviewed) — this project's evidence bar is live-observed proof over architectural inference
- **Max feedback latency:** 60 seconds

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| 14-01-XX | TBD | 0 | CLOUD-01 | — | idx-data serves streamable HTTP on Cloud Run with min-instances=0 | smoke (live deploy) | `curl` against deployed `.../mcp` after auth (see RESEARCH.md §5) | ❌ Wave 0 | ⬜ pending |
| 14-01-XX | TBD | 0 | CLOUD-02 | — | Unauthenticated call rejected at the app layer (401 + WWW-Authenticate) | scripted smoke | `scripts/verify_oauth_gate.sh` | ❌ Wave 0 | ⬜ pending |
| 14-01-XX | TBD | — | CLOUD-03 | — | Real Claude client completes OAuth + calls a read tool | manual-only, justified | operator performs the connector-add flow live | — (manual by nature) | ⬜ pending |
| 14-01-XX | TBD | 0 | CLOUD-06 | — | No secret appears in a plaintext cloud-env-var | scripted check | `gcloud run services describe idx-data --format=json \| jq '.spec.template.spec.containers[0].env'` — assert every sensitive field is `valueFrom.secretKeyRef`, never a literal `value` | ❌ Wave 0 | ⬜ pending |
| 14-01-XX | TBD | — | CLOUD-07 | — | Daily pipeline completes with Cloud Run scaled to zero/unreachable | live/manual, per CONTEXT.md D-08 | `daily_engine.py`'s existing `run_log` row check, scaled-to-zero Cloud Run during the 20:00/22:00 WIB window | — (already fully specified by CONTEXT.md) | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*
*Task IDs are placeholders — planner assigns final plan/task numbering.*

---

## Wave 0 Requirements

- [ ] `scripts/verify_oauth_gate.sh` — curl-based 401 + `WWW-Authenticate: Bearer resource_metadata="..."` (RFC 9728) check, reusable across the spike and the real deploy (CLOUD-02)
- [ ] `scripts/verify_no_plaintext_secrets.sh` — `gcloud run services describe` + `jq` check asserting no sensitive env var is a plaintext literal (CLOUD-06)
- [ ] fastmcp upgrade regression run — re-run the existing local stdio test suite after upgrading `fastmcp` from `3.4.7` to `>=4.0.8` (required for persistent `GitHubProvider`/`OAuthProxy` client storage to survive Cloud Run's `min-instances=0` cold starts); not a new file, but a required Wave 0 gate before any Cloud Run/auth code is written

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Real Claude client (mobile + desktop) completes GitHub OAuth as a custom connector and successfully calls a read tool | CLOUD-03 | No automated Claude-client harness exists to script the connector-add + OAuth-consent flow | Operator adds the deployed Cloud Run URL as a custom connector in Claude mobile and Claude desktop, completes GitHub OAuth, and calls a read tool (e.g. `get_quote`); confirm a real result is returned, not an auth error |
| Daily pipeline (`daily_engine.py`) completes to an `OK` `run_log` row during a real overnight `launchd` fire window while Cloud Run is scaled to zero / unreachable | CLOUD-07 | Requires a live, timed outage window aligned with the 20:00/22:00 WIB fallback schedule — not something a test suite can simulate in CI | Scale the deployed `idx-data` Cloud Run service to zero (or otherwise make it unreachable) before a scheduled `launchd` fire window; after the window, confirm `run_log` shows a normal `OK` row with no Cloud Run dependency in the write path |

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 60s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
