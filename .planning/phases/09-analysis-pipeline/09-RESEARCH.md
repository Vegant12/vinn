# Phase 9: Analysis Pipeline - Research

**Researched:** 2026-08-25
**Domain:** Headless Claude Code CLI orchestration of an isolated multi-agent evidence/synthesis pipeline, git-backed MCP persistence
**Confidence:** HIGH on CLI mechanics (empirically verified against this repo's own `.mcp.json` and installed `claude` 2.1.245 in this session) and on existing-code integration points (all read directly); MEDIUM on exact token-budget sizing and on two unresolved design forks flagged as Open Questions

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

**Execution surface (Spike 3)**
- **D-01:** Spike 3 resolves via **local execution**, not Claude Code cloud Routines. The orchestrator runs as **headless Claude Code CLI** (e.g. `claude -p`), invoked by the same `launchd` job Phase 7 already installed, against the existing local stdio `.mcp.json` unchanged. No OAuth conversion, no remote MCP transport, no new network exposure. Rationale: `idx-journal` already `git push`es tolerantly after every commit (`mcp_servers/idx_journal/tools/writes.py:156`, `_push_tolerantly`), so the local path requires no new persistence design — it's a drop-in extension of the pipeline Phase 7 already proved reliable. This also sidesteps the entire documented cloud-Routines risk class (OAuth server conversion, or the `enableAllProjectMcpServers`/untrusted-folder caveat on committed `.mcp.json`).
- **D-02:** Billing/runtime is **headless Claude Code CLI on the existing subscription**, not the Python Claude Agent SDK against the metered Anthropic API. No new `anthropic`/`claude-agent-sdk` dependency. Subagents (`.claude/agents/*.md`) work identically to interactive Claude Code. The consequence: `policy/IPS.md`'s "$20/month" budget means subscription-usage headroom, not literal API dollars — token/cost figures come from the CLI's own reported usage (see D-08/D-09), not a separate billing API.
- **D-03:** The LLM analysis step (routing → analysts → R3) runs **synchronously inside `daily_engine.py`'s existing `run_date()`**, immediately after triggers/risk are written and before `load_brief_inputs`/`render_brief`. One `launchd` invocation, one script, one commit sequence. No separate signal/handoff mechanism (the blueprint §7.4 "Signal Claude Routine T2" two-stage picture is explicitly **not** adopted). Planning/research should treat this as a new step inserted into `run_date()`, not a new entry point.

**Agent roster & routing (`policy/routing.yml`)**
- **D-04:** Phase 9 builds exactly **A2 (technical), A4 (disclosure), A5 (macro), R3 (research manager)** — matching PROJECT.md's M3 list precisely. A1 (fundamentals), A3 (flow), D1–D3 (decision tier) stay deferred to M4. No scope expansion.
- **D-05:** Trigger classes that route to not-yet-built agents in blueprint §9.2's table are handled as follows in `routing.yml` (explicit `no_analyst` entries, not silent omissions — the rule file must stay complete and testable per PIPE-02):
  - **Liquidity** (`T_VALUE_DRY`) and **Risk** (`T_FLAG`, `T_AUTO_REJECT`) → **skip the LLM pipeline entirely**. These are already in Phase 5's `ALWAYS_ESCALATING` set and surface deterministically in the brief today (Phase 5/6/7 machinery); no analyst is dispatched.
  - **Hygiene** (`T_STALE`) → **skip the LLM pipeline entirely**. It's a data-quality signal, not an analysis trigger.
  - **Corporate `T_FILING`** (blueprint routes it to "P2", a full earnings pipeline that doesn't exist yet) → **routes to A4**. A4 can extract evidence from the filing without needing P2's full earnings-model machinery.
  - Everything else per blueprint §9.2: Price/Volume/Level/Technical (`T_MOVE`, `T_GAP`, `T_VOLUME`, `T_ZONE_IN`, `T_STOP`, `T_TARGET`, `T_MA_CROSS`, `T_RSI`) → A2; Corporate `T_ANNOUNCE`/`T_CA` → A4; Macro (`T_MACRO`, `T_COMMODITY`) → A5.
  - The ≤2-analysts-per-ticker / escalate-to-P3-instead rule (blueprint §9.2 [HARD RULE], PIPE-03) still applies across whatever classes *do* dispatch an analyst.

**Pending-decision mechanism (PIPE-12)**
- **D-06:** A WEAKENED/BROKEN thesis-status change with no D-tier to route to is recorded as a **new `EventType` value: `PENDING_DECISION`**, added to the existing closed vocabulary in `mcp_servers/idx_journal/tools/writes.py` (`COVERAGE, DELTA, EARNINGS, DECISION, REVIEW, CORPORATE_ACTION, OVERRIDE`). R3's synthesis calls `append_event(type="PENDING_DECISION", ...)` alongside writing the delta report; no new file/ledger format.
- **D-07:** Resolution is a **plain `commit_decision()` call** — no new tool. The operator reviews the delta report, then calls the existing `commit_decision` tool with the new rating/conviction and a reason. A later `commit_decision` commit on that ticker (after the `PENDING_DECISION` event) is itself the resolution signal — no explicit "resolved" flag needed.
- **D-08:** An unresolved `PENDING_DECISION` **keeps surfacing in every subsequent daily brief** until resolved. The brief must check for any position whose most recent thesis-relevant event is `PENDING_DECISION` with no later `commit_decision` commit, and keep showing it as an open item. This is a direct extension of the project's core value ("never lose a thesis or the reasoning behind it") — planning must design this open-items query against the event log / prediction ledger.

**Token budget & miscalibration gate**
- **D-09:** Since billing is subscription-based (D-02), PIPE-15's pre-run spend check **parses the headless CLI's own usage/cost JSON output** (`claude -p --output-format json` reports token counts and an estimated USD cost per invocation regardless of billing plan). That figure is written into `RunLogRow.token_usage` (`engine/schema/run_log.py` — field already exists, currently always hardcoded to `0`) after each analyst/R3 call. Before starting a run, sum the trailing month from `ledger/run_log.jsonl` and abort if it would exceed the `IPS.md` ceiling.
- **D-10:** Phase 9 declares a **per-run ceiling of 100k tokens** (research/planning may adjust the exact constant with documented rationale; comfortably above blueprint §12.4's 30-60k estimate for 2 analysts + R3, revisit once real run data exists). This is a new declaration — no per-run ceiling exists anywhere in the repo today, only the $20/month figure in `policy/IPS.md`.
- **D-11:** The blueprint's `<20%` escalation-rate KPI (§14.2) and the research-proposed `>30%` circuit-breaker (PITFALLS.md Pitfall 19, PIPE-16) are **not the same threshold and are not reconciled to one number**: **20% is a monthly-review KPI** (informational, surfaced in the heartbeat/status report), **30% is the hard automated gate** that blocks further escalation and files the miscalibration report. Keep both, distinctly labeled.
- **D-12:** A `THRESHOLDS_MISCALIBRATED` report is a **committed markdown file** (e.g. `reports/miscalibration/YYYY-MM.md`), written through `idx-journal` like other reports, summarizing which tickers/trigger classes over-fired. It is **log-only** — it does not suspend or block future runs on any ticker. Muting/threshold changes remain a manual policy edit (`policy/muted_triggers.yml`), consistent with how Phase 5/6 already treat overrides as human-driven, not automatic.

### Claude's Discretion
- Exact wording/structure of the `PENDING_DECISION` open-items query (brief-side logic for "still open") — planner/researcher designs this against the existing event log and prediction ledger schema.
- The precise 100k-token-per-run constant is a starting point (D-10); Claude may adjust with documented rationale during planning if the blueprint's cost model or early real-run data suggests otherwise.
- Exact vocabulary-check word list (PIPE-05) and disconfirming-evidence section structure (PIPE-10) were not raised as a discussion area — build per the blueprint's [HARD RULE] wording (§8.2) and PIPE-07/PIPE-10's schema requirements, informed by the three-layer enforcement mechanism research/ARCHITECTURE.md §A3 already describes (schema + `SubagentStop` linter + CI check).
- Data-gap tiering inside analyst artifacts: reuse Phase 6's STRUCTURAL/DEGRADED/BLOCKING taxonomy (already established, `06-CONTEXT.md`) rather than inventing a new one, per FEATURES.md §3's proposal to generalize it to the analyst layer.

### Deferred Ideas (OUT OF SCOPE)
None — discussion stayed within phase scope. All four selected areas (execution surface, agent roster/routing, pending-decision mechanism, token budget/miscalibration) are Phase 9 implementation decisions, not new capabilities.

Reviewed todos: none — `.planning/todos/pending/` had no entries relevant to Phase 9 (STATE.md: "Pending Todos: None yet").
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| PIPE-01 | A non-empty trigger set dispatches analysis; an empty one does not | Compute-plane gate in `daily_engine.py`'s new step, before any subprocess spawns — see Architecture Patterns diagram and PIPE-01 row in Validation Architecture |
| PIPE-02 | Trigger class routes to analyst by a testable rule file, not prose | `policy/routing.yml`, Pattern 4 — trigger-class-level (9 rows), reuses `TriggerClass` Literal |
| PIPE-03 | At most two analysts run per ticker; more trigger classes escalate instead | Python-side dedup over routed analyst ids before dispatch; Pitfall 5 flags the undefined ">2" escalation target as an Open Question |
| PIPE-04 | Analysts run in isolated contexts and cannot read each other's output | Pattern 1 — process-boundary isolation (separate `claude -p --agent <id>` OS processes) plus `tools:` allowlist omitting `read_analysis_artifacts` from A-tier |
| PIPE-05 | An analyst cannot emit a rating, recommendation, or valuation judgment — schema + vocabulary check | Pattern 2 — server-side `WriteAnalysisArtifactParams` validator, code example provided |
| PIPE-06 | Every analyst figure carries an as-of date | `WriteAnalysisArtifactParams.data_asof` required field, code example |
| PIPE-07 | An empty data-gaps section is a schema violation | `data_gaps: Annotated[list[str], Field(min_length=1)]` — structural, not a runtime branch |
| PIPE-08 | Synthesis cites every claim to an analyst artifact | R3's `citations` field + Don't Hand-Roll citation-resolver row |
| PIPE-09 | Numeric citations are resolved and compared against the source value, not merely checked for existence | Don't Hand-Roll table — resolver pattern, explicitly contrasted with presence-only checking (Pitfall 11 cross-ref) |
| PIPE-10 | Synthesis output includes a mandatory disconfirming-evidence section | `WriteAnalysisArtifactParams` R3 branch, `disconfirming_evidence` required when `agent_id == "R3"` |
| PIPE-11 | Synthesis compares evidence against the stored thesis and emits a thesis status | R3 tool list includes `get_position` (stored thesis) + `read_analysis_artifacts`; Architectural Responsibility Map |
| PIPE-12 | A thesis status change with no decision tier available routes to a pending-decision state for human resolution | D-06/D-07 (locked) restated in Architecture diagram; R3's tool list explicitly excludes `commit_decision` (Anti-Patterns) |
| PIPE-13 | An intact thesis appends an event and changes no rating | `append_event(REVIEW)` path in Architecture diagram; test row in Validation Architecture |
| PIPE-14 | No action recommended on a position reviewed within 5 trading days unless an always-escalating trigger fired | Reuses Phase 5's calendar oracle and `ALWAYS_ESCALATING` frozenset; test row in Validation Architecture |
| PIPE-15 | Token spend is checked before a run and aborts on breach, per run and per month | D-09 (locked) + `--max-budget-usd` (CLI-native second layer) — Standard Stack, Code Examples |
| PIPE-16 | A sustained high escalation rate files a miscalibration report instead of escalating | D-11/D-12 (locked), restated; test row in Validation Architecture |
| PIPE-17 | The orchestrator cannot write files directly — all persistence goes through the journal | Pitfall 4 (preflight must be a direct Python call, not a token-spending subprocess) + Anti-Patterns |
| PIPE-18 | Analysis artifacts are written to date-stamped paths so a rerun overwrites | Pattern 3 — declarative overwrite, no CAS on the artifact path, mirrors `_persist_run_log` |
</phase_requirements>

## Project Constraints (from CLAUDE.md)

Directives from `./CLAUDE.md` that bind this phase's plan, restated so the planner does not need to re-derive them:

- **No distribution:** output never shared/sold/published — the automated pipeline this phase builds produces analysis artifacts and events only; it must never gain a delivery/publish path (this phase adds none).
- **Four-plane separation, no boundary crossing:** LLMs never compute numbers code could compute. This phase's agents read only precomputed, named fields from `idx-data` (never raw series) and never receive a generic query tool.
- **A-tier may not rate; R-tier may not introduce uncited facts:** the two blueprint HARD RULEs this entire phase exists to enforce (PIPE-05/08/09) — see Architecture Patterns Pattern 2.
- **No dual-write; journal is the only write path:** `analysis/**` and `positions/**` are written exclusively through `idx-journal` MCP tools, never by the orchestrator directly (PIPE-17) — see Anti-Patterns.
- **If the journal MCP is unreachable, LLM pipelines abort rather than produce unpersistable analysis:** PIPE-17's literal source; implemented as a direct Python call to `check_journal()`, not a token-spending subprocess (Pitfall 4).
- **Monthly token budget declared in `IPS.md` and checked before expensive pipelines:** PIPE-15's literal source; `policy/IPS.md`'s "## Monthly Token Budget" section already exists ($20/month) and is the number Python's pre-run check must read.
- **Tech stack: Python 3.13, FastMCP, plain PostgreSQL, git-backed state — no new dependency for this phase.** D-01/D-02 already comply: headless CLI, not the Agent SDK; no new `pyproject.toml` entry.
- **Repository must remain private:** unaffected by this phase; no new external exposure (D-01 explicitly avoids "new network exposure").

## Summary

Phase 9 wires a headless-CLI-orchestrated multi-agent pipeline into `daily_engine.py`, exactly as CONTEXT.md's D-01/D-02/D-03 lock down: no cloud Routines, no Agent SDK, no new billing surface, no new pip dependency. This research empirically resolves the single highest-risk open question named in CONTEXT.md and STATE.md — **Spike 3, "can a scheduled run reach both MCP servers without a blocking approval prompt" — passes today, in this repo, unmodified.** A `claude -p` invocation with `--mcp-config .mcp.json --allowedTools "mcp__idx-journal__journal_health" --permission-mode dontAsk --output-format json` connected to `idx-journal`, called `journal_health`, and returned its real envelope with `permission_denials: []` and `is_error: false`. The CLI's own docs confirm why: *"A `-p` session shows no workspace trust dialog and no per-server approval prompt"* — the approval-prompt risk documented in `.planning/research/ARCHITECTURE.md` §A2 is specific to Claude Code **Routines'** cloud sessions and does not apply to a local headless invocation of the same binary the operator already uses interactively.

The second major finding reshapes how the orchestrator should be built: `daily_engine.py` should **not** run one `claude -p` session that internally fans out Task-tool subagents. It should run one `claude -p --agent <id>` **subprocess per dispatched analyst plus one for R3**, with Python (the compute plane) computing routing, the ≤2-analyst cap, and per-agent token accounting entirely from `policy/routing.yml` and each subprocess's own `--output-format json` result. This gives PIPE-03/04/09/15/17 to code, not prompts, and sidesteps `CLAUDE_CODE_FORK_SUBAGENT` entirely by using OS-process isolation instead of intra-session subagent isolation. The empirical spike also surfaced a real cost pitfall for D-10's budget: a single fresh session connecting both configured MCP servers burned **44k–69k tokens of pure schema-loading overhead before a single real tool call executed**, and a too-tight `--max-budget-usd` aborted mid-turn on that overhead alone. This must inform how the plan sizes the per-run ceiling and scopes each agent's `--mcp-config`.

**Primary recommendation:** Python-orchestrated, one-subprocess-per-agent design — `daily_engine.py` computes routing as pure data, shells out to `claude -p --agent a2/a4/a5 --mcp-config <tier-scoped config> --strict-mcp-config --allowedTools "<exact tool list>" --permission-mode dontAsk --output-format json --max-budget-usd <per-agent ceiling>` for each dispatched analyst, then the same for `r3`, parses `total_cost_usd`/`usage` from each JSON result into `RunLogRow.token_usage`, and aborts before spending anything if `journal_health()` reports `writable: false`. Enforcement of the two HARD RULEs lives primarily **server-side inside the new `write_analysis_artifact` MCP tool** (Pydantic validators, exactly like `CommitDecisionParams`/`UpdatePositionPatch` already do for JRNL-05), with `tools:`/`disallowedTools:` frontmatter and a `PreToolUse` hook as defense-in-depth layers, not the primary guarantee.

## Architectural Responsibility Map

This project's own four-plane model (data / compute / judgment / state — CLAUDE.md) is the correct substitute for a generic browser/API tier table.

| Capability | Primary Plane | Secondary Plane | Rationale |
|---|---|---|---|
| Trigger-class → analyst routing (PIPE-02) | Compute | — | `policy/routing.yml` is data; Python reads it. Zero LLM involvement, testable with no model call (ARCHITECTURE.md §A7). |
| ≤2-analyst cap / escalate (PIPE-03) | Compute | — | Set arithmetic over routed analyst ids in Python, before any subprocess is spawned. |
| Analyst dispatch (subprocess spawn) | Compute | Judgment | Python spawns; the spawned process is where judgment happens. |
| Evidence extraction, findings (PIPE-06/07) | Judgment | Data (read) | A-tier reads `idx-data` only; writes structured findings. |
| Vocabulary/schema enforcement (PIPE-05/07) | State (MCP tool) | Judgment (hook, defense-in-depth) | Primary gate lives in `write_analysis_artifact`'s Pydantic validator, mirroring `CommitDecisionParams`. |
| Citation resolution (PIPE-08/09) | State (MCP tool / CI) | Judgment | Numeric-claim resolution is a deterministic string/number match — code, not a prompt instruction. |
| Synthesis, thesis-status comparison (PIPE-11) | Judgment | State (read) | R3 reads prior thesis (`get_position`) + analyst artifacts (`read_analysis_artifacts`); never reads `idx-data` directly (HARD RULE 2). |
| Pending-decision bridging (PIPE-12) | State (MCP tool) | Judgment (proposes) | R3 proposes; only `append_event(PENDING_DECISION)` executes automatically. `commit_decision` stays human-only. |
| Token budget check/abort (PIPE-15) | Compute | — | Pre-run: sum `ledger/run_log.jsonl` trailing month in Python before any subprocess spawns. Per-run: `--max-budget-usd` on each subprocess is a second, CLI-native layer. |
| Miscalibration report (PIPE-16) | Compute | — | Pure aggregation over `triggers`/`trigger_runs`, no LLM. |
| Journal-unreachable abort (PIPE-17) | Compute | State (probe) | Python calls `journal_health()` via a throwaway `claude -p` call or directly via the health module's Python API before spending any tokens. |
| All persistence (PIPE-17/18) | State (MCP tool) | — | Only `write_analysis_artifact`/`append_event`/`commit_decision` write; the orchestrator (Python + the top-level `claude -p` processes) never calls `Write`/`Edit`. |

## Standard Stack

### Core

| Component | Version | Purpose | Why Standard |
|---|---|---|---|
| Headless `claude` CLI | 2.1.245 (installed and verified in this session) | Runs each analyst/R3 as an isolated OS process | D-01/D-02 lock this in; no new pip/npm dependency (`.mcp.json`, `.claude/agents/*.md` are the only new inputs). `[VERIFIED: claude --version]` |
| `.mcp.json` (existing, unmodified) | — | stdio config for `idx-data`/`idx-journal` | Already present and connects successfully in this repo today: `claude mcp list` returned `idx-data: ... ✔ Connected` and `idx-journal: ... ✔ Connected`. `[VERIFIED: claude mcp list, this session]` |
| `policy/routing.yml` (new) | schema_version: 1 | Trigger-class → analyst rule file (PIPE-02) | Reuses `engine.schema.trigger.TriggerClass`'s existing 9-value Literal — no new vocabulary invented. |
| `write_analysis_artifact` MCP tool (new, on `idx-journal`) | — | The only write path for `analysis/<ticker>/<date>/<agent>.md` | Fills the exact gap `read_analysis_artifacts`'s docstring already names: "Nothing writes to analysis/<T>/<date>/<agent>.md until Phase 9's PIPE-18." `[VERIFIED: mcp_servers/idx_journal/tools/reads.py]` |
| `.claude/agents/{a2,a4,a5,r3}.md` (new) | — | Per-tier agent definitions with `tools:`/`disallowedTools:` allowlists | Directory exists today, empty except `.gitkeep`. `[VERIFIED: repo listing]` |

### Supporting

| Component | Purpose | When to Use |
|---|---|---|
| `--output-format json` | Structured per-invocation result: `total_cost_usd`, `usage.{input_tokens,output_tokens,cache_creation_input_tokens,cache_read_input_tokens}`, `modelUsage`, `permission_denials`, `is_error`, `stop_reason` | Every subprocess call, to populate `RunLogRow.token_usage` (D-09) |
| `--max-budget-usd <amount>` | Hard per-invocation spend ceiling; aborts mid-turn with `subtype: "error_max_budget_usd"` if exceeded | Per-agent ceiling, as a second, CLI-native layer under Python's own pre-run monthly-sum check |
| `--permission-mode dontAsk` | Denies anything not in `--allowedTools`/`permissions.allow`; never blocks waiting for a human | The correct mode for unattended `launchd` execution — confirmed empirically to allow the exact allowlisted MCP tool with zero prompts and zero `permission_denials` |
| `--strict-mcp-config` | Only connects the servers named in the accompanying `--mcp-config`, ignoring `.mcp.json` and any other configured servers | Use per-tier: R-tier's subprocess should be given a config naming **only** `idx-journal` (never `idx-data`) — this is both the HARD RULE 2 enforcement AND a token-cost optimization (skips loading `idx-data`'s ~12 tool schemas entirely) |
| `--agent <id>` | Runs the entire session's conversation as that named subagent (its system prompt, its `tools:`/`disallowedTools:`) | One subprocess per dispatched analyst / per R3 |

### Alternatives Considered

| Instead of | Could use | Tradeoff |
|---|---|---|
| Python subprocess-per-agent | One `claude -p` orchestrator session using the built-in Agent/Task tool to fan out A2/A4/A5/R3 as intra-session subagents | Matches ARCHITECTURE.md's originally-researched Routines-era design more literally, and pays MCP schema-loading cost once instead of N times. But it moves the ≤2-analyst cap and per-agent token accounting into the LLM's own tool-call sequencing rather than deterministic Python, and requires `CLAUDE_CODE_FORK_SUBAGENT=0` discipline to avoid the fork-inherits-parent-context leak (ARCHITECTURE.md §A3). Recommended only if the per-subprocess MCP overhead proves prohibitive after Wave 0 measurement — see Open Questions. |
| `write_analysis_artifact` reused by R3 (`agent_id: "R3"`) | A separate `write_report` tool for R3's delta report under `reports/delta/` | RUNBOOK.md's Phase 8 "Known limits" names both `write_analysis_artifact` and `write_report` as unshipped Phase-9 work, which conflicts with CONTEXT.md's phase description naming only "the missing `write_analysis_artifact` capability" (singular). Flagged as an Open Question — the single-tool design is recommended as the CONTEXT-consistent default. |

**Installation:** None. No new `pyproject.toml` dependency (D-02's explicit constraint). The only new artifacts are files: `.claude/agents/*.md`, `policy/routing.yml`, and Python/Pydantic additions inside the existing `mcp_servers/idx_journal` and `scripts` packages.

**Version verification:**
```bash
claude --version   # -> 2.1.245 (Claude Code)   [VERIFIED, this session]
claude mcp list    # -> idx-data ✔ Connected, idx-journal ✔ Connected   [VERIFIED, this session]
```

## Architecture Patterns

### System Architecture Diagram

```
launchd (existing, Phase 7)
   │
   ▼
scripts/daily_engine.py :: run_date()          [COMPUTE PLANE — unmodified through step 3]
   │  1. write_triggers()   (Phase 5)
   │  2. write_risk()       (Phase 5)
   │  3. LEDGER-04 maturity scan
   │
   ▼  NEW STEP inserted here, before load_brief_inputs (D-03)
   │
   ├─▶ PIPE-17 preflight: journal_health() ──▶ writable:false ──▶ ABORT, spend $0, log FAILED
   │
   ├─▶ PIPE-01/15: trigger set empty OR monthly budget already breached? ──▶ skip LLM step entirely
   │
   ├─▶ PIPE-02/03: for each triggered ticker, routing.yml[trigger_class] → analyst_id (pure data)
   │        dedupe to a set of ≤2 distinct analyst ids per ticker; >2 distinct ids ⇒ escalate, no dispatch
   │
   ├─▶ subprocess: claude -p --agent a2 --mcp-config idx-data-only.json --strict-mcp-config
   │       --allowedTools "mcp__idx-data__*,mcp__idx-journal__write_analysis_artifact"
   │       --permission-mode dontAsk --output-format json --max-budget-usd <ceiling>
   │       [ISOLATED PROCESS — cannot see A4's output: no shared context, no read_analysis_artifacts tool]
   │       → writes analysis/<ticker>/<date>/a2.md via write_analysis_artifact (server-side gated, PIPE-05/06/07)
   │
   ├─▶ subprocess: claude -p --agent a4 ... (same shape, parallel-safe — separate process, separate lock acquisition)
   │
   ├─▶ subprocess: claude -p --agent r3 --mcp-config idx-journal-only.json --strict-mcp-config
   │       --allowedTools "mcp__idx-journal__read_analysis_artifacts,mcp__idx-journal__get_position,
   │                        mcp__idx-journal__read_policy,mcp__idx-journal__write_analysis_artifact,
   │                        mcp__idx-journal__append_event"
   │       --permission-mode dontAsk --output-format json --max-budget-usd <ceiling>
   │       [NO mcp__idx-data at all — HARD RULE 2 enforced by omission, not just disallowedTools]
   │       → reads analysis/<ticker>/<date>/{a2,a4}.md, compares against get_position's stored thesis
   │       → writes analysis/<ticker>/<date>/r3.md (citation-resolved, disconfirming-evidence mandatory)
   │       → INTACT: append_event(REVIEW)         [PIPE-13]
   │       → status change, no D-tier: append_event(PENDING_DECISION)   [PIPE-12] — commit_decision NOT in its tool list
   │
   ▼  back in Python (compute plane)
   4. Sum this run's token_usage from each subprocess's `usage`/`total_cost_usd` → RunLogRow.token_usage (D-09)
   5. load_brief_inputs / render_brief   (existing, extended to surface open PENDING_DECISION items — D-08)
   6. one git commit (existing pattern)
```

### Recommended Project Structure

```
.claude/
└── agents/
    ├── a2.md          # technical analyst — idx-data (price/vol/indicator subset) + write_analysis_artifact
    ├── a4.md           # disclosure analyst — idx-data (announcements/financials/corporate-actions) + write_analysis_artifact
    ├── a5.md           # macro analyst — idx-data (macro/index) + write_analysis_artifact
    └── r3.md           # research manager — idx-journal read tools + write_analysis_artifact + append_event
                         #   (NOT commit_decision — reserved for the human's interactive session)
policy/
└── routing.yml         # trigger_class -> analyst_id | no_analyst (9 rows, matches TriggerClass Literal exactly)
scripts/
└── daily_engine.py     # extended with the new step; still the only orchestrator; never calls Write/Edit itself
mcp_servers/idx_journal/tools/
└── writes.py            # + WriteAnalysisArtifactParams, write_analysis_artifact tool, PENDING_DECISION EventType value
```

### Pattern 1: Process-boundary isolation instead of intra-session subagent isolation

**What:** Each dispatched analyst and R3 run as a **separate `claude -p --agent <id>` OS process**, not as Task-tool subagents spawned from one parent `claude -p` session.
**When to use:** Whenever the orchestrating logic (routing, dispatch cap, budget) is better trusted to code than to a model's tool-call sequencing — which CONTEXT.md's D-03 and PIPE-02/03/04 all point toward.
**Why it satisfies PIPE-04 more strongly than intra-session isolation:** Claude Code's own subagent isolation guarantees a fresh context window and no shared conversation history [CITED: code.claude.com/docs/en/sub-agents], but *"isolation is only half of what the blueprint needs... All the artifacts live in git; any agent with `read_analysis_artifacts` or `Read` can pull a sibling's output"* [CITED: .planning/research/ARCHITECTURE.md §A3]. Separate OS processes remove even the theoretical shared-session attack surface (there is no parent conversation to leak from, and no `CLAUDE_CODE_FORK_SUBAGENT` footgun to configure defensively) — the isolation is structural, not a session-scoping property that could regress on a Claude Code version bump.
**Example:**
```bash
# A2, dispatched because a Price/Volume/Level/Technical trigger fired for CBDK
claude -p "Extract technical evidence for CBDK as of 2026-08-25. Ticker: CBDK. Date: 2026-08-25." \
  --agent a2 \
  --mcp-config .claude/mcp-configs/a-tier.json --strict-mcp-config \
  --allowedTools "mcp__idx-data__get_ohlcv,mcp__idx-data__get_indicators,mcp__idx-data__get_triggers,mcp__idx-journal__write_analysis_artifact" \
  --permission-mode dontAsk \
  --output-format json \
  --max-budget-usd 0.60
```

### Pattern 2: Server-side enforcement is the primary gate; hooks are defense-in-depth

**What:** `write_analysis_artifact`'s Pydantic model does the vocabulary check, the `data_gaps`-non-empty check, and (for R3) the citation-resolution + disconfirming-evidence check — the same way `CommitDecisionParams`/`UpdatePositionPatch` already make JRNL-05 "a property of the type system, not a runtime branch" [VERIFIED: mcp_servers/idx_journal/tools/writes.py docstring].
**When to use:** Always, for this codebase — it is the established house pattern, not a Phase-9 invention.
**Why not `SubagentStop` as the primary mechanism:** ARCHITECTURE.md §A3 describes a `SubagentStop` hook as the citation/rating linter for an intra-session subagent model. Under Pattern 1's process-per-agent design, there is no "subagent" to stop — the write already lands (or is refused) *inside* the `write_analysis_artifact` tool call itself, mid-session. A `PreToolUse` hook matching `mcp__idx-journal__write_analysis_artifact` remains a valid **second layer** (it can inspect and deny the tool call before the server even runs), but the tool's own validator is what makes the guarantee unconditional regardless of which Claude Code version, hook config, or invocation path is used.
**Example:**
```python
# mcp_servers/idx_journal/tools/writes.py -- new, mirrors CommitDecisionParams's shape
RATING_VOCABULARY = re.compile(
    r"\b(BUY|SELL|STRONG_BUY|STRONG_SELL|HOLD|attractive|undervalued|overvalued|"
    r"cheap|expensive|compelling|recommend|target price|fair value implies)\b",
    re.IGNORECASE,
)

class WriteAnalysisArtifactParams(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ticker: Ticker
    date: dt.date
    agent_id: Literal["A2", "A4", "A5", "R3"]
    data_confidence: Annotated[int, Field(ge=1, le=5)]
    data_asof: dt.date
    sources: Annotated[list[str], Field(min_length=1)]
    findings: Annotated[str, Field(min_length=1)]
    changes_since_last_run: str = ""
    data_gaps: Annotated[list[str], Field(min_length=1)]        # PIPE-07: structurally non-empty
    # R3-only fields, optional for A-tier:
    thesis_status: Literal["INTACT", "STRENGTHENED", "WEAKENED", "BROKEN"] | None = None
    disconfirming_evidence: Annotated[str, Field(min_length=1)] | None = None
    citations: list[str] = Field(default_factory=list)          # e.g. ["a2.md#finding-3"]

    @model_validator(mode="after")
    def _hard_rules(self) -> WriteAnalysisArtifactParams:
        if self.agent_id in ("A2", "A4", "A5"):
            for field_text in (self.findings, self.changes_since_last_run):
                if RATING_VOCABULARY.search(field_text):
                    raise ValueError(
                        f"{self.agent_id} output contains rating/valuation vocabulary "
                        "(HARD RULE 1 / PIPE-05) -- analysts may not rate"
                    )
        if self.agent_id == "R3":
            if not (self.disconfirming_evidence or "").strip():
                raise ValueError("R3 output missing mandatory disconfirming_evidence (PIPE-10)")
            # PIPE-09: resolve, don't just presence-check -- see citation resolver pattern below
        return self
```

### Pattern 3: `write_analysis_artifact` is a declarative overwrite, not a CAS patch

**What:** Unlike `update_position`/`append_event`/`commit_decision`, the new tool does **not** take `expected_head`/`expected_blob` CAS tokens on the artifact path itself.
**When to use:** Any write to a fresh, date-stamped, agent-scoped path where "no prior content to protect" and "a rerun overwrites" (PIPE-18) are both true by construction.
**Why:** `engine/journal/cas.py`'s `write_with_cas` exists to stop a writer from clobbering *another writer's concurrent edit to the same existing content* — the scenario that doesn't arise for `analysis/<ticker>/<date>/<agent>.md`, since only one (ticker, date, agent) triple is ever in flight and PIPE-18 explicitly wants overwrite-on-rerun, not conflict-on-rerun. The correct precedent already in this codebase is `daily_engine.py::_persist_run_log`, which also skips CAS and simply takes `journal_lock`, writes, `git add`, checks for an empty diff (no-op), and commits [VERIFIED: scripts/daily_engine.py:147-204]. Still acquire `journal_lock` — that serializes against a concurrent human `commit_decision` call or the daily brief's own commit, all of which share one lock per repo (`engine/journal/cas.py::journal_lock`).

### Pattern 4: `routing.yml` is trigger-class-level, not trigger-id-level

**What:** Because D-05 routes **every** Corporate-class trigger (`T_ANNOUNCE`, `T_FILING`, `T_CA`) to A4 uniformly, and every Price/Volume/Level/Technical-class trigger to A2 uniformly, `routing.yml` needs exactly 9 rows keyed by `TriggerClass` — not 17 rows keyed by `TriggerId`.
```yaml
schema_version: 1
routes:
  Price: A2
  Volume: A2
  Level: A2
  Technical: A2
  Corporate: A4
  Macro: A5
  Liquidity: no_analyst   # T_VALUE_DRY -- already ALWAYS_ESCALATING, surfaces deterministically
  Risk: no_analyst        # T_FLAG, T_AUTO_REJECT -- already ALWAYS_ESCALATING
  Hygiene: no_analyst      # T_STALE -- data-quality signal, not an analysis trigger
```
**Testable as pure data**, per ARCHITECTURE.md §A7: `assert set(routing["routes"]) == set(get_args(TriggerClass))` and a table-driven test asserting the ≤2-distinct-analyst-ids dedup logic, with zero LLM involvement.

### Anti-Patterns to Avoid

- **Giving the orchestrator (Python or the top-level `claude -p` calls) `Write`/`Edit`/`Bash` on the repo.** `daily_engine.py` already never does this for the brief/run-log path; the new step must hold to the same rule — all persistence goes through `write_analysis_artifact`/`append_event` (PIPE-17). If a subprocess is spawned with `--bare` for speed, note that `--bare` also *disables* `.claude/agents/`, hooks, and MCP entirely [CITED: code.claude.com/docs/en/headless] — do not use `--bare` for the analyst/R3 subprocesses.
- **Letting R3's tool allowlist include `commit_decision`.** D-06/D-07 are explicit: the automated pipeline may propose (`append_event(PENDING_DECISION)`) but only the operator's own interactive session resolves via `commit_decision`. Including it in R3's `--allowedTools` would make an unattended `launchd` run capable of rating a position with zero human review, defeating the entire pending-decision bridge.
- **Trusting `--allowedTools` alone as the vocabulary/citation gate.** It only pre-approves a tool *call*; it says nothing about the *content* of that call's arguments. The gate must be inside `write_analysis_artifact`'s own validation (Pattern 2).
- **Connecting every subprocess to the full `.mcp.json`.** This is both a HARD RULE 2 leak risk (R3 must never even have the *option* to call `idx-data`) and, per the empirical spike below, a real token-cost pitfall.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---|---|---|---|
| Per-invocation cost/token accounting | A custom token counter reading model responses | `--output-format json`'s `total_cost_usd` / `usage.*` fields | Anthropic already computes this per-request; parsing it is one `json.loads` and a field read, verified working in this session. |
| Budget circuit-breaking mid-run | A custom watchdog that kills a runaway subprocess after N tool calls | `--max-budget-usd <amount>` | CLI-native, aborts the *in-flight* turn with a structured `subtype: "error_max_budget_usd"` result — verified in this session to trigger correctly before a tool call completed. |
| Analyst isolation | A custom sandboxing/session-partitioning layer | `--agent <id>` (separate OS process) + `tools:`/`disallowedTools:` frontmatter | Tool exclusion is absolute: *"A tool you leave out isn't in the subagent's session at all... with no permission prompt or error"* [CITED: code.claude.com/docs/en/sub-agents, corroborated in ARCHITECTURE.md §A3]. |
| Citation presence checking | A regex that just checks "does this file/line exist" | A resolver that extracts each numeric claim, looks it up in the cited A-tier finding, and asserts equality within tolerance | Presence-only checking passes the exact hallucination class most likely here — a real citation to a real file with a subtly wrong number [CITED: .planning/research/PITFALLS.md Pitfall 11, arXiv 2605.06635/2607.18360]. |
| Data-gap tiering for analyst artifacts | A new taxonomy | Reuse `engine/brief/gaps.py`'s `GapTier = Literal["STRUCTURAL","DEGRADED","BLOCKING"]` | Already built, already tested, and Claude's Discretion in CONTEXT.md explicitly asks for exactly this reuse. |

**Key insight:** Every mechanism this phase needs — dispatch caps, isolation, budget enforcement, cost accounting — already exists either as a CLI flag or as an established pattern in this exact codebase (`CommitDecisionParams`, `_persist_run_log`, `gaps.py`). The phase's job is composition and one new MCP tool, not new infrastructure.

## Common Pitfalls

### Pitfall 1: MCP schema-loading overhead can consume the per-run budget before any real work happens

**What goes wrong:** A single `claude -p` session connecting to both configured MCP servers (`idx-data` + `idx-journal`, ~22 tool schemas combined) pays **44,000–69,000 tokens of pure context/cache-creation overhead** just from session initialization — before any tool actually executes. In this session's spike, a `--max-budget-usd 0.25` run was aborted (`terminal_reason: "budget_exhausted"`, `stop_reason: "tool_use"`) with the pending `journal_health` call never having run at all; a `--max-budget-usd 2.00` run succeeded at a real cost of $0.215 for one trivial tool call. `[VERIFIED: this session, two claude -p invocations against this repo's .mcp.json]`

**Why it happens:** Claude Code loads every registered tool's full schema from every connected MCP server into context at session start, independent of `--allowedTools` (which gates *permission*, not *context inclusion*). D-10's declared "100k tokens/run" ceiling and the blueprint's §12.4 "30–60k tokens/run for P1" estimate both predate this overhead being measured against this repo's actual two-server, ~22-tool `.mcp.json`.

**How to avoid:**
- Give each subprocess a **tier-scoped `--mcp-config`** with `--strict-mcp-config`, naming only the server(s) that tier actually needs (A-tier: `idx-data` + `idx-journal`; R3: `idx-journal` only — this also structurally enforces HARD RULE 2). This roughly halves the fixed overhead for R3 and for any tier that doesn't need both servers.
- Treat D-10's "100k tokens/run" as a **per-agent**, not whole-pipeline, ceiling in the plan, or re-derive it: 3 subprocesses (2 analysts + R3) × ~50k fixed overhead alone is already 150k before any real analysis, which would blow a single whole-pipeline 100k ceiling. Flagged as an Open Question below — this needs either a larger per-run number or a design that shares one warm session across agents (Pattern 1's alternative).
- Measure this for real in a Wave-0 dry run against the actual `a2.md`/`a4.md`/`a5.md`/`r3.md` agent definitions once written, and record the real number rather than trusting the blueprint's pre-CLI-era estimate.

**Warning signs:** A subprocess whose `--output-format json` result shows `terminal_reason: "budget_exhausted"` with an empty or near-empty `iterations` array — that means the ceiling was consumed by connection/context overhead, not by the agent doing its job.

### Pitfall 2: `--bare` mode silently disables everything this phase depends on

**What goes wrong:** `--bare` is documented as *"the recommended mode for scripted and SDK calls, and will become the default for `-p` in a future release"* — a plausible thing to reach for when hardening the `launchd` invocation. It also skips `.mcp.json`, `.claude/agents/`, hooks, and `CLAUDE.md` entirely.
**Why it happens:** The flag's stated purpose (faster, more reproducible CI runs) sounds exactly like what an unattended daily job wants.
**How to avoid:** Never pass `--bare` to the analyst/R3/journal-health subprocesses in this phase. If startup latency matters later, address it by trimming `--mcp-config` scope (Pitfall 1's fix), not by dropping agent/MCP loading altogether.
**Warning signs:** A subprocess's `--allowedTools "mcp__idx-journal__..."` silently has no effect and Claude falls back to a generic response with no tool calls at all — that is the signature of `--bare` (or a missing `--mcp-config`) having stripped MCP loading.

### Pitfall 3: `permission_denials` is the ground-truth field to assert on in tests, not exit code alone

**What goes wrong:** A CI/Wave-0 test that only checks `is_error: false` can pass even when a tool call was silently skipped rather than approved, if the agent's own reasoning avoided calling a tool it wasn't sure was allowed.
**How to avoid:** Assert `permission_denials == []` **and** that the expected `mcp__...` tool actually appears in the transcript/`usage.iterations`, not just that the process exited 0. This was the exact assertion this session's successful spike satisfied.

### Pitfall 4: `journal_health()` must be called from Python, not from inside a `claude -p` session, for the PIPE-17 preflight

**What goes wrong:** Calling `journal_health` via a `claude -p` subprocess to implement the abort gate (as this session's spike did, for verification purposes) spends real tokens to answer a question code can answer directly — the exact judgment/compute boundary violation the project's four-plane rule forbids for anything code could compute.
**How to avoid:** `mcp_servers/idx_journal/health.py::check_journal(repo)` is a plain Python function with no MCP/LLM machinery — `assert_journal_writable(REPO_ROOT)` or `check_journal(REPO_ROOT).writable` can be called directly from `daily_engine.py` before spawning any subprocess. RUNBOOK.md already names this as "Phase 9's PIPE-17 contract" and there is no reason to route it through a model call. `[VERIFIED: mcp_servers/idx_journal/health.py]`

### Pitfall 5: A >2-analyst-class collision has no defined behavior once P3 doesn't exist

**What goes wrong:** If a single ticker fires triggers spanning all three analyst-mapped classes (Price/Volume/Level/Technical → A2, Corporate → A4, Macro → A5) on the same day, PIPE-03's "escalate rather than adding a third" has no concrete target — the blueprint's escalation path is P3 (Full Coverage), explicitly out of Phase 9's scope.
**How to avoid:** Design this as a **zero-token, deterministic** escalation (log/surface it the same way `ALWAYS_ESCALATING` triggers already bypass suppression) rather than inventing partial LLM dispatch logic for an edge case the current ~3–7-ticker book will rarely hit. Flagged as an Open Question — needs a CONTEXT-level or planner decision, not an assumption baked silently into code.

## Code Examples

### Preflight abort before spending anything (PIPE-17)

```python
# Source: mcp_servers/idx_journal/health.py (existing) + this phase's new call site in daily_engine.py
from mcp_servers.idx_journal.health import check_journal

def _pipe17_preflight(repo_root: Path) -> str | None:
    """Returns an error string if the journal cannot persist, else None. Call BEFORE any
    subprocess is spawned -- PIPE-17: abort the pipeline rather than produce unpersistable
    analysis."""
    health = check_journal(repo_root)
    if not health.writable:
        return "journal unwritable: " + "; ".join(health.reasons)
    return None
```

### Parsing a subprocess result into `RunLogRow.token_usage` (D-09)

```python
# Source: this session's empirical --output-format json schema (verified fields)
import json, subprocess

def run_agent(agent_id: str, prompt: str, *, mcp_config: str, allowed_tools: str,
              max_budget_usd: float) -> dict:
    proc = subprocess.run(
        ["claude", "-p", prompt,
         "--agent", agent_id,
         "--mcp-config", mcp_config, "--strict-mcp-config",
         "--allowedTools", allowed_tools,
         "--permission-mode", "dontAsk",
         "--output-format", "json",
         "--max-budget-usd", str(max_budget_usd)],
        capture_output=True, text=True, check=False,
    )
    result = json.loads(proc.stdout)
    if result.get("terminal_reason") == "budget_exhausted":
        raise RuntimeError(f"{agent_id}: budget exhausted before completing "
                            f"(cost so far ${result['total_cost_usd']})")
    if result["permission_denials"]:
        raise RuntimeError(f"{agent_id}: unexpected permission denial(s): "
                            f"{result['permission_denials']}")
    usage = result["usage"]
    tokens = (usage["input_tokens"] + usage["output_tokens"]
              + usage["cache_creation_input_tokens"] + usage["cache_read_input_tokens"])
    return {"tokens": tokens, "cost_usd": result["total_cost_usd"], "raw": result}
```

### `.claude/agents/a2.md` frontmatter shape (structural enforcement of HARD RULE 1's tool half)

```markdown
---
name: a2
description: Technical analyst. Extracts price/volume/indicator evidence. Never rates.
tools: mcp__idx-data__get_ohlcv, mcp__idx-data__get_indicators, mcp__idx-data__get_triggers,
       mcp__idx-journal__write_analysis_artifact
---
# Role
Extract technical evidence for the given ticker/date. You MUST NOT output a rating,
recommendation, or valuation judgment -- write_analysis_artifact will reject the write if you
do (HARD RULE 1 / PIPE-05). Every figure MUST carry data_asof. data_gaps MUST be non-empty --
if genuinely nothing is missing, say so explicitly as a data_gaps entry, not by omitting the
section.
```
`tools:` as an allowlist means `Write`, `Edit`, `Bash`, and `mcp__idx-journal__read_analysis_artifacts`/`commit_decision` **do not exist** in this subagent's session at all — not merely "denied", genuinely absent, per Claude Code's documented behavior [CITED: code.claude.com/docs/en/sub-agents].

## State of the Art

| Old Approach (blueprint/prior research) | Current Approach (this research) | When Changed | Impact |
|---|---|---|---|
| Cloud Claude Routines as primary orchestration surface, `.mcp.json` approval status "UNVERIFIED" | Local headless `claude -p` under the existing `launchd` job — approval-free, verified | CONTEXT.md D-01 (2026-08-25), empirically confirmed this session | Removes the entire OAuth/connector/network-allowlist risk class ARCHITECTURE.md §A2 and STACK.md §7 spent the most words on. Spike 3 is resolved, not deferred. |
| "Record `record_prediction`/`upsert_position` coupling enforced by session bookkeeping" (blueprint §6.2) | `commit_decision` as one transactional tool, already shipped in Phase 8, reserved for human-only invocation in Phase 9 | Phase 8 (shipped), reaffirmed by D-06/D-07 here | R3 never gets `commit_decision` in its tool list — the pending-decision bridge is structural, not a prompt instruction. |
| Blueprint §12.4 cost model: P1 ≈ 30–60k tokens/run | Empirically ≥44k–69k tokens of MCP-connection overhead alone, per fresh session, before any real work | This session's spike | The per-run/per-agent budget in the plan needs re-deriving against the *actual* `.mcp.json` tool count, not the blueprint's pre-verification estimate. |
| ARCHITECTURE.md §A3: `SubagentStop` hook as the rating/citation linter's primary mechanism | Server-side Pydantic validation inside `write_analysis_artifact`, matching the codebase's existing JRNL-05 pattern; hooks as a secondary layer | This research, informed by D-03's process-per-agent design not matching the intra-session-subagent model ARCHITECTURE.md assumed | Stronger guarantee (unconditional on hook config) and consistent with how `CommitDecisionParams` already works. |

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|---|---|---|
| A1 | Phase 9 needs exactly one new write tool (`write_analysis_artifact`, reused by A-tier and R3 alike) rather than two (`write_analysis_artifact` + a separate `write_report`) | Standard Stack (Alternatives), Architecture Patterns | RUNBOOK.md's Phase 8 "Known limits" names both tools as Phase-9 scope; if the planner intended two, the delta-report path/schema needs separate design work this research did not produce. |
| A2 | A >2-distinct-analyst-class collision on one ticker should be a zero-token deterministic escalation (logged/surfaced without dispatching a 3rd analyst or any LLM call) rather than a partial-dispatch or LLM-mediated decision | Common Pitfalls (Pitfall 5) | If the intended behavior is different (e.g., dispatch 2 by priority order and silently drop the 3rd, or route through P3-shaped LLM logic), PIPE-03's test suite would need different fixtures than this research's recommendation implies. |
| A3 | `--max-budget-usd` and Python's own pre-run trailing-month sum (D-09/D-10) should both be wired, as two independent layers, rather than relying on only one | Standard Stack | Low risk either way — both are cheap to implement — but the plan should decide explicitly rather than default to only the CLI flag (which resets per-invocation and has no memory of the trailing month) or only the Python check (which cannot interrupt an already-runaway single call mid-turn). |
| A4 | The single-orchestrator-session-with-Task-tool-subagents design (this research's "Alternative Considered") is strictly worse for this phase's needs than the process-per-agent design | Architecture Patterns (Pattern 1) | If Wave-0 measurement shows per-process MCP overhead (Pitfall 1) is prohibitive even after `--strict-mcp-config` scoping, the alternative becomes more attractive and the plan should revisit before committing to N subprocess spawns per run. |

**If this table is empty:** N/A — see entries above; all four need explicit confirmation or a deliberate planner decision before being treated as locked.

## Open Questions (RESOLVED)

1. **Does Phase 9 need one write tool or two (`write_analysis_artifact` vs. `write_analysis_artifact` + `write_report`)?**
   - What we know: CONTEXT.md's phase description names one ("adds the missing `write_analysis_artifact` capability"); RUNBOOK.md's Phase 8 "Known limits" names two, both unshipped and both attributed to Phase 9.
   - What's unclear: whether R3's delta-report output belongs under `analysis/<ticker>/<date>/r3.md` (reusing `write_analysis_artifact`, consistent with `read_analysis_artifacts`'s existing directory convention) or under a separate `reports/delta/` namespace with its own tool and its own rendering into the daily brief.
   - Recommendation: default to the single-tool design (Pattern in Standard Stack/Architecture); the planner should explicitly confirm or override before task-writing, since it affects both the MCP tool surface and how D-08's "keeps surfacing in every subsequent daily brief" gets implemented (a query over `analysis/**/r3.md` + event log vs. a query over `reports/delta/*.md`).
   - **RESOLVED: 09-08 — single-tool design adopted.** `write_analysis_artifact` is reused by R3; `09-08-PLAN.md` explicitly states "Do NOT add a second tool (`write_report`)". The miscalibration report (09-05) is the one report-shaped artifact that stays outside this tool, written as plain Python aggregation through `journal_lock` directly since it has no LLM author.

2. **What is the real per-agent token/cost ceiling, once measured against the actual written agent definitions?**
   - What we know: D-10's 100k figure is explicitly a "starting point... may adjust with documented rationale" (CONTEXT.md), and this session's spike shows 44k-69k tokens of pure connection overhead per fresh process even before `--strict-mcp-config` scoping is applied.
   - What's unclear: the real number after `a2.md`/`a4.md`/`a5.md`/`r3.md` are written and each is scoped to its minimal `--mcp-config`.
   - Recommendation: treat D-10's constant as provisional until a Wave-0 dry run against real agent files produces an actual number; do not hardcode 100k as a whole-pipeline ceiling without first confirming it covers 2 analysts + R3's combined overhead + real work.
   - **RESOLVED: 09-04 declares the provisional ceilings (per-agent 100k / per-run 600k / monthly 6M, in `policy/IPS.md`'s new "## LLM Run Ceilings" section with written arithmetic); 09-07 (Spike 3, operator-run) revises those figures against the operator's own measured numbers by a mechanical rule rather than leaving them as an untouched guess.**

3. **Should the orchestrator use one warm `claude -p` session (Task-tool subagents) instead of N subprocesses, to amortize MCP connection overhead?**
   - What we know: Both are documented, working invocation shapes; process-per-agent gives Python (compute plane) direct control and stronger structural isolation; one-warm-session amortizes the ~50k-token connection tax across all agents instead of paying it N times.
   - What's unclear: whether the token savings from one warm session outweigh the isolation/control tradeoffs, without empirical A/B measurement.
   - Recommendation: build process-per-agent first (this research's primary recommendation) since it is simpler to reason about and test in isolation (each agent's subprocess call is independently testable); revisit only if Pitfall 1's overhead proves unaffordable even after `--strict-mcp-config` scoping.
   - **RESOLVED: 09-11 — process-per-agent (one OS subprocess per dispatched analyst plus R3) built as designed, per this research's primary recommendation.** No warm-session/Task-tool alternative was implemented; revisiting it remains an option only if a future measured run shows Pitfall 1's overhead is unaffordable even after `--strict-mcp-config` scoping.

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|---|---|---|---|---|
| `claude` CLI | All of Phase 9's LLM steps | ✓ | 2.1.245 | — |
| `.mcp.json` stdio servers (`idx-data`, `idx-journal`) | Every MCP tool call | ✓ (both `✔ Connected` via `claude mcp list`, this session) | — | — |
| `launchd` job (Phase 7) | The invocation point for the new step | ✓ (shipped Phase 7, per RUNBOOK.md) | — | — |
| `.claude/agents/{a2,a4,a5,r3}.md` | Agent dispatch (`--agent <id>`) | ✗ (directory exists, empty except `.gitkeep`) | — | None — this phase must create them; no fallback, this is the phase's own deliverable |
| `policy/routing.yml` | PIPE-02 | ✗ (does not exist yet) | — | None — this phase's own deliverable |
| Anthropic subscription (billing surface) | Headless CLI token spend | Assumed ✓ (D-02: "on the existing subscription") | — | — |

**Missing dependencies with no fallback:** `.claude/agents/*.md` and `policy/routing.yml` — both are this phase's own primary deliverables, not external blockers.

## Validation Architecture

### Test Framework

| Property | Value |
|---|---|
| Framework | pytest 9.1.1 (existing, `[tool.pytest.ini_options] testpaths = ["engine/tests"]`) |
| Config file | `pyproject.toml` |
| Quick run command | `uv run pytest engine/tests/test_routing.py engine/tests/test_write_analysis_artifact.py -x` (new files, Wave 0) |
| Full suite command | `uv run pytest engine/tests/` |

### Phase Requirements → Test Map

| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|---|---|---|---|---|
| PIPE-01 | Empty trigger set dispatches nothing, spends nothing | unit | `pytest engine/tests/test_daily_engine.py::test_llm_step_skipped_when_no_triggers -x` | ❌ Wave 0 |
| PIPE-02 | Trigger class routes to analyst via `routing.yml`, data-only | unit | `pytest engine/tests/test_routing.py -x` | ❌ Wave 0 |
| PIPE-03 | ≤2 analysts/ticker; >2 escalates | unit | `pytest engine/tests/test_routing.py::test_escalation_cap -x` | ❌ Wave 0 |
| PIPE-04 | Analysts isolated, cannot read siblings | integration (process-boundary + tool-allowlist assertion) | `pytest engine/tests/test_agent_isolation.py -x` | ❌ Wave 0 |
| PIPE-05/07 | Rating vocabulary / empty data_gaps rejected | unit | `pytest engine/tests/test_write_analysis_artifact.py::test_rejects_rating_vocabulary -x` / `::test_rejects_empty_data_gaps -x` | ❌ Wave 0 |
| PIPE-06 | Every figure carries `data_asof` | unit (schema) | `pytest engine/tests/test_write_analysis_artifact.py::test_requires_data_asof -x` | ❌ Wave 0 |
| PIPE-08/09 | Citations resolved against source values | unit | `pytest engine/tests/test_citation_resolver.py -x` | ❌ Wave 0 |
| PIPE-10 | Disconfirming-evidence mandatory, non-empty | unit | `pytest engine/tests/test_write_analysis_artifact.py::test_r3_requires_disconfirming_evidence -x` | ❌ Wave 0 |
| PIPE-11/13 | INTACT appends event, no rating change | unit | `pytest engine/tests/test_write_analysis_artifact.py::test_intact_appends_review_event -x` | ❌ Wave 0 |
| PIPE-12 | Status change with no D-tier → `PENDING_DECISION` | unit | `pytest engine/tests/test_pending_decision.py -x` | ❌ Wave 0 |
| PIPE-14 | No action within 5 trading days unless always-escalating | unit (reuses Phase 5's calendar oracle) | `pytest engine/tests/test_cooling_off.py -x` | ❌ Wave 0 |
| PIPE-15 | Token spend checked pre-run, aborts on breach | unit | `pytest engine/tests/test_budget_gate.py -x` | ❌ Wave 0 |
| PIPE-16 | Sustained high escalation rate → miscalibration report, not escalation | unit | `pytest engine/tests/test_miscalibration.py -x` | ❌ Wave 0 |
| PIPE-17 | Journal unreachable aborts before spend | unit | `pytest engine/tests/test_daily_engine.py::test_pipe17_preflight_abort -x` | ❌ Wave 0 |
| PIPE-18 | Rerun overwrites, date-stamped paths | unit | `pytest engine/tests/test_write_analysis_artifact.py::test_rerun_overwrites -x` | ❌ Wave 0 |

### Sampling Rate
- **Per task commit:** the specific new test file(s) for that task
- **Per wave merge:** `uv run pytest engine/tests/`
- **Phase gate:** full suite green before `/gsd-verify-work`; additionally, a real (non-mocked) `claude -p --agent a2 ...` dry run against a fixture ticker, asserting `permission_denials == []` and `is_error: false`, as the literal Spike-3-in-context proof this phase's own Success Criteria #1 demands.

### Wave 0 Gaps
- [ ] `engine/tests/test_routing.py` — covers PIPE-02/03
- [ ] `engine/tests/test_write_analysis_artifact.py` — covers PIPE-05/06/07/10/18
- [ ] `engine/tests/test_citation_resolver.py` — covers PIPE-08/09
- [ ] `engine/tests/test_pending_decision.py` — covers PIPE-12
- [ ] `engine/tests/test_cooling_off.py` — covers PIPE-14
- [ ] `engine/tests/test_budget_gate.py` — covers PIPE-15
- [ ] `engine/tests/test_miscalibration.py` — covers PIPE-16
- [ ] `engine/tests/test_agent_isolation.py` — covers PIPE-04
- [ ] `.claude/agents/{a2,a4,a5,r3}.md` and `.claude/mcp-configs/{a-tier,r3}.json` — needed before the real subprocess dry run in the phase gate can run at all

## Security Domain

### Applicable ASVS Categories

| ASVS Category | Applies | Standard Control |
|---|---|---|
| V2 Authentication | No | Single-operator, stdio transport, process-boundary trust (Phase 8's D-06, unchanged) |
| V3 Session Management | No | No session concept crosses a trust boundary here — each subprocess is independently authenticated by the operator's own Claude Code login |
| V4 Access Control | Yes | Enforced via `tools:`/`disallowedTools:` frontmatter + `--allowedTools`/`--strict-mcp-config` + server-side Pydantic validation (Pattern 2) — this IS the phase's central access-control problem (which agent may write what, and never rate/introduce facts) |
| V5 Input Validation | Yes | `WriteAnalysisArtifactParams`'s `ConfigDict(extra="forbid")` + Pydantic field constraints, matching every existing write tool in `mcp_servers/idx_journal/tools/writes.py` |
| V6 Cryptography | No | No new secrets/crypto surface introduced by this phase |

### Known Threat Patterns for this stack

| Pattern | STRIDE | Standard Mitigation |
|---|---|---|
| Prompt injection via a compromised/malicious IDX announcement or filing text reaching an A-tier agent, attempting to make it write outside its role (e.g., embed instructions to call a disallowed tool) | Tampering / Elevation of Privilege | Tool allowlist is absolute regardless of prompt content (`tools:` frontmatter — a tool not listed "isn't in the subagent's session at all"); server-side Pydantic validation on `write_analysis_artifact` cannot be talked out of its checks by session content, since the checks run on the final structured arguments, not on free-form reasoning |
| An analyst or R3 attempting to call `commit_decision` or `Write`/`Edit`/`Bash` despite prompt instructions not to | Elevation of Privilege | Structural absence via `tools:` allowlist, not a system-prompt instruction — verified pattern: Claude Code's own docs state excluded tools produce no error and no prompt, because they don't exist for that session |
| Unbounded token spend from a misbehaving or looping agent | Denial of Service (of the monthly budget) | `--max-budget-usd` per subprocess (hard abort mid-turn, verified working) + Python's pre-run trailing-month check (PIPE-15) as a second, independent layer |

## Sources

### Primary (HIGH confidence)
- `claude --version`, `claude mcp list`, and two `claude -p --mcp-config .mcp.json ...` invocations against this repo — executed and inspected directly in this session
- `mcp_servers/idx_journal/tools/writes.py`, `reads.py`, `health.py`, `engine/journal/cas.py`, `engine/schema/{trigger,position,run_log}.py`, `scripts/daily_engine.py`, `engine/brief/gaps.py`, `.mcp.json`, `RUNBOOK.md` — read directly from the repository at HEAD
- code.claude.com/docs/en/headless — fetched this session; `-p` flag behavior, `--bare` scope, `--output-format json`/`stream-json` shape, `--max-budget-usd` implied by CLI help
- `claude -p --help` (installed CLI 2.1.245) — full flag list, executed this session

### Secondary (MEDIUM confidence)
- code.claude.com/docs/en/sub-agents — fetched via WebFetch summarization this session; frontmatter schema, tools/disallowedTools semantics, SubagentStop hook shape, headless-mode fork-default behavior
- code.claude.com/docs/en/permission-modes, code.claude.com/docs/en/mcp — fetched this session, corroborated by WebSearch results on `dontAsk`/`bypassPermissions`/`requiresUserInteraction`
- `.planning/research/ARCHITECTURE.md`, `PITFALLS.md`, `STACK.md`, `SUMMARY.md`, `FEATURES.md` — prior-phase research, dated 2026-08-05, verified against official Claude Code docs at the time; this research updates its orchestration-surface conclusions (Routines → local headless CLI) per CONTEXT.md's D-01

### Tertiary (LOW confidence)
- WebSearch aggregation on `--output-format json` field names before direct verification — superseded by this session's own empirical JSON output, which is authoritative

## Metadata

**Confidence breakdown:**
- Standard stack / CLI mechanics: HIGH — empirically executed against this exact repo and CLI version in this session
- Architecture (process-per-agent design): MEDIUM-HIGH — grounded in verified CLI behavior and existing codebase patterns, but the "process-per-agent vs. one warm session" tradeoff (Open Question 3) is reasoned, not A/B measured
- Pitfalls (token overhead sizing): MEDIUM — the specific 44k-69k figure was observed twice in one environment/session; treat as directionally reliable, not a precise budget constant

**Research date:** 2026-08-25
**Valid until:** ~30 days for the architectural recommendations; the exact token-overhead figures (Pitfall 1) should be re-measured once real agent files exist rather than trusted long-term, since they depend on the exact tool count/schema size of `idx-data`/`idx-journal` at time of measurement.
