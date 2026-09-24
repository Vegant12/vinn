# Architecture Research

**Domain:** Semi-automated single-operator equity research system — Python ETL + TimescaleDB + MCP servers + git-backed state + scheduled Claude multi-agent pipelines
**Researched:** 2026-08-05
**Confidence:** HIGH on Claude/MCP platform mechanics (verified against current official docs), MEDIUM on git-backed-MCP deployment (verified from primitives, no direct prior art found), MEDIUM on testing/idempotency patterns (standard practice, not vendor-documented)

---

## Executive verdict on the blueprint

The four-plane separation is sound and, more importantly, **enforceable** — the platform primitives to make it structural rather than aspirational all exist and were verified. Three blueprint assumptions do not survive verification unchanged:

| # | Blueprint assumption | Verdict | Where |
|---|---|---|---|
| 1 | `idx-journal` wraps a **local working clone**, serialized behind a lock, deployed on scale-to-zero Cloud Run | **Does not survive.** Cloud Run has no durable per-instance disk; GCS FUSE has no file locking (last-write-wins — the exact failure the blueprint forbids); an in-process lock does not span instances. | [§A1](#a1-the-git-as-database-problem) |
| 2 | Sub-agents give per-agent isolated context windows — the primitive A/R/D-tier separation requires | **Survives, strongly.** Verified verbatim in current docs. But isolation is only half of what the blueprint needs; the *other* half (analysts can't see each other, researchers can't introduce facts) comes from tool allowlists and hooks, not from isolation. | [§A3](#a3-context-isolation-verified--and-what-it-does-not-buy-you) |
| 3 | The trigger engine loads position frontmatter **via `idx-journal`** (§7.4) | **Unnecessary coupling.** Git *is* the authoritative store; a shallow clone reads it directly. Routing the engine through MCP adds a JSON-RPC hop, a network failure mode, and a false M2 build-order dependency. | [§A5](#a5-build-order-what-actually-depends-on-what) |

Everything else in §3–§10 holds up, and two things are *better* than the blueprint assumes: schema-enforced agent output is a real product feature now, and hooks give you deterministic, code-plane veto power over judgment-plane behaviour.

---

## Standard Architecture

### System overview (revised)

```
┌──────────────────────────────────────────────────────────────────────────┐
│  JUDGMENT PLANE — Claude (no numeric computation, no direct DB access)   │
├──────────────────────────────────────────────────────────────────────────┤
│  ┌────────────────────┐   ┌────────────────────┐   ┌──────────────────┐  │
│  │  Orchestrator      │   │  A-tier subagents  │   │  R/D-tier        │  │
│  │  (Routine prompt   │──▶│  A2 A4 A5          │   │  R3 (later R1/R2,│  │
│  │   or SDK script)   │   │  fresh ctx each    │   │  D1-D3)          │  │
│  └─────────┬──────────┘   └──────────┬─────────┘   └────────┬─────────┘  │
│            │       ┌─────────────────┴──────────────────────┘            │
│            │       │  HOOKS (PreToolUse / SubagentStop) = deterministic   │
│            │       │  guard rails: dispatch caps, rating linter, citation │
│            ▼       ▼  check. Code plane policing judgment plane.          │
├────────────┼───────┼─────────────────────────────────────────────────────┤
│            │  MCP LAYER — the only doorway between judgment and state    │
│  ┌─────────▼───────────────┐            ┌─────────────────────────────┐  │
│  │  idx-data (read-only)   │            │  idx-journal (read/write)   │  │
│  │  stateless HTTP         │            │  stateless HTTP             │  │
│  │  Cloud Run, scale-to-0  │            │  Cloud Run, scale-to-0      │  │
│  │  → Postgres reads only  │            │  → GitHub API (no clone)    │  │
│  └─────────┬───────────────┘            └──────────┬──────────────────┘  │
├────────────┼───────────────────────────────────────┼─────────────────────┤
│  COMPUTE PLANE — pure Python, Cloud Run Jobs, no LLM in the process      │
│  ┌─────────▼───────────────────────────────────────▼──────────────────┐  │
│  │  indicators/  triggers/  risk/   ← shared lib: positions/ (parser)  │  │
│  │  reads TimescaleDB + a shallow git clone. Writes TSDB + git.        │  │
│  └─────────┬───────────────────────────────────────┬──────────────────┘  │
├────────────┼───────────────────────────────────────┼─────────────────────┤
│  DATA PLANE ────────────────────────┐   STATE PLANE                      │
│  ┌──────────────────────────────┐   │   ┌──────────────────────────────┐ │
│  │ ETL: yfinance / IDX scrape / │   │   │ TimescaleDB   │   Git (GitHub)│ │
│  │ macro → normalized upserts   │───┼──▶│ ohlcv, ind.,  │  positions/   │ │
│  │ (Cloud Run Job, cron)        │   │   │ announcements,│  policy/      │ │
│  └──────────────────────────────┘   │   │ predictions,  │  analysis/    │ │
│                                     │   │ run_log       │  reports/     │ │
│                                     │   └──────────────────────────────┘ │
└──────────────────────────────────────────────────────────────────────────┘
```

### Component responsibilities

| Component | Owns | Talks to | Must never |
|---|---|---|---|
| **ETL workers** (Cloud Run Job) | Fetching, normalizing, upserting raw market/corporate data | Vendors, IDX site, TimescaleDB | Interpret; compute derived indicators |
| **`engine.positions`** (shared Python lib) | Parsing + validating position frontmatter (Pydantic) | Filesystem (a git checkout) | Hold state of its own |
| **Indicator calculator** (Job) | Deriving the §7.1 set, versioned by `engine_ver` | TimescaleDB r/w | Read git; know about theses |
| **Trigger engine** (Job) | 16 rules → trigger set + evidence; writes `reports/daily/` | TimescaleDB r, shallow git clone r, git w | Call an LLM; call `idx-journal` |
| **Risk checker** (Job) | §7.3 hard limits, portfolio aggregates | TimescaleDB r, git clone r | Opine; be overridable by an agent |
| **`idx-data` MCP** | Read-only projection of TimescaleDB + engine outputs for agents | TimescaleDB r | Write anything; expose raw SQL |
| **`idx-journal` MCP** | The *only* write path from judgment → state | GitHub API, TimescaleDB w (`predictions`) | Hold a long-lived working clone |
| **Orchestrator** | Routing triggers → agents, sequencing, assembling the brief | MCP layer, subagents | Compute a number; be the only place a rule lives |
| **Hooks** (code) | Enforcing the [HARD RULE]s at tool-call time | Reads tool input/output | Contain judgment |
| **A-tier subagents** | Evidence extraction into schema'd artifacts | `idx-data` (subset), `write_analysis_artifact` | Rate; read another A-tier artifact |
| **R/D-tier subagents** | Adjudication, thesis, levels, rating | `read_analysis_artifacts`, `read_policy`, write tools | Call `idx-data` (structural fact-introduction block) |

---

## A1. The git-as-database problem

### What was verified

**Cloud Run has no durable per-instance disk.** `/tmp` is ephemeral and "does not persist across container lifetimes"; files there "are not shared between different running container instances." Cloud Storage volume mounts (GCS FUSE) are available, but GCS FUSE "does not provide concurrency control for multiple writes (file locking) to the same file. When multiple writes try to replace a file, the last write wins and all previous writes are lost." That is verbatim the failure mode §13.4 says is unacceptable. (Confidence: HIGH — Google Cloud docs.)

**MCP itself is now stateless.** Spec revision `2026-07-28` explicitly removed protocol-level sessions and the GET stream endpoint: *"Revision 2026-07-28 changed the behavior of Streamable HTTP… Removal of the GET stream endpoint. Removal of protocol-level sessions."* Earlier revisions' `Mcp-Session-Id` header is to be ignored; `Last-Event-ID` resumption is gone. FastMCP exposes `stateless_http=True` for exactly this shape. So **the transport is not what forces statefulness — the working clone is.** (Confidence: HIGH — MCP spec + FastMCP docs.)

**No production prior art found for "MCP server as git-backed database."** Existing git MCP servers (cyanheads/git-mcp-server, the reference `mcp-server-git`, mseep) all wrap a *local* clone and are designed for stdio/developer-machine use. None of them solve multi-writer durability. Searches surfaced no remote, multi-writer, git-as-authoritative-store MCP deployment. **Treat this as a design you are inventing, not adopting.** (Confidence: MEDIUM — absence of evidence, thoroughly searched.)

### Three viable shapes

| Shape | How writes work | Concurrency safety | Fits scale-to-zero | Verdict |
|---|---|---|---|---|
| **(A) Clone-per-request** | Cold start or per-call `git clone --depth 1 --filter=blob:none`; edit; commit; push | Git's ref update is already **compare-and-swap**: a non-fast-forward push is rejected. Retry with `pull --rebase`. | Yes — repo is a few MB of markdown, clone is sub-second | Viable. Good local-dev implementation. |
| **(B) GitHub GraphQL `createCommitOnBranch`** ⭐ | One API call carries `expectedHeadOid` + `fileChanges.{additions,deletions}` + message. No clone, ever. Reads via Contents/raw API. | `expectedHeadOid` is explicit optimistic concurrency — the mutation fails if HEAD moved. Commits come back **GPG-signed and verified**. | Yes, natively — the server holds zero disk state | **Recommended for the deployed journal MCP.** |
| **(C) Always-on single instance with a persistent clone** | Cloud Run `min-instances=1`, `max-instances=1`, in-process `asyncio.Lock` | Works, but only because you disabled scaling | No — kills scale-to-zero and the $50/mo budget assumption | Reject. |

### The correction to §6.2

> **Blueprint says:** *"wrap a local clone; each write is `add → commit → push`… Serialize writes behind a lock; last-write-wins on conflict is unacceptable here."*

The instinct is right; the mechanism is wrong. **A lock is not what prevents last-write-wins — a compare-and-swap on the ref is.** A mutex only serializes; two serialized writers can still clobber each other's *semantic* intent (agent A sets `conviction: 3`, agent B sets `rating: HOLD` from a stale read, B's whole-file write reverts A). What you actually want is:

1. **Ref-level CAS** — `expectedHeadOid` (shape B) or non-fast-forward rejection (shape A). Never `push --force`.
2. **Field-level optimistic concurrency** — `upsert_position(ticker, frontmatter_patch, ..., expected_blob_sha)`. The patch is a *diff of named fields*, not a whole-file replace, and it fails loudly if the blob moved. This is what makes `predictions.thesis_hash` (already in §5.1) do double duty.
3. **Bounded retry with re-read** — on CAS failure, re-read, re-apply the patch, retry ≤3, then fail loudly. Which is what §13.4 asks for.

Restated as a rule for the roadmap: **the journal MCP is a git *client*, not a git *host*. It should be able to lose its disk between any two calls without consequence.**

### The scheduled-vs-interactive concurrency question, answered

The realistic collision is not two agents inside one pipeline — the orchestrator serializes those. It is **the 17:15 engine job and an interactive session on the same evening**. With CAS this resolves correctly: one commits, the other gets a rejected push, re-reads, and retries against the new HEAD. With a mutex living inside one Cloud Run instance, it does not resolve at all, because the engine job isn't even calling the MCP server (it has its own clone).

**Additional constraint discovered:** if the orchestration surface is Claude Routines, the routine session *also* has a clone and can push directly. That is a **third concurrent writer** the blueprint doesn't account for. See [§A2](#a2-mcp--orchestration-deployment-reality).

---

## A2. MCP + orchestration deployment reality

### Remote MCP: what works with headless/scheduled Claude

| Concern | Finding | Confidence |
|---|---|---|
| Transport | Streamable HTTP is the current binding; SSE (2024-11-05 HTTP+SSE) is **deprecated and eligible for removal**. Build streamable HTTP only. Claude Code accepts `--transport http` and treats `streamable-http` as an alias in `.mcp.json`. | HIGH |
| Statelessness | Protocol sessions removed in `2026-07-28`. FastMCP `stateless_http=True` + `json_response=True` is the serverless-correct configuration. | HIGH |
| Auth — spec | OAuth 2.1 is the specified path and is **OPTIONAL** ("Authorization is OPTIONAL for MCP implementations"). Servers that do implement it MUST support RFC 9728 Protected Resource Metadata. | HIGH |
| Auth — Claude Code | Static bearer supported directly: `claude mcp add --transport http idx-data <url> --header "Authorization: Bearer …"`. `/mcp` handles OAuth flows. | HIGH |
| Auth — claude.ai connectors | OAuth is the GA path. **Request-header (static bearer) auth exists but is explicitly in beta and gated**: *"This feature is being slowly rolled out to customers; contact Anthropic for early access."* Header names are restricted to a reviewed allowlist (`authorization`, `x-api-key`, `x-auth-token`, …), max four headers. | HIGH |
| Cold start | Scale-to-zero means the first tool call of the day eats a container cold start. Set a per-server `"timeout"` in `.mcp.json` (ms) — the default will bite on a 17:30 run against a cold Cloud Run service + cold Postgres connection. | MEDIUM |
| Output caps | Claude Code warns above 10k tokens of MCP output and **truncates at 25k by default** (`MAX_MCP_OUTPUT_TOKENS`). `get_ohlcv` over 5 years will blow this. Design read tools to return summaries/windows by default. | HIGH |

**Practical consequence:** if the interactive surface is a claude.ai Project with custom connectors, you are betting on beta header auth or you must implement OAuth 2.1 + RFC 9728 discovery on both MCP servers. That is a meaningful amount of work for a single-user system. **Recommendation: make Claude Code (CLI or web) the interactive surface instead of a claude.ai Project.** You get bearer-token MCP auth today, a real working clone for free, and the same `.claude/agents/` definitions the pipelines use.

### Two servers or one?

**Keep two, but for a different reason than §6 gives.** The blueprint's rationale ("grant a session read-only access") is now achievable with one server, because tool-level permission rules and subagent `tools`/`disallowedTools` allowlists both accept `mcp__<server>__<tool>` and server-level wildcards `mcp__<server>` / `mcp__<server>__*`. Per-tool gating does not require per-server separation.

The reasons the split still earns its keep:

1. **Different failure semantics.** §10.1's [HARD RULE] says an unreachable `idx-journal` aborts the run while an unreachable `idx-data` marks it PARTIAL. Two processes give you two health signals and two independently observable dependency chains.
2. **Different dependency graphs.** `idx-data` needs Postgres only. `idx-journal` needs GitHub + Postgres. Separate deploy cadence, separate secrets, separate blast radius.
3. **Coarse allowlisting is what you'll actually maintain.** `disallowedTools: mcp__idx-journal` on every A-tier agent is one line and cannot silently drift when you add a twelfth write tool. Enumerating tool names in eleven agent files will drift.
4. **They ship at different milestones** (M1 vs M2). Coupling them delays M1.

They can share a Python package and a Dockerfile; "two servers" is two entrypoints, not two codebases.

### Orchestration surface: Routines verified

Claude Routines are real (research preview, announced April 2026, Pro/Max/Team/Enterprise with Claude Code on the web). Verified properties that matter:

- ✅ **Fresh clone confirmed:** *"Each repository is cloned at the start of a run, starting from the default branch."* The blueprint's "the repo *is* the state, so a fresh clone loses nothing" reasoning is correct.
- ✅ **Minimum interval one hour** — confirmed, fine for EOD. Presets via web/CLI; arbitrary cron via `/schedule update`. Runs "may start a few minutes after the scheduled time due to stagger."
- ✅ **Runs autonomously with no permission prompts**; can run shell commands and use committed skills.
- ⚠️ **Branch push policy is a hard constraint the blueprint misses.** *"Claude pushes its work to branches prefixed with `claude/`, which are always accepted."* Pushing to any other branch (i.e. `main`) is checked and **rejected if the branch is protected, has someone else's open PR, or carries commits authored by someone other than you.** For a solo unprotected repo this probably works — but "probably" is doing a lot of work in a system whose O1 objective is *never lose a thesis*. **Design the commit path so the routine writes through `idx-journal` (GitHub API, your PAT, your branch policy) rather than through its clone's `git push`.** That also collapses the three-writer problem back to two.
- ⚠️ **MCP in routines is the sharp edge.** Routines use claude.ai *connectors* — *"MCP servers you added locally in the CLI with `claude mcp add` … do not appear in the connectors list. To use one of those servers in a routine, add it as a connector at claude.ai/customize/connectors, or declare it in a committed `.mcp.json`."* Both paths have friction: connectors need OAuth or beta header auth; committed `.mcp.json` normally requires interactive approval and workspace trust, and **whether a cloud routine auto-approves a committed `.mcp.json` is UNVERIFIED**. Treat "connect the MCP servers to a routine" as a spike with a real chance of failure, not a checkbox.
- ✅ **Network:** the Default environment allows only a curated allowlist; your Cloud Run hosts are not on it, so direct HTTP from the routine to your MCP host needs a Custom allowed-domains environment. *"MCP connector traffic is routed through Anthropic's servers rather than that path"* — so the connector route sidesteps this, and the `.mcp.json` route probably does not.
- ⚠️ **Daily run caps** apply per account on top of subscription usage. Pro-tier caps are tight relative to daily + weekly + monthly routines.
- ⚠️ **Requires a claude.ai subscription login.** `/schedule` is unavailable with a Console API key or via Bedrock/Vertex/Foundry.

### Orchestrator-as-prompt-file vs script-driven

Three real options, all verified to exist:

| | `.claude/CLAUDE.md` prompt (blueprint) | Dynamic Workflow script | Agent SDK job |
|---|---|---|---|
| Who decides what runs next | Claude, turn by turn | **The script** | **Your code** |
| Where intermediate results live | Claude's context window | Script variables | Your variables |
| Schema-enforced agent output | No | **Yes** — `agent(prompt, { schema })` | Yes, via structured outputs |
| Parallel fan-out | Ad-hoc; ~20 concurrent subagent cap | `pipeline(items, fn)`, 16 concurrent, 1000/run | Your concurrency |
| Deterministic routing | No | Yes | Yes |
| Testable without an LLM | No | Partially | **Yes** |
| Infra to run | None (Routine) | None (inside a session) | You run a container |
| Billing | Subscription | Subscription | API key |
| Maturity | Stable | v2.1.154+, `/config` gated on Pro | Stable |

Verified workflow shape (from official docs, saved to `.claude/workflows/`):

```javascript
export const meta = { name: 'daily-delta', description: '…' }

const triggers = await agent('Call get_daily_triggers for today and return the trigger set.', {
  schema: { type: 'object', required: ['tickers'], properties: { /* … */ } },
})

const analyses = await pipeline(triggers.tickers, t =>
  agent(`Dispatch the analyst matching ${t.class} for ${t.ticker}.`, { label: t.ticker }),
)

return analyses.filter(Boolean)
```

The `schema` option on `agent()` is the single most useful thing found for this project: it is **the mechanism the blueprint's A-tier schema needs**, and it lives in the orchestration layer where the operator controls it, not in a prompt the agent could talk itself out of.

**Recommendation — sequence, don't choose.** For M3, ship the prompt-file orchestrator in a Routine, because it is genuinely one weekend of work and it validates the pipeline shape. But *build for replaceability*, because the prompt-driven orchestrator will fail exactly where the blueprint's KPIs measure (deterministic routing, `run_log` completeness, the ≤2-analyst rule). Make the swap cheap by keeping these three things **outside** the orchestrator from day one:

1. **Agent definitions** in `.claude/agents/*.md` — the Agent SDK reads the same files via `settingSources`, and Workflows spawn the same subagents. Portable across all three surfaces.
2. **Routing rules** in a data file (`policy/routing.yml`: trigger class → agent id, escalation thresholds, max analysts). A prompt can read it; a script can import it; a test can assert on it.
3. **All persistence** behind MCP tools. Never let the orchestrator write files directly, even when it has a clone.

Do that and "move orchestration into a script" is a one-file change, not a rewrite. Get it wrong — routing rules living in prose inside `CLAUDE.md` — and it is M3 all over again.

---

## A3. Context isolation: verified — and what it does not buy you

### The claim holds

Verified verbatim from current Claude Code docs:

> *"Each subagent runs in its own context window with a custom system prompt, specific tool access, and independent permissions."*

> *"Each subagent starts with a fresh, isolated context window. It doesn't see your conversation history, the skills you've already invoked, or the files Claude has already read."*

A non-fork subagent's initial context is exactly: its own system prompt + environment details, the delegation task message, the CLAUDE.md hierarchy, a git-status snapshot, preloaded `skills`, and (only if it has `SendMessage`) a sibling roster. **The parent's conversation history and tool results are explicitly not included.** Same guarantee in the Agent SDK: *"The only content you pass from parent to subagent is the Agent tool's prompt string."*

The §11 stack-table rationale — *"Isolated context windows per agent — the primitive this architecture requires and that chat windows cannot provide"* — is **correct and current.** The decision to skip LangGraph stands on this.

Relevant limits (all verified, all changed recently — pin your CLI version and re-check at each milestone):
- 20 concurrent subagents per session (`CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS`), 200 per session total, nesting depth 3.
- Subagents run **in the background by default** as of v2.1.198, and background subagents get a **reduced built-in tool set** — MCP tools survive, but many built-ins are stripped. Same definition, different tool pool depending on foreground/background. This will surprise you.
- One gotcha with teeth: **`fork` subagents inherit the entire parent conversation.** *"This drops the input isolation that subagents otherwise provide."* If `CLAUDE_CODE_FORK_SUBAGENT=1` is ever set, R1 could be spawned as a fork and silently see R2's output. **Set `CLAUDE_CODE_FORK_SUBAGENT=0` in project settings and treat it as a safety config, not a preference.**

### But isolation ≠ the constraints the blueprint actually needs

Isolation guarantees an agent doesn't see the *conversation*. It does **not** guarantee an agent can't go *fetch* what you don't want it to see. All the artifacts live in git; any agent with `read_analysis_artifacts` or `Read` can pull a sibling's output. The blueprint's two [HARD RULE]s are therefore enforced by the **tool surface and hooks**, not by isolation.

#### Enforcing "an analyst may not see another analyst's output"

Structural, three layers:

1. **Tool allowlist.** A-tier `tools:` must not include `read_analysis_artifacts`, `Read`, `Grep`, or `Glob`. Docs are unambiguous: *"A tool you leave out isn't in the subagent's session at all: Claude works without it, with no permission prompt or error."* An A-tier agent gets exactly its `idx-data` read subset plus `write_analysis_artifact`. Nothing else.
2. **Parallel dispatch.** Fan A2/A4/A5 out simultaneously — a sibling's artifact doesn't exist yet to be read.
3. **`PreToolUse` hook** as backstop: deny `mcp__idx-journal__read_analysis_artifacts` when `agent_type` starts with `a`. Hook input carries `agent_id` and `agent_type` for subagent calls (verified). Denial is `{"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"deny","permissionDecisionReason":"…"}}` on exit 0.

#### Enforcing "a researcher may not introduce facts"

1. **Remove the source of new facts.** R-tier `disallowedTools: mcp__idx-data` — the whole server. A researcher that cannot query market data cannot introduce a market number. This is the single highest-leverage line in the whole design and it is one line of YAML.
2. **Citation linter as a `SubagentStop` hook.** `SubagentStop` **can block** (exit 2 prevents the subagent from stopping). Extract every numeric token from the R-tier artifact; assert each appears in a cited A-tier file. Deterministic, testable, no LLM.
3. R1/R2 round-1 isolation is a *protocol* constraint that prompts cannot hold. **Encode it in the tool surface**: give round 1 a tool that returns A-tier only (`read_evidence(ticker, date)`), and expose the rebuttal read as a *different* tool (`read_opponent(ticker, date, round)`) that is only in the agent's allowlist during round 2. Two tools, two agent definitions (`r1-bull-round1`, `r1-bull-round2`), zero trust in prompt compliance. (M4, but design the journal MCP's tool surface for it in M2 so you aren't renaming tools later.)

#### Enforcing "analysts may not rate"

Three complementary mechanisms, in increasing order of reliability:

| Mechanism | Catches | Confidence |
|---|---|---|
| **Schema-enforced output** — Anthropic structured outputs compile the JSON Schema into a grammar and constrain token generation; `output_config.format` for JSON mode, `strict: true` on tool definitions. In a Workflow, `agent(prompt, { schema })`. | A `rating` field appearing at all. Structurally impossible. | HIGH |
| **`SubagentStop` linter hook** — regex/vocabulary check for `BUY`, `SELL`, `attractive`, `undervalued`, `overvalued`, `recommend`, `should buy` in the prose body. Blocks the subagent from stopping. | Ratings smuggled into free text. Schemas cannot stop this. | HIGH |
| **CI check on `analysis/**`** — same linter, second chance, catches anything that got committed. | Drift after a prompt edit. | HIGH |

**The important nuance:** a JSON schema forbids a *field*; it cannot forbid the sentence "the setup looks attractive here" inside a `findings` string. Schema alone is necessary and insufficient. The blueprint says *"An A-tier output containing 'BUY', 'attractive', 'undervalued', or a recommendation is a schema violation"* — that framing is only true if you build the linter. Build the linter.

---

## A4. Where the four planes leak

The plane model is right. Here is where it leaks in practice and what closes each leak.

| # | Leak | How it happens | Structural fix |
|---|---|---|---|
| L1 | **Judgment → Compute.** "The agent should calculate the 20-day average volume." | An agent has `Bash`, or `idx-data` exposes a `query_sql` tool, or an agent is handed a raw OHLCV series and asked a question that requires arithmetic. | No `Bash`/`PowerShell`/`Write`/`Edit` in any A/R/D tool list. **No generic SQL tool on `idx-data` — ever.** Every `idx-data` tool returns a *named, precomputed* field. If an agent needs a number that doesn't exist, that's a compute-plane backlog item, not a prompt. |
| L2 | **Judgment → Data.** An agent fills a gap by estimating. | `idx-data` omits a field when it's null; the agent infers. | Return explicit `null` plus `data_asof: null` and a `missing: [...]` list — never omit. Make `data_gaps` a required non-empty-able schema field (§8.3 already says this; make it a schema constraint, not a prompt line). |
| L3 | **State → Compute.** A `positions` cache appears in Postgres. | Someone finds joining theses to time series in SQL convenient. | No positions table in `schema.sql`. A CI grep for `positions` in `.sql` files. §3.3's [HARD RULE] is correct; give it a test. |
| L4 | **Compute → Judgment.** The trigger engine starts scoring materiality. | A "suppression" heuristic grows into narrative judgment. | Triggers must be expressible as a boolean over named numeric fields, one function per rule, one golden test per rule. If a rule needs a paragraph to explain, it belongs to A4. |
| L5 | **Judgment → State without the doorway.** The orchestrator writes a file directly with `Write` because it has a clone. | Routines give the session a real working tree. This is the most likely leak in M3. | `disallowedTools: Write, Edit` on the orchestrator agent. All persistence through `idx-journal`. Otherwise the `record_prediction` [HARD RULE] in §6.2 is trivially bypassable. |
| L6 | **The `record_prediction` coupling is unenforceable as specified.** §6.2 requires `upsert_position` to reject a rating/conviction change "without an accompanying `record_prediction` call in the same session" — but the 2026-07-28 MCP spec has **no protocol-level session**. The server cannot see "the same session." | Restructure the tool: make it a **single transactional tool**, `commit_decision(ticker, frontmatter_patch, prediction, body_sections, expected_blob_sha)`, that writes the prediction row and the git commit or neither. Keep `upsert_position` for non-rating edits and have it **reject any patch touching `rating` or `conviction`** outright. Now the rule is enforced by the type system, not by session bookkeeping. **This is the most important correction in this document after §A1.** |

### The "LLMs never compute numbers" rule, made real

Stating it is not enforcing it. Enforcement is four things:

1. **Tool surface** — every number an agent can state is a field name it read from `idx-data`, never a series it was given to reduce.
2. **`data_asof` on every response** (§6.1 already requires this) plus a **provenance linter**: for every numeric token in an agent artifact, either it appears verbatim in a recorded MCP response for that run, or it is flagged. This needs the MCP tool-call log — record it. This is the same linter as the R-tier citation check, generalized, and it is what turns §6.1's [HARD RULE] from an aspiration into a gate.
3. **No Bash.** Not "please don't use Bash."
4. **`engine_ver`** on `indicators` (already in the schema) so a number's definition is reproducible.

---

## A5. Build order: what actually depends on what

### Real dependency graph (M0 → M3)

```
M0  repo skeleton + Pydantic position schema + hand-written theses + IPS
     │
     ├──────────────────────────────┬─────────────────────────────┐
     ▼                              ▼                             ▼
M1a  TimescaleDB + schema.sql   M2a engine.positions lib     M0b CI: schema
     ▼                              │  (parser/validator)         validation
M1b  ETL: OHLCV + backfill          │  ← depends only on M0       (fast, free,
     ▼                              │                              catches drift)
M1c  indicators + golden tests      │
     │  + CA replay test            │
     ├──────────────┐               │
     ▼              ▼               ▼
M1d  idx-data   ┌─ M2b trigger engine ─┐   ← reads TSDB + shallow clone.
     MCP        │  (16 rules)          │     NO dependency on idx-journal.
     (read-only)│  M2c risk checker    │
     │          └──────────┬───────────┘
     │                     ▼
     │          M2d  P0 job: cron 17:15 → engine → reports/daily/ committed
     │                     │            ← FIRST WORKING DAILY BRIEF. Zero LLM.
     │                     ▼
     └────────▶  M2e  idx-journal MCP (GitHub API, CAS writes)
                          ▼
                 M3a  agents (A2/A4/A5/R3) + policy/routing.yml
                          ▼
                 M3b  hooks: dispatch cap, rating linter, citation linter
                          ▼
                 M3c  orchestrator + Routine + commit_decision wired
```

### The three build-order corrections

**1. The trigger engine does not need the journal MCP.** §7.4's *"Load all position frontmatter via idx-journal"* is a needless coupling. The engine is a Python job; it can `git clone --depth 1` and parse `positions/*.md` with the same `engine.positions` library the MCP server uses. This is **not** a dual-write violation — git is still the single authoritative home, and the engine is reading it directly rather than through a proxy. Routing through MCP would add a JSON-RPC hop, a second network failure mode on the critical path of the one job that must never miss a day, and a false M2 ordering constraint.

**Restructured as: `engine.positions` is a shared library. `idx-journal` is a thin MCP adapter over it. The trigger engine imports it.** Which means M2b (triggers) and M2e (journal MCP) are **parallel, not sequential** — the largest schedule win available in M2.

**2. `idx-data` can and should ship before `idx-journal`.** No dependency at all: `idx-data` is read-only over Postgres. It is also the cheapest way to de-risk the entire MCP deployment story (transport, auth, cold start, output caps, connector plumbing) on a server where a bug cannot corrupt state. The blueprint already has this order (M1 → M2); the finding is that it's *load-bearing*, not incidental. **Do not let `idx-journal` slip into M1.**

**3. The smallest slice that produces a working daily brief is M0 + M1a–c + M2a–d — and it contains no MCP server and no LLM at all.**

```
cron 17:15 → ETL → indicators → clone positions/ → evaluate 16 rules
           → risk checks → render reports/daily/YYYY-MM-DD.md
           → commit + push
```

That is the blueprint's own M2 exit criterion (*"a daily brief appears every trading day with zero LLM cost"*) and it is reachable without `idx-data` or `idx-journal` existing. **Treat it as the true MVP and sequence toward it directly.** The MCP servers are then additive: `idx-data` makes the brief interrogable, `idx-journal` makes it writable by agents. If both MCP servers were deleted, the O1 (never lose a thesis) and O2 (surface change within a day) objectives would still be met. That is the correct shape for a system whose stated failure mode is doing too much.

**Corollary for phase planning:** put the MCP layer *after* the deterministic brief in the roadmap, and be explicit that a phase-level failure in the MCP work does not block the system from being useful.

---

## A6. Idempotency and safe reruns

### The schema needs two changes before this works

`run_log` as specified (§5.1) has `id UUID PRIMARY KEY` and no natural key. §10.3 says pipelines are *"keyed on `(pipeline, date, ticker)` and check `run_log` before starting"* — but the table cannot express that key, and check-then-insert is a race regardless. Fix:

```sql
ALTER TABLE run_log ADD COLUMN run_date DATE NOT NULL;
ALTER TABLE run_log ADD COLUMN ticker_key TEXT NOT NULL DEFAULT '*';  -- '*' for book-wide
CREATE UNIQUE INDEX run_log_natural_key ON run_log (pipeline, run_date, ticker_key);
```

Then **claim, don't check** — the standard pattern:

```sql
INSERT INTO run_log (id, pipeline, run_date, ticker_key, started_at, status)
VALUES (gen_random_uuid(), $1, $2, $3, now(), 'RUNNING')
ON CONFLICT (pipeline, run_date, ticker_key) DO NOTHING
RETURNING id;
```

Zero rows back means someone else owns this run — exit clean. One row back means you own it. A `RUNNING` row older than a timeout is reclaimable. This is atomic; check-then-insert is not.

`predictions` has the same problem: `id UUID PRIMARY KEY` random means a rerun creates a duplicate rated call, breaking O4 (100% coverage) and the calibration math. Fix with a deterministic id — `uuid5(namespace, f"{ticker}|{made_at}|{thesis_hash}")` — plus `ON CONFLICT (id) DO NOTHING`. `thesis_hash` is already in the schema and is exactly the right discriminator: same thesis blob + same day + same ticker = same call.

### The pattern per layer

| Layer | Idempotency mechanism | Notes |
|---|---|---|
| **ETL — OHLCV** | `INSERT … ON CONFLICT (ticker, ts) DO UPDATE SET …` (upsert). Refetch a rolling window (e.g. last 5 trading days) every run rather than only new bars — this is also how corporate-action re-adjustments propagate. | Natural PK already exists. |
| **ETL — announcements** | Content-hash PK (`sha256(url+title)`) + `ON CONFLICT DO NOTHING`. Already in §5.1. | The blueprint got this one right. |
| **ETL — watermarks** | A `etl_watermark(source, last_success_ts)` table, advanced only after a successful transaction commit. Never derive the watermark from `max(ts)` in the target table — that silently skips on partial failures. | Not in the current schema. Add it. |
| **Indicators** | Recompute deterministically from OHLCV, upsert on `(ticker, ts)`. Bump `engine_ver` on any formula change and **recompute forward from the change date**, don't backfill silently. | |
| **Git — file writes** | **Make every write declarative** (set file to content X), never imperative (append line). Declarative writes are naturally idempotent: a rerun stages identical bytes, `git commit` finds nothing, no-op. | |
| **Git — `append_event`** | ⚠️ This is the one non-idempotent tool in §6.2. An append is not a set. **Fix:** the event log is a *derived rendering* of dated event records. Store events as `analysis/<TICKER>/<DATE>/events.yml` (declarative, one file per run) and regenerate the `## Event log` table in `positions/<T>.md` from all of them. Rerun overwrites `events.yml`; the table regenerates identically. | Blueprint §10.3 assumes date-stamped artifact paths make reruns safe — true for `analysis/`, false for `append_event`. |
| **Git — concurrency** | `expectedHeadOid` / non-fast-forward rejection + bounded retry with re-read. Never force-push. | See §A1. |
| **LLM pipeline** | Reruns are not free (tokens) and not deterministic (output varies). Gate on the `run_log` claim above. Write artifacts to date-stamped paths so a rerun *replaces* rather than accumulates. Accept that rerun output differs — that is a property of the judgment plane, and it is why the deterministic brief must be independently reproducible. | |

**Design rule that makes all of this fall out:** *every write in the system is either an upsert on a natural key or a whole-file set at a deterministic path.* No appends, no auto-increment identity, no random UUIDs on rows that represent facts.

---

## A7. Testing strategy

The strongest property of this architecture for testability is one the blueprint didn't argue for explicitly: **every agent writes its output to a file at a deterministic path.** That makes each tier independently testable by staging the previous tier's artifacts on disk. Preserve this property at all costs; it is worth more than the isolation guarantee.

### The pyramid

| Layer | Technique | Runs in CI | Notes |
|---|---|---|---|
| **Indicators** | **Golden-file / approval tests.** Committed input fixture (small OHLCV slice, real data, real IDX ticker with real quirks) + committed expected output. Compare with an explicit float tolerance; equality on floats will flake across numpy versions. Provide a `--regen` flag and require an `engine_ver` bump in the same commit as any golden diff — enforce that pairing in CI, which is exactly §10.4's intent. | Yes, every push to `engine/indicators/` | Cover `adtv20_idr` first; §7.1 flags it as the field generic libraries omit. |
| **Corporate actions** | **Replay test** — raw unadjusted OHLCV spanning a known historical IDX rights issue, plus the expected adjusted series. Add a **property assertion** alongside the golden values: total-return continuity across the ex-date within tolerance. The property catches classes of error the specific golden file doesn't. Add one case per action type (RIGHTS, SPLIT, BONUS, DIVIDEND) as data becomes available. | Yes | §13.2 calls this load-bearing. It is. Weekly (per §10.4) is too infrequent — run it on every push to `engine/`. |
| **Triggers** | **Table-driven tests**, ≥3 rows per rule: fires, does not fire, boundary. 16 rules × 3 = 48 cases, all pure functions over a fixture dict. Also test the *evidence payload* shape, not just the boolean — evidence is what the agent reads. | Yes | |
| **Risk checks** | Table-driven over synthetic portfolios, including the grandfathered-exception path from PROJECT.md Key Decisions. Assert that a grandfathered breach warns and a *new* breach blocks. | Yes | |
| **Position schema** | Pydantic model + a test that every file in `positions/` validates. This is §10.4's check and it is the cheapest safety net in the project. | Yes, every push | Ship in M0, before anything reads the files. |
| **MCP tools** | **Contract tests** against a seeded ephemeral Postgres (testcontainers or a CI service container). Assert: every response carries `data_asof` and `source`; null fields are explicit; output stays under the token cap for realistic parameters. | Yes | The `data_asof` assertion enforces §6.1's [HARD RULE] mechanically. |
| **Journal writes** | Test against a scratch repo (local bare remote for shape-A, a throwaway GitHub repo for shape-B). Assert: CAS failure on a stale `expected_blob_sha`; rerun produces zero new commits; `commit_decision` writes both prediction row and commit or neither. | Yes (shape A), nightly (shape B) | |
| **Agent artifact schema** | Pure-function validators over `analysis/**` and `reports/**`. **No LLM required.** Run the same validators in the `SubagentStop` hook and in CI — one implementation, two call sites. | Yes | |
| **The linters (rating / citation / provenance)** | Unit-test them against handwritten *violating* artifacts. This is how you know the guard rails actually catch things — a linter with no failing fixture is decoration. | Yes | |
| **Orchestrator routing** | If routing lives in `policy/routing.yml`, test it as data: trigger classes → expected agent set, including the ≤2 cap and the >2 → escalate-to-P3 rule. **No LLM required.** | Yes | This is the single strongest argument for extracting routing from the prompt. |
| **Pipeline stage in isolation** | Stage fixture `analysis/<T>/<date>/A2.md` + `A4.md` on disk, run only R3, assert its output validates and that its claims cite the staged files. Deterministic *inputs*; assert on *structure and provenance*, never on prose. | Manual / nightly | |
| **End-to-end judgment quality** | A small held-out set of real historical trigger days with a recorded "what actually happened." Run manually at milestone boundaries. Score: did it correctly say INTACT vs WEAKENED? | **No** — never gate CI on LLM output | This is an eval, not a test. Treat the distinction as load-bearing. |

### The rule for testing LLM stages deterministically

You cannot make the model deterministic. You can make **everything around it** deterministic, and then assert only on things that are:

- **Assert on structure**, never prose: schema validity, required sections present, `data_gaps` non-empty.
- **Assert on provenance**: every number traceable to a recorded MCP response; every R-tier claim citing an A-tier file.
- **Assert on invariants**: A-tier artifact contains no rating vocabulary; R-tier introduced no number absent from A-tier.
- **Assert on the deterministic layer independently**: the daily brief's numbers come from the engine, so a golden-file test on the brief's *data section* is possible even though its narrative section is not testable.

Record the MCP tool-call log per run. It is what makes provenance checkable, it is what makes the pipeline debuggable when the model does something odd, and it costs one table.

---

## Anti-Patterns

### AP1: Mutex-as-conflict-resolution for git writes
**What people do:** serialize writes behind a lock and consider the concurrency problem solved.
**Why it's wrong:** a lock serializes; it does not prevent a serialized writer from clobbering the previous writer's semantic change from a stale read. And on scale-to-zero compute the lock doesn't even span instances.
**Instead:** compare-and-swap at the ref (`expectedHeadOid`) *and* at the blob (`expected_blob_sha`), with field-level patches and bounded retry. Then a lock is unnecessary.

### AP2: The MCP server as the only way to read state
**What people do:** route every reader through the MCP layer for "consistency," including code that could read the store directly.
**Why it's wrong:** MCP is an *LLM* interface. Making a Python job speak JSON-RPC to reach files it could `git clone` adds latency, a failure mode, and a build-order dependency, for zero correctness gain. "No dual write" is about *authoritative homes*, not access paths.
**Instead:** one shared library; MCP is one adapter over it, the engine is another.

### AP3: Rules that live in prose
**What people do:** put "dispatch at most 2 analysts per ticker" in `CLAUDE.md` and consider it enforced.
**Why it's wrong:** it is a request, not a constraint. It is untestable, and when it is violated you find out from a token bill.
**Instead:** rules that can be data go in a data file and get a unit test. Rules that must be enforced at runtime go in a `PreToolUse` hook that can return `permissionDecision: "deny"`.

### AP4: A generic query tool on the read-only MCP server
**What people do:** ship `run_sql(query)` or `get_series(table, filters)` because it's flexible and saves adding tools.
**Why it's wrong:** it hands the judgment plane a compute-plane capability. Every "the agent should calculate…" leak in this system will come through a generic tool.
**Instead:** named tools returning named precomputed fields. When an agent needs a number that doesn't exist, that is a compute-plane ticket.

### AP5: Trusting schema alone to stop ratings
**What people do:** define an A-tier output schema with no `rating` field and declare HARD RULE 1 enforced.
**Why it's wrong:** grammar-constrained decoding controls *fields*, not the contents of a free-text string. "The setup looks attractive" is schema-valid.
**Instead:** schema for shape + a vocabulary linter in a `SubagentStop` hook + the same linter in CI.

### AP6: Letting the orchestrator hold a filesystem
**What people do:** the Routine has a real clone, so the orchestrator writes the daily brief with `Write` because it's right there.
**Why it's wrong:** it bypasses every invariant the journal MCP enforces — the prediction coupling, CAS, commit-message structure, schema validation.
**Instead:** `disallowedTools: Write, Edit` on the orchestrator. The clone is for *reading* and for the engine's own commits, never for judgment-plane writes.

### AP7: Building on a research-preview product's specifics
**What people do:** encode Routines' behaviour (fresh clone, `claude/` branch policy, connector plumbing) into the design.
**Why it's wrong:** Routines is explicitly research preview — *"Behavior, limits, and the API surface may change."* Daily run caps and subscription-login requirements are policy, not architecture.
**Instead:** treat the scheduler as a swappable trigger. Anything a Routine can do, a Cloud Run Job with the Agent SDK can also do. Keep agents, routing, and persistence outside the orchestrator so the swap costs a day.

---

## Integration Points

### External services

| Service | Integration pattern | Gotchas |
|---|---|---|
| GitHub (state) | GraphQL `createCommitOnBranch` with `expectedHeadOid` for writes; Contents/raw API for reads. PAT or GitHub App in Secret Manager. | Commits come back GPG-signed and verified. 5,000 req/hr authenticated — ample. Batch a whole pipeline's file changes into one commit; that also makes the commit readable, which is the point of using git. |
| Claude (judgment) | Routine (subscription billing) or Agent SDK (API-key billing). Not both. | Routines require a claude.ai login; unavailable via Console API key, Bedrock, Vertex, Foundry. Daily run caps apply per account. |
| MCP transport | Streamable HTTP only. FastMCP `stateless_http=True, json_response=True`. | HTTP+SSE (2024-11-05) is deprecated and eligible for removal — do not implement it. Set per-server `timeout` in `.mcp.json` for cold starts. |
| TimescaleDB | psycopg3 from ETL/engine/MCP. Connection pooling matters on scale-to-zero — cold connection setup is on the critical path of the first tool call. | Hypertables on `ohlcv`, `indicators`, `flow`, `macro` (already specified). Add `run_log` natural key and an `etl_watermark` table. |
| IDX site | Scrape + content-hash dedup. | §13.2's alert (zero announcements in 3 trading days) is the canary. Wire it in M1, not later. |

### Internal boundaries

| Boundary | Communication | Notes |
|---|---|---|
| ETL ↔ engine | Via TimescaleDB only | Never in-process; ETL failure must not fail indicator computation for other tickers |
| engine ↔ git | Direct, shallow clone, via `engine.positions` | Reading the authoritative store directly. Not a dual-write. |
| engine ↔ `idx-journal` | **None.** | Removes §7.4's coupling; unblocks parallel M2 work |
| `idx-data` ↔ `idx-journal` | **None.** Separate processes, shared library, separate deploys | Different failure semantics per §10.1 |
| orchestrator ↔ subagents | Agent tool; delegation prompt in, final message out | Only the prompt string crosses. Verified. |
| subagents ↔ state | MCP tools only. Never `Write`/`Edit`/`Bash`. | The doorway. |
| hooks ↔ everything | `PreToolUse` (can deny), `SubagentStop` (can block), `PostToolUse` (can rewrite output via `updatedToolOutput`) | Code plane policing judgment plane. The blueprint has no equivalent concept — add it. |

---

## Scaling Considerations

Scale here is not users; it is tickers, trading days, and tokens.

| Scale | What changes |
|---|---|
| **5 positions / ~20 watchlist (now)** | Everything fits. Sub-second clones, trivial Postgres, ~$0 compute. The bottleneck is entirely human: writing theses. |
| **~50 watchlist** | `get_daily_triggers` output approaches Claude Code's 25k-token MCP truncation limit — return summaries, not full evidence payloads. Indicator computation still trivial. |
| **~900 tickers (full IDX, needed for M6 screener)** | ETL becomes the bottleneck (yfinance rate limits, IDX scraping politeness). Indicators need batching. Hypertable compression starts mattering. The screener's hard filters must run in SQL, never in Python-over-all-rows. Deferred with M6 — but keep the ETL interface batch-shaped so this isn't a rewrite. |
| **Token spend** | The real scaling axis. P0 gating is the whole cost control (§12.4). If quiet-day rate drops below ~70%, cost scales linearly with false triggers. Instrument trigger precision (§14.2) from M2, not M5 — it is the input to the only cost lever you have. |

**First bottleneck to actually break:** MCP response size against the 25k-token cap, on `get_ohlcv` and `get_daily_triggers`. Design read tools to return windows and summaries from day one.

---

## Sources

**Official — Claude Code / Agent SDK** (all fetched 2026-08-05, HIGH confidence)
- [Create custom subagents](https://code.claude.com/docs/en/sub-agents) — context isolation, `tools`/`disallowedTools`, background default, concurrency/depth/session limits, fork isolation caveat
- [Subagents in the SDK](https://code.claude.com/docs/en/agent-sdk/subagents) — `AgentDefinition`, what subagents inherit, parallelization, tool restrictions
- [Orchestrate subagents at scale with dynamic workflows](https://code.claude.com/docs/en/workflows) — `agent()`, `pipeline()`, `schema`, 16-concurrent / 1000-agent caps, resume semantics
- [Automate work with routines](https://code.claude.com/docs/en/routines) — Anthropic-managed cloud, per-run repo clone from default branch, `claude/` branch push policy, connector/`.mcp.json` constraints, network allowlist, one-hour minimum interval, daily caps
- [Connect Claude Code to tools via MCP](https://code.claude.com/docs/en/mcp) — transports, `--header` bearer auth, scopes, `.mcp.json` approval, `MAX_MCP_OUTPUT_TOKENS`
- [Hooks](https://code.claude.com/docs/en/hooks) — `PreToolUse` `permissionDecision: "deny"`, `SubagentStop` blocking, `PostToolUse` `updatedToolOutput`, `agent_id`/`agent_type` in subagent hook input

**Official — MCP specification** (revision `2026-07-28`, HIGH confidence)
- [Transports overview](https://modelcontextprotocol.io/docs/concepts/transports)
- [Streamable HTTP](https://modelcontextprotocol.io/specification/2026-07-28/basic/transports/streamable-http) — removal of protocol-level sessions and the GET stream; HTTP+SSE deprecated
- [Authorization](https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization) — OAuth 2.1, RFC 9728; authorization is OPTIONAL

**Official — Anthropic platform / claude.ai** (HIGH confidence)
- [Structured outputs](https://platform.claude.com/docs/en/build-with-claude/structured-outputs) — `output_config.format`, `strict: true` tool use, grammar-constrained decoding
- [Third party connectors with remote MCP](https://claude.com/docs/connectors/custom/remote-mcp) — OAuth vs request-header auth; header auth is beta and gated, allowlisted header names, max four

**Official — Google Cloud** (HIGH confidence)
- [Configure Cloud Storage volume mounts for Cloud Run services](https://docs.cloud.google.com/run/docs/configuring/services/cloud-storage-volume-mounts) — GCS FUSE has no file locking; last write wins
- [Configure an ephemeral disk for Cloud Run services](https://docs.cloud.google.com/run/docs/configuring/services/ephemeral-disk) — `/tmp` not durable, not shared between instances

**Official — GitHub** (MEDIUM–HIGH confidence)
- [A simpler API for authoring commits](https://github.blog/changelog/2021-09-13-a-simpler-api-for-authoring-commits/) — `createCommitOnBranch`, automatic GPG signing. `expectedHeadOid` semantics inferred from the mutation's input schema rather than read verbatim — **verify against the GraphQL schema before implementing.**
- [REST API endpoints for Git trees](https://docs.github.com/en/rest/git/trees) — blobs/tree/commit/ref path as the REST fallback

**Ecosystem** (MEDIUM confidence — community sources, corroborated)
- [FastMCP stateless mode](https://gofastmcp.com) / [Deploy a stateless MCP server on Modal](https://modal.com/docs/examples/mcp_server_stateless) — `stateless_http=True`, `json_response=True` for multi-instance/serverless
- [cyanheads/git-mcp-server](https://github.com/cyanheads/git-mcp-server), [Top MCP servers for Git tools](https://apidog.com/blog/top-10-mcp-servers-for-git-tools/) — surveyed for prior art; all wrap a local clone for developer-machine use. **No production remote git-as-database MCP found.**
- [Claude Routines guide](https://www.mindstudio.ai/blog/claude-code-routines-scheduled-agents) — launch timing and plan limits, corroborated against official docs

**Unverified / flagged**
- Whether a cloud Routine auto-approves a committed `.mcp.json` (workspace-trust interaction). **Spike this before committing M3 to the Routine path.**
- Whether a saved `/workflow` command can be invoked from a Routine prompt — docs confirm the `ultracode` *keyword* does not fire from a scheduled-task prompt, but say nothing about saved workflow commands.
- `expectedHeadOid` exact conflict-error shape and retry semantics.
- Cloud Run cold-start latency for a stateless FastMCP container against the 17:30 pipeline window — measure in M1.

---
*Architecture research for: semi-automated single-operator IDX equity research system (M0–M3)*
*Researched: 2026-08-05*
