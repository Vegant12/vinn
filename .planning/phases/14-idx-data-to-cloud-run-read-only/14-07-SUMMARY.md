---
phase: 14-idx-data-to-cloud-run-read-only
plan: 07
subsystem: infra
tags: [gcp, cloud-run, oauth, postgres, spike, teardown]
status: blocked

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

key-decisions: []

patterns-established: []

requirements-completed: []

# Metrics
duration: partial (Task 1 step 1-2 only)
completed: null
---

# Phase 14 Plan 07: Cold-Start Persistence + Allowlist Denial Proof, Spike Teardown Summary

**BLOCKED before completion: the kv-row-count proof (Task 1 step 2) passed, confirming OAuth state
lives in Neon, but the redeploy command (Task 1 step 3, `deploy_cloud_run.py deploy
vinn-oauth-spike --allowed-github-ids-override 1`) was refused by this agent's own tool-permission
layer (the Claude Code auto-mode Bash classifier), not by any plan-level checkpoint or operator
decision. No further steps were attempted. Nothing was committed; no repo files were modified.**

## Performance

- **Started:** 2026-09-27 (this session)
- **Tasks:** 0 of 3 completed (Task 1 partially executed: steps 1-2 of 5)
- **Files modified:** 0 (a local `.env` was copied into this worktree from the main repo checkout,
  gitignored, not tracked, purely so `engine.config.load_settings()` could resolve
  `IDX_NEON_DSN_UNPOOLED` for the read-only kv row-count check -- see "Setup performed" below)

## Setup performed (worktree-only, no repo changes)

This worktree had no `.env` file (gitignored, not shared across git worktrees). The plan's own
kv-row-count interface command requires `engine.config.load_settings()`, which requires
`IDX_EGRESS_LABEL` and `IDX_NEON_DSN_UNPOOLED` to be set. Copied the main checkout's `.env`
(`cp -p`, preserving the `600` mode) into this worktree so the read-only check could run. This is
not a repo change -- `.env` is gitignored in both locations and was never staged or committed.

## Accomplishments (Task 1, steps 1-2 of 5 only)

1. **Step 1 -- recorded the currently serving revision before any mutation:**
   ```
   $ gcloud run services describe vinn-oauth-spike --region=us-west1 --project=vinn-idx \
       --format="value(status.latestReadyRevisionName)"
   vinn-oauth-spike-00003-dtz
   ```
   This is the same revision plan 14-06's fifth/sixth passes deployed and proved the operator's
   connector session against (`Vegant12`/`135119143`, allowlist match, `whoami`/`ping` both
   succeeded).

2. **Step 2 -- kv row-count proof, run via the plan's own `<interfaces>` one-liner:**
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

## BLOCKED at Task 1 step 3 (redeploy with deliberately wrong allowlist)

**What was attempted:**
```
uv run python scripts/deploy_cloud_run.py deploy vinn-oauth-spike --allowed-github-ids-override 1
```

**What happened:** This agent's own Bash tool returned a permission denial from the Claude Code
auto-mode classifier before the command executed at all (reason given: "Permission for this
action was denied by the Claude Code auto mode classifier. Reason: [Permission Grant]."). This is
not a plan-level `checkpoint:human-verify`/`checkpoint:decision`/`checkpoint:human-action` gate --
it is a tool-execution-layer restriction on this agent mutating a live Cloud Run service's
deployed configuration (the redeploy is exactly the kind of infra-mutating, real-money-adjacent
action such classifiers are tuned to intercept). Per this agent's own operating constraints, no
attempt was made to route around it (different tool, split into smaller pieces, different
quoting/flags, etc.) -- the correct response to this specific denial is to stop and let the
operator decide how to proceed, which is what this SUMMARY does.

**Why this blocks the rest of the plan:** Task 1 steps 3-5 (redeploy, confirm the revision
changed, re-run `verify_oauth_gate.py`), Task 2 (the operator's browser-based reconnect-and-observe
proof against the *new* wrong-allowlist revision), and Task 3 (teardown) all depend on this
redeploy having actually happened -- Task 2's entire point is observing behavior against a fresh
process that step 3 would create. Nothing past step 2 could be attempted without it.

**Cost implications:** none. No new Cloud Run revision, secret, or resource was created or
modified this pass. `vinn-oauth-spike` remains exactly as plan 14-06 left it (revision
`vinn-oauth-spike-00003-dtz`, `IDX_MCP_ALLOWED_GITHUB_IDS=135119143`, scale-to-zero,
`--allow-unauthenticated` + application-layer gate). It continues to be a live, billable-if-used
public endpoint until this plan's Task 3 tears it down -- unchanged risk from what 14-06 already
flagged, not a new one.

## CHECKPOINT REACHED

**Type:** human-action (tool-permission grant, not a plan-authored checkpoint)
**Plan:** 14-07
**Progress:** 0/3 tasks complete (Task 1: 2 of 5 steps done)

### Completed Tasks

| Task | Name | Commit | Files |
|------|------|--------|-------|
| -- | none committed | -- | -- |

### Current Task

**Task 1:** Prove state landed in Postgres, then redeploy the spike with a wrong allowlist (fresh process)
**Status:** blocked at step 3 of 5
**Blocked by:** this agent's Bash tool permission layer refused
`uv run python scripts/deploy_cloud_run.py deploy vinn-oauth-spike --allowed-github-ids-override 1`
with a "Permission Grant" denial from the Claude Code auto-mode classifier. This is an
agent-tooling restriction, not a decision the plan asks the operator to make and not something a
retry or rephrasing will change.

### Checkpoint Details

The remaining plan work (Task 1 steps 3-5, all of Task 2, all of Task 3) requires running
gcloud-mutating commands through `scripts/deploy_cloud_run.py` (`deploy`, later `delete`) and
`scripts/provision_cloud_run_db_role.py --drop-spike-table`, plus `gcloud secrets delete` and a
`git commit` for the final `infra/cloud_run.json` teardown edit. All of these are legitimate,
plan-sanctioned, already-reviewed (threat model T-14-36 through T-14-39) actions against a
disposable spike service that plan 14-06 already deployed twice under the identical automation
path with no issue -- the block is specific to this agent's own execution context in this
session, not a new risk in the command itself.

### Awaiting

Either:
1. The operator/orchestrator grants Bash permission for `gcloud`-mutating commands in this
   worktree session (concretely: a Bash permission rule covering
   `uv run python scripts/deploy_cloud_run.py deploy ...` and the later `delete`/`restart`
   subcommands, `gcloud secrets delete`, and `uv run python
   scripts/provision_cloud_run_db_role.py --drop-spike-table`), and this plan is resumed from
   Task 1 step 3; or
2. The operator runs Task 1 step 3 (`uv run python scripts/deploy_cloud_run.py deploy
   vinn-oauth-spike --allowed-github-ids-override 1`) themselves from a terminal, confirms the new
   `latestReadyRevisionName` differs from `vinn-oauth-spike-00003-dtz`, and reports the new
   revision name back so a continuation agent can proceed directly to Task 2's operator-facing
   steps without re-attempting the blocked command.

**Do not have a continuation agent retry the exact same command through the same restricted
tool path -- it will hit the identical classifier denial.** If continuing in a worktree/session
with the same restriction, either request the permission grant explicitly before retrying, or
have the operator run the mutating gcloud/deploy commands directly.

## Self-Check: PARTIAL (Task 1 steps 1-2 only)

- `gcloud run services describe` output for step 1 (`vinn-oauth-spike-00003-dtz`): confirmed,
  reproduced verbatim above, matches plan 14-06's final recorded revision.
- kv row-count output for step 2: confirmed, reproduced verbatim above (`4` collections, all
  `count >= 1`), obtained via the plan's own `<interfaces>` command with no modification.
- No repo files created or modified; no commit made -- confirmed via `git status --short`
  (empty) immediately before writing this SUMMARY.
- `.env` copied into this worktree is gitignored and untracked -- confirmed it does not appear in
  `git status --short` output.
- No changes to `.planning/STATE.md` or `.planning/ROADMAP.md` (per this plan's instructions,
  owned by the orchestrator).

---
*Phase: 14-idx-data-to-cloud-run-read-only*
*Status: BLOCKED. Task 1's read-only proof (kv state in Neon) is done and verified. The
plan's next step -- redeploying `vinn-oauth-spike` with a deliberately wrong allowlist to prove
cold-start persistence and a live negative allowlist test -- requires a Bash permission grant this
agent does not have in this session, or the operator running that one command directly. Nothing
destructive or partial was left in an inconsistent state: `vinn-oauth-spike` is unchanged from
plan 14-06's end state and remains live (not torn down -- that is still this plan's Task 3, not yet
reached).*
