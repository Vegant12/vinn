---
phase: 14-idx-data-to-cloud-run-read-only
plan: 06
subsystem: infra
tags: [gcp, cloud-run, oauth, github-provider, fastmcp, spike]
status: partial — paused at checkpoint (Task 2)

# Dependency graph
requires:
  - phase: 14-05
    provides: infra/cloud_run.json (project, secrets, GitHub OAuth App client ids)
  - phase: 14-04
    provides: mcp_servers/idx_data/auth.py (build_auth/build_middleware/serve/transport_from_env), mcp_servers/_oauth_spike/server.py
provides:
  - "Live vinn-oauth-spike Cloud Run service in us-west1, --allow-unauthenticated + application-layer GitHubProvider gate"
  - "Scripted proof (verify_oauth_gate.py PASS) that an unauthenticated /mcp POST is rejected at the FastMCP layer, not Cloud Run IAM/ingress"
  - "Scripted proof (verify_no_plaintext_secrets.py PASS) that the deployed service config holds no plaintext secret"
affects: [14-07]

tech-stack:
  added: []
  patterns:
    - "gcloud run deploy always goes through scripts/deploy_cloud_run.py -- no hand-typed gcloud commands"

key-files:
  created: []
  modified: []

key-decisions:
  - "Deterministic URL (https://vinn-oauth-spike-323878773208.us-west1.run.app) used for all scripted verification, per the plan's explicit direction that this is the URL GitHubProvider's base_url and the GitHub OAuth callback are built against -- confirmed it answers identically to the actual assigned URL (https://vinn-oauth-spike-ep4hgyotxa-uw.a.run.app)"

patterns-established: []

requirements-completed: []  # CLOUD-02/CLOUD-06 not yet marked complete -- Task 2 (operator connector proof) is still outstanding

# Metrics
duration: ~10min (Task 1 only; paused before Task 2)
completed: null
---

# Phase 14 Plan 06: OAuth Spike Deploy + Proof Summary (PARTIAL)

**vinn-oauth-spike is live on Cloud Run in us-west1 with the identical GitHubProvider auth wiring as idx-data; the scripted 401/resource_metadata gate and the no-plaintext-secrets check both PASS on the first attempt. Task 2 (a real Claude custom-connector OAuth round trip) requires the operator's browser and is not yet done.**

## Performance

- **Duration:** ~10 min (Task 1 only)
- **Started:** 2026-09-27
- **Completed:** not yet -- paused at Task 2's checkpoint:human-verify gate
- **Tasks:** 1 of 2 completed
- **Files modified:** 0 (this plan's `files_modified` is `[]` by design -- all changes are live Cloud Run state, nothing in the repo tree)

## Accomplishments

### Task 1: Deploy vinn-oauth-spike and run the scripted gate and secrets checks

- `uv run python scripts/deploy_cloud_run.py deploy vinn-oauth-spike` succeeded on the first attempt -- Cloud Build built from the repo Dockerfile (first run created the `cloud-run-source-deploy` Artifact Registry repo, as the interfaces note anticipated), and the service deployed with revision `vinn-oauth-spike-00001-92k`, 100% traffic.
- **Service URLs recorded:**
  - Deterministic (computed): `https://vinn-oauth-spike-323878773208.us-west1.run.app`
  - Actual (`gcloud run services describe ... status.url`): `https://vinn-oauth-spike-ep4hgyotxa-uw.a.run.app`
  - `deploy_cloud_run.py url` printed a WARNING that these differ (expected per the plan's own interfaces note); the deterministic URL is what `GitHubProvider`'s `base_url` and the GitHub OAuth callback registration are built against, and step 4 confirmed it answers.
- **D-06 direction-1 evidence -- `verify_oauth_gate.py` full stdout (PASS on first run):**

```
[no-auth] POST https://vinn-oauth-spike-323878773208.us-west1.run.app/mcp -> 401
[resource_metadata] https://vinn-oauth-spike-323878773208.us-west1.run.app/.well-known/oauth-protected-resource/mcp
[invalid-bearer] POST https://vinn-oauth-spike-323878773208.us-west1.run.app/mcp -> 401
PASS
```

  This confirms: (1) the no-Authorization-header probe got 401, not 403 (so the rejection happened in FastMCP/GitHubProvider, not Cloud Run IAM/ingress); (2) the resource_metadata URL resolved and its `authorization_servers` list pointed at AS metadata containing `registration_endpoint`; (3) the invalid-bearer probe (D-06's second, required assertion) also got 401, not 200.

- **CLOUD-06 evidence -- `verify_no_plaintext_secrets.py` output:**

```
OK: vinn-oauth-spike has no plaintext secret-like env vars and all 4 required secrets are Secret Manager references
```

- **Scale settings confirmed:**
  `gcloud run services describe vinn-oauth-spike --region=us-west1 --project=vinn-idx --format="value(spec.template.metadata.annotations)"` returned:
  `autoscaling.knative.dev/maxScale=1;run.googleapis.com/client-name=gcloud;run.googleapis.com/client-version=578.0.0;run.googleapis.com/startup-cpu-boost=true`
  -- `maxScale=1` present, no `minScale` annotation at all (Cloud Run's implicit default is 0, i.e. scale-to-zero, matching `--min-instances=0`).

- **IAM policy confirmed** (the deliberate `--allow-unauthenticated` deviation, expected and required):
  `gcloud run services get-iam-policy vinn-oauth-spike --region=us-west1 --project=vinn-idx --format=json`:
  ```json
  {"bindings": [{"members": ["allUsers"], "role": "roles/run.invoker"}], "etag": "BwZcbyAVi60=", "version": 1}
  ```

- **Startup logs confirmed clean** (`gcloud run services logs read vinn-oauth-spike --region=us-west1 --project=vinn-idx --limit=50`):
  ```
  2026-09-27 04:10:31 <@beartype(...)>:13: UserWarning: A configured store is unstable and may change in a backwards incompatible way. Use at your own risk.
  2026-09-27 04:10:32 INFO     Starting MCP server 'vinn-oauth-spike' with transport 'http' (stateless) on http://0.0.0.0:8080/mcp
  2026-09-27 04:10:32 INFO:     Started server process [1]
  2026-09-27 04:10:32 INFO:     Waiting for application startup.
  2026-09-27 04:10:32 INFO:     Application startup complete.
  2026-09-27 04:10:32 INFO:     Uvicorn running on http://0.0.0.0:8080 (Press CTRL+C to quit)
  2026-09-27 04:11:06 POST 401 .../mcp
  2026-09-27 04:11:06 GET 200 .../.well-known/oauth-protected-resource/mcp
  2026-09-27 04:11:07 GET 200 .../.well-known/oauth-authorization-server
  2026-09-27 04:11:07 POST 401 .../mcp
  2026-09-27 04:11:07 INFO     Auth error returned: invalid_token (status=401)
  ```
  No traceback. The only warning (`beartype`/keyvalue store "unstable" notice) is a known, benign upstream library warning unrelated to correctness -- not a startup failure.

No deviations were needed for Task 1 -- deploy, gate, and secrets checks all passed on the first attempt.

## Task Commits

No repo-tracked files were created or modified by Task 1 (per the plan's `files_modified: []` -- this task's output is entirely live Cloud Run/GCP state, evidenced above and reproducible via the commands in `<interfaces>`). No commit was made for Task 1.

## CHECKPOINT REACHED (Task 2)

**Type:** human-verify
**Plan:** 14-06
**Progress:** 1/2 tasks complete

### Completed Tasks

| Task | Name | Commit | Files |
|------|------|--------|-------|
| 1 | Deploy vinn-oauth-spike and run the scripted gate and secrets checks | none (no repo files modified; live Cloud Run deploy, evidence above) | none |

### Current Task

**Task 2:** Operator connects Claude to the spike and calls its tools (D-06 direction 2)
**Status:** awaiting verification (genuine human-only step -- requires a browser-based GitHub OAuth consent flow only the operator can complete)
**Blocked by:** Claude custom-connector setup + GitHub OAuth consent must happen in the operator's own Claude client / browser session; this cannot be scripted or simulated by the executor.

### Checkpoint Details

**What's built:** `vinn-oauth-spike` is live at:
- Deterministic URL (use this one for the connector): `https://vinn-oauth-spike-323878773208.us-west1.run.app/mcp`
- (Actual assigned URL, should answer identically: `https://vinn-oauth-spike-ep4hgyotxa-uw.a.run.app/mcp`)

It is gated by FastMCP's `GitHubProvider` plus the numeric-GitHub-id allowlist (`278754547`), with OAuth state persisted in the Neon table `mcp_oauth_kv_spike`. The scripted proof of the application-layer 401 gate and the no-plaintext-secrets check both already PASS (see Task 1 evidence above).

**How to verify (operator steps, from the plan):**
1. In Claude desktop (or claude.ai in a browser): Settings -> Connectors -> "Add custom connector". Name: `VINN spike`. URL: `https://vinn-oauth-spike-323878773208.us-west1.run.app/mcp`. Leave the advanced OAuth client fields empty (the server supports dynamic registration). Click Add, then Connect.
2. A FastMCP consent page appears; approve it. You are redirected to GitHub, which asks you to authorize "VINN oauth-spike" for "Read user profile data" (`read:user` only). **If GitHub asks for any broader scope, STOP and report it exactly** -- do not authorize. Otherwise authorize.
3. You land back in Claude with the connector showing Connected.
4. In a NEW chat with the VINN spike connector enabled, ask: "Use the whoami tool and show me its raw output." Expected: `{"login": "vegant-enzy", "sub": "278754547"}` (or your own login/id).
5. Ask: "Call the ping tool." Expected: `pong`.
6. If the connector shows Connected but Claude reports no tools available, or a tool call errors, do not retry repeatedly -- report the exact wording verbatim (RESEARCH.md Pitfall 4 documents two known external failure modes: "Connected but no tools" and "no Authorization header after token issued"). The executor will read the Cloud Run request logs to help diagnose.

### Awaiting

Reply `approved` with the whoami output pasted verbatim, or describe exactly what Claude showed (including any error wording) if it did not work as expected, or report if GitHub requested a broader scope than `read:user`.

Once the operator provides this, resume execution: the continuation agent should verify the automated log check in the plan (`gcloud logging read ... AND httpRequest.status=200 ...` for `/mcp` after the operator's connect time), append the operator's verbatim evidence plus the log excerpt to this SUMMARY, mark Task 2 complete, and finalize the SUMMARY.

## Threat Flags

None found -- this plan deploys the throwaway spike using the identical, already-reviewed auth wiring from `mcp_servers/idx_data/auth.py` (per plan 14-04) and the threat model in this plan's own frontmatter (T-14-31 through T-14-35) already covers the new surface (`--allow-unauthenticated` ingress, GitHub scope creep, DoS-by-idle-spike, repudiation). No new surface was introduced beyond what the plan's threat model already names.

## Ongoing-cost provisioning (flagged per instructions)

- **vinn-oauth-spike is now a live Cloud Run service** in `us-west1`, `min-instances=0` / `max-instances=1`, `--allow-unauthenticated`. At `min-instances=0` it costs nothing while idle (scale-to-zero); the only cost exposure is per-request compute time during actual test traffic, which is negligible (a handful of curl probes plus one operator connector session). This is within the plan's own stated scope (CLOUD-02: "validated by a throwaway deploy before the real one") and the CLAUDE.md $50/month cap -- no CFO-level decision needed.
- **This service is explicitly temporary.** Per the plan's own docstring reference (`mcp_servers/_oauth_spike/server.py`): it is torn down in plan 14-07 (D-07) once both directions of D-06 are proven. Until 14-07 runs, `vinn-oauth-spike` remains live and billable-if-used; the operator should be aware it exists as a public, unauthenticated-ingress (but application-layer-gated) endpoint until then.
- No new Neon resources, no new secrets, no new IAM bindings beyond what plan 14-05 already provisioned and IAM-scoped.

## User Setup Required

**Task 2 requires the operator to complete a browser-based GitHub OAuth consent flow.** See "Checkpoint Details" above for the exact steps. This cannot be automated or scripted -- it is a genuine human-only action (Claude Desktop/claude.ai UI interaction plus a GitHub consent screen).

## Next Phase Readiness

- Task 1's scripted proofs (D-06 direction 1, CLOUD-06) are both PASS and committed as evidence in this SUMMARY.
- Task 2 (D-06 direction 2) is the sole remaining item before this plan is complete and before plan 14-07 (spike teardown) can run.
- No blockers beyond the operator's own availability to complete the browser-based OAuth consent step.

## Self-Check: PARTIAL (Task 1 only)

- `vinn-oauth-spike` Cloud Run service exists and is serving: confirmed via `gcloud run services describe` (used for the maxScale/IAM checks above) and via `verify_oauth_gate.py`'s live HTTP calls against it.
- `verify_oauth_gate.py` PASS output reproduced above: confirmed (pasted verbatim from this run).
- `verify_no_plaintext_secrets.py` PASS output reproduced above: confirmed (pasted verbatim from this run).
- No repo files were created/modified by Task 1, so there is no commit hash to verify for it (consistent with the plan's `files_modified: []`).
- Task 2 not yet attempted -- self-check for it is deferred to the continuation agent once the operator responds.

---
*Phase: 14-idx-data-to-cloud-run-read-only*
*Status: PAUSED at Task 2 checkpoint:human-verify -- awaiting operator's browser-based OAuth consent and whoami/ping evidence*
