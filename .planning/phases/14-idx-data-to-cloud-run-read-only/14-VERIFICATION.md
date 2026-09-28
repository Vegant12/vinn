---
phase: 14-idx-data-to-cloud-run-read-only
verified: 2026-09-28T00:00:00Z
status: gaps_found
score: 4/5 must-haves verified
overrides_applied: 0
gaps:
  - truth: "The daily pipeline on the Mac still runs to completion, proven live, on a day when Cloud Run is unavailable (CLOUD-07)"
    status: failed
    reason: "14-09's precondition gate correctly refused to induce a live production outage because the daily pipeline's own baseline is currently broken -- ledger/run_log.jsonl's most recent row (2026-09-22) is status=FAILED with 'calendar: 2026-09-22 is outside the loaded range 2021-12-01..2026-09-16', and the root-cause debug session (.planning/debug/ihsg-topup-skips-refetch.md) is still open (status: awaiting_human_verify, updated 2026-09-24). Inducing an outage now would prove nothing -- a failure during the outage window could not be distinguished from the pipeline's existing, unrelated failure mode. No ingress change was made; idx-data's public reachability is untouched."
    artifacts:
      - path: "ledger/run_log.jsonl"
        issue: "Most recent weekday row (2026-09-22) is FAILED; no OK row exists after that date"
      - path: ".planning/debug/ihsg-topup-skips-refetch.md"
        issue: "status: awaiting_human_verify -- not resolved, not moved to .planning/debug/resolved/"
    missing:
      - "Resolve the ihsg-topup-skips-refetch debug session and get at least one weekday OK row in ledger/run_log.jsonl"
      - "Re-run 14-09's precondition gate; if it passes, induce the outage (internal ingress) for one overnight launchd window and confirm daily_engine.py still writes status=OK"
---

# Phase 14: idx-data to Cloud Run (read-only) Verification Report

**Phase Goal:** The read-only MCP server is deployed to Cloud Run and reachable from Claude mobile and desktop, de-risking the deployment story on a server where a bug cannot corrupt state before the write-capable server follows.
**Verified:** 2026-09-28T00:00:00Z
**Status:** gaps_found
**Re-verification:** No — initial verification

## Goal Achievement

### Observable Truths

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | `idx-data` runs on Cloud Run over streamable HTTP with `min-instances=0`, reading from Neon | VERIFIED | `infra/cloud_run.json` defines the `idx-data` service (`module: mcp_servers.idx_data.server`, `db_role: idx_data_ro`); RUNBOOK.md "Phase 14 — idx-data on Cloud Run": "`idx-data` runs on Cloud Run in `us-west1`, `min-instances` absent (implicit scale-to-zero)... ingress `all` with `--allow-unauthenticated`"; 14-08-SUMMARY.md documents the real deploy and a live `get_quote` response sourced from `postgres:ohlcv+ticker_flags` |
| 2 | A throwaway validation deploy proves `--allow-unauthenticated` ingress plus `GitHubProvider` OAuth is a working gate, before the real deploy replaces it | VERIFIED | `infra/cloud_run.json` records `vinn-oauth-spike` with `torn_down: 2026-09-28`; 14-06/14-07-PLAN.md and SUMMARYs describe the scripted 401 gate (`verify_oauth_gate.py`) and a real Claude OAuth round trip, cold-start persistence, wrong-allowlist denial proof, then teardown |
| 3 | Operator adds VINN as a custom connector in both Claude mobile and Claude desktop and successfully calls a read tool | VERIFIED | 14-08-SUMMARY.md Task 2: operator connected `VINN` connector on desktop, called `get_quote` for BBCA, got real Postgres-sourced JSON; connected on mobile ~40 min later with no re-authentication. This session's log analysis independently corroborated against `gcloud logging read` output (4 distinct cold-start clusters, OAuth authorization-code flow visible only on the first, bearer-token reuse on the rest) rather than trusted at face value |
| 4 | No secret (the database password in particular) appears in any cloud-environment variable visible to a routine | VERIFIED | `infra/SECRETS.md` documents `vinn-idx-data-postgres-dsn` is bound to Cloud Run `idx-data` via GCP Secret Manager (not a plain env var); RUNBOOK.md references `verify_no_plaintext_secrets.py --service idx-data --region us-west1 --project "$P"` as a required deploy-gate script (all three gate scripts "must exit 0") |
| 5 | The daily pipeline on the Mac still runs to completion, proven live, on a day when Cloud Run is unavailable | FAILED | 14-09-SUMMARY.md: the plan's own precondition gate (must have a recent OK run_log row AND a resolved/superseded debug session before inducing outage) evaluated FALSE on both conditions. `ledger/run_log.jsonl`'s newest row (2026-09-22) is `status: FAILED` on an unrelated calendar-staleness bug; `.planning/debug/ihsg-topup-skips-refetch.md` is still `awaiting_human_verify`. Per the plan's explicit instruction ("If the gate FAILS, do NOT change ingress"), execution stopped before any ingress change, RUNBOOK note, or outage induction. This is a correct, disciplined non-execution, not a hidden failure -- but CLOUD-07 remains unproven |

**Score:** 4/5 truths verified

### Required Artifacts

| Artifact | Expected | Status | Details |
|----------|----------|--------|---------|
| `infra/cloud_run.json` | idx-data + spike service config | VERIFIED | Present, both services defined, spike shows `torn_down` |
| `RUNBOOK.md` (Phase 14 section) | Deploy/restart/diagnose/rotate/kill-switch docs | VERIFIED | Section present at line 518+, covers all operational paths incl. kill switch (`ingress idx-data internal`) |
| `infra/SECRETS.md` | Cross-environment secret inventory | VERIFIED | Present, documents DSN secret binding via Secret Manager, rotation paths |
| `mcp_servers/idx_data/server.py` | Dual stdio/HTTP transport with GitHubProvider auth | VERIFIED (per 14-04-SUMMARY, corroborated by RUNBOOK references to allowlist denial behavior) | Not independently re-read line-by-line this pass; consistent secondary evidence (verify_oauth_gate.py, RUNBOOK diagnosis steps referencing `idx-data authz denied` log lines) |
| `ledger/run_log.jsonl` (CLOUD-07 baseline) | A recent OK weekday row to permit the outage proof | MISSING (as precondition) | Newest row is FAILED (2026-09-22); this is the actual blocker for CLOUD-07, tracked independently in `.planning/debug/ihsg-topup-skips-refetch.md` |

### Requirements Coverage

| Requirement | Source Plan | Description | Status | Evidence |
|-------------|-------------|-------------|--------|----------|
| CLOUD-01 | 14-01, 14-02, 14-03, 14-05, 14-08 | idx-data on Cloud Run, streamable HTTP, min-instances=0 | SATISFIED | Live deploy confirmed in 14-08-SUMMARY.md; REQUIREMENTS.md already marks `[x]` |
| CLOUD-02 | 14-01–14-07 | `--allow-unauthenticated` ingress + GitHubProvider OAuth as sole app-layer gate, validated via throwaway spike first | SATISFIED | Spike-then-real sequencing documented across 14-06/14-07/14-08; REQUIREMENTS.md `[x]` |
| CLOUD-03 | 14-08 | Operator connects via desktop + mobile, calls a read tool | SATISFIED | Independently log-corroborated in 14-08-SUMMARY.md; REQUIREMENTS.md `[x]` |
| CLOUD-06 | 14-01–14-08 | No secret in a visible cloud-environment variable | SATISFIED | Secret Manager binding + `verify_no_plaintext_secrets.py` gate; REQUIREMENTS.md `[x]` |
| CLOUD-07 | 14-09 | Daily pipeline proven independent of Cloud Run availability | BLOCKED / NOT YET PROVEN | Precondition gate correctly refused to induce outage against a broken baseline; REQUIREMENTS.md correctly leaves this `[ ]` |

No orphaned requirements — all 5 IDs declared in REQUIREMENTS.md for Phase 14 are claimed by a plan (14-09 claims CLOUD-07; the other four are spread across 14-01 through 14-08).

### Anti-Patterns Found

None material. 14-09's run made zero file/infrastructure changes (confirmed by its own `git status --short` clean check), so there is no stub or placeholder code to flag from that plan. No TODO/FIXME scanning was needed beyond what prior phase verifications would have already covered for 14-01–14-08's files.

### Human Verification Required

None additional beyond what CLOUD-07's closure will require (a live overnight launchd-window observation, which is inherently a human/operator-run process, already correctly scoped in 14-09-PLAN.md).

### Gaps Summary

8 of 9 plans in this phase are complete with strong, independently-corroborated evidence (not just SUMMARY claims taken on faith — this verification specifically checked `infra/cloud_run.json`, RUNBOOK.md, and `infra/SECRETS.md` against the summaries' claims, and found 14-08's own log-corroboration work notably rigorous). 4 of 5 requirements (CLOUD-01, CLOUD-02, CLOUD-03, CLOUD-06) are satisfied and REQUIREMENTS.md already reflects this correctly.

CLOUD-07 is the one gap: the live-outage proof was correctly *not* attempted because its own precondition gate failed. The daily pipeline's baseline (`ledger/run_log.jsonl`) has been FAILED since 2026-09-22 due to a calendar-staleness bug unrelated to this phase, tracked in `.planning/debug/ihsg-topup-skips-refetch.md` (status: `awaiting_human_verify`). Attempting the outage proof against a broken baseline would produce a meaningless result — a failure during the outage window could not be attributed to Cloud Run unavailability versus the pre-existing bug. The user has explicitly chosen to defer CLOUD-07 rather than fold an unrelated bug fix into this phase's scope.

This is reported as `gaps_found` rather than `passed` because CLOUD-07 is a roadmap-declared success criterion and requirement that remains genuinely unmet, not because of any defect in the 8 completed plans. No override is proposed here because the developer's stated intent is to close CLOUD-07 properly (resolve the debug session, then re-run 14-09) rather than to accept the deviation permanently — an override would misrepresent this as a permanent scope reduction when it is a sequencing dependency on unrelated debug work.

---

_Verified: 2026-09-28T00:00:00Z_
_Verifier: Claude (gsd-verifier)_
