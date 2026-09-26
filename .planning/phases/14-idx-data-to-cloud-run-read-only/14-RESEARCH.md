# Phase 14: idx-data to Cloud Run (read-only) - Research

**Researched:** 2026-09-26
**Domain:** FastMCP OAuth deployment mechanics on Google Cloud Run, GitHub OAuth Apps, Secret Manager wiring, Claude custom connectors
**Confidence:** MEDIUM-HIGH on mechanics verified against live docs/changelog; MEDIUM on a few Claude-connector edge cases where public bug reports are the only signal

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

- **D-01:** Operator has a personal Google Cloud account with an active billing account already linked — no billing setup step needed in the plan.
- **D-02:** No GCP project exists yet for VINN. Plan must include project creation (`gcloud projects create`) and enabling required APIs (Cloud Run, Secret Manager, Artifact Registry, and whatever else the deploy needs).
- **D-03:** Project ID/name should be `vinn`, falling back to `vinn-<suffix>` only if `vinn` is unavailable as a globally-unique GCP project ID.
- **D-04:** Region is already decided in Phase 13 — `us-west1`, paired with Neon's `aws-us-west-2` project. Do not re-decide this.
- **D-05:** The throwaway validation deploy is a minimal stub server — a separate, small FastMCP server with one dummy tool and `GitHubProvider` auth wired up, deployed to its own disposable Cloud Run service (e.g. `vinn-oauth-spike`). NOT the real `idx-data` code.
- **D-06:** Proof bar is both directions: (1) an unauthenticated HTTP call to the stub's tool endpoint is rejected by the FastMCP/`GitHubProvider` layer, not just a network-level block; (2) a real Claude client completes GitHub OAuth as a custom connector and successfully calls the dummy tool.
- **D-07:** Once both directions are proven, the stub service should be torn down — the real `idx-data` deploy replaces it, not runs alongside it.
- **D-08 (CLOUD-07 proof):** Scale the deployed `idx-data` Cloud Run service to zero (or otherwise make it unreachable) for one real overnight `launchd` fire window (20:00/22:00 WIB), and confirm `daily_engine.py` completes to a normal `OK` `run_log` row with zero dependency on Cloud Run being reachable. Pair with a short written note of *why* it's expected to hold (direct-Neon DSN, no MCP-server dependency in `daily_engine.py`'s write path).

### Claude's Discretion

- **GitHub OAuth App authorization scope** — GitHub's OAuth flow does not, by default, restrict *who* can authorize against a given OAuth App. Decide whether additional restriction is needed (e.g. checking the authorized GitHub username/ID against an operator allowlist inside the tool layer) or whether "only the operator knows this Cloud Run URL and has the GitHub OAuth App's client credentials" is an acceptable gate on its own. Flag explicitly in the plan rather than silently assuming either answer. **This research's recommendation: add the allowlist check — see §7 below; it is nearly free and closes a real gap.**
- Secret naming/organization inside GCP Secret Manager, and how the rotation-date tracking file (PITFALLS.md's secrets-sprawl recommendation) gets implemented, if at all, in this phase vs. deferred.
- Whether the stub server for the throwaway deploy lives as a permanent fixture in the repo (e.g. `mcp_servers/_oauth_spike/`) for future reference, or is written and discarded without being committed.

### Deferred Ideas (OUT OF SCOPE)

None — discussion stayed within phase scope.

</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| CLOUD-01 | `idx-data` runs on Cloud Run over streamable HTTP with `min-instances=0` | §2 (Dockerfile/deploy mechanics), §3 (dual-transport entrypoint pattern) |
| CLOUD-02 | `--allow-unauthenticated` ingress + `GitHubProvider` OAuth as sole app-layer gate, validated by a throwaway deploy first | §1 (GitHubProvider concrete usage, version requirement), §5 (curl-based objective proof) |
| CLOUD-03 | Operator adds VINN as a custom connector in Claude mobile and desktop and calls a read tool | §6 (custom connector setup steps, known FastMCP+Claude connector bugs) |
| CLOUD-06 | Secrets managed without the DB password appearing in any cloud-environment variable visible to a routine | §4 (Secret Manager `--set-secrets` vs `--set-env-vars`) |
| CLOUD-07 | Daily pipeline survives a Cloud Run outage, proven live | Already fully specified by CONTEXT.md D-08; this research only confirms the architectural premise (`engine/etl/db.py` / `daily_engine.py` connect directly to Neon via `IDX_POSTGRES_DSN`/`IDX_NEON_DSN_*`, never through either MCP server — verified by reading `mcp_servers/idx_data/db.py` and `engine/config.py`, which have no code path routing engine writes through Cloud Run) |

</phase_requirements>

---

## Summary

The mechanics are well-documented and low-risk on the Cloud Run/GitHub/gcloud side. The one finding that materially changes the plan is version-related: **`fastmcp` is currently pinned at 3.4.7 in this repo's `uv.lock`, but `OAuthProxy`/`GitHubProvider`'s persistent-client-storage support (`client_storage`, `jwt_signing_key`) did not exist until 4.0.0 (2026-08-31), with security-relevant fixes continuing through 4.0.8 (2026-09-23).** Without persistent storage, GitHubProvider's DCR-proxy state (the mapping between the ephemeral client_id it issues to Claude and the one real GitHub OAuth App's credentials) lives only in the process's memory — and `min-instances=0` means every cold start (SC #1's own explicit requirement) *is* a process restart. This would silently break exactly the "operator adds it once and it keeps working" experience SC #3 requires, on a timer as short as the next idle-then-request cycle. **The plan must upgrade `fastmcp` to >=4.0.8 as an explicit task before wiring `GitHubProvider`, and must configure `client_storage`** — not accept the in-memory default.

For the persistent store, this research found and recommends a genuinely good fit for this project's own constraints: `py-key-value-aio`'s PostgreSQL backend, pointed at the already-provisioned Neon instance, rather than adding a new Redis dependency and its own cost/secret-sprawl surface. This keeps CLOUD-06's "don't multiply secret-holding services" spirit intact and reuses infrastructure Phase 13 already proved.

Everything else — the GitHub OAuth App creation flow, the Dockerfile pattern, `gcloud run deploy` flags, `--set-secrets` syntax, the stdio/HTTP dual-entrypoint branch, and objective curl-based proof of the 401 rejection — is standard, current, and low-ambiguity. One `git-grade` finding worth flagging to the planner: public, still-open bug reports against both FastMCP and Claude's custom-connector implementation describe real failure modes (OAuth completes but tools never surface to the model; tokens not sent on subsequent calls) that this phase's SC #2 spike-first discipline is specifically well-suited to catch early — see §6.

**Primary recommendation:** Upgrade `fastmcp` to >=4.0.8 first; build the throwaway `vinn-oauth-spike` stub with `GitHubProvider` backed by a Postgres-backed `client_storage` from the start (do not build it in-memory and "fix later" — the whole point of the spike is to prove the pattern that `idx-data` will reuse); prove both directions of D-06 with a scripted curl check plus a real Claude-client round trip; then repeat the identical wiring on the real `idx-data` server with a branch on `IDX_MCP_TRANSPORT` between stdio (local `.mcp.json`) and streamable-HTTP+auth (Cloud Run).

---

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| MCP tool execution (market/corporate/fundamental/peers/triggers reads) | API / Backend (Cloud Run container) | Database (Neon) | Existing `mcp_servers/idx_data` tools already query Postgres directly; Cloud Run just changes the container's network reachability, not the tool logic |
| OAuth authentication/authorization gate | API / Backend (FastMCP `GitHubProvider`, in-process) | — | Cloud Run's own ingress (`--allow-unauthenticated`) deliberately does no gating; FastMCP is the only auth tier, per STACK.md §0 |
| OAuth client/token persistence (DCR proxy state) | Database (Neon, via `py-key-value-aio` postgres backend) | — | Must survive Cloud Run cold starts (`min-instances=0`); in-memory default does not; reusing Neon avoids adding Redis as a new paid/managed dependency |
| Secret storage (DB password, GitHub OAuth client secret, JWT signing key) | GCP Secret Manager | — | Injected at container start via `--set-secrets`, never as a literal `--set-env-vars` value — this is the CLOUD-06 mechanism itself |
| Daily ETL/engine writes | Database (Neon), direct from the Mac | — | `daily_engine.py` / `engine/etl/db.py` hold `IDX_POSTGRES_DSN`/`IDX_NEON_DSN_*` directly; no code path routes through either MCP server — this is what makes CLOUD-07 true by construction, not by luck |
| Custom connector registration/session | Claude's own cloud infrastructure (Anthropic-hosted) | API / Backend (this project's Cloud Run URL) | Claude connects to the remote MCP server *from Anthropic's cloud*, not from the operator's device — confirmed in Claude's own connector docs; the Cloud Run URL must be public-internet-reachable with no VPN/firewall allowlist |

---

## Standard Stack

### Core

| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| `fastmcp` | **>=4.0.8** (latest verified: 4.0.10, current repo pin: 3.4.7 — must upgrade) | HTTP transport, `GitHubProvider`/`OAuthProxy` auth | `client_storage`/`jwt_signing_key` (persistent OAuth state) shipped in 4.0.0 (2026-08-31); security fixes to `OAuthProxy` upstream refresh-token handling landed through 4.0.8 (2026-09-23). 3.4.7 predates all of this. [VERIFIED: PyPI JSON API + gofastmcp.com changelog, fetched 2026-09-26] |
| `py-key-value-aio[postgresql]` | latest (check `pip index versions` at implementation time) | Persistent `AsyncKeyValue` store for `OAuthProxy.client_storage`, backed by Neon Postgres | Purpose-built `AsyncKeyValue` protocol FastMCP's docs explicitly recommend wiring in for production; the `postgresql` extra lets this reuse the already-provisioned Neon instance instead of adding Redis. [VERIFIED: gofastmcp.com docs list backends including postgresql; PyPI project `py-key-value-aio` confirmed to exist] |
| `cryptography` (`Fernet`) | already likely present transitively; pin explicitly if not | Encrypts OAuth client secrets/tokens at rest in the `client_storage` backend | FastMCP's own production-config docs wrap every persistent backend in `FernetEncryptionWrapper` — tokens are otherwise stored in plaintext in whatever KV store is chosen. [CITED: gofastmcp.com docs] |
| Google Cloud SDK (`gcloud`) | current (`gcloud components update` at implementation time) | Project creation, API enablement, Cloud Run deploy, Secret Manager wiring | Already the only tool CONTEXT.md D-02 names for project/API setup |

### Supporting

| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| `python:3.13-slim` (Docker base image) | — | Container base for the Cloud Run image | Matches the project's Python 3.13 pin (see CLAUDE.md Technology Stack); Google's own remote-MCP tutorial uses `python:3.14-slim`, but this project should NOT jump to 3.14 solely to match a tutorial — pin to the same 3.13 the rest of the project already uses, since `uv sync` will resolve the same locked dependency set either way |
| `uv` | already a project dependency | Dependency install inside the Docker build (`uv sync`), matching the project's existing dev-tooling choice | Reuse the existing `uv.lock`-driven install rather than a separate `requirements.txt` |

### Alternatives Considered

| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| `py-key-value-aio[postgresql]` client_storage | `py-key-value-aio[redis]` (e.g. Upstash free tier) | Redis is FastMCP's own most-documented example backend, but it's a fifth secret-holding service (on top of Mac `.env`, Cloud Run Secret Manager, Neon, GitHub PAT — PITFALLS.md's secrets-sprawl pitfall already names four; don't add a fifth for no architectural gain) |
| Cloud Run `--source .` build | Pre-built image pushed to Artifact Registry, then `gcloud run deploy --image` | `--source .` (Cloud Build under the hood) is simpler for a single-operator, low-frequency-deploy service; switch to Artifact Registry only if build times or reproducibility become a problem |
| GitHub username allowlist inside tool handlers | Restricting the GitHub OAuth App's organization/team membership (GitHub Apps-only feature) | A plain OAuth App (not a GitHub App) has no built-in "restrict to these users" setting — the allowlist must be application-layer code; this is the correct default for a single-operator system, not a workaround |

**Installation:**
```bash
uv add "fastmcp>=4.0.8"
uv add "py-key-value-aio[postgresql]"
uv add "cryptography"  # if not already a transitive dependency at a pinned version
```

**Version verification:** run before writing the final plan:
```bash
uv run python -c "import fastmcp; print(fastmcp.__version__)"
curl -s https://pypi.org/pypi/fastmcp/json | python3 -c "import json,sys; print(json.load(sys.stdin)['info']['version'])"
curl -s https://pypi.org/pypi/py-key-value-aio/json | python3 -c "import json,sys; print(json.load(sys.stdin)['info']['version'])"
```
Confirmed 2026-09-26: installed `fastmcp` is 3.4.7 (2026-08-10); PyPI latest is 4.0.10. `py-key-value-aio` exists on PyPI with a documented `postgresql` extra (exact latest version not pinned in this research — verify at implementation time, it was not independently re-fetched from PyPI's JSON API in this session, only confirmed to exist via WebSearch of its own PyPI page and GitHub org).

---

## Architecture Patterns

### System Architecture Diagram

```
                    ┌─────────────────────────────┐
                    │  Claude mobile / desktop     │
                    │  (custom connector, OAuth     │
                    │   client)                     │
                    └──────────────┬────────────────┘
                                   │ HTTPS, streamable-HTTP
                                   │ (Anthropic's cloud infra
                                   │  initiates this call —
                                   │  never the operator's device)
                                   ▼
        ┌──────────────────────────────────────────────────┐
        │  Cloud Run service "idx-data" (us-west1)          │
        │  min-instances=0, --allow-unauthenticated ingress │
        │                                                    │
        │  ┌──────────────────────────────────────────┐    │
        │  │ FastMCP app                                │    │
        │  │  1. Unauthenticated request arrives         │    │
        │  │     → GitHubProvider intercepts             │    │
        │  │     → no valid token → 401 + WWW-Authenticate│   │
        │  │       (RFC 9728 resource_metadata pointer)  │    │
        │  │  2. Claude follows the OAuth discovery chain│    │
        │  │     → redirects operator's GitHub login     │    │
        │  │     → OAuthProxy exchanges code for token,   │    │
        │  │       persists client mapping in            │    │
        │  │       client_storage (Postgres-backed)      │    │
        │  │  3. Authenticated request → tool dispatch    │    │
        │  │     → (optional) allowlist check on          │    │
        │  │       token.claims["login"]                 │    │
        │  │     → mcp_servers/idx_data/tools/*.py        │    │
        │  └──────────────┬─────────────────────────────┘    │
        │                 │ psycopg_pool.ConnectionPool        │
        └─────────────────┼──────────────────────────────────┘
                           │ pooled DSN (-pooler)
                           ▼
                 ┌───────────────────────┐
                 │  Neon Postgres          │
                 │  (aws-us-west-2)        │
                 │  - VINN's data tables   │
                 │  - OAuthProxy's         │
                 │    client_storage table │
                 └───────────────────────┘
                           ▲
                           │ direct DSN, NEVER through
                           │ Cloud Run — this is what
                           │ makes CLOUD-07 true
                           │
                 ┌───────────────────────┐
                 │  Mac (launchd)          │
                 │  daily_engine.py        │
                 │  ETL + engine writes    │
                 └───────────────────────┘
```

### Recommended Project Structure

```
mcp_servers/
├── idx_data/
│   ├── server.py          # gains: transport branch (stdio vs http+auth), GitHubProvider wiring
│   ├── auth.py             # NEW: build_auth() -> GitHubProvider | None, allowlist check helper
│   ├── db.py               # unchanged
│   └── tools/               # unchanged
├── _oauth_spike/            # D-05's throwaway stub — if kept (operator's discretion item)
│   └── server.py            # one dummy tool, identical GitHubProvider wiring, deployed to vinn-oauth-spike
Dockerfile                    # NEW, first Dockerfile in the repo
.dockerignore                 # NEW — exclude var/raw, .env, .git, __pycache__
```

### Pattern 1: Env-driven transport branch (stdio vs. streamable-HTTP+auth)

**What:** A single `server.py` that reads one env var (`IDX_MCP_TRANSPORT`, default `"stdio"`) and branches `mcp.run()` accordingly, rather than maintaining two files.

**When to use:** Exactly this phase's requirement — local dev via `.mcp.json` must keep working unchanged (CONTEXT.md: "`.mcp.json` ... unaffected by this phase"), while Cloud Run needs HTTP+auth.

**Example:**
```python
# mcp_servers/idx_data/server.py
import os

from mcp_servers.idx_data.auth import build_auth

mcp = FastMCP("idx-data", lifespan=lifespan, auth=build_auth())
# ^ auth=None is a valid no-op for local stdio; FastMCP only enforces
#   auth on HTTP-transport servers per the existing docstring's own D-06 note

if __name__ == "__main__":
    transport = os.environ.get("IDX_MCP_TRANSPORT", "stdio")
    if transport == "stdio":
        mcp.run()  # unchanged local-dev path
    else:
        port = int(os.environ.get("PORT", "8080"))  # Cloud Run injects PORT
        mcp.run(transport="http", host="0.0.0.0", port=port)
```
```python
# mcp_servers/idx_data/auth.py
import os
from fastmcp.server.auth.providers.github import GitHubProvider

def build_auth() -> GitHubProvider | None:
    if os.environ.get("IDX_MCP_TRANSPORT") != "http":
        return None  # stdio: process-spawn boundary IS the auth, per existing docstring
    from mcp_servers.idx_data.client_storage import build_client_storage
    return GitHubProvider(
        client_id=os.environ["IDX_GITHUB_OAUTH_CLIENT_ID"],
        client_secret=os.environ["IDX_GITHUB_OAUTH_CLIENT_SECRET"],
        base_url=os.environ["IDX_CLOUD_RUN_BASE_URL"],  # the deployed https://...run.app URL
        jwt_signing_key=os.environ["IDX_JWT_SIGNING_KEY"],
        client_storage=build_client_storage(),
    )
```
Source basis: [CITED: gofastmcp.com — `GitHubProvider` constructor args, `mcp.run(transport="http", host=, port=)` signature, both fetched live 2026-09-26]. The `PORT` env var handling and `if __name__ == "__main__"` structure is [ASSUMED] to compose cleanly with the existing `_register_all()` call already in `server.py` — verify no import-order issue when `auth.py` is added, since `server.py` currently registers tools via a deferred import inside `_register_all()`.

### Pattern 2: Postgres-backed persistent OAuth client storage

**What:** Wrap `py-key-value-aio`'s PostgreSQL store in `FernetEncryptionWrapper`, point it at the existing Neon DSN, and pass it as `GitHubProvider(..., client_storage=...)`.

**When to use:** Any HTTP-transport FastMCP deployment where the process can restart between requests — i.e. every Cloud Run deployment with `min-instances=0`, which CLOUD-01 mandates.

**Example (shape, verify exact import path/table-creation behavior against the installed version before relying on it):**
```python
# mcp_servers/idx_data/client_storage.py
import os
from cryptography.fernet import Fernet
from key_value.aio.wrappers.encryption import FernetEncryptionWrapper
# exact postgres store import path not independently confirmed this session —
# verify against py-key-value-aio's own docs/source at implementation time
from key_value.aio.stores.postgresql import PostgresStore

def build_client_storage() -> FernetEncryptionWrapper:
    return FernetEncryptionWrapper(
        key_value=PostgresStore(dsn=os.environ["IDX_NEON_DSN_POOLED"]),
        fernet=Fernet(os.environ["IDX_STORAGE_ENCRYPTION_KEY"]),
    )
```
[ASSUMED — flagged, not directly verified]: the exact `PostgresStore` import path and constructor signature (`dsn=` vs `connection_string=` vs a psycopg-style kwarg set) were not fetched from `py-key-value-aio`'s own source in this session — only its existence and the `postgresql` extra name were confirmed via WebSearch of its PyPI/GitHub pages. **This is the single most important thing for the planner to verify with a live `pip show`/source read before writing implementation tasks**, since getting the constructor wrong here silently degrades to in-memory-equivalent failure only under Cloud Run's specific cold-start conditions — exactly the kind of bug that "looks done but isn't" until the second day of testing.

### Anti-Patterns to Avoid

- **Deploying `GitHubProvider` with its default in-memory `client_storage`:** works perfectly in every manual test during the same warm process, then silently breaks the *next day* when Cloud Run has scaled to zero overnight and comes back up with empty state — a textbook "looks done but isn't" bug, and the worst possible one to discover only after SC #3 is declared done.
- **Splitting `server.py` into two files (one for stdio, one for HTTP)** instead of one env-branched file — CONTEXT.md's own code_context section already flags this as the wrong shape ("likely needs an env-driven branch... rather than two divergent entrypoints").
- **Using `--set-env-vars` for the Neon DSN or GitHub client secret** — this is exactly what CLOUD-06 forbids; see §4.
- **Testing the throwaway spike's unauthenticated-rejection proof by eyeballing a browser** — not scriptable, not repeatable, and easy to fool yourself about (a browser retries and follows redirects transparently). Use the curl recipe in §5.

---

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| OAuth 2.1 + PKCE + Dynamic Client Registration facade for GitHub (which doesn't support DCR) | A custom OAuth proxy/relay | FastMCP's `GitHubProvider` (pre-configured `OAuthProxy`) | This exact problem — bridging a DCR-expecting MCP client to a non-DCR upstream IdP — is what `OAuthProxy` exists to solve; hand-rolling it means re-implementing PKCE forwarding, redirect URI validation, and token exchange correctly, none of which this phase's evidence bar (a working round trip) actually requires reinventing |
| Persistent, encrypted key-value storage with TTL support | A bespoke Postgres table + manual encryption/expiry logic | `py-key-value-aio[postgresql]` + `FernetEncryptionWrapper` | FastMCP's own docs name this as the sanctioned integration point (`AsyncKeyValue` protocol); building a parallel one duplicates a solved, swappable abstraction for no benefit |
| Secret injection into a container without a plaintext env-var leak | A custom startup script that reads Secret Manager via the API and sets `os.environ` before the app starts | `gcloud run deploy --set-secrets=ENV_NAME=secret-name:version` | Cloud Run's native mechanism does exactly this already, with IAM-scoped access control and no custom bootstrap code to maintain |

**Key insight:** every piece of this phase's "hard" mechanics (OAuth-to-GitHub bridging, encrypted persistent storage, secret injection) already has a first-class, documented FastMCP or gcloud primitive. The actual engineering work in this phase is *wiring*, not *building* — which raises the bar for verifying the wiring is correct (see §8) rather than lowering the total amount of code.

---

## Common Pitfalls

### Pitfall 1: fastmcp 3.4.7's `GitHubProvider` has no persistent-storage option at all

**What goes wrong:** The plan is written against 3.4.7 (the currently-installed version), `client_storage`/`jwt_signing_key` don't exist as constructor args, and the implementer either hits a `TypeError` immediately (easy to catch) or — worse — the constructor silently accepts extra kwargs in some intermediate version and nothing indicates the storage is non-persistent until the first cold-start-induced connector failure days after "it worked."

**Why it happens:** The repo's `uv.lock` was last touched in the CLOUD-04/05 phase (13), before this security-relevant 4.0.0 release existed.

**How to avoid:** Make "upgrade fastmcp to >=4.0.8, re-run the existing MCP test suite, confirm no breaking changes to the tool-registration/lifespan pattern already in `server.py`" an explicit first task, before any auth code is written.

**Warning signs:** `client_storage` or `jwt_signing_key` raising `TypeError: unexpected keyword argument` at import time.

### Pitfall 2: The throwaway spike proves the pattern with in-memory storage, and the "real" deploy inherits the gap because the spike "passed"

**What goes wrong:** D-06's proof bar (unauthenticated rejection + one successful real OAuth round trip) is satisfiable with the in-memory default in a single test session — the failure only appears after the *second* cold start, which a same-session spike test will never exercise. This risks the exact trap CONTEXT.md's own D-05/D-06 design is trying to avoid: "SC #2 de-risks the pattern" — but only if the pattern actually being tested is the one the real deploy will use.

**How to avoid:** Build the spike with the *same* Postgres-backed `client_storage` wiring from day one, not a simplified in-memory version "to keep it minimal." The stub tool and its business logic can be trivial; the auth wiring must not be.

**Warning signs:** The spike's `GitHubProvider(...)` call has no `client_storage=` argument.

### Pitfall 3: `--set-secrets` typos silently fall back to no value rather than failing loudly

**What goes wrong:** `--set-secrets=IDX_NEON_DSN_POOLED=vinn-neon-dsn:latest` requires the secret name (`vinn-neon-dsn`) to already exist in Secret Manager in the *same project*, and the Cloud Run service's runtime service account to have `roles/secretmanager.secretAccessor` on it. Get either wrong and the container may fail to start (loud, good) or — for some misconfigurations — the env var is simply absent, which `engine/config.py`'s `Settings(extra="forbid")` pattern is well-suited to catch (fails fast, unlike a silent `None`-DSN fallback).

**How to avoid:** Explicitly grant the Cloud Run service's default compute service account (or a dedicated one) `secretAccessor` on each secret as its own deploy step, and verify with `gcloud run services describe idx-data --format=... ` that the secret binding is actually present after deploy, not just that the deploy command exited 0.

**Warning signs:** Container logs showing a Pydantic validation error for a missing required field at startup — this is actually the *good* failure mode here, given the existing `Settings` fail-fast discipline; treat its absence (a silent wrong-DSN connect) as the actual danger to design against.

### Pitfall 4: Public, currently-open bugs in Claude's own custom-connector implementation can look identical to a misconfiguration on this project's side

**What goes wrong:** As of this research (2026-09-26), there are multiple open, unresolved GitHub issues against `anthropics/claude-ai-mcp` describing: OAuth completing successfully and the connector showing "Connected," but the model never receiving the tool list; and Claude's backend sending a request with no `Authorization` header at all after a token was already issued. [CITED: WebSearch of `anthropics/claude-ai-mcp` issue tracker, titles and issue numbers retrieved live, content of each issue not individually fetched — treat issue existence as MEDIUM confidence, exact reproduction conditions as unverified]. If SC #3 fails, the first diagnostic step should be checking whether the failure matches a known open issue, not assuming the server-side wiring is wrong.

**How to avoid:** Before debugging server-side auth code, curl the deployed endpoint directly (see §5) to confirm the 401/WWW-Authenticate contract is correct in isolation. If that passes but the Claude client still fails, search the connector issue tracker for the specific symptom before spending further engineering time on the FastMCP side.

**Warning signs:** Connector shows "Connected" in Claude's settings UI, but tool calls silently fail or the model reports "no tools available."

---

## Code Examples

### GitHub OAuth App creation (concrete steps)

[CITED: gofastmcp.com/servers/auth/oauth-proxy, fetched live 2026-09-26]

1. GitHub → Settings → Developer settings → OAuth Apps → New OAuth App.
2. Application name: e.g. `VINN idx-data (production)` for the real deploy, a clearly-labeled second app (e.g. `VINN oauth-spike`) for the throwaway stub — **use two separate GitHub OAuth Apps**, not one shared between the spike and the real service, so the spike's teardown (D-07) doesn't require touching the real deploy's credentials.
3. Homepage URL: the Cloud Run service URL (or any placeholder for the spike).
4. **Authorization callback URL: `<base_url>/auth/callback`** — must match `GitHubProvider`'s `redirect_path` (default `/auth/callback`); production requires HTTPS (Cloud Run's `*.run.app` URL is HTTPS by default, so this is satisfied automatically).
5. Generate a client secret; store client ID + secret in GCP Secret Manager immediately, never in a local file that could get committed.

### curl-based objective proof of unauthenticated rejection (SC #2, direction 1)

[CITED: RFC 9728 §5.1 requirement + community-confirmed MCP client behavior, WebSearch fetched live 2026-09-26]

```bash
# Deployed spike URL from `gcloud run deploy` output
SPIKE_URL="https://vinn-oauth-spike-xxxxx-uw.a.run.app"

# 1. Confirm an unauthenticated POST is rejected with 401 and a WWW-Authenticate
#    header pointing at RFC 9728 protected-resource metadata -- this is the
#    scriptable, non-subjective proof D-06 direction 1 asks for.
curl -s -D - -o /dev/null -X POST "$SPIKE_URL/mcp" \
  -H 'Content-Type: application/json' \
  -d '{"jsonrpc":"2.0","method":"tools/list","id":1}' \
  | grep -i -E '^(HTTP|WWW-Authenticate)'

# Expected: `HTTP/1.1 401 Unauthorized` and a `WWW-Authenticate: Bearer
# resource_metadata="https://.../.well-known/oauth-protected-resource"` line.
# A bare network-level 403 (Cloud Run ingress) or a connection refusal would be
# the WRONG failure mode -- it would mean --allow-unauthenticated isn't
# actually applied, not that the auth gate is working as designed.

# 2. Confirm the pointed-to metadata document itself resolves (a broken pointer
#    is functionally the same failure as a missing header, just one layer deeper):
curl -s "$SPIKE_URL/.well-known/oauth-protected-resource" | python3 -m json.tool
```

Automate this as a pre-teardown checklist item for the spike, and re-run the identical script (with the real `idx-data` URL) as part of the real deploy's own acceptance check — this is the "template SC #3 repeats" CONTEXT.md D-06 describes.

### `gcloud` project/deploy sequence

[VERIFIED: gcloud syntax cross-checked against Cloud Run docs + Secret Manager docs, fetched live 2026-09-26]

```bash
# D-02/D-03: project creation
gcloud projects create vinn --name="VINN"
gcloud config set project vinn
gcloud services enable run.googleapis.com \
  secretmanager.googleapis.com \
  artifactregistry.googleapis.com \
  cloudbuild.googleapis.com

# Secrets (create once; --set-secrets references these by name below)
echo -n "$NEON_POOLED_DSN" | gcloud secrets create vinn-neon-dsn-pooled --data-file=-
echo -n "$GITHUB_OAUTH_CLIENT_SECRET" | gcloud secrets create vinn-github-oauth-secret --data-file=-
echo -n "$JWT_SIGNING_KEY" | gcloud secrets create vinn-jwt-signing-key --data-file=-
echo -n "$STORAGE_ENCRYPTION_KEY" | gcloud secrets create vinn-storage-encryption-key --data-file=-

# Deploy (real idx-data; identical shape for the vinn-oauth-spike stub)
gcloud run deploy idx-data \
  --source . \
  --region=us-west1 \
  --allow-unauthenticated \
  --min-instances=0 \
  --set-env-vars="IDX_MCP_TRANSPORT=http,IDX_GITHUB_OAUTH_CLIENT_ID=<non-secret-id>,IDX_CLOUD_RUN_BASE_URL=<filled-in-after-first-deploy-or-precomputed>" \
  --set-secrets="IDX_NEON_DSN_POOLED=vinn-neon-dsn-pooled:latest,IDX_GITHUB_OAUTH_CLIENT_SECRET=vinn-github-oauth-secret:latest,IDX_JWT_SIGNING_KEY=vinn-jwt-signing-key:latest,IDX_STORAGE_ENCRYPTION_KEY=vinn-storage-encryption-key:latest"
```

Note the **`--set-env-vars` vs `--set-secrets` distinction is the entire CLOUD-06 mechanism**: `--set-env-vars` bakes a literal string into the service's revision config (visible in `gcloud run services describe`, in Cloud Console, and per PITFALLS.md's own Security Mistakes table, to "anyone who uses the environment"); `--set-secrets` injects the secret's *current value* into the container's environment at start time, while the *service configuration itself* only ever records a reference (`secret-name:version`), never the plaintext. A reviewer or routine reading the Cloud Run service's config sees `vinn-neon-dsn-pooled:latest`, never the DSN itself. The GitHub OAuth **client ID** is not secret (it's a public identifier by GitHub's own design) and is fine as `--set-env-vars`; only the **client secret**, the DB password/DSN, the JWT signing key, and the storage encryption key need `--set-secrets`.

The Cloud Run service URL is only known after the first deploy — for `GitHubProvider(base_url=...)` and the GitHub OAuth App's callback URL, either (a) do a first deploy without auth wired to learn the URL, then a second deploy with `IDX_CLOUD_RUN_BASE_URL` set and the GitHub App's callback URL updated to match, or (b) pre-assign a custom domain/fixed URL pattern if Cloud Run's naming is deterministic enough in this project's case (`gcloud run services describe idx-data --format='value(status.url)'` after deploy 1 gives the exact string either way).

### Dockerfile

```dockerfile
FROM python:3.13-slim

COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev

COPY . .

ENV PYTHONUNBUFFERED=1

CMD ["uv", "run", "python", "-m", "mcp_servers.idx_data.server"]
```

[ASSUMED]: exact invocation (`python -m mcp_servers.idx_data.server` vs `uv run mcp_servers/idx_data/server.py`) depends on this repo's actual package layout/entry-point convention — verify against how the existing `.mcp.json` invokes it today and keep the two consistent, rather than inventing a third invocation style just for Docker.

**Do NOT hardcode `EXPOSE 8080`/`PORT=8080`** — Cloud Run injects `PORT` itself and the app must read it from the environment (already reflected in the Pattern 1 code example above); an `EXPOSE` directive is documentation-only in Docker and does not need to match Cloud Run's actual injected value, but the app's `port=int(os.environ["PORT"])` read is load-bearing.

### GitHub username allowlist (Claude's Discretion item — recommended default)

```python
# mcp_servers/idx_data/auth.py (continued)
from fastmcp.server.dependencies import get_access_token
from fastmcp.exceptions import ToolError

ALLOWED_GITHUB_LOGINS = frozenset({"Vegant12"})  # the operator's own GitHub username

def assert_operator() -> None:
    token = get_access_token()
    login = token.claims.get("login")
    if login not in ALLOWED_GITHUB_LOGINS:
        raise ToolError(f"GitHub user {login!r} is not authorized for this server")
```
Call `assert_operator()` at the top of each registered tool, or — more centrally — as FastMCP middleware if the version in use supports auth middleware hooks (verify at implementation time; not independently confirmed this session whether 4.0.x exposes a single-point-of-enforcement hook vs. requiring a per-tool call). [CITED: `get_access_token()`/`token.claims` pattern verified live from gofastmcp.com's own GitHubProvider example]. **Recommendation and rationale:** a plain GitHub OAuth App (as opposed to a GitHub App with org/team installation restrictions) has no built-in "only these users may authorize" setting — anyone who discovers the Cloud Run URL and knows it uses GitHub OAuth could complete the GitHub-side login with *their own* GitHub account and reach the tool-dispatch layer, at which point only this allowlist check stands between them and the data. Given this project's stated regulatory sensitivity (private corpus, OJK exposure risk per CLAUDE.md), the marginal cost of a five-line allowlist check is far lower than the cost of relying solely on "security through obscurity of the URL."

---

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|---------------|--------|
| `GitHubProvider`/`OAuthProxy` in-memory-only client state | `client_storage=` + `jwt_signing_key=` for persistent, encrypted state | fastmcp 4.0.0, 2026-08-31 | Directly load-bearing for this phase — `min-instances=0` makes persistence mandatory, not optional |
| FastMCP 3.x transport args on the `FastMCP()` constructor | Transport args (`host`, `port`, `transport`) moved to `mcp.run()` | Some point in the 3.x→4.x line (exact version not pinned this session) | Low practical impact for this repo since `server.py` never set constructor-level transport args, but confirms the Pattern 1 code example's `mcp.run(transport="http", host=, port=)` call shape is the current, not deprecated, form |

**Deprecated/outdated:**
- Google's own `deploy-remote-mcp-server` tutorial's `--no-allow-unauthenticated` + `--functional-type=mcp-server` default pattern — already correctly identified as the wrong shape for this project by STACK.md §0; this research's live fetch of that tutorial (2026-09-26) confirms it is still the documented Google default, i.e. this deviation must be made deliberately at deploy time (`--allow-unauthenticated`, no `--functional-type` flag needed for this project's use case) and not left to a copy-pasted tutorial command.

---

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | `py-key-value-aio`'s PostgreSQL store's exact import path is `key_value.aio.stores.postgresql.PostgresStore` with a `dsn=` kwarg | Pattern 2 code example | Low-medium — a wrong import/kwarg fails loudly at container startup (import error), not silently; verify against the installed package's actual source before writing the implementation task, cheap to fix if wrong |
| A2 | FastMCP 4.0.x exposes a middleware-level hook for the operator-allowlist check, in addition to per-tool calls | Code Examples, GitHub allowlist section | Low — worst case, the allowlist check is called at the top of each of the ~5 tool modules instead of centrally; more repetitive, not incorrect |
| A3 | The exact Docker `CMD` invocation style matches how `.mcp.json` already launches `server.py` today | Dockerfile section | Low — a wrong invocation fails at container start (loud), easy to fix by reading `.mcp.json`'s actual command before finalizing the Dockerfile |
| A4 | Public Claude-connector bug reports found via WebSearch (issue titles only) accurately describe currently-reproducible behavior, not already-fixed historical issues | Pitfall 4 | Low-medium — worst case, the planner budgets debugging time for a class of bug that's already been fixed upstream by the time this phase executes; harmless caution either way, but should not be treated as a certain blocker |

**If this table is empty:** N/A — see above.

---

## Open Questions

1. **Does the currently-installed FastMCP version in this repo (3.4.7) get upgraded as part of THIS phase, or does that upgrade need its own separate task/verification against the existing local-stdio test suite first?**
   - What we know: 3.4.7 lacks persistent client_storage entirely; 4.0.x has it but is a real major-version jump (per STACK.md's own v2.0 research) that "should be smoke-tested before deploying," not assumed backward-compatible.
   - What's unclear: whether the existing `mcp_servers/idx_data` local stdio test suite (if one exists) passes unchanged under 4.0.8, given `server.py`'s `_register_all()` deferred-import pattern and the lifespan contextmanager shape.
   - Recommendation: make the fastmcp upgrade + full local-stdio regression test its own first task in the plan, gated as a hard prerequisite before any Cloud Run/auth work begins — mirroring the same "spike first, before anything depends on it" discipline CONTEXT.md already applies to the OAuth pattern itself.

2. **Exact `py-key-value-aio` PostgreSQL store API (constructor kwargs, whether it auto-creates its table, whether it needs a separate schema/namespace from VINN's own application tables)** — not independently verified this session against the library's actual source.
   - What we know: the extra name is `postgresql`; the library exists on PyPI and is referenced by FastMCP's own official docs as a recommended backend choice.
   - What's unclear: the precise constructor signature and table-management behavior.
   - Recommendation: read the installed package's source (`uv add "py-key-value-aio[postgresql]"` then inspect) as the very first implementation step, before writing `client_storage.py` against assumed syntax.

3. **Whether FastMCP 4.0.x's `GitHubProvider` needs any additional constructor argument to restrict `required_scopes`/`allowed_scopes` narrowly** (e.g. GitHub's `read:user` scope only, no `repo` scope, since this server has no reason to act on GitHub on the operator's behalf) — the `allowed_scopes` param was seen in the GitHubProvider Configuration Parameters snippet in §1 but not deeply explored for this project's minimal-scope case.
   - Recommendation: set `allowed_scopes=["read:user"]` explicitly (the minimum needed to read `login`/`name`/`email` claims for the allowlist check) rather than accepting GitHub's default OAuth App scope grant, which can be broader than needed.

---

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| `gcloud` CLI | Project creation, deploy | Not verified this session (research subagent has no access to the target GCP account) | — | Operator confirms `gcloud --version` and `gcloud auth login` before plan execution begins |
| Docker (local build/test before `gcloud run deploy --source .`) | Optional local Dockerfile validation | Not verified this session | — | `--source .` performs the build remotely via Cloud Build; a local Docker install is a nice-to-have for faster iteration, not a hard requirement |
| GitHub account with OAuth App creation permission | GitHub OAuth App setup | Operator already has a working GitHub account (existing repo owner, per gitStatus) | — | None needed — this is already proven infrastructure for this project |

**Missing dependencies with no fallback:** None identified — `gcloud` CLI absence would block the entire phase, but this is a standard, easily-installed tool the operator can confirm in the plan's first task rather than a genuine environment risk.

---

## Validation Architecture

*(Included per default — `workflow.nyquist_validation` not found as explicitly `false` in `.planning/config.json`; verify this at plan time if the key has since been added.)*

### Test Framework

| Property | Value |
|----------|-------|
| Framework | pytest (existing project convention) |
| Config file | existing `pyproject.toml`/`pytest.ini` (not independently re-read this session; assume unchanged from prior phases) |
| Quick run command | `uv run pytest mcp_servers/idx_data/ -x` |
| Full suite command | `uv run pytest -x` |

### Phase Requirements → Test Map

| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| CLOUD-01 | idx-data serves streamable HTTP on Cloud Run with min-instances=0 | smoke (live deploy) | `curl` against deployed `.../mcp` after auth (see §5) | ❌ Wave 0 — no existing Cloud Run smoke-test script |
| CLOUD-02 | Unauthenticated call rejected at the app layer | scripted smoke | the curl recipe in §5, wrapped in a shell script under a `scripts/` or test-adjacent location | ❌ Wave 0 |
| CLOUD-03 | Real Claude client completes OAuth + calls a read tool | manual-only, justified | operator performs the connector-add flow live; no automated Claude-client exists to script this | — (manual by nature) |
| CLOUD-06 | No secret appears in a plaintext cloud-env-var | scripted check | `gcloud run services describe idx-data --format=json \| jq '.spec.template.spec.containers[0].env'` and assert every sensitive field is a `valueFrom.secretKeyRef`, never a literal `value` | ❌ Wave 0 |
| CLOUD-07 | Daily pipeline completes with Cloud Run down | live/manual, per CONTEXT.md D-08 | `daily_engine.py`'s existing `run_log` row check, scaled-to-zero Cloud Run during the window | — (already fully specified by CONTEXT.md, no new test framework needed) |

### Sampling Rate

- **Per task commit:** local stdio regression (`uv run pytest mcp_servers/idx_data/`) after the fastmcp upgrade and after any `auth.py`/`client_storage.py` addition.
- **Per wave merge:** full curl-based smoke script against whichever Cloud Run service (spike or real) is currently deployed.
- **Phase gate:** all five success criteria observed live, not just code-reviewed — consistent with this project's own established evidence bar (STATE.md: "live-observed proof over architectural inference").

### Wave 0 Gaps

- [ ] `scripts/verify_oauth_gate.sh` (or equivalent) — the curl-based 401/WWW-Authenticate check from §5, scriptable and reusable across the spike and the real deploy
- [ ] `scripts/verify_no_plaintext_secrets.sh` — the `gcloud run services describe` + `jq` check for CLOUD-06
- [ ] fastmcp upgrade regression test run (not a new file — re-running the existing suite is the gap-closer here)

---

## Security Domain

*(Included per default — no explicit `security_enforcement: false` found in `.planning/config.json` this session; verify at plan time.)*

### Applicable ASVS Categories

| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2 Authentication | yes | FastMCP `GitHubProvider` (OAuth 2.1 + PKCE), never a hand-rolled bearer scheme |
| V3 Session Management | yes | OAuth token lifecycle managed by `OAuthProxy`; persistent, encrypted `client_storage` (this phase's key new control) |
| V4 Access Control | yes | Operator-GitHub-username allowlist inside tool handlers (§7) — the one piece of access control this phase must add itself, since a plain GitHub OAuth App has no upstream equivalent |
| V5 Input Validation | yes (unchanged) | Existing bound-parameter SQL discipline in `mcp_servers/idx_data/db.py` — this phase does not touch tool logic, only transport/auth |
| V6 Cryptography | yes | `Fernet` symmetric encryption for OAuth client storage at rest — never hand-rolled |

### Known Threat Patterns for this stack

| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| Unauthorized GitHub account completes OAuth and reaches tool dispatch | Elevation of Privilege | Operator-username allowlist check (§7) inside every tool handler |
| Secret (DB DSN, OAuth client secret, JWT signing key) exposed via `gcloud run services describe` or Cloud Console | Information Disclosure | `--set-secrets`, never `--set-env-vars`, for every sensitive value (§4) |
| OAuth client_storage state lost on cold start, silently degrading to a weaker/broken auth posture rather than failing loudly | Denial of Service (of the legitimate operator) / potential Tampering if it masks a real config error | Persistent Postgres-backed `client_storage`, verified with a deliberate second-cold-start test, not just a same-session smoke test |
| A connector granted broader tool access than intended (write tools accidentally exposed) | Elevation of Privilege | This phase only deploys `idx-data` (read-only); confirm no `idx-journal` tools are importable/reachable from this server's `_register_all()` — already true today, verify it stays true |

---

## Sources

### Primary (HIGH confidence)
- gofastmcp.com/llms-full.txt (via ctx7 CLI fallback for `/websites/gofastmcp`) — `GitHubProvider` constructor args, `OAuthProxy` production `client_storage`/`jwt_signing_key` config, `mcp.run(transport=, host=, port=)` signature, backend-selection guidance, `get_access_token()`/`token.claims` pattern — fetched live 2026-09-26
- PyPI JSON API — `fastmcp` version history (installed: 3.4.7 uploaded 2026-08-10; latest: 4.0.10) — fetched live 2026-09-26
- gofastmcp.com/changelog — version-dated entries for 4.0.0 (2026-08-31, EdDSA/KeyValueResponseCacheStore), 4.0.4/4.0.6/4.0.8 (2026-09), 3.4.7 (2026-08-10) — fetched live 2026-09-26
- docs.cloud.google.com/run/docs/tutorials/deploy-remote-mcp-server — Dockerfile pattern, `--functional-type=mcp-server`/`--no-allow-unauthenticated` default (confirmed still the tutorial's default, and confirmed as the wrong shape for this project per STACK.md §0) — fetched live 2026-09-26
- Existing project files: `mcp_servers/idx_data/server.py`, `mcp_servers/idx_data/db.py`, `engine/config.py` — read directly this session, confirming no engine write path routes through either MCP server (the CLOUD-07 architectural premise)

### Secondary (MEDIUM confidence)
- WebSearch, cross-referenced: `gcloud run deploy --set-secrets` syntax (multiple sources agreeing: env-var-name=secret-name:version format, comma-delimited for multiple secrets)
- WebSearch: Cloud Run `PORT` env var injection behavior, `--source .` build-from-Dockerfile flow
- WebSearch: Claude custom-connector setup flow (Settings → Connectors → Add custom connector, OAuth Client ID/Secret optional advanced fields; "Claude connects from Anthropic's cloud infrastructure, not the operator's device")
- WebSearch: RFC 9728 §5.1's `WWW-Authenticate` + `resource_metadata` requirement for MCP 401 responses, corroborated by a Zuplo troubleshooting article and multiple GitHub issue threads describing the expected vs. broken shape
- WebSearch: `py-key-value-aio` PyPI/GitHub pages confirming existence and a documented `postgresql` extra — package's own source was not independently fetched this session (see Assumption A1/Open Question 2)

### Tertiary (LOW confidence)
- WebSearch: existence of open GitHub issues against `anthropics/claude-ai-mcp` describing OAuth-completes-but-tools-don't-surface and missing-Authorization-header failure modes — issue titles/numbers retrieved, individual issue bodies not fetched; flagged in Pitfall 4 as a diagnostic aid, not a confirmed current blocker

---

## Metadata

**Confidence breakdown:**
- Standard stack (fastmcp version requirement, py-key-value-aio choice): HIGH on the version-gap finding (directly verified via PyPI + changelog), MEDIUM on py-key-value-aio's exact API (existence confirmed, constructor signature not independently verified)
- Architecture (transport branch, secret wiring, GitHub OAuth App setup): HIGH — all directly sourced from live-fetched official docs or cross-verified gcloud syntax
- Pitfalls: MEDIUM-HIGH — Pitfall 1/2/3 are direct logical consequences of verified facts; Pitfall 4 is MEDIUM (issue-tracker existence, not reproduced firsthand)

**Research date:** 2026-09-26
**Valid until:** ~30 days for the gcloud/GitHub OAuth mechanics (stable, mature APIs); ~7-14 days for the fastmcp version-specific claims given the project's own STACK.md note that FastMCP is on an active, fast-moving release train (four point releases in September 2026 alone) — re-verify the installed vs. latest version gap immediately before implementation if more than two weeks elapse between this research and plan execution.
