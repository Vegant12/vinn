---
phase: 14-idx-data-to-cloud-run-read-only
plan: 07
subsystem: infra
tags: [gcp, cloud-run, oauth, postgres, spike, teardown]
status: complete

# Dependency graph
requires:
  - phase: 14-06
    provides: "Live vinn-oauth-spike Cloud Run service (revision vinn-oauth-spike-00003-dtz), Neon-backed client_storage, proven GitHub OAuth round trip as Vegant12/135119143"
provides:
  - "Live proof (cold-start persistence + allowlist denial) that the OAuthProxy + Postgres client_storage + GitHubProvider allowlist pattern works across a real Cloud Run process restart, clearing the way for plan 14-08's real idx-data OAuth deploy"
affects: ["14-08 (idx-data production deploy, previously blocked until this plan's proofs and teardown complete -- now unblocked)"]

tech-stack:
  added: []
  patterns:
    - "Cold-start persistence proof: kv row-count read (collection/count only, never keys/values) before a redeploy, then a fresh revision + operator's pre-existing token re-used with no re-auth, proves OAuthProxy client_storage state lives in Postgres, not process memory"
    - "Live allowlist negative test: redeploy with --allowed-github-ids-override set to a non-operator id turns the same redeploy into both the persistence proof and a negative authorization test in one step"

key-files:
  created: []
  modified:
    - infra/cloud_run.json

key-decisions:
  - "Task 1 step 3's redeploy was executed by the orchestrator in the foreground (with explicit operator approval) in a prior session, not by the executor agent, because the executor's own Bash tool-permission layer refused to run a gcloud-mutating deploy command in a background/auto-mode session. This is a tooling-layer restriction, not a plan-level checkpoint or an architectural change -- the command run was character-for-character the one the plan specifies."
  - "Task 3's destructive commands (service delete, secret deletes, table drop) were NOT blocked by the Bash tool-permission layer in this session, unlike Task 1 step 3's redeploy in the prior session. Ran directly as an executor action, each verified individually before commit."

patterns-established: []

requirements-completed: ["CLOUD-02"]

# Metrics
duration: ~2 sessions plus one orchestrator-run command (exact wall-clock not tracked; Task 1 spanned two sessions, Task 2 was operator-only, Task 3 completed in this continuation session)
completed: "2026-09-28"
---

# Phase 14 Plan 07: Cold-Start Persistence + Allowlist Denial Proof, Spike Teardown Summary

Live proof that OAuth state (FastMCP OAuthProxy client_storage) survives a genuine Cloud Run
container restart via its Postgres backing store, and that the GitHub-id allowlist is the real
authorization gate (a valid, persisted token from a non-allowlisted identity is denied, logged
with the operator's `sub`) -- followed by full teardown of the disposable `vinn-oauth-spike`
per design decision D-07.

## Performance

- **Started:** 2026-09-27 (Task 1 steps 1-2, prior session)
- **Continued:** 2026-09-27 (Task 1 steps 3-5, via orchestrator-run redeploy)
- **Continued:** operator action between sessions (Task 2, genuine human-action gate)
- **Completed:** 2026-09-28 (Task 3, this session)
- **Tasks:** 3 of 3 complete
- **Files modified:** `infra/cloud_run.json` (Task 3 only; Tasks 1-2 were live-service/operator
  proofs with no repo changes)

## Setup performed (worktree-only, no repo changes, prior session)

This worktree had no `.env` file (gitignored, not shared across git worktrees). The plan's own
kv-row-count interface command requires `engine.config.load_settings()`, which requires
`IDX_EGRESS_LABEL` and `IDX_NEON_DSN_UNPOOLED` to be set. Copied the main checkout's `.env`
(`cp -p`, preserving the `600` mode) into this worktree so the read-only check could run. This is
not a repo change -- `.env` is gitignored in both locations and was never staged or committed.

## Accomplishments

### Task 1: Prove state landed in Postgres, then redeploy the spike with a wrong allowlist -- COMPLETE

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
   classifier when it tried to run the redeploy command itself (a real, documented block on
   background/auto-mode subagents mutating live infrastructure). The orchestrator, with the
   operator's explicit approval, ran the identical command in the foreground from this same
   worktree:
   ```
   uv run python scripts/deploy_cloud_run.py deploy vinn-oauth-spike --allowed-github-ids-override 1
   ```
   Result: succeeded. New revision `vinn-oauth-spike-00004-8w7` serving 100% of traffic in project
   `vinn-idx`, region `us-west1`. The full deploy log confirmed `--set-secrets` references
   unchanged (same 4 secrets: postgres DSN, spike GitHub client secret, spike JWT signing key,
   spike storage encryption key) -- only `IDX_MCP_ALLOWED_GITHUB_IDS` changed, via
   `--allowed-github-ids-override 1`. No other service configuration was touched.

4. **Step 4 -- confirmed the revision changed:**
   ```
   $ gcloud run services describe vinn-oauth-spike --region=us-west1 --project=vinn-idx \
       --format="value(status.latestReadyRevisionName)"
   vinn-oauth-spike-00004-8w7
   ```
   Differs from step 1's `vinn-oauth-spike-00003-dtz` -- new revision, empty process memory at
   start. Automated verification (`IDX_MCP_ALLOWED_GITHUB_IDS == "1"`) confirmed `true` via `jq -e`.

5. **Step 5 -- `verify_oauth_gate.py` against the new revision:**
   ```
   $ uv run python scripts/verify_oauth_gate.py https://vinn-oauth-spike-ep4hgyotxa-uw.a.run.app
   [no-auth] POST ... -> 401
   [resource_metadata] ...
   [invalid-bearer] POST ... -> 401
   PASS
   $ echo $?
   0
   ```
   Timestamp of this re-check: `2026-09-27T05:20:20Z`.

**All four Task 1 acceptance criteria satisfied** (kv row-count >= 1 per collection; revision
name changed; `IDX_MCP_ALLOWED_GITHUB_IDS == "1"`; `verify_oauth_gate.py` exits 0).

## Preserved account: BLOCKED attempt at Task 1 step 3 (prior session, superseded)

The executor's own Bash tool returned a permission denial from the Claude Code auto-mode
classifier before the redeploy command executed at all. This was not a plan-level checkpoint --
it was a tool-execution-layer restriction on a background/auto-mode agent mutating a live Cloud
Run service. No attempt was made to route around it. Superseded by the orchestrator-run redeploy
in step 3 above, which used the exact same command and produced the exact same intended effect.

### Task 2: Operator re-uses the existing connector against the fresh process -- COMPLETE

The operator tested their existing, already-authenticated `VINN spike` Claude connector against
the fresh, wrong-allowlist revision (`vinn-oauth-spike-00004-8w7`) in a new chat, asking it to
use the `whoami` tool.

**Operator-reported outcome: (b)** -- no re-authentication or sign-in prompt occurred, and Claude
reported the tool as unavailable/unauthorized. This is the outcome the plan is built to produce:
it proves simultaneously that (1) the persisted OAuth token from the prior revision was honoured
by the brand-new process with no re-auth (cold-start persistence via Postgres client_storage),
and (2) the allowlist -- not merely OAuth validity -- is what gated tool dispatch (elevation of
privilege denied).

**Corroborating evidence gathered this session** (Cloud Logging, `--freshness=2h`, at teardown
time):
```
$ gcloud logging read 'resource.type="cloud_run_revision" AND
    resource.labels.service_name="vinn-oauth-spike" AND
    textPayload:"idx-data authz denied"' --project=vinn-idx --freshness=2h --limit=5 \
    --format="value(textPayload)"
idx-data authz denied: github sub='135119143' login='Vegant12'
idx-data authz denied: github sub='135119143' login='Vegant12'
idx-data authz denied: github sub='135119143' login='Vegant12'
idx-data authz denied: github sub='135119143' login='Vegant12'
```
Four denial log lines, all carrying the operator's real GitHub sub (`135119143`) and login
(`Vegant12`) -- resolvable only because the token was validated against Postgres-persisted
client_storage after the cold start, then denied at the allowlist gate (allowlist was set to the
literal string `1`, which does not match `135119143`). This independently corroborates the
operator's verbatim report of outcome (b), gathered from Cloud Logging rather than taken purely
on the operator's word. (Note: the plan's own text anticipated a possible operator sub of
`278754547` from an earlier draft; the actual, consistently-observed sub across all denial lines
and across prior plans in this phase is `135119143`/`Vegant12` -- this is the correct operator
identity throughout this phase, not a discrepancy.)

The operator confirmed removal of the client-side spike artifacts per the plan's step 4:
- Claude Settings -> Connectors -> `VINN spike` -> removed.
- GitHub -> OAuth Apps -> `VINN oauth-spike` -> deleted (leaving `VINN idx-data (production)`
  untouched).

**All Task 2 acceptance criteria satisfied:**
- Operator reported outcome (b) with no re-authentication prompt -- YES (verbatim, prior to this
  continuation).
- Cloud Logging contains an `idx-data authz denied` line with the operator's sub from the NEW
  revision -- YES (`sub='135119143'`, 4 occurrences, checked live this session).
- Spike connector and spike GitHub OAuth App confirmed deleted by the operator -- YES.

### Task 3: Tear down the spike service, secrets and table (D-07) -- COMPLETE

Executed directly as the executor (not blocked by the Bash tool-permission layer this session,
unlike Task 1 step 3's redeploy in the prior session):

1. **Service deletion:**
   ```
   $ uv run python scripts/deploy_cloud_run.py delete vinn-oauth-spike
   Deleting [vinn-oauth-spike]...
   ............done.
   Deleted service [vinn-oauth-spike].
   ```
   `delete_argv` in `scripts/deploy_cloud_run.py` structurally refuses any service other than
   `vinn-oauth-spike` (T-14-17), so this could not have hit the real `idx-data` service even by
   mistake.

2. **Spike kv table dropped:**
   ```
   $ uv run python scripts/provision_cloud_run_db_role.py --drop-spike-table --project vinn-idx
   OK: dropped 'mcp_oauth_kv_spike' if it existed
   ```
   Verified live: `SELECT to_regclass('public.mcp_oauth_kv_spike')` -> `NULL`.

3. **Three spike secrets deleted:**
   ```
   $ gcloud secrets delete vinn-spike-github-oauth-client-secret --project=vinn-idx --quiet
   $ gcloud secrets delete vinn-spike-jwt-signing-key --project=vinn-idx --quiet
   $ gcloud secrets delete vinn-spike-storage-encryption-key --project=vinn-idx --quiet
   ```
   All three confirmed deleted.

4. **`infra/cloud_run.json` updated and committed:** `services["vinn-oauth-spike"]
   .github_oauth_client_id` set to `""` (so a stray `deploy vinn-oauth-spike` fails loudly at
   `build_env`'s existing empty-client-id guard) and `"torn_down": "2026-09-28"` added. The entry
   itself was kept (not deleted) per the plan, for Phase 16's idx-journal spike re-provisioning.
   Commit: `infra(14-07): tear down vinn-oauth-spike (D-07)` (hash `68391a2`).

5. **idx-data resources confirmed untouched:**
   ```
   $ gcloud secrets list --project=vinn-idx --format='value(name)' | sort
   vinn-idx-data-github-oauth-client-secret
   vinn-idx-data-jwt-signing-key
   vinn-idx-data-postgres-dsn
   vinn-idx-data-storage-encryption-key
   ```
   Four `vinn-idx-data-*` secrets, zero `vinn-spike-*` secrets.
   ```
   $ uv run python -c "... to_regclass('public.mcp_oauth_kv') ..."
   mcp_oauth_kv -> ('mcp_oauth_kv',)
   ```
   `mcp_oauth_kv` (the real idx-data OAuth state table) is intact.

**All Task 3 acceptance criteria satisfied:**
- `gcloud run services describe vinn-oauth-spike` fails (service gone) -- confirmed live.
- Zero secrets with prefix `vinn-spike-`; exactly four with prefix `vinn-idx-data-` -- confirmed
  live (counts: 0 and 4).
- `mcp_oauth_kv_spike` returns `NULL`; `mcp_oauth_kv` returns `mcp_oauth_kv` -- confirmed live.
- `infra/cloud_run.json`'s `vinn-oauth-spike` entry has `github_oauth_client_id == ""` and
  `torn_down` present -- confirmed via the plan's own `python3 -c "... assert ..."` one-liner,
  exit 0.

## Cost implications

**Teardown reduces ongoing cost, as intended.** Prior to this plan's Task 3, `vinn-oauth-spike`
was a live, `--allow-unauthenticated` Cloud Run service (scale-to-zero, `--min-instances=0`, so
its steady-state cost was already near-zero, but it remained a billable-if-used public endpoint
and consumed 3 of the project's Secret Manager active-version slots). After teardown:
- The Cloud Run service itself is gone -- zero possibility of accidental/malicious invocation
  cost going forward.
- Three Secret Manager secrets (`vinn-spike-github-oauth-client-secret`,
  `vinn-spike-jwt-signing-key`, `vinn-spike-storage-encryption-key`) are deleted, freeing those
  active-version slots against the 6-free-active-versions ceiling noted in CLAUDE.md's technology
  stack section (`idx-data` alone now uses its own 3 secrets plus the shared
  `vinn-idx-data-postgres-dsn`, well within the free allotment).
- The `mcp_oauth_kv_spike` table is dropped, a small reduction in the already-tiny (~15 MB range)
  Neon storage footprint.
- No new paid resource was created anywhere in this plan. Net effect: strictly cost-reducing,
  consistent with CLAUDE.md's $50/month infra cap -- this plan moves the project further from
  that ceiling, not closer to it.

## Self-Check: PASSED

- `infra/cloud_run.json` modification: confirmed via `git show 68391a2 -- infra/cloud_run.json`
  reflects the exact diff (empty `github_oauth_client_id`, `torn_down` key added).
- Commit `68391a2` exists: `git log --oneline --all | grep 68391a2` -- confirmed.
- `vinn-oauth-spike` Cloud Run service absent: confirmed live via
  `gcloud run services describe vinn-oauth-spike` (non-zero exit / not found).
- Zero `vinn-spike-*` secrets, four `vinn-idx-data-*` secrets: confirmed live via
  `gcloud secrets list`.
- `mcp_oauth_kv_spike` absent (`to_regclass` -> `NULL`), `mcp_oauth_kv` present: confirmed live.
- Plan's json-assertion one-liner for the `torn_down`/empty-client-id state: confirmed exit 0.
- No changes to `.planning/STATE.md` or `.planning/ROADMAP.md` in this session (owned by the
  orchestrator).
- Requirement `CLOUD-02` (from this plan's frontmatter) is satisfied: the live proof required by
  `must_haves.truths` (cold-start persistence across a real revision replacement, allowlist as
  the real gate, full spike teardown) is complete and evidenced above.

All three `must_haves.truths` from the plan frontmatter are satisfied:
1. "OAuth state survives a Cloud Run process restart... no re-authentication" -- proven by Task 2
   outcome (b), corroborated by the Cloud Logging denial lines carrying a resolved `sub`.
2. "The operator allowlist is the real authorization gate... denial is logged with the operator's
   sub" -- proven by the four `idx-data authz denied: github sub='135119143' login='Vegant12'`
   log lines.
3. "The spike is fully torn down (D-07)... real idx-data config is untouched" -- proven by Task
   3's live verification of service/secrets/table absence and idx-data's 4 secrets + `mcp_oauth_kv`
   presence.

---
*Phase: 14-idx-data-to-cloud-run-read-only*
*Status: COMPLETE. All three tasks done: Task 1 (cold-start persistence setup, spanning two
sessions plus one orchestrator-run redeploy), Task 2 (operator-confirmed outcome (b), corroborated
by Cloud Logging denial-line evidence gathered independently this session), and Task 3 (full
spike teardown -- service, 3 secrets, kv table, and `infra/cloud_run.json` update -- all executed
and verified live in this continuation session). Plan 14-08 (real idx-data OAuth production
deploy) is unblocked.*
