# Stack Research — v2.0 Additions

**Domain:** Cloud migration + remote-MCP OAuth + managed Postgres + atomic remote git writes + mobile push + deterministic technical-analysis pattern detection, for an already-shipped single-user IDX equity research system (VINN v1.0)
**Researched:** 2026-09-12
**Confidence:** HIGH on library/API existence and pricing (PyPI/GitHub API/official docs fetched live); MEDIUM on a few Cloud Run/FastMCP interaction details that could not be verified against a rendered page (JS-only doc pages returned nav-only content to the fetch tool); LOW/flagged explicitly where noted (ntfy iOS push delivery mechanism, exact `createCommitOnBranch` file-count limit)

This document covers **only the five v2.0 capability additions**. It does not re-litigate v1.0's stack (Python 3.13, FastMCP, plain Postgres, curl_cffi, TA-Lib, lxml, git-backed state) — see `.planning/milestones/v1.0-research/STACK.md`, which remains authoritative background and is not contradicted here.

---

## 0. Read this first — the one finding that changes the Cloud Run design

Google's own "deploy a remote MCP server to Cloud Run" tutorial defaults to **`--no-allow-unauthenticated`** and gates access with Cloud Run IAM (Invoker role) or Identity-Aware Proxy — a machine-to-machine pattern where the *caller* holds a GCP identity. **That is the wrong shape for this project.** Claude's mobile/desktop client authenticates as a custom OAuth connector; it has no GCP service account and cannot satisfy a Cloud Run IAM check. The correct architecture is the inverse of the tutorial's default: deploy Cloud Run **`--allow-unauthenticated`** at the ingress level, and let **FastMCP's own auth layer** (`GitHubProvider`/`OAuthProxy`) be the sole gatekeeper at the application layer. Confidence: MEDIUM-HIGH — this is architectural reasoning from two independently-confirmed facts (Cloud Run's tutorial default, and the documented requirement that custom-connector MCP servers be "publicly internet-reachable — no VPN, no firewall allowlist" per v1.0 research's Claude connector findings), not a single directly-fetched source stating the conclusion. Validate this as the first task of the Cloud Run phase, with a throwaway deploy.

---

## 1. Remote MCP on Cloud Run with OAuth

### 1.1 FastMCP version and what changed since v1.0's research

**Confidence: HIGH** (PyPI JSON API, fetched live 2026-09-12).

FastMCP has moved from **3.4.5** (v1.0's research date, 2026-07-27) to **4.0.3** (released 2026-09-04). This is a real major-version bump, not a patch train continuation:

- Protocol negotiation now targets MCP spec `2026-07-28` with backward compatibility for older clients.
- Server-initiated sampling/roots removed; "3.x-era compatibility shims" removed.
- New `UserSession`/`SessionId` primitives for stateless MCP apps — directly relevant here since v2.0's `idx-journal` becomes stateless (GraphQL commits, no local clone).
- `fastmcp-remote` (introduced 3.4.0) bridges stdio-only hosts to HTTP-hosted servers — not needed for this project's HTTP-native deployment, but worth knowing it exists.
- v3.4.3 hardened streamable-HTTP: Host/Origin validation before session handling, to block DNS rebinding against localhost-bound servers — relevant defense-in-depth for a publicly reachable Cloud Run service.
- Auth provider interfaces (`GitHubProvider`, `RemoteAuthProvider`, `OAuthProxy`, `JWTVerifier`, `MultiAuth`, `StaticTokenVerifier`) were **not** among the removed 3.x shims; multiple secondary sources describe FastMCP 3.x servers upgrading to 4.x "without code changes" for the common cases. Treat the auth-provider API surface as stable across this bump, but pin and smoke-test before deploying.

**Recommendation: `fastmcp>=4.0.3`.** Do not stay on 3.4.5 — the two MCP servers are being redeployed anyway for this milestone, so there's no upgrade-avoidance benefit to staying behind, and 4.x is where the stateless-session primitives that fit the new stateless-Cloud-Run design actually live.

### 1.2 OAuth: use FastMCP's built-in `GitHubProvider`, not a third-party IdP

**Confidence: HIGH** on the API's existence and shape (fetched from gofastmcp.com); MEDIUM on the exact FastMCP version it first shipped in (changelog search did not surface an exact version number, but it predates 3.x per multiple sources describing a 2.x→3.x config change to it).

The question the milestone context poses is "what identity provider options exist that are free or near-free for a single user." The honest answer is **you already have one, and it's the correct choice for this exact project**: GitHub. VINN is already GitHub-centric — the repo *is* the state, the journal already commits to GitHub, the operator already has a GitHub account. FastMCP ships a purpose-built provider for exactly this:

```python
from fastmcp import FastMCP
from fastmcp.server.auth.providers.github import GitHubProvider

auth = GitHubProvider(
    client_id="...",       # from a free GitHub OAuth App, Settings → Developer settings
    client_secret="...",
    base_url="https://idx-data-xxxx.run.app",
)
mcp = FastMCP(name="idx-data", auth=auth)
```

Mechanically, `GitHubProvider` is FastMCP's `OAuthProxy` pre-configured for GitHub: GitHub does not support Dynamic Client Registration (DCR), which is what MCP clients (including Claude's custom connectors) expect to speak. `OAuthProxy` is the bridge — it presents a DCR-compliant façade to the MCP client while holding one fixed, pre-registered GitHub OAuth App's credentials upstream. Concretely: register one free GitHub OAuth App per MCP server (idx-data, idx-journal), point its callback at the Cloud Run URL, and the operator authorizes with their own GitHub account once per client (Claude mobile, Claude desktop) — no external IdP, no per-MAU billing, no infrastructure beyond what already exists.

**Alternatives that exist but are the wrong choice here, and why:**

| Option | Free tier | Why not the first choice |
|---|---|---|
| **WorkOS AuthKit** | Free for first 1M MAU, then $2,500/mo/million (verified live 2026-09-12) | Free tier is generously sized for a single user, but it's a new external account/dependency solving a problem GitHub already solves for free, with zero marginal benefit at n=1 user. `RemoteAuthProvider` (the FastMCP class built for DCR-native IdPs like this) is the right shape *if* you ever need SSO/enterprise features — you don't. |
| **Descope** | Has a free tier (not independently priced-verified this session) | Same reasoning as WorkOS — DCR-native, built for multi-tenant SaaS auth, overkill for one operator. |
| **`StaticTokenVerifier` / plain JWT bearer** | Free (no external service at all) | This is what a *custom connector* specifically cannot use — Claude's custom-connector protocol requires OAuth, not a static bearer header (confirmed in v1.0 research from `support.claude.com`'s custom-connector docs). FastMCP's own docs explicitly warn `StaticTokenVerifier` stores tokens in plaintext and is not for production/public exposure — appropriate only for the `.mcp.json` local-network path v1.0 already used, not the new publicly-reachable Cloud Run deployment. |

**Recommendation:** `GitHubProvider` for both `idx-data` and `idx-journal`. Keep the read/write split from v1.0 (Phase 8) — this is precisely why v1.0's research flagged that "connectors are included in a routine by default and Claude can use every tool including writes without asking." A GitHub-authenticated connector still authorizes at the *server* level, not per-tool, so the read/write server boundary remains the only enforcement point; do not conflate "OAuth is configured" with "writes are gated."

### 1.3 Cloud Run configuration specifics

**Confidence: HIGH** on the numeric limits (official docs, fetched live); MEDIUM on session-affinity/streamable-HTTP interaction specifics (the official remote-MCP tutorial page returned deployment mechanics but not performance-tuning guidance to the fetch tool).

- **Request timeout:** default 300s (5 min), configurable up to **3600s (60 min)**. An MCP tool call inside a chat session is not a single multi-minute request in the common case, so the default is very likely sufficient; raise it only if a specific tool (e.g., a slow screener pass) needs it.
- **Session affinity:** Cloud Run supports a best-effort sticky-session cookie (30-day TTL) that routes repeat calls from one client to the same revision instance, but affinity breaks if that instance is recycled, hits max concurrency, or hits max CPU. **This project should not need it.** The entire point of moving `idx-journal`'s CAS to GitHub GraphQL `createCommitOnBranch` is to remove per-instance disk state; with no local clone and no in-memory lock, any instance can correctly answer any request, so statelessness — not sticky routing — is the actual reliability mechanism. Treat a session-affinity requirement appearing in testing as a signal that some other piece of state leaked onto the instance, not as a configuration gap to patch over.
- **Min instances / cold start:** **do not set `min-instances` ≥ 1.** A search for realistic pricing found a always-allocated 1 vCPU / 0.5 GB instance runs roughly **$50/month in Tier 1 regions** — that is the entire infra budget for one always-on container, before Neon, before anything else. `min-instances=0` (scale-to-zero) is the only configuration compatible with the stated budget. The cost is a 2–5 second cold start on the first tool call of a session, which v1.0's own research already judged acceptable for an EOD system, and which is unchanged in 2026.
- **Free tier, reconfirmed 2026-09-12:** 180,000 vCPU-seconds + 360,000 GiB-seconds + 2,000,000 requests/month on request-based billing (240k vCPU-s / 450k GiB-s on instance-based billing), unchanged from v1.0's research. Two scale-to-zero MCP servers answering a single operator's occasional tool calls will not come close to this ceiling.
- **Ingress:** deploy `--allow-unauthenticated` (see §0) and rely on `GitHubProvider` for the actual gate. This directly contradicts the Cloud Run remote-MCP tutorial's own default and must be a deliberate, documented deviation, not an oversight.

---

## 2. Managed Postgres — Neon

### 2.1 Free-tier limits, reconfirmed for 2026-09-12

**Confidence: HIGH** (multiple pricing-aggregator sources agree, consistent with Neon's own pricing page cited in v1.0 research; note Neon doubled the free compute allowance in October 2025 from 50 to 100 CU-hours, so the free tier is *more* generous now than at v1.0's research date, not less).

- **Storage:** 0.5 GB per project.
- **Compute:** 100 CU-hours/month (up from 50 CU-h as of Oct 2025), auto-scaling to 2 CU, scale-to-zero after 5 minutes of inactivity.
- **Projects/branches:** up to 100 projects, 10 branches/project — irrelevant at this scale but notably not a binding constraint.
- **Egress:** 5 GB/month.
- **Hard-stop behavior, unchanged from v1.0's finding:** exceeding any monthly limit **suspends compute until the next billing cycle** — a cliff, not a throttle. Design for headroom, not the limit's edge.
- The Free plan remains a **permanent tier**, not a trial — confirmed independently by two more sources than v1.0's research had.

### 2.2 Does v2.0's data fit?

v1.0's research already sized the base workload at well under 500 MB with typed (not universe-wide JSONB) indicator columns and a watchlist-scoped indicator table (~15 MB at 40 tickers). v2.0 adds:

- **Four tiers of technical-analysis output** (market structure, patterns, divergence, synthesis) — but these are computed **for the existing book (a handful of tickers)** at daily cadence, plus the **screener pass runs weekly across ~963 tickers but at zero-token, compute-only ranking** — meaning its intermediate outputs (liquidity, fundamental ratios, TA setup scores) are the kind of small, typed, per-ticker-per-week rows that stayed cheap in v1.0's sizing table, not a new universe-wide daily OHLCV/indicator table. Estimate: low tens of MB added even generously.
- **`fundamental_ratios`** already exists (Phase 999.1) and is small (per-ticker, per-quarter).
- **New reflection-agent output (`policy/lessons.md`)** lives in git, not Postgres — zero DB impact.

**Verdict: the 0.5 GB free tier plausibly still fits v2.0**, provided the discipline v1.0 established (typed columns over JSONB, watchlist/screener-shortlist scope rather than universe-wide storage) is maintained for the new tables. This is a "plausibly fits, verify once schema is written" call, not a certainty — flag it as a concrete phase-verification checkpoint rather than assuming it silently.

### 2.3 Realistic paid-tier cost if the free tier binds

**Confidence: HIGH**, consistent with and reconfirming v1.0's research.

**Neon Launch** (pay-as-you-go, no monthly minimum): $0.106/CU-hour + $0.35/GB-month storage + 500 GB egress included. v1.0's research estimated $2–4/month for the base workload; v2.0's modest additions do not change this order of magnitude. This stays inside the $50/month total-infra ceiling with enormous headroom even stacked against Cloud Run's near-zero cost and the free identity provider.

### 2.4 Migration mechanics: local Docker Postgres → Neon

**Confidence: HIGH** (Neon's own migration docs, fetched live).

Two documented paths, and the choice matters for this project's specific constraint (a `launchd`-scheduled ETL that must keep writing to *some* Postgres throughout the cutover):

1. **`pg_dump` / `pg_restore`** — the simple path, appropriate given downtime is acceptable (the operator can pause the nightly `launchd` job for one cutover night). Neon's docs explicitly warn: **use the unpooled/direct connection string for `pg_dump`, not the pooled `-pooler` one** — `pg_dump` relies on session-level consistency that PgBouncer transaction-mode pooling does not provide.
2. **Logical replication** — Neon supports being a logical-replication *subscriber* from an external Postgres (including a local Docker instance), enabling a near-zero-downtime cutover: replicate continuously, then flip the application's connection string once caught up. This requires the destination tables to already exist with matching names/columns (create schema first via `pg_dump --schema-only` + `pg_restore`, then start replication). **Recommended given this project's existing discipline around resumability and idempotent operations** (`(source, run_key)` keys already exist in `etl_run_log`) — a `pg_dump`/`pg_restore` cutover is simpler to execute correctly for a single-operator system and is the pragmatic default; logical replication is the fallback if the cutover window turns out to be more disruptive than expected (e.g. if it collides with the fixed 17:15/20:00/22:00 WIB schedule and can't be paused).

### 2.5 Connection pooling: Cloud Run → Neon

**Confidence: HIGH** (Neon's own connection-method docs, fetched live).

Neon's pooled endpoint (hostname with `-pooler` suffix) runs **PgBouncer in transaction mode in front of every database**, with `max_client_conn` = 10,000 — this is Neon's own infrastructure, not something the project provisions. **Use the pooled connection string from both MCP servers**, connected via plain `psycopg[binary,pool]` (v1.0's existing dependency, unchanged) using `psycopg_pool.ConnectionPool` exactly as v1.0's research already specified. **No separate pgbouncer deployment is needed** — that would be redundant infrastructure duplicating what Neon already runs. Reserve the *unpooled* connection string for the one-time `pg_dump`/schema-setup step and any future `CREATE INDEX CONCURRENTLY` or `LISTEN`/`NOTIFY` need, per Neon's own guidance; the MCP services' everyday read/write query traffic is exactly the "serverless, connection-per-request" pattern the pooled endpoint exists for.

---

## 3. GitHub GraphQL `createCommitOnBranch` — the journal's new CAS mechanism

### 3.1 Why this is resurrected, not new invention

Per `PROJECT.md`'s Key Decisions table, this design was **already worked out and shelved in v1.0** when Phase 2's Spike 1 made a local machine the viable host (making `flock` + a real clone sufficient). v2.0's Cloud Run migration removes durable per-instance disk, so the shelved design comes back. This section verifies it against 2026-09-12 documentation rather than re-deriving it.

### 3.2 Mutation shape, confirmed from a working community example plus the GitHub changelog

**Confidence: MEDIUM-HIGH.** The canonical GraphQL reference pages (`docs.github.com/en/graphql/reference/...`) render via client-side JavaScript and returned only navigation-shell content to this session's fetch tooling on every attempt (input-objects page, mutations page, and the Enterprise-Server mirror all failed the same way) — flagging this explicitly rather than asserting the schema from memory. The shape below is corroborated by (a) a real working mutation example quoted verbatim in a live GitHub Community Discussion, (b) an independent third-party technical writeup (DeepWiki analysis of a production GitHub Action that wraps this exact mutation), and (c) the 2021 GitHub changelog announcement — three independent sources agreeing on the same shape is why this is MEDIUM-HIGH rather than LOW.

```graphql
mutation($input: CreateCommitOnBranchInput!) {
  createCommitOnBranch(input: $input) {
    commit { oid url }
  }
}
```

```json
{
  "input": {
    "branch": {
      "repositoryNameWithOwner": "owner/vinn",
      "branchName": "main"
    },
    "message": { "headline": "thesis: BBCA conviction 4→3, prediction recorded" },
    "fileChanges": {
      "additions": [
        { "path": "positions/BBCA.md",         "contents": "<base64>" },
        { "path": "ledger/predictions.jsonl",  "contents": "<base64, full new file content>" },
        { "path": "ledger/events.jsonl",       "contents": "<base64, full new file content>" }
      ]
    },
    "expectedHeadOid": "the current main HEAD sha, e.g. from a prior GraphQL read"
  }
}
```

Key confirmed facts:
- **`fileChanges.additions` and `.deletions` are arrays.** This directly answers the milestone's critical question: **yes, multiple files commit atomically in one mutation call.** `commit_decision()`'s three-file write (thesis + event row + prediction row) maps onto exactly one `additions` array with three entries — one GraphQL call, one commit, or the whole mutation fails and nothing is written. This is a strict improvement over v1.0's local-clone approach in one respect: atomicity is now enforced by GitHub's server, not by an advisory `flock` the caller must remember to take.
- **File contents must be base64-encoded** — confirmed directly from the working example (`"contents": "SGVsbG8gV29ybGQ="` decodes to `"Hello World"`). Append-only files like `ledger/predictions.jsonl` require sending the **full new file content**, not a diff/patch — the mutation replaces file contents wholesale, it does not append.
- **`expectedHeadOid` is the optimistic-concurrency token.** It must equal the branch's actual current head SHA at commit time. On mismatch, the mutation **fails outright** rather than silently rebasing or merging — multiple sources describe this surfacing as a stale-OID error requiring the caller to re-fetch the current head and retry, which is precisely the CAS semantics the journal's design already assumes (`JRNL-02`/`JRNL-04`'s existing tests assert "concurrent writer fails loudly," not "writes silently reorder"). Implement retry-with-refetch, not retry-with-same-oid.
- **Commits are automatically GPG-signed and shown as "Verified"** in GitHub's UI — a byproduct of using this API rather than a raw git push, and a mild upgrade over v1.0's unsigned local commits.

### 3.3 Auth requirements

**Confidence: MEDIUM** — GitHub's docs are consistent that both a fine-grained PAT (with repository **Contents: Read and write** permission scoped to just the VINN repo) and a GitHub App installation token will work; GitHub's own general guidance recommends Apps for "long-lived integrations," but for a single-operator, single-repo system, a **fine-grained PAT scoped to one repository with only Contents read/write** is simpler to provision and rotate, and is the pragmatic choice here — a GitHub App adds an installation/webhook surface this project has no other use for. Store it the same way v1.0 already stores IDX/Neon credentials (Secret Manager on Cloud Run), never as a Cloud-Run environment variable, since v1.0's own research already flagged that "cloud-environment variables are visible to anyone who uses the environment."

### 3.4 Size/rate limits

**Confidence: MEDIUM.** GitHub's official GraphQL resource-limitations page (fetched live) states: **mutations cost a flat 5 points each**, against a budget of **5,000 points/hour** for an authenticated user (10,000/hour for Enterprise Cloud) and a hard **2,000 points/minute** secondary cap. At one journal-write mutation per thesis change (a handful per week, not per day, per this project's own stated behavioral premise of staying mostly silent), this is not a meaningful constraint — a single daily commit consumes 0.1% of the hourly budget. **No official, explicitly-documented limit on file count or payload bytes per `createCommitOnBranch` call was found** in the sources reachable this session; a third-party project (`github/gh-aw`) validates against a self-imposed 100-file default in its own wrapper code, which is that project's own safety margin, not a GitHub API limit. Given VINN's actual write shape (2–3 small text files per commit), this is nowhere near any plausible limit either way — flagged as an open item only for completeness, not as a design risk.

### 3.5 Libraries: none exist, use raw `httpx`

**Confidence: HIGH.** Neither `PyGithub` nor `github3.py` — the two mainstream Python GitHub clients — wrap GraphQL mutations; both are REST-v3-focused. No search surfaced a maintained Python wrapper specifically for `createCommitOnBranch`. **Recommendation: a single-purpose `httpx.post("https://api.github.com/graphql", json={"query": ..., "variables": ...}, headers={"Authorization": f"Bearer {token}"})` call**, using `httpx` (already a v1.0 dependency for non-Cloudflare sources) rather than adding a new GraphQL client library for one mutation. This is a case where "write it yourself" is the correct, not merely acceptable, answer — the mutation is small and stable, and a bespoke wrapper of ~30–50 lines in `engine/journal/cas.py` (replacing the `flock`-based implementation, not the file it lives in) is easier to test and reason about than a general-purpose GraphQL client dependency.

---

## 4. Mobile push notifications

### 4.1 Comparison

**Confidence: MEDIUM-HIGH on setup mechanics (official docs for each service); MEDIUM on ntfy's exact iOS delivery mechanism specifically (see caveat below — a key source was blocked from direct fetch, so this is triangulated rather than directly quoted).**

| Option | Cost | App install | Deep link support | Reliability notes |
|---|---|---|---|---|
| **ntfy (hosted `ntfy.sh`)** | Free | Free official iOS app (App Store) | `Click`/`X-Click` header — any URL, opens browser or a registered URI-scheme app | Official iOS app is APNs-backed for the hosted service. A documented "instant push workaround" (an upstream relay forwarding poll requests) applies specifically to **self-hosting your own ntfy server** — the iOS app's background-wake mechanism for self-hosted instances needs a relay because Apple restricts background HTTP long-polling; this does not apply when publishing to the free `ntfy.sh` service directly. **This distinction could not be independently confirmed from a primary source this session** (the most specific writeup 403'd on fetch) — triangulated from the official docs describing the workaround as a self-hosting concern plus general knowledge that App-Store-distributed apps must use APNs for background delivery. Treat as MEDIUM confidence and validate end-to-end (one real test notification) before depending on it for DELIV-02. |
| **Pushover** | $4.99 one-time iOS app purchase (after 30-day trial), free API/account otherwise | Paid app, one-time | `url` + `url_title` POST parameters, deep link shown as a tappable button | Long-established, purpose-built for exactly this use case (script → phone push); no subscription |
| **Telegram bot** | Free (Bot API is part of the free Telegram platform) | Free, and the operator very plausibly already has Telegram installed | `InlineKeyboardButton` with a `url` field on `sendMessage`, or `tg://` deep links | Delivered over Telegram's own infrastructure; effectively zero incremental cost since a bot is just a `POST` call, no bot "runtime" to host |

**Recommendation:** Given VINN's cost discipline and single-user scope, **ntfy hosted at `ntfy.sh`** is the primary recommendation — free, one small free app install, and the notification body/deep-link mechanism (`Click` header for the URL, `Title`/`Message` body, `Priority` for urgency) maps directly onto DELIV-01/02's existing quiet-day/action-day body split. **Telegram bot is the credible fallback** if ntfy's iOS delivery proves unreliable in practice (zero cost, zero new app install if Telegram is already present, and its delivery infrastructure has no comparable self-host/hosted distinction to get wrong). Pushover is a fine third option but the one-time paid app is a needless cost when two free options exist and neither has been ruled out. **Do not build DELIV-02/03's mobile half on an unverified assumption about ntfy's iOS reliability — the first task should be a real test notification from a real scheduled job to a real installed app**, exactly the discipline v1.0 already applied to `alerter` and to the MCP-in-routine spike.

### 4.2 What was explicitly not chosen, and why

- **APNs direct** — requires an Apple Developer Program membership ($99/year), a full push-certificate/token pipeline, and functionally reinvents what ntfy/Pushover/Telegram already operate as a service. Disqualified on cost and complexity for a single user.
- **Email-to-push** (e.g., an email triggering a Shortcuts automation) — adds a dependency on Apple's Shortcuts automation reliability and Mail push timing, neither of which is designed for this and both of which are less deterministic than a purpose-built push API. Not recommended.
- **Apprise** (a Python library unifying ~80 notification backends including ntfy, Pushover, and Telegram behind one API) surfaced during research and is worth naming: if the eventual choice turns out to need swapping between two of the above services during testing, `apprise` removes the need to hand-write each service's HTTP call. For a single, already-decided target service, a direct `httpx` call (consistent with §3.5's reasoning) is simpler and avoids an extra dependency — reach for `apprise` only if the notification target ends up needing to be configurable across more than one backend.

---

## 5. Deterministic technical-analysis pattern detection

### 5.1 The honest answer: mostly write it yourself

**Confidence: HIGH on the maintenance-status findings (live GitHub API queries); this is the section where the "be skeptical" instruction in the question is most directly answered by evidence, not assumption.**

Two candidate "chart pattern recognition" Python libraries surfaced repeatedly in search results, and both fail a maintenance check:

| Library | Patterns claimed | Stars | `pushed_at` (last real commit) | Verdict |
|---|---|---|---|---|
| `PatternPy` (keithorange) | H&S, double top/bottom, triangles, wedges, channels, S/R | 479 | **2024-02-27** | Dead for 2.5 years. `updated_at` shows recent activity but that reflects stars/forks, not commits — `pushed_at` is the real signal and it hasn't moved. No published license (GitHub reports `NOASSERTION`). |
| `chart_patterns` (zeta-zetra) | Doubles, flag, H&S/inverse H&S, triangles, pennant | 121 | **2024-07-08** | Same pattern: stale since mid-2024, no license found in the repo metadata. |

Neither is disqualified for being *wrong*, necessarily — but both are unmaintained (no commits in 2+ years, against a project whose engineering culture explicitly demands `ENGINE_VER`-stamped, golden-tested, CI-replayed compute) and neither publishes a license clear enough to depend on with confidence. **Recommendation: do not add either as a dependency.** Use their READMEs only as one more cross-reference for algorithm shape (e.g., PatternPy's stated approach of rolling-window pivot comparison for H&S) alongside the actual authoritative source for pattern definitions: **Thomas Bulkowski's *Encyclopedia of Chart Patterns*** (2nd ed., Wiley) — the standard, citable, algorithmically-precise reference for exact validation criteria (e.g., head-and-shoulders: three peaks with the center highest, roughly symmetric shoulders, a "neckline" drawn through the two troughs, confirmed on a neckline break with above-average volume) that a from-scratch implementation can be tested against. This is a book citation, not a library — appropriate given the milestone's own framing ("if the honest answer is write it yourself, here are the published algorithmic definitions").

### 5.2 Market structure (BOS/CHoCH): a maintained reference implementation exists, but the same "write it yourself" logic still applies

**Confidence: HIGH on the library's maintenance status (live GitHub API); MEDIUM-HIGH on the recommendation itself, which is a judgment call informed by this project's own stated engineering doctrine rather than a pure library-quality finding.**

`smartmoneyconcepts` (PyPI: `smartmoneyconcepts`, GitHub: `joshyattridge/smart-money-concepts`) is a genuinely different case from §5.1's two dead repos:

- **1,992 stars, 850 forks, MIT license, `tests/` directory present, real commits through 2026-04-03** (most recently a divide-by-zero fix and an 80x performance vectorization of `previous_high_low` — the kind of ordinary maintenance activity that indicates a live project, not a snapshot).
- Provides `swing_highs_lows` (a fractal-style pivot detector parameterized by `swing_length`, directly analogous to VINN's existing Williams-fractal `pivot_high`/`pivot_low` at k=2), `bos_choch` (consumes the swing dataframe to emit break-of-structure/change-of-character events), plus `fvg`, `ob` (order blocks), `liquidity`, `previous_high_low`, `sessions`, and `retracements`.
- `bos_choch` is deterministic given its swing input and `swing_length` parameter — there is no fuzzy matching or ML in this library's approach, which is the correct category of tool for this project's determinism requirement.

**Despite this, the recommendation is still to hand-write BOS/CHoCH/market-structure logic in `engine/compute/`, using this library only as a reference/cross-validation tool, not a runtime dependency.** Reasoning, not just caution:
1. **VINN already computes Williams-fractal `pivot_high`/`pivot_low` at k=2** (Phase 4). Market-structure labeling (HH/HL/LH/LL, BOS, CHoCH) is a straightforward sequence-comparison over an *already-computed* pivot series — it does not need a second, independent swing-detection implementation. Depending on `smartmoneyconcepts` here would mean carrying two different fractal parameterizations (its `swing_length` vs. VINN's `k=2`) that must somehow agree, or reconciling them, for no compute gained.
2. **The milestone's own text is explicit**: "every capability is deterministic compute-plane Python, `ENGINE_VER`-stamped and golden-tested." That is a bar for *this project's own code*, which an external MIT-licensed but externally-versioned (`0.0.27` — pre-1.0, no semver stability guarantee) library cannot satisfy on VINN's behalf. A golden-file test against a dependency whose maintainer can change output shape in a patch release is a fragile test.
3. `smartmoneyconcepts`'s own README carries an explicit "for educational purposes only" disclaimer — a reasonable stance for the library's authors, but a signal that it was not built to the correctness bar this project holds itself to (the four-planes doctrine, CI replay tests, the corporate-action golden-file discipline already proven in Phase 4).

**Recommendation:** implement BOS/CHoCH/consolidation/breakout classification directly in `engine/compute/market_structure.py`, reusing the existing pivot infrastructure, with `smartmoneyconcepts`'s public README/source kept as a **reference implementation to compare golden-file outputs against during development** (a second opinion, not a dependency) — the same relationship v1.0 already has with `arelle-release` as an offline cross-check for the hand-written XBRL extractor.

### 5.3 Support/resistance zones: `trendln` is a legitimate dependency candidate

**Confidence: HIGH** (live PyPI + GitHub metadata).

`trendln` (PyPI, GitHub: `GregoryMorse/trendln`) is a materially better case than either §5.1 candidate: **v0.1.18, released 2026-04-09** (i.e., five months ago, not two years), **725 stars, 163 forks, 0 open issues, MIT license, `Production/Stable` classifier, Python ≥3.10 with wheels through 3.14**. Its `calc_support_resistance` function computes local extrema plus support/resistance trend lines via several selectable methods (deterministic numerical/clustering approaches, not ML shape-matching), and its dependency footprint (`numpy`, `findiff`, `scikit-image`, `pandas`, `matplotlib`) is reasonable for a v2.0 milestone already carrying `pandas`.

**Recommendation:** `trendln` is worth evaluating as a **starting point/reference for the support-resistance zone engine** — genuinely maintained, genuinely tested by a real release cadence, MIT-licensed — but the same golden-file/`ENGINE_VER` discipline applies: if it's used at all, wrap it behind VINN's own compute-plane function so its output is pinned by a golden-file snapshot and any upstream version bump is a deliberate, tested `ENGINE_VER` change, not a silent drift. Given it depends on `scikit-image` (image processing) and `findiff` (numerical differentiation) for what is fundamentally a peak-detection-plus-regression problem, also weigh a simpler hand-rolled approach (cluster the existing pivot highs/lows by price proximity, fit a line through each cluster) against pulling in two moderately heavy dependencies for one feature — this is a real tradeoff to make at design time, not a settled recommendation either way.

### 5.4 RSI/MACD divergence over pivots

**Confidence: MEDIUM** (PyPI metadata confirmed the package exists and its stated approach; GitHub repo metadata could not be fetched — `api.github.com/repos/AKzar1el/rsi-divergence-detector` returned 404, meaning either the repo is private/renamed/deleted, or the PyPI project's declared source link is stale. This is flagged explicitly rather than silently omitted).

`rsi-divergence-detector` (PyPI, v0.1.0, uploaded 2025-08-11, Python `>=3.9,<3.14`) describes itself as using Wilder-style RSI, SciPy-based robust peak-finding, and "deterministic, monotonic pivot pairing" to detect regular and hidden bullish/bearish divergence. This is conceptually exactly what the milestone asks for (divergence over real pivots, not raw closes) — but a single-release, unverifiable-provenance package (the GitHub source 404s) is not a dependency to trust for a project with VINN's determinism/testing bar. **Recommendation: treat this package's existence only as confirmation that the "RSI value vs. price at successive pivots" divergence-pairing approach is a recognized, implementable pattern — implement it directly against VINN's own already-computed RSI (TA-Lib) and pivot series (`pivot_high`/`pivot_low`)**, which is a genuinely small amount of code (pair up the last two confirmed pivots of the same type, compare price direction to indicator direction) and has the enormous advantage of running on data structures the rest of the engine already produces and golden-tests.

**MACD divergence** follows the identical pattern (pair confirmed pivots, compare MACD-line or histogram direction against price direction) — no dedicated library was found for MACD divergence specifically, which is unsurprising since the algorithm is the same shape as RSI divergence with a different indicator input. Implement both with one shared pivot-pairing helper.

### 5.5 Multi-timeframe resampling

**Confidence: HIGH** — this needs no new library at all. `pandas.DataFrame.resample('W')` / `resample('ME')` (v2.3.x, already a v1.0 dependency) on the existing daily OHLCV, with the standard OHLCV resample aggregation (`open`: first, `high`: max, `low`: min, `close`: last, `volume`/`value`: sum), is the entire mechanism. The only project-specific nuance is aligning weekly bars to IDX's actual trading calendar (the existing `ihsg` trading-day oracle) rather than a generic calendar-week boundary, so that a week containing a holiday-shortened trading week resamples correctly — this is a data-correctness detail for VINN's own resampling function, not a library gap.

### 5.6 TA-Lib's candlestick functions: a false-positive worth ruling out explicitly

**Confidence: HIGH.** TA-Lib (already a v1.0 dependency) ships ~61 `CDL*` candlestick pattern functions (`CDLDOJI`, `CDLENGULFING`, `CDLMORNINGSTAR`, etc.). These are **not** the multi-bar chart patterns this milestone asks for (head & shoulders, triangles, cup & handle are multi-week swing structures; TA-Lib's `CDL*` functions are 1–3 candle Japanese candlestick patterns). Worth stating explicitly so nobody on the team later assumes "we already have pattern recognition, it's in TA-Lib" — the existing dependency covers a different, narrower category and does not reduce the §5.1–5.4 build scope.

---

## 6. Installation additions

```bash
# New runtime dependencies for v2.0
uv add "fastmcp>=4.0.3"          # up from 3.4.5 — breaking-ish major, smoke-test auth providers
uv add "psycopg[binary,pool]>=3.3.4"  # unchanged from v1.0, now pointed at Neon's pooled endpoint

# Technical analysis — evaluate, wrap behind engine/compute/, pin exactly once chosen
uv add --optional ta-reference "trendln>=0.1.18"          # support/resistance reference impl, MIT, actively released
uv add --optional ta-crosscheck "smartmoneyconcepts>=0.0.27"  # BOS/CHoCH cross-validation only, not a runtime dependency of engine/

# Push notifications — pick one after the ntfy iOS validation test (§4.1)
# ntfy: no library needed, plain httpx.post() to https://ntfy.sh/<topic>
# Telegram fallback: no library needed, plain httpx.post() to api.telegram.org/bot<token>/sendMessage

# GitHub GraphQL CAS — no library, plain httpx against https://api.github.com/graphql (already have httpx>=0.28.1)
```

**Do NOT add:** `PatternPy`, `chart_patterns` (zeta-zetra) — both dead since 2024, see §5.1. Do NOT add `apprise` unless the push-notification target needs to be configurable across more than one backend (§4.2). Do NOT add a GraphQL client library for the journal (§3.5) — one mutation does not justify a new dependency category.

---

## 7. Alternatives Considered

| Recommended | Alternative | When to use the alternative |
|---|---|---|
| `GitHubProvider` (FastMCP OAuthProxy over GitHub) | WorkOS AuthKit / Descope (`RemoteAuthProvider`, DCR-native) | If the project ever needs multi-tenant SSO or a second human user — not applicable to a single-operator system, but the free-tier headroom (1M MAU on WorkOS) means cost is never the blocker if this changes. |
| Neon Free → Neon Launch | Self-hosted Postgres on the existing local Mac | Already rejected by this exact milestone's own Key Decisions — the Mac is deliberately being taken out of the always-on path. Would only reverse if Cloud Run + Neon egress/latency to the operator's actual usage pattern proves worse than expected. |
| `pg_dump`/`pg_restore` cutover | Logical replication | If the cutover cannot tolerate even a single-night pause in the `launchd` schedule — logical replication gives near-zero downtime at the cost of a more involved setup (schema pre-creation, replication slot management). |
| Raw `httpx` against GitHub's GraphQL endpoint | A GitHub App + a general GraphQL client library | If the journal's write surface grows well beyond "commit N files transactionally" (e.g., needs webhooks, org-level permissions, or multi-repo orchestration) — not the case today. |
| ntfy (hosted) | Pushover | If ntfy's iOS delivery reliability test (§4.1) fails — Pushover's $4.99 one-time app cost is a small, known-good fallback with a purpose-built API. |
| ntfy (hosted) | Telegram bot | If ntfy's iOS delivery test fails and the operator already has Telegram installed — zero-cost, zero-new-app fallback. |
| Hand-written BOS/CHoCH, pivot-based divergence, hand-written or `trendln`-assisted S/R zones | `smartmoneyconcepts`, `rsi-divergence-detector`, `PatternPy`/`chart_patterns` as runtime dependencies | Only as reference implementations / cross-validation during development — never as a production `engine/compute/` dependency, per this project's `ENGINE_VER`/golden-file/four-planes doctrine. |

---

## 8. What NOT to Use

| Avoid | Why | Use instead |
|---|---|---|
| Cloud Run `--no-allow-unauthenticated` / IAM-gated ingress for the two MCP servers | Claude's custom-connector clients have no GCP identity to satisfy an IAM Invoker check; this is Google's own tutorial default but is architecturally wrong for this specific auth model | `--allow-unauthenticated` at the Cloud Run ingress layer, `GitHubProvider` OAuth at the FastMCP application layer (§0, §1.3) |
| Cloud Run `min-instances ≥ 1` on either MCP server | An always-allocated 1 vCPU/0.5GB instance runs ~$50/month in Tier 1 regions — the entire infra budget, alone | `min-instances=0`, accept the 2–5s cold start already judged acceptable in v1.0's research |
| `pg_dump` over Neon's **pooled** (`-pooler`) connection string | PgBouncer transaction-mode pooling doesn't provide the session-level consistency `pg_dump` needs | The **unpooled/direct** connection string for `pg_dump`/`pg_restore`/schema setup; pooled for everyday MCP query traffic |
| `StaticTokenVerifier` for the newly-public Cloud Run MCP servers | FastMCP's own docs say it stores tokens in plaintext and is not for production/public exposure; separately, Claude's custom-connector protocol requires OAuth, not a static bearer | `GitHubProvider` |
| `PatternPy` (keithorange) or `chart_patterns` (zeta-zetra) as runtime dependencies | Both unmaintained since 2024 (`pushed_at` confirms no real commits in 2+ years despite cosmetic "updated_at" activity); neither carries a clear license | Hand-written pattern detection in `engine/compute/`, validated against Bulkowski's published algorithmic definitions |
| `smartmoneyconcepts`, `rsi-divergence-detector` as **runtime** dependencies of `engine/compute/` | Pre-1.0 versioning (`0.0.27`, `0.1.0`) with no semver stability guarantee; an external dependency cannot satisfy this project's own `ENGINE_VER`-stamped golden-file discipline; `smartmoneyconcepts` explicitly self-describes as educational-only; `rsi-divergence-detector`'s declared GitHub source 404s, an unresolved provenance flag | Hand-written, golden-tested implementations reusing VINN's existing pivot/RSI/MACD outputs; keep the external packages only as dev-time cross-validation references |
| A new GraphQL client library for `createCommitOnBranch` | Neither mainstream Python GitHub client (`PyGithub`, `github3.py`) wraps GraphQL mutations; one mutation does not justify a new dependency category | Plain `httpx.post()` against `api.github.com/graphql` (already have `httpx`) |
| APNs direct integration | Apple Developer Program ($99/yr) plus a full certificate/token pipeline, reinventing what a hosted push service already does | ntfy (hosted, free) or Telegram bot (free) |

---

## 9. Stack Patterns by Variant

**If ntfy's hosted iOS delivery proves unreliable in the first real test:**
- Switch to Telegram bot (zero cost, zero new app install if Telegram is already present) as the primary; keep ntfy configured as a secondary channel for redundancy at effectively zero marginal cost.

**If Neon's 0.5 GB free tier binds once the new TA/screener tables are populated:**
- Move to Neon Launch (PAYG). Estimated realistic bill stays in the $2–6/month range based on v1.0's sizing plus v2.0's modest additions — reconfirm against actual `\dt+`/`pg_total_relation_size` output once the new schema exists, don't guess.

**If the `createCommitOnBranch` cutover reveals an undocumented file-count or payload-size limit in practice:**
- Split a multi-file commit into the smallest number of calls that preserves the "thesis + event + prediction, one commit or none" atomicity requirement for the *related* files, while allowing genuinely independent writes (e.g., a screener run's shortlist file) to commit separately. Do not silently drop the atomicity requirement to work around a limit — surface it and re-scope which files must be atomic.

**If Cloud Run's cold start (2–5s) proves noticeably worse from Claude mobile's UX than from testing:**
- Cloud Run supports "startup CPU boost" (extra CPU during container startup only, no extra idle cost) — worth trying before reaching for `min-instances=1`'s ~$50/month cost.

---

## 10. Version Compatibility

| Package | Compatible with | Notes |
|---|---|---|
| `fastmcp` 4.0.3 | Python ≥3.10 | Up from 3.4.5 in v1.0's research (2026-07-27 → 2026-09-04 is a real jump across a major version). Auth-provider classes (`GitHubProvider`, `OAuthProxy`, `RemoteAuthProvider`, `JWTVerifier`, `StaticTokenVerifier`) survive the 3→4 transition per multiple secondary sources describing a no-code-change upgrade path for common cases — smoke-test before relying on this for the OAuth-critical path. |
| Neon Postgres | PG17/18, unchanged from v1.0 | Free tier's compute allowance doubled (50→100 CU-h) since v1.0's research (Oct 2025 change) — the free tier is more comfortable now, not less. |
| `trendln` 0.1.18 | Python ≥3.10, through 3.14 per PyPI classifiers | Depends on `numpy>=1.23.5`, `findiff>=0.10.0`, `scikit-image>=0.19.0`, `pandas>=1.4.0` (satisfied by v1.0's `pandas~=2.3.3` pin), `matplotlib>=3.5.0` (new dependency category for `engine/` if adopted — evaluate whether it's needed at runtime or only for exploratory plotting). |
| `smartmoneyconcepts` 0.0.27 | No `requires_python` declared on PyPI | MIT license, tests directory present, real commit history through 2026-04; use as a dev/cross-validation dependency only, per §5.2. |
| GitHub GraphQL API | Any current PAT with fine-grained `Contents: Read and write` on the target repo | Mutation cost is flat (5 points) regardless of payload size within any observed limit; 5,000 points/hour ceiling is not a practical constraint at VINN's actual commit cadence. |
| ntfy (hosted `ntfy.sh`) | Official iOS app, App Store | No account/API key required for the free hosted service; a self-hosted ntfy server (not recommended here) would need an additional relay workaround for iOS background wake — does not apply to the hosted service per this research's best-available triangulation (§4.1). |

---

## 11. Confidence Summary

| Claim | Confidence | Basis |
|---|---|---|
| FastMCP is at 4.0.3 (up from 3.4.5), auth providers unbroken across the bump | HIGH (version)/MEDIUM (auth-provider survival specifics) | PyPI JSON API live query; gofastmcp.com changelog fetch; secondary sources describing no-code-change upgrades |
| `GitHubProvider` exists, wraps `OAuthProxy` for GitHub, requires only a free GitHub OAuth App | HIGH | gofastmcp.com direct fetch, code example rendered |
| Cloud Run IAM-gated ingress is incompatible with Claude custom-connector auth, requiring `--allow-unauthenticated` + app-layer OAuth instead | MEDIUM-HIGH | Architectural inference from two independently confirmed facts, not a single source stating the conclusion directly |
| Cloud Run request timeout 300s default/3600s max, session affinity best-effort with 30-day cookie, min-instances cost ~$50/mo for 1vCPU/0.5GB always-on | HIGH | docs.cloud.google.com fetched live; independent pricing-guide corroboration for the min-instances cost figure |
| Cloud Run free tier: 180k vCPU-s / 360k GiB-s / 2M req (request-based) | HIGH | Reconfirmed live 2026-09-12, unchanged from v1.0's research |
| Neon free tier: 0.5GB storage, 100 CU-h/mo (doubled from 50 in Oct 2025), scale-to-zero after 5 min, hard-suspend on overage | HIGH | Multiple pricing aggregators agree; consistent with and updating v1.0's research |
| Neon pooled endpoint = PgBouncer transaction mode, 10,000 max_client_conn, use unpooled for pg_dump | HIGH | neon.com/docs/connect/choose-connection, fetched live |
| `createCommitOnBranch` supports multiple files (additions array) in one atomic mutation; contents base64; expectedHeadOid triggers hard failure on mismatch | MEDIUM-HIGH | Three independent secondary sources agree (community discussion worked example, DeepWiki analysis of a production wrapper, 2021 GitHub changelog); the canonical docs.github.com schema page itself could not be fetched (JS-rendered, returned nav-shell only) |
| No official documented file-count/size limit specific to `createCommitOnBranch` | LOW — absence of evidence, not evidence of absence | Only a third-party project's self-imposed 100-file default was found; the authoritative resource-limitations page (fetched live) covers points/hour and node counts but not this specific mutation's payload shape |
| No mainstream Python library wraps `createCommitOnBranch`; raw httpx is the right call | HIGH | Direct search of PyGithub/github3.py documentation and issue trackers, no wrapper found |
| ntfy hosted service delivers via APNs on iOS without the "self-host relay" workaround | MEDIUM | Triangulated, not directly quoted from a primary source (key source blocked the fetch tool with 403); flagged explicitly, first validation task for the push-notification phase |
| Pushover iOS app is $4.99 one-time, no subscription | HIGH | Live web search of Pushover's own pricing/support pages |
| Telegram Bot API supports URL-button deep links via `InlineKeyboardButton`, free | HIGH | python-telegram-bot official docs |
| `PatternPy` and `chart_patterns` (zeta-zetra) are unmaintained since 2024 | HIGH | Live GitHub API query of `pushed_at`, not just README claims |
| `smartmoneyconcepts` is actively maintained (real commits through April 2026), MIT-licensed, has tests | HIGH | Live GitHub API query of `pushed_at`/commit history/license/contents listing |
| `trendln` is actively maintained (v0.1.18, released April 2026), MIT-licensed, 725 stars | HIGH | Live GitHub API + PyPI JSON query |
| `rsi-divergence-detector` package exists on PyPI but its declared GitHub source 404s | MEDIUM (existence) / flagged (provenance) | PyPI JSON confirmed the package; GitHub API returned 404 for the linked repo — stated as an open provenance flag, not glossed over |
| TA-Lib's `CDL*` functions are single/few-candle Japanese patterns, distinct from multi-bar chart patterns | HIGH | Established TA-Lib documentation knowledge, consistent with v1.0's existing TA-Lib usage |

---

## 12. Sources

**Live-fetched this session (2026-09-12), highest confidence:**
- PyPI JSON API: `fastmcp` (4.0.3), `mcp` (2.2.0), `TA-Lib` (0.7.1, unchanged), `trendln` (0.1.18), `rsi-divergence-detector` (0.1.0), `smartmoneyconcepts` (0.0.27)
- GitHub REST API (`api.github.com/repos/...`): `keithorange/PatternPy`, `zeta-zetra/chart_patterns`, `GregoryMorse/trendln`, `joshyattridge/smart-money-concepts` — stars, `pushed_at`, license, open issues, forks, recent commit log, root contents listing
- `https://gofastmcp.com/servers/auth/remote-oauth` — `RemoteAuthProvider`, `JWTVerifier`, `OAuthProxy` distinctions
- `https://gofastmcp.com/servers/auth/oauth-proxy` — `GitHubProvider` code example, GitHub OAuth App setup
- `https://gofastmcp.com/changelog` — 4.0.0/4.0.3 changes, breaking-change inventory
- `https://docs.cloud.google.com/run/docs/tutorials/deploy-remote-mcp-server` — deployment mechanics, `--no-allow-unauthenticated` default
- `https://docs.cloud.google.com/run/docs/configuring/request-timeout`, `.../session-affinity` (via search-result synthesis) — timeout/affinity specifics
- `https://neon.com/docs/connect/choose-connection` — pooled vs. direct connection guidance
- `https://docs.github.com/en/graphql/overview/resource-limitations` — points-per-hour, mutation cost, node limits
- `https://github.com/orgs/community/discussions/24599` — working `createCommitOnBranch` example (base64 contents confirmed)
- `https://deepwiki.com/grafana/github-api-commit-action/2.2-graphql-integration` — independent confirmation of the mutation's field shape
- `https://github.blog/changelog/2021-09-13-a-simpler-api-for-authoring-commits/` — mutation's original announcement

**WebSearch-synthesized, cross-referenced against ≥2 independent secondary sources (MEDIUM confidence unless upgraded above):**
- Neon free-tier limits (agentdeals.dev, saaspricepulse.com, freetiers.com, checkthat.ai, makerkit.dev all agree on 0.5GB/100 CU-h)
- Cloud Run min-instances always-on pricing (~$50/mo for 1vCPU/0.5GB Tier 1) — oneuptime.com, cloudchipr.com
- ntfy vs. Pushover vs. Telegram comparison — bigiron.cc, stackshare.io
- WorkOS AuthKit pricing (free to 1M MAU, $2,500/mo/additional million) — idsync.com, budgetforge.dev, stackcostlab.com

**Not independently verifiable this session, flagged rather than asserted:**
- Exact `docs.github.com/en/graphql/reference/*` schema pages (JS-rendered, fetch tool received nav-shell only on every attempt)
- ntfy hosted-service iOS delivery mechanism as distinct from self-hosted (403 on the most specific source found)
- `rsi-divergence-detector`'s actual GitHub repository (PyPI-declared link 404s)
- Official, GitHub-documented file-count/payload-size limit specific to `createCommitOnBranch` (only a third party's self-imposed default was found)

---
*Stack research for: VINN v2.0 (Cloud, Technical Depth & Idea Generation) — additions only, v1.0 stack unchanged*
*Researched: 2026-09-12*
