# Phase 14: idx-data to Cloud Run (read-only) - Context

**Gathered:** 2026-09-26
**Status:** Ready for planning

<domain>
## Phase Boundary

Deploy the existing `idx-data` MCP server (`mcp_servers/idx_data/`) — currently a local stdio subprocess launched by `.mcp.json` — to Cloud Run over streamable HTTP, gated by `--allow-unauthenticated` ingress plus FastMCP's `GitHubProvider` OAuth as the sole application-layer gate. Prove the auth pattern with a throwaway deploy before the real one replaces it. Connect it as a custom connector from both Claude mobile and Claude desktop and call a real read tool. Manage secrets (the Neon DB password in particular) without any of them landing in a plaintext cloud-environment variable. Prove, live, that the Mac's daily pipeline survives a Cloud Run outage.

Nothing else. This phase does not touch `idx-journal` (write-capable server, Phase 16), does not move ETL to Cloud Run (deliberately stays on the Mac — Cloudflare egress risk, out of scope per `REQUIREMENTS.md`), and does not change the Mac's own commit paths (Phase 15).

**Requirements covered:** CLOUD-01, CLOUD-02, CLOUD-03, CLOUD-06, CLOUD-07.

</domain>

<decisions>
## Implementation Decisions

### GCP Project & Billing
- **D-01:** Operator has a personal Google Cloud account with an **active billing account already linked** — no billing setup step needed in the plan.
- **D-02:** No GCP project exists yet for VINN. Plan must include project creation (`gcloud projects create`) and enabling the required APIs (Cloud Run, Secret Manager, Artifact Registry, and whatever else the deploy needs).
- **D-03:** Project ID/name should be `vinn`, falling back to `vinn-<suffix>` only if `vinn` is unavailable as a globally-unique GCP project ID (Claude records whichever ID `gcloud` actually accepts).
- **D-04:** Region is **already decided in Phase 13** — `us-west1`, paired with Neon's `aws-us-west-2` project (see `STATE.md`: "Neon Free project 'vinn' provisioned in aws-us-west-2, paired with Cloud Run's future us-west1 for Phase 14"). Do not re-decide this.

### Throwaway Validation Deploy (SC #2)
- **D-05:** The throwaway deploy is a **minimal stub server** — a separate, small FastMCP server with one dummy tool and `GitHubProvider` auth wired up, deployed to its own disposable Cloud Run service (e.g. `vinn-oauth-spike`). It is NOT the real `idx-data` code. This keeps the auth-pattern validation isolated from the real deployment artifact and its DB wiring.
- **D-06:** Proof bar is **both directions**:
  1. An unauthenticated HTTP call to the stub's tool endpoint is rejected by the FastMCP/`GitHubProvider` layer (not just a network-level block).
  2. A real Claude client (mobile or desktop) completes the GitHub OAuth flow as a custom connector and successfully calls the dummy tool.
  This full round-trip becomes the template SC #3 (real idx-data + real connector) repeats — don't treat SC #2 and SC #3 as redundant work; SC #2 de-risks the pattern, SC #3 proves the real artifact.
- **D-07:** Once both directions are proven, the stub service should be torn down (it's explicitly throwaway) — the real `idx-data` deploy replaces it, not runs alongside it.

### CLOUD-07 — Daily Pipeline Independence Proof
- **D-08:** Proof is a **deliberately induced outage**, not passive observation. Scale the deployed `idx-data` Cloud Run service to zero (or otherwise make it unreachable) for one real overnight `launchd` fire window (20:00/22:00 WIB), and confirm `daily_engine.py` completes to a normal `OK` `run_log` row with zero dependency on Cloud Run being reachable.
- **Rationale (operator-approved):** this project's evidence bar, established across Phases 11-13, is live-observed proof over architectural inference — a code-review claim that "the Mac talks to Neon directly, never through Cloud Run" was explicitly judged insufficient on its own. Waiting for a coincidental real-world Cloud Run outage was rejected as open-ended and unreliable. Pair the deliberate outage test with a short written note of *why* it's expected to hold (direct-Neon DSN, no MCP-server dependency in `daily_engine.py`'s write path) — belt and suspenders, not proof-by-assertion alone.

### Claude's Discretion
The following gray areas were surfaced but not deep-dived — the operator chose to let planning/research propose defaults, per this project's established "Claude's Discretion" pattern from Phase 13:
- **GitHub OAuth App authorization scope** — GitHub's OAuth flow does not, by default, restrict *who* can authorize against a given OAuth App. For a single-operator system, decide whether any additional restriction is needed (e.g., checking the authorized GitHub username/ID against an operator allowlist inside the tool layer) or whether "only the operator knows this Cloud Run URL and has the GitHub OAuth App's client credentials" is an acceptable gate on its own. Flag this explicitly in the plan rather than silently assuming either answer.
- Secret naming/organization inside GCP Secret Manager, and how the rotation-date tracking file (`PITFALLS.md`'s recommendation for a single tracked rotation-date file spanning Mac `.env`, Cloud Run Secret Manager, Neon, GitHub PAT) gets implemented, if at all, in this phase vs. deferred.
- Whether the stub server for the throwaway deploy lives as a permanent fixture in the repo (e.g. `mcp_servers/_oauth_spike/`) for future reference, or is written and discarded without being committed.

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Cloud Run + OAuth deployment mechanics
- `.planning/research/STACK.md` §0 ("Read this first — the one finding that changes the Cloud Run design") — why `--allow-unauthenticated` + `GitHubProvider` is correct and Google's own IAM-gated tutorial default is wrong for this auth model
- `.planning/research/STACK.md` §1 ("Remote MCP on Cloud Run with OAuth") — `GitHubProvider` code example, GitHub OAuth App setup, `min-instances=0` cost rationale (an always-on instance costs ~$50/mo — the entire infra budget), session-affinity note (not needed — this server is stateless), ingress config
- `.planning/research/STACK.md` §2.5 ("Connection pooling: Cloud Run → Neon") — pooled endpoint usage from Cloud Run
- `.planning/research/PITFALLS.md` (secrets sprawl section, ~line 95, and the summary table ~line 480) — the four-environment secrets-rotation risk (Mac `.env`, Cloud Run Secret Manager, Neon, GitHub PAT/App) this phase's secrets work must not add to unmanaged

### Requirements & prior decisions
- `.planning/REQUIREMENTS.md` — CLOUD-01, CLOUD-02, CLOUD-03, CLOUD-06, CLOUD-07 (this phase's requirements)
- `.planning/ROADMAP.md` §"Phase 14: idx-data to Cloud Run (read-only)" — the five success criteria this phase's plan must satisfy
- `.planning/STATE.md` — Phase 13 accumulated context: Neon region (`aws-us-west-2`) and the paired Cloud Run region decision (`us-west1`) already recorded there; do not re-decide
- `.planning/phases/13-cloud-foundation-sizing-cas-spike/13-CONTEXT.md` — Phase 13's own decisions this phase inherits (region pairing, Neon Free tier, the "Claude's Discretion" pattern this phase's own discretion items follow)

### Existing code this phase deploys
- `mcp_servers/idx_data/server.py` — the current server entrypoint; currently `mcp.run()` with implicit stdio transport and no lifespan-level auth (D-06 in the server's own docstring: "the process-spawn boundary IS the authentication" — this phase changes that boundary, must update the docstring accordingly)
- `mcp_servers/idx_data/db.py` — `open_pool()` / `POOL_KEY`, the Neon DSN connection point already in place from Phase 13's cutover
- `.mcp.json` — current local stdio config; unaffected by this phase (Claude Code's local dev path stays stdio; Cloud Run is the new *additional* remote path for mobile/desktop custom connectors)

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `mcp_servers/idx_data/server.py` — existing FastMCP app (`FastMCP("idx-data", lifespan=lifespan)`) with five registered tool modules (market, corporate, fundamental_ratios, peers, triggers_risk) and an async lifespan managing a Postgres connection pool. This is the artifact that gets a transport change (stdio → streamable HTTP) and an auth layer (`GitHubProvider`) added — not rewritten.
- `mcp_servers/idx_data/db.py`'s `open_pool()` — already points at the Neon DSN post-Phase-13 cutover; Cloud Run's env just needs the same DSN delivered via Secret Manager instead of a local `.env`.
- `engine/config.py`'s typed `Settings` pattern (fail-fast, `extra="forbid"`) — the established config discipline to extend for any new Cloud Run-specific settings (GitHub OAuth client ID/secret, project ID) rather than inventing a new pattern.

### Established Patterns
- CRITICAL constraint already documented in `server.py`'s own docstring: never `print()` in this package — stdout is the JSON-RPC stream for stdio transport. Once transport changes to streamable HTTP this constraint may relax, but don't assume it's gone without checking FastMCP's HTTP-transport logging behavior.
- `psycopg_pool.ConnectionPool` lifecycle (open in lifespan, close in finally) is the existing pattern — Cloud Run's own container lifecycle (start/stop on scale-to-zero) must be compatible with this, not fought.

### Integration Points
- `mcp_servers/idx_data/server.py`'s `if __name__ == "__main__": mcp.run()` — this is where transport (stdio vs. streamable-HTTP) and auth (`GitHubProvider`) get wired in; likely needs an env-driven branch (local dev stdio vs. Cloud Run HTTP+auth) rather than two divergent entrypoints.
- No existing Dockerfile anywhere in the repo — this phase is the first to containerize any part of VINN.

</code_context>

<specifics>
## Specific Ideas

- GCP project ID target: `vinn` (fallback `vinn-<suffix>` if taken).
- Cloud Run region: `us-west1` (already fixed by Phase 13's pairing decision — not open for reconsideration here).
- Throwaway OAuth-pattern validation happens against a deliberately separate, disposable Cloud Run service, never against the real `idx-data` deploy.
- CLOUD-07's proof is an actual scale-to-zero/outage night, timed against the existing 20:00/22:00 WIB launchd fallback schedule (see `PROJECT.md`'s v2.0 goal note about closing the "nothing keeps the Mac awake" gap — related but distinct; don't conflate the two).

</specifics>

<deferred>
## Deferred Ideas

None — discussion stayed within phase scope.

</deferred>

---

*Phase: 14-idx-data-to-cloud-run-read-only*
*Context gathered: 2026-09-26*
