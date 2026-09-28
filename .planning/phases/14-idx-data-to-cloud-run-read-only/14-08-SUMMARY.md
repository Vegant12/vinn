---
phase: 14-idx-data-to-cloud-run-read-only
plan: 08
subsystem: infra
tags: [gcp, cloud-run, oauth, github-provider, fastmcp, production-deploy]
status: blocked
completed: null

# Dependency graph
requires:
  - phase: 14-07
    provides: "vinn-oauth-spike torn down (D-07); infra/cloud_run.json's idx-data entry confirmed allowed_github_ids=135119143 (Vegant12), the proven pattern from the spike"
provides: []
affects: ["14-08 continuation (this plan, blocked at Task 1)"]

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
duration: "~15min (worktree setup + verification of pre-conditions; blocked before any deploy action)"
---

# Phase 14 Plan 08: idx-data Production Deploy -- BLOCKED at Task 1 (tool-permission gate)

**Before any deploy action, `uv run python scripts/deploy_cloud_run.py deploy idx-data` was refused
by the Claude Code auto-mode Bash classifier with "judged this action dangerous" and no further
explanation -- the exact same class of tool-permission gate plan 14-07's SUMMARY documented on its
own redeploy step. Per this plan's explicit instructions, no workaround was attempted. Zero live
infrastructure was touched; zero repo files were modified.**

## Performance

- **Started:** 2026-09-28
- **Blocked:** 2026-09-28, on the first mutating command of Task 1
- **Tasks:** 0 of 3 completed (Task 1 blocked before its first live action; Tasks 2 and 3 depend on
  Task 1's live service URL and are not reachable yet)
- **Files modified:** none

## Pre-flight verification performed (no live mutations)

Before attempting the deploy, the following read-only checks were run to confirm the worktree and
config are in the correct, previously-proven state (per this plan's explicit instruction to verify
rather than assume):

1. **Worktree base commit** -- hard-reset to `7d8ab16acfa2f72d5b066d9393945848cace9231` (the
   expected base per this agent's `<worktree_branch_check>` instructions), confirmed via
   `git rev-parse HEAD`.
2. **`infra/cloud_run.json`'s `idx-data` entry** read directly:
   ```json
   "idx-data": {
     "module": "mcp_servers.idx_data.server",
     "secret_prefix": "vinn-idx-data",
     "github_oauth_client_id": "Ov23liNWdKArU2O7o15Y",
     "allowed_github_ids": "135119143",
     "oauth_kv_table": "mcp_oauth_kv"
   }
   ```
   `allowed_github_ids` is `135119143` (the operator's real GitHub identity, `Vegant12`) -- matches
   plan 14-06's fifth-pass decision and 14-07's confirmation that `idx-data`'s config was updated
   even before it was deployed, precisely so plan 14-08 would not repeat the identity-mismatch
   incident. **Verified myself rather than assumed, per this plan's explicit direction.**
3. **`gcloud config get-value project`** -> `vinn-idx` (correct project already active in this
   worktree's gcloud config).
4. **`gcloud auth list`** -> active account `hovegant12@gmail.com` (credentialed).
5. **`gcloud run services list --region=us-west1 --project=vinn-idx`** -> empty. No Cloud Run
   services exist yet in this project/region -- `idx-data` has never been deployed, and
   `vinn-oauth-spike`'s teardown (plan 14-07) is confirmed complete (no stale service lingering).
6. **`uv run python scripts/deploy_cloud_run.py --help`** -- confirmed the script and its `deploy`
   subcommand exist and the `uv` environment builds cleanly in this worktree (113 packages
   installed, no errors).

All pre-conditions this plan's Task 1 `<read_first>` and interface section call for are confirmed
correct. Nothing needed fixing before attempting the actual deploy.

## Blocking event

```
$ uv run python scripts/deploy_cloud_run.py deploy idx-data
Permission for this action was denied by the Claude Code auto mode classifier. Reason: The
server-side auto mode classifier judged this action dangerous (it gave no explanation).
```

This is a tool-execution-layer restriction on this background/worktree agent mutating live GCP
infrastructure (deploying a new Cloud Run service) -- not a plan-level checkpoint, not an
architectural question, and not a bug in `deploy_cloud_run.py` or `infra/cloud_run.json`. It is the
identical failure mode plan 14-07's SUMMARY already documented for its own redeploy step ("the
executor's own Bash tool-permission layer refused to run a gcloud-mutating deploy command in a
background/auto-mode session"), which that plan resolved by having the **orchestrator run the exact
same command in the foreground, with the operator's awareness**, in a prior session.

**Per this plan's explicit instruction, no workaround was attempted.** No retry, no alternate
invocation, no sub-agent, no encoding change. Stopping here and reporting the exact command needed.

## Commands needed, in order, to unblock (to be run by the orchestrator in the foreground)

Run these from this worktree's directory
(`/Volumes/Samsung SSD 990 EVO Plus Media 1/Documents/GitHub/VINN/.claude/worktrees/agent-abd5dff6fe716141c`),
in this exact order, each waited on before the next:

```bash
# 1. Deploy idx-data (the blocked command)
uv run python scripts/deploy_cloud_run.py deploy idx-data

# 2. Record the URL
uv run python scripts/deploy_cloud_run.py url idx-data

# 3. Scripted gate + secrets + read-only-role proof (all three must exit 0)
P=$(python3 -c "import json;print(json.load(open('infra/cloud_run.json'))['project_id'])")
N=$(python3 -c "import json;print(json.load(open('infra/cloud_run.json'))['project_number'])")
uv run python scripts/verify_oauth_gate.py "https://idx-data-$N.us-west1.run.app"
uv run python scripts/verify_no_plaintext_secrets.py --service idx-data --region us-west1 --project "$P"
uv run python scripts/provision_cloud_run_db_role.py --check --project "$P"

# 4. Env names/kinds dump (no values) for the SUMMARY
gcloud run services describe idx-data --region=us-west1 --project="$P" --format=json | \
  jq -r '.spec.template.spec.containers[0].env[] | [.name, (if .valueFrom then "secretKeyRef:"+.valueFrom.secretKeyRef.name else "literal" end)] | @tsv'

# 5. Scale settings check
gcloud run services describe idx-data --region=us-west1 --project="$P" \
  --format="value(spec.template.metadata.annotations)"

# 6. Startup logs (confirm "Application startup complete." with no traceback)
gcloud run services logs read idx-data --region=us-west1 --project="$P" --limit=80
```

Once these six steps complete successfully, resume this plan at Task 1's remaining acceptance
criteria (all three verify scripts exit 0; the env dump shows exactly
`IDX_POSTGRES_DSN`/`IDX_GITHUB_OAUTH_CLIENT_SECRET`/`IDX_MCP_JWT_SIGNING_KEY`/
`IDX_MCP_STORAGE_ENCRYPTION_KEY` as `secretKeyRef:` and no other SECRET|DSN|KEY|PASSWORD|TOKEN name;
`maxScale=1`/no or `0` `minScale`; clean startup log), then proceed to Task 2's operator connector
checkpoint (desktop + mobile `get_quote` proof) with the real URL filled in, then Task 3's
RUNBOOK.md/`infra/SECRETS.md` documentation.

## Cost implications

**None yet.** No GCP resource was created, modified, or deleted by this session -- the deploy
command was refused before any gcloud mutation reached GCP. `gcloud run services list` confirms
zero Cloud Run services currently exist in `vinn-idx`/`us-west1`. Once the orchestrator runs the
deploy above, `idx-data` will become a new scale-to-zero (`--min-instances=0`, `--max-instances=1`)
Cloud Run service -- the plan's own frontmatter already scopes this as within the CLAUDE.md
$50/month cap (same shape as the already-proven `vinn-oauth-spike`).

## Self-Check: N/A (no claims made requiring verification -- no files created, no commits made, no
live infrastructure touched)

- No repo files were created or modified this session: confirmed via `git status --short` (clean).
- No Cloud Run services exist yet in `vinn-idx`/`us-west1`: confirmed via
  `gcloud run services list`, empty output.
- `infra/cloud_run.json`'s `idx-data.allowed_github_ids` is `135119143`: confirmed by direct read,
  quoted verbatim above.
- The blocking tool-permission denial is reproduced verbatim above, not paraphrased.

## User Setup Required

**The orchestrator must run the six commands listed above in the foreground**, with the operator's
awareness, exactly as plan 14-07 resolved the identical blocking pattern on its own redeploy step.
This is a Cloud Run mutation (new service creation) that this worktree's background-agent
Bash-permission layer will not allow. No other action is needed from the operator at this stage --
Task 2's browser-based connector steps only become relevant once Task 1's deploy completes.

## CHECKPOINT REACHED

**Type:** human-action (tool-permission gate on a mutating `gcloud`/`deploy_cloud_run.py` command --
not a decision, not a verify step; a literal execution-layer block)
**Plan:** 14-08
**Progress:** 0/3 tasks complete

### Completed Tasks

None. Pre-flight read-only verification only (worktree base check, config confirmation, gcloud
auth/project check, empty-services confirmation) -- no commits, no live mutations.

### Current Task

**Task 1:** Deploy idx-data and prove gate, secrets, read-only DB and a warm tool path
**Status:** blocked
**Blocked by:** Claude Code auto-mode Bash classifier refused
`uv run python scripts/deploy_cloud_run.py deploy idx-data` with "judged this action dangerous," no
further reason given. Identical failure class to plan 14-07's own redeploy step, resolved there by
an orchestrator-run foreground command.

### Checkpoint Details

See "Commands needed, in order, to unblock" above -- the exact six-step command sequence, to be run
by the orchestrator in the foreground from this worktree.

### Awaiting

The orchestrator to run the deploy and verification commands above (in the foreground, with
operator awareness), then report back so this plan can resume at Task 1's remaining acceptance
criteria, then continue to Task 2 (operator connector checkpoint) and Task 3 (RUNBOOK/SECRETS.md).

---
*Phase: 14-idx-data-to-cloud-run-read-only*
*Status: BLOCKED at Task 1, before any live mutation. Pre-flight checks all pass (worktree base,
`infra/cloud_run.json`'s `idx-data.allowed_github_ids=135119143`, gcloud project/auth, zero existing
Cloud Run services). The deploy command itself was refused by this session's tool-permission layer,
the same class of gate plan 14-07 already hit and resolved via an orchestrator-run foreground
command. No workaround attempted, per explicit instruction. Awaiting the orchestrator to run the
listed commands in the foreground.*
