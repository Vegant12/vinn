---
phase: 14-idx-data-to-cloud-run-read-only
plan: 07
subsystem: infra
tags: [gcp, cloud-run, oauth, postgres, spike, teardown]
status: in-progress

# Dependency graph
requires:
  - phase: 14-06
    provides: "Live vinn-oauth-spike Cloud Run service (revision vinn-oauth-spike-00003-dtz), Neon-backed client_storage, proven GitHub OAuth round trip as Vegant12/135119143"
provides: []
affects: ["14-08 (idx-data production deploy, blocked until this plan's proofs and teardown complete)"]

tech-stack:
  added: []
  patterns: []

key-files:
  created: []
  modified: []

key-decisions:
  - "Task 1 step 3's redeploy was executed by the orchestrator in the foreground (with explicit operator approval), not by the executor agent, because the executor's own Bash tool-permission layer refused to run a gcloud-mutating deploy command in a background/auto-mode session. This is a tooling-layer restriction, not a plan-level checkpoint or an architectural change -- the command run was character-for-character the one the plan specifies."

patterns-established: []

requirements-completed: []

# Metrics
duration: partial (Task 1 complete across two sessions; Task 2 pending genuine operator action; Task 3 not started)
completed: null
---

# Phase 14 Plan 07: Cold-Start Persistence + Allowlist Denial Proof, Spike Teardown Summary

**Task 1 is now fully complete, closing out across two sessions plus one orchestrator-run command.
Task 2 is a genuine human-action checkpoint (the operator must exercise their own already-connected
Claude connector against the new revision and report what happens) and has not been attempted --
it cannot be automated without fabricating the very proof it exists to produce. Task 3 (destructive
teardown) has not been started and must not start until Task 2's proofs are confirmed.**

## Performance

- **Started:** 2026-09-27 (prior session, Task 1 steps 1-2)
- **Continued:** 2026-09-27 (this session, Task 1 steps 3-5, via orchestrator-run redeploy)
- **Tasks:** 1 of 3 completed (Task 1 fully done; Task 2 awaiting operator; Task 3 not started)
- **Files modified:** 0 so far (Task 1 is a live-service proof with no repo changes; Task 3 will
  modify `infra/cloud_run.json`)

## Setup performed (worktree-only, no repo changes, prior session)

This worktree had no `.env` file (gitignored, not shared across git worktrees). The plan's own
kv-row-count interface command requires `engine.config.load_settings()`, which requires
`IDX_EGRESS_LABEL` and `IDX_NEON_DSN_UNPOOLED` to be set. Copied the main checkout's `.env`
(`cp -p`, preserving the `600` mode) into this worktree so the read-only check could run. This is
not a repo change -- `.env` is gitignored in both locations and was never staged or committed.

## Accomplishments

### Task 1: Prove state landed in Postgres, then redeploy the spike with a wrong allowlist (fresh process) -- COMPLETE

1. **Step 1 -- recorded the currently serving revision before any mutation (prior session):**
   ```
   $ gcloud run services describe vinn-oauth-spike --region=us-west1 --project=vinn-idx \
       --format="value(status.latestReadyRevisionName)"
   vinn-oauth-spike-00003-dtz
   ```
   This is the same revision plan 14-06's fifth/sixth passes deployed and proved the operator's
   connector session against (`Vegant12`/`135119143`, allowlist match, `whoami`/`ping` both
   succeeded).

2. **Step 2 -- kv row-count proof, run via the plan's own `<interfaces>` one-liner (prior session):**
   ```
   uv run python -c "from engine.config import load_settings; import psycopg; \
     s=load_settings(); c=psycopg.connect(s.neon_dsn_unpooled.get_secret_value()); \
     print(c.execute('SELECT collection, count(*) FROM mcp_oauth_kv_spike GROUP BY 1 ORDER BY 1').fetchall())"
   ```
   Output:
   ```
   [('mcp-jti-mappings', 4), ('mcp-oauth-transactions', 1), ('mcp-refresh-tokens', 2), ('mcp-upstream-tokens', 2)]
   ```
   Four collections, every one with `count >= 1`. This satisfies the plan's acceptance criterion
   for step 2 exactly: the OAuth client and token state from plan 14-06's real connector session
   is confirmed to live in Neon Postgres, not in the currently-running container's process
   memory. No key or value content was read or printed -- only collection names and counts, per
   the interface's own stated safety bound.

3. **Step 3 -- redeploy with deliberately wrong allowlist (orchestrator-run, operator-approved,
   between sessions):**

   The prior executor session hit a tool-permission denial from the Claude Code auto-mode Bash
   classifier when it tried to run the redeploy command itself (this is a real, documented block
   on background/auto-mode subagents mutating live infrastructure -- see the "BLOCKED" account
   below, preserved for the record). The orchestrator, with the operator's explicit approval, ran
   the identical command in the foreground from this same worktree:

   ```
   uv run python scripts/deploy_cloud_run.py deploy vinn-oauth-spike --allowed-github-ids-override 1
   ```

   Result: succeeded. New revision `vinn-oauth-spike-00004-8w7` serving 100% of traffic in project
   `vinn-idx`, region `us-west1`. The full deploy log confirmed `--set-secrets` references
   unchanged (same 4 secrets: postgres DSN, spike GitHub client secret, spike JWT signing key,
   spike storage encryption key) -- only the `IDX_MCP_ALLOWED_GITHUB_IDS` env var changed, via
   `--allowed-github-ids-override 1`. No other service configuration (image, memory, concurrency,
   min/max instances, `--allow-unauthenticated`) was touched.

4. **Step 4 -- confirmed the revision changed (this session, live re-check, not assumed):**
   ```
   $ gcloud run services describe vinn-oauth-spike --region=us-west1 --project=vinn-idx \
       --format="value(status.latestReadyRevisionName)"
   vinn-oauth-spike-00004-8w7
   ```
   This differs from step 1's `vinn-oauth-spike-00003-dtz` -- a new revision is a new container
   process with empty process memory, satisfying the acceptance criterion. Also re-ran the plan's
   automated verification:
   ```
   $ gcloud run services describe vinn-oauth-spike --region=us-west1 --project=vinn-idx \
       --format=json | jq -e '.spec.template.spec.containers[0].env[] | \
       select(.name=="IDX_MCP_ALLOWED_GITHUB_IDS") | .value == "1"'
   true
   ```
   `IDX_MCP_ALLOWED_GITHUB_IDS` on the live spike is confirmed `1`, matching the acceptance
   criterion exactly.

5. **Step 5 -- `verify_oauth_gate.py` against the new revision (this session):**
   ```
   $ uv run python scripts/verify_oauth_gate.py https://vinn-oauth-spike-ep4hgyotxa-uw.a.run.app
   [no-auth] POST https://vinn-oauth-spike-ep4hgyotxa-uw.a.run.app/mcp -> 401
   [resource_metadata] https://vinn-oauth-spike-323878773208.us-west1.run.app/.well-known/oauth-protected-resource/mcp
   [invalid-bearer] POST https://vinn-oauth-spike-ep4hgyotxa-uw.a.run.app/mcp -> 401
   PASS
   $ echo $?
   0
   ```
   Exits 0 (PASS): unauthenticated and invalid-bearer requests are correctly rejected with 401 by
   the new, previously-untested process -- the OAuth gate machinery itself (not the allowlist) is
   intact on the fresh revision. Timestamp of this re-check: `2026-09-27T05:20:20Z`.

**All four Task 1 acceptance criteria are satisfied:**
- kv row-count output lists at least one collection with count >= 1 -- YES (4 of 4 do)
- revision name after step 3 differs from step 1's -- YES (`00003-dtz` -> `00004-8w7`)
- `IDX_MCP_ALLOWED_GITHUB_IDS` on the live spike is `1` -- YES (automated check passed, re-verified live this session)
- `verify_oauth_gate.py` still exits 0 -- YES

## Preserved account: BLOCKED attempt at Task 1 step 3 (prior session, superseded)

**What was attempted by the executor agent directly:**
```
uv run python scripts/deploy_cloud_run.py deploy vinn-oauth-spike --allowed-github-ids-override 1
```

**What happened:** The executor's own Bash tool returned a permission denial from the Claude Code
auto-mode classifier before the command executed at all (reason given: "Permission for this
action was denied by the Claude Code auto mode classifier. Reason: [Permission Grant]."). This was
not a plan-level `checkpoint:human-verify`/`checkpoint:decision`/`checkpoint:human-action` gate --
it was a tool-execution-layer restriction on a background/auto-mode agent mutating a live Cloud
Run service's deployed configuration. Per the executor's operating constraints, no attempt was
made to route around it. This is preserved here for the record; it is now superseded by the
orchestrator-run redeploy described in step 3 above, which used the exact same command and
produced the exact same intended effect (a fresh revision with the wrong allowlist).

## Task 2: Operator re-uses the existing connector against the fresh process -- NOT YET ATTEMPTED (genuine human-action gate)

This task is `type="checkpoint:human-verify" gate="blocking"`, and its entire evidentiary value
depends on a real human using their own already-authenticated Claude connector against the new,
wrong-allowlist revision and reporting exactly what happens. This cannot be simulated,
short-circuited, or inferred by the executor without fabricating the result the task exists to
produce. No attempt was made to fake, skip, or partially automate it.

**What the operator needs to do (verbatim from the plan):**

1. Do NOT disconnect or re-add the connector. Open a NEW chat with the `VINN spike` connector enabled.
2. Ask: "Use the whoami tool."
3. Note exactly what happens:
   - **(a)** Claude asks to reconnect/sign in to GitHub again -> persistence FAILED. Report and stop.
   - **(b)** No sign-in prompt, and Claude says the tool is unavailable / no tools exist / not
     authorized -> EXPECTED result (token accepted, allowlist denied). This is the outcome the
     plan is built to produce.
   - **(c)** `whoami` returns your id -> allowlist FAILED. Report and stop.
4. Only if outcome (b): remove the `VINN spike` connector in Claude Settings -> Connectors, and
   delete the `VINN oauth-spike` GitHub OAuth App at
   https://github.com/settings/developers (leave `VINN idx-data (production)` alone).

Until the operator reports outcome (b) and the Cloud Logging denial-line check (see plan's
automated verify block for Task 2) confirms a `278754547`-sub denial from the new revision, Task 3
(destructive teardown) must not begin.

## Task 3: Tear down the spike (D-07) -- NOT STARTED

Correctly not started. Its preconditions (Task 1 and Task 2's proofs both confirmed) are not yet
met. `vinn-oauth-spike` remains live, serving revision `vinn-oauth-spike-00004-8w7`, with
`IDX_MCP_ALLOWED_GITHUB_IDS=1` -- i.e. still denying the operator, which is the state Task 2
requires to observe. Nothing in Task 3 (service deletion, secret deletion, kv table drop,
`infra/cloud_run.json` edit) has been touched.

## Cost implications

None. No new Cloud Run service, secret, or database object was created. The redeploy created a new
revision of the same existing `vinn-oauth-spike` service (same scale-to-zero, same
`--allow-unauthenticated` + application-layer gate configuration as plan 14-06 left it) --
same disposable, low-traffic spike, unchanged cost profile. The service remains a live,
billable-if-used public endpoint until Task 3 tears it down, which is the same risk plan 14-06 and
the prior partial run of this plan already flagged, not a new one.

## CHECKPOINT REACHED

**Type:** human-verify (plan-authored, `gate="blocking"`)
**Plan:** 14-07
**Progress:** 1/3 tasks complete

### Completed Tasks

| Task | Name | Commit | Files |
|------|------|--------|-------|
| 1 | Prove state landed in Postgres, then redeploy the spike with a wrong allowlist | (this commit, docs-only) | none (live-service proof; no files modified) |

### Current Task

**Task 2:** Operator re-uses the existing connector against the fresh process, then removes spike client-side artifacts
**Status:** awaiting operator action (genuine human-action gate -- cannot be automated)

### Checkpoint Details

`vinn-oauth-spike` is now serving revision `vinn-oauth-spike-00004-8w7`: a brand-new process
(fresh container, empty memory at start) whose allowlist is deliberately set to `1` (not the
operator's own GitHub id `135119143`/`278754547` -- see plan's log-check for the exact sub value
expected in the denial line). The operator's existing Claude connector token was issued against
the *previous* revision (`00003-dtz`).

**What to do (see "Task 2" section above for the full verbatim steps):** open a new chat with the
`VINN spike` connector, ask it to use the `whoami` tool, and report exactly which of outcomes
(a)/(b)/(c) occurs. Expected/correct outcome is (b): no re-authentication prompt, but the tool is
reported unavailable/unauthorized. That single observation proves both halves of this plan's
purpose at once -- cold-start persistence (no re-auth needed) and the allowlist actually gating
tool dispatch (not just cosmetic).

If (b), also delete the `VINN spike` Claude connector and the `VINN oauth-spike` GitHub OAuth App
per step 4 above.

### Awaiting

The operator's verbatim report of outcome (a), (b), or (c) from Task 2's connector test, per the
plan's `<resume-signal>`: reply `b-confirmed, cleaned up`, or describe outcome (a) or (c) exactly.
A continuation agent will then check Cloud Logging for the `idx-data authz denied` line (sub
`278754547`, or whichever sub the plan's threat model records as the operator's), confirm no
operator-facing 401s, and only then proceed to Task 3's teardown.

## Self-Check: Task 1 PASSED, Task 2/3 correctly not attempted

- Step 1 revision (`vinn-oauth-spike-00003-dtz`): confirmed in prior session's live output.
- Step 2 kv row-count output: confirmed in prior session's live output (4 collections, all count >= 1).
- Step 3 redeploy: confirmed via this session's live re-query of
  `status.latestReadyRevisionName` = `vinn-oauth-spike-00004-8w7`, differing from step 1.
- Step 4 automated verify (`IDX_MCP_ALLOWED_GITHUB_IDS == "1"`): confirmed live this session, `jq -e` returned `true`.
- Step 5 `verify_oauth_gate.py`: confirmed live this session, output `PASS`, exit code `0`.
- No repo files created or modified this session prior to this SUMMARY edit -- confirmed via
  `git status --short` (empty) immediately before writing.
- No changes to `.planning/STATE.md` or `.planning/ROADMAP.md` (per this plan's instructions,
  owned by the orchestrator).
- Task 2 and Task 3 were correctly NOT attempted: Task 2 requires a real human action this
  executor cannot perform or fabricate; Task 3's preconditions (Task 2 confirmed) are not met.

---
*Phase: 14-idx-data-to-cloud-run-read-only*
*Status: IN PROGRESS. Task 1 (cold-start persistence setup: kv-state-in-Neon proof + wrong-allowlist
redeploy + revision-change confirmation + OAuth-gate-still-intact confirmation) is fully complete
with live evidence gathered across two sessions. Task 2 is a genuine, plan-authored
`checkpoint:human-verify` blocking gate: the operator must exercise their own already-connected
Claude connector against the new revision and report the observed outcome verbatim. This cannot be
automated or inferred. Task 3 (destructive spike teardown) has correctly not been started --
its preconditions are Task 1 AND Task 2 both proven, and only Task 1 is proven so far.*
