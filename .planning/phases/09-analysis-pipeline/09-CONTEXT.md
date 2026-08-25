# Phase 9: Analysis Pipeline - Context

**Gathered:** 2026-08-25
**Status:** Ready for planning

<domain>
## Phase Boundary

On a triggered day, isolated analysts (A2 technical, A4 disclosure, A5 macro) extract evidence and a research manager (R3) synthesizes a thesis-status update — with structural guarantees that an analyst cannot rate, a researcher cannot invent a fact, and nothing reaches state except through `idx-journal`. This phase resolves Spike 3 (can a scheduled run reach both MCP servers without a blocking approval prompt) before any agent definition is written, builds `policy/routing.yml` as the trigger-class → analyst rule file, adds the missing `write_analysis_artifact` capability, wires token-budget enforcement, and bridges the missing decision tier (D1–D3, out of scope until M4) with a `PENDING_DECISION` mechanism.

</domain>

<decisions>
## Implementation Decisions

### Execution surface (Spike 3)
- **D-01:** Spike 3 resolves via **local execution**, not Claude Code cloud Routines. The orchestrator runs as **headless Claude Code CLI** (e.g. `claude -p`), invoked by the same `launchd` job Phase 7 already installed, against the existing local stdio `.mcp.json` unchanged. No OAuth conversion, no remote MCP transport, no new network exposure. Rationale: `idx-journal` already `git push`es tolerantly after every commit (`mcp_servers/idx_journal/tools/writes.py:156`, `_push_tolerantly`), so the local path requires no new persistence design — it's a drop-in extension of the pipeline Phase 7 already proved reliable. This also sidesteps the entire documented cloud-Routines risk class (OAuth server conversion, or the `enableAllProjectMcpServers`/untrusted-folder caveat on committed `.mcp.json`).
- **D-02:** Billing/runtime is **headless Claude Code CLI on the existing subscription**, not the Python Claude Agent SDK against the metered Anthropic API. No new `anthropic`/`claude-agent-sdk` dependency. Subagents (`.claude/agents/*.md`) work identically to interactive Claude Code. The consequence: `policy/IPS.md`'s "$20/month" budget means subscription-usage headroom, not literal API dollars — token/cost figures come from the CLI's own reported usage (see D-08/D-09), not a separate billing API.
- **D-03:** The LLM analysis step (routing → analysts → R3) runs **synchronously inside `daily_engine.py`'s existing `run_date()`**, immediately after triggers/risk are written and before `load_brief_inputs`/`render_brief`. One `launchd` invocation, one script, one commit sequence. No separate signal/handoff mechanism (the blueprint §7.4 "Signal Claude Routine T2" two-stage picture is explicitly **not** adopted). Planning/research should treat this as a new step inserted into `run_date()`, not a new entry point.

### Agent roster & routing (`policy/routing.yml`)
- **D-04:** Phase 9 builds exactly **A2 (technical), A4 (disclosure), A5 (macro), R3 (research manager)** — matching PROJECT.md's M3 list precisely. A1 (fundamentals), A3 (flow), D1–D3 (decision tier) stay deferred to M4. No scope expansion.
- **D-05:** Trigger classes that route to not-yet-built agents in blueprint §9.2's table are handled as follows in `routing.yml` (explicit `no_analyst` entries, not silent omissions — the rule file must stay complete and testable per PIPE-02):
  - **Liquidity** (`T_VALUE_DRY`) and **Risk** (`T_FLAG`, `T_AUTO_REJECT`) → **skip the LLM pipeline entirely**. These are already in Phase 5's `ALWAYS_ESCALATING` set and surface deterministically in the brief today (Phase 5/6/7 machinery); no analyst is dispatched.
  - **Hygiene** (`T_STALE`) → **skip the LLM pipeline entirely**. It's a data-quality signal, not an analysis trigger.
  - **Corporate `T_FILING`** (blueprint routes it to "P2", a full earnings pipeline that doesn't exist yet) → **routes to A4**. A4 can extract evidence from the filing without needing P2's full earnings-model machinery.
  - Everything else per blueprint §9.2: Price/Volume/Level/Technical (`T_MOVE`, `T_GAP`, `T_VOLUME`, `T_ZONE_IN`, `T_STOP`, `T_TARGET`, `T_MA_CROSS`, `T_RSI`) → A2; Corporate `T_ANNOUNCE`/`T_CA` → A4; Macro (`T_MACRO`, `T_COMMODITY`) → A5.
  - The ≤2-analysts-per-ticker / escalate-to-P3-instead rule (blueprint §9.2 [HARD RULE], PIPE-03) still applies across whatever classes *do* dispatch an analyst.

### Pending-decision mechanism (PIPE-12)
- **D-06:** A WEAKENED/BROKEN thesis-status change with no D-tier to route to is recorded as a **new `EventType` value: `PENDING_DECISION`**, added to the existing closed vocabulary in `mcp_servers/idx_journal/tools/writes.py` (`COVERAGE, DELTA, EARNINGS, DECISION, REVIEW, CORPORATE_ACTION, OVERRIDE`). R3's synthesis calls `append_event(type="PENDING_DECISION", ...)` alongside writing the delta report; no new file/ledger format.
- **D-07:** Resolution is a **plain `commit_decision()` call** — no new tool. The operator reviews the delta report, then calls the existing `commit_decision` tool with the new rating/conviction and a reason. A later `commit_decision` commit on that ticker (after the `PENDING_DECISION` event) is itself the resolution signal — no explicit "resolved" flag needed.
- **D-08:** An unresolved `PENDING_DECISION` **keeps surfacing in every subsequent daily brief** until resolved. The brief must check for any position whose most recent thesis-relevant event is `PENDING_DECISION` with no later `commit_decision` commit, and keep showing it as an open item. This is a direct extension of the project's core value ("never lose a thesis or the reasoning behind it") — planning must design this open-items query against the event log / prediction ledger.

### Token budget & miscalibration gate
- **D-09:** Since billing is subscription-based (D-02), PIPE-15's pre-run spend check **parses the headless CLI's own usage/cost JSON output** (`claude -p --output-format json` reports token counts and an estimated USD cost per invocation regardless of billing plan). That figure is written into `RunLogRow.token_usage` (`engine/schema/run_log.py` — field already exists, currently always hardcoded to `0`) after each analyst/R3 call. Before starting a run, sum the trailing month from `ledger/run_log.jsonl` and abort if it would exceed the `IPS.md` ceiling.
- **D-10:** Phase 9 declares a **per-run ceiling of 100k tokens** (research/planning may adjust the exact constant with documented rationale; comfortably above blueprint §12.4's 30-60k estimate for 2 analysts + R3, revisit once real run data exists). This is a new declaration — no per-run ceiling exists anywhere in the repo today, only the $20/month figure in `policy/IPS.md`.
- **D-11:** The blueprint's `<20%` escalation-rate KPI (§14.2) and the research-proposed `>30%` circuit-breaker (PITFALLS.md Pitfall 19, PIPE-16) are **not the same threshold and are not reconciled to one number**: **20% is a monthly-review KPI** (informational, surfaced in the heartbeat/status report), **30% is the hard automated gate** that blocks further escalation and files the miscalibration report. Keep both, distinctly labeled.
- **D-12:** A `THRESHOLDS_MISCALIBRATED` report is a **committed markdown file** (e.g. `reports/miscalibration/YYYY-MM.md`), written through `idx-journal` like other reports, summarizing which tickers/trigger classes over-fired. It is **log-only** — it does not suspend or block future runs on any ticker. Muting/threshold changes remain a manual policy edit (`policy/muted_triggers.yml`), consistent with how Phase 5/6 already treat overrides as human-driven, not automatic.

### Claude's Discretion
- Exact wording/structure of the `PENDING_DECISION` open-items query (brief-side logic for "still open") — planner/researcher designs this against the existing event log and prediction ledger schema.
- The precise 100k-token-per-run constant is a starting point (D-10); Claude may adjust with documented rationale during planning if the blueprint's cost model or early real-run data suggests otherwise.
- Exact vocabulary-check word list (PIPE-05) and disconfirming-evidence section structure (PIPE-10) were not raised as a discussion area — build per the blueprint's [HARD RULE] wording (§8.2) and PIPE-07/PIPE-10's schema requirements, informed by the three-layer enforcement mechanism research/ARCHITECTURE.md §A3 already describes (schema + `SubagentStop` linter + CI check).
- Data-gap tiering inside analyst artifacts: reuse Phase 6's STRUCTURAL/DEGRADED/BLOCKING taxonomy (already established, `06-CONTEXT.md`) rather than inventing a new one, per FEATURES.md §3's proposal to generalize it to the analyst layer.

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Blueprint — agent design, hard rules, pipeline flow
- `IDX_RESEARCH_BLUEPRINT.md` §6.1/§6.2 — idx-data / idx-journal tool tables (names now superseded by the actual implementation; cross-check against `mcp_servers/`)
- `IDX_RESEARCH_BLUEPRINT.md` §8.1 — agent roster (A1–A5, R1–R3, D1–D3, tier/isolation table)
- `IDX_RESEARCH_BLUEPRINT.md` §8.2 — [HARD RULE 1] analysts may not rate; [HARD RULE 2] researchers may not introduce facts
- `IDX_RESEARCH_BLUEPRINT.md` §8.3 — agent file template (`.claude/agents/<id>.md` frontmatter + body shape)
- `IDX_RESEARCH_BLUEPRINT.md` §8.4 — A-tier output schema (`data_confidence`, `data_asof`, `sources`, `## Findings`/`## Changes since last run`/`## Data gaps`)
- `IDX_RESEARCH_BLUEPRINT.md` §9.1 — pipeline catalogue (P0–P7); Phase 9 = P0→P1 wiring only
- `IDX_RESEARCH_BLUEPRINT.md` §9.2 — daily flow / routing table, ≤2-analyst [HARD RULE], thesis_status transitions
- `IDX_RESEARCH_BLUEPRINT.md` §9.5 — interactive flow (already built in Phase 8; Phase 9 is the scheduled counterpart)
- `IDX_RESEARCH_BLUEPRINT.md` §10.1/§10.2 — component communication matrix, journal-unreachable-aborts [HARD RULE], Claude Routines orchestration description
- `IDX_RESEARCH_BLUEPRINT.md` §12.3/§12.4 — fallback priority order, cost model table, monthly budget check
- `IDX_RESEARCH_BLUEPRINT.md` §13.1/§13.3 — correlated agent error (informative, M4-scoped), cooling-off [HARD RULE] (PIPE-14)
- `IDX_RESEARCH_BLUEPRINT.md` §14.2/§14.5 — escalation-rate KPI, monthly token spend KPI

### Research — corrections and additions layered on the blueprint
- `.planning/research/ARCHITECTURE.md` §A3 — isolation enforcement (tool allowlists, `PreToolUse`/`SubagentStop` hooks), vocabulary-check three-layer mechanism, `CLAUDE_CODE_FORK_SUBAGENT=0` safety config
- `.planning/research/ARCHITECTURE.md` §A4 — orchestrator-writes-directly leak (L5) and its fix (`disallowedTools: Write, Edit`), provenance/citation-resolution linter requirement
- `.planning/research/ARCHITECTURE.md` §A7 — testing `routing.yml` as data, no LLM required
- `.planning/research/FEATURES.md` §3 — three-tier data-gap model (Structural/Degraded/Blocking), `UNVERIFIED` thesis-status proposal
- `.planning/research/FEATURES.md` §6 — `DECISION_PENDING`/disconfirming-evidence bridge proposal (superseded here by D-06/D-07/D-08's concrete mechanism)
- `.planning/research/PITFALLS.md` Pitfall 19 — hard budget check before any LLM pipeline starts (abort, don't warn), per-run ceiling, quiet-day/escalation-rate gate filing `THRESHOLDS_MISCALIBRATED`
- `.planning/research/STACK.md` §7 — Claude orchestration for M3: Routines vs. local Agent SDK/cron tradeoffs, Path A (OAuth connector) vs Path B (`.mcp.json`) risk detail
- `.planning/research/SUMMARY.md` Part 5 — Spike 3 pass/fail criterion and fallback ladder

### Repo — implemented precedent Phase 9 must build on, not redesign
- `policy/IPS.md` — "## Monthly Token Budget" ($20/month, only figure declared today) and "## Portfolio Value" sections
- `engine/schema/trigger.py` — canonical 17 `TriggerId` values (16 blueprint + `T_AUTO_REJECT`), `TRIGGER_CLASS` mapping, `ALWAYS_ESCALATING` frozenset
- `engine/schema/position.py` — `PositionBase.thesis_status` enum (`INTACT/STRENGTHENED/WEAKENED/BROKEN`), `rating`/`conviction` (write-protected), `invalidators`, `last_reviewed` (PIPE-14 source field)
- `engine/schema/run_log.py` — `RunLogRow.token_usage` (exists, currently hardcoded `0` in `scripts/daily_engine.py::_build_run_log_row`)
- `mcp_servers/idx_journal/tools/writes.py` — `commit_decision`, `append_event`, current `EventType` closed vocabulary, `_push_tolerantly` (line ~156)
- `mcp_servers/idx_journal/tools/reads.py` — `read_analysis_artifacts` (built; its own docstring flags that nothing writes `analysis/<ticker>/<date>/<agent>.md` yet — Phase 9 must add the write side)
- `engine/journal/cas.py` — `journal_lock`, `write_with_cas` (the atomic-write primitive the orchestrator must go through, never bypass, per PIPE-17)
- `scripts/daily_engine.py` — `run_date()`, the orchestration entry point Phase 9's LLM step is inserted into per D-03
- `.mcp.json` — existing stdio server config for `idx-data`/`idx-journal`, used unchanged per D-01
- `RUNBOOK.md` — Phase 8 "Known limits" section stating JRNL-07's caller-side half (`journal_health()` check before dispatch) is explicitly Phase 9's PIPE-17 contract
- `.planning/phases/05-trigger-risk-engine/05-CONTEXT.md` — trigger classes, `ALWAYS_ESCALATING` set (source for D-05)
- `.planning/phases/06-daily-brief-ledger-automation/06-CONTEXT.md` — STRUCTURAL/DEGRADED/BLOCKING data-gap taxonomy (reuse target, Claude's Discretion note above)
- `.planning/phases/07-scheduling-delivery-operations/07-CONTEXT.md` — `launchd` scheduling this phase's execution surface reuses (D-01)
- `.planning/phases/08-mcp-services-idx-data-idx-journal/08-CONTEXT.md` and `08-VERIFICATION.md` — MCP server implementation detail, explicit note that Spike 3 was deliberately deferred entirely to Phase 9

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `.mcp.json` (stdio config for `idx-data`/`idx-journal`) — reused unchanged for the local execution path (D-01)
- `engine/journal/cas.py`'s `journal_lock`/`write_with_cas` — the orchestrator calls MCP tools that already use this; no new atomic-write primitive needed
- `RunLogRow.token_usage` field — already exists, just needs a real value populated (D-09)
- `read_analysis_artifacts` MCP tool — read side is done; only the write side (`write_analysis_artifact` or equivalent) needs building
- Phase 6's three-tier data-gap taxonomy (STRUCTURAL/DEGRADED/BLOCKING) — reusable pattern for analyst `## Data gaps` sections

### Established Patterns
- All journal writes go through MCP tools using compare-and-swap + `flock`, never direct git/filesystem access from callers (`daily_engine.py`, `record_override.py` both already follow this)
- `_push_tolerantly` — every commit-producing write tool pushes to `main` after committing; this pattern extends naturally to whatever new write tool(s) Phase 9 adds
- Trigger classes and `ALWAYS_ESCALATING` triggers are already fully deterministic and don't currently touch any LLM — Phase 9 must not disturb `daily_engine.py`'s existing "ZERO TOKENS on a quiet day" guarantee (asserted by test) for triggers that skip the LLM pipeline per D-05

### Integration Points
- New LLM-dispatch step inserted into `scripts/daily_engine.py::run_date()`, after `write_triggers`/`write_risk`, before `load_brief_inputs`/`render_brief` (D-03)
- New `.claude/agents/{a2,a4,a5,r3}.md` files (directory currently empty except `.gitkeep`)
- New `policy/routing.yml` (does not exist yet)
- New write-side MCP tool on `idx-journal` for analysis artifacts (`analysis/<ticker>/<date>/<agent>.md`)
- New `PENDING_DECISION` value added to the `EventType` literal in `mcp_servers/idx_journal/tools/writes.py`

</code_context>

<specifics>
## Specific Ideas

- The operator explicitly favors keeping everything local and reusing the already-proven `launchd` + local-repo pattern from Phase 7/8 rather than introducing cloud infrastructure, OAuth, or a new billing surface for Phase 9.
- No new pip dependency should be introduced for the LLM runtime (headless Claude Code CLI, not the Agent SDK) — keeps `pyproject.toml`'s dependency set unchanged aside from whatever Phase 9's own tooling needs.

</specifics>

<deferred>
## Deferred Ideas

None — discussion stayed within phase scope. All four selected areas (execution surface, agent roster/routing, pending-decision mechanism, token budget/miscalibration) are Phase 9 implementation decisions, not new capabilities.

### Reviewed Todos (not folded)
None — `.planning/todos/pending/` had no entries relevant to Phase 9 (STATE.md: "Pending Todos: None yet").

</deferred>

---

*Phase: 09-analysis-pipeline*
*Context gathered: 2026-08-25*
