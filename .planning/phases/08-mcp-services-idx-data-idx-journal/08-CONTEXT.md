# Phase 8: MCP Services (idx-data, idx-journal) - Context

**Gathered:** 2026-08-25
**Status:** Ready for planning

<domain>
## Phase Boundary

Two MCP servers make the system's state interrogable in conversation and writable through a single doorway that fails loudly instead of silently overwriting:

- **`idx-data`** (read-only) — exposes quotes, price history, indicators, financials, announcements, corporate actions, flow, ownership, flags, macro, peers, triggers, and risk verdicts as named, typed tools. No general query interface.
- **`idx-journal`** (read/write, git-backed) — exposes thesis/policy reads, and gates any rating-or-conviction change behind one transactional call that writes the prediction row and the git commit together or not at all.

This is the **interactive** surface (INT-01/INT-02, blueprint M0) — answering ad-hoc chat questions and persisting decisions reached in conversation. It is explicitly **not** Phase 9's scheduled agent pipeline: Spike 3 (can a scheduled routine reach an MCP server without a blocking approval prompt) stays Phase 9's problem per the roadmap, and this phase does not attempt to resolve or pre-test it.

Roadmap ordering note (already decided, not reopened here): ship `idx-data` before `idx-journal` — de-risks transport, auth, and cold start on a server where a bug cannot corrupt state.

</domain>

<decisions>
## Implementation Decisions

### Journal write mechanism (supersedes a flagged PROJECT.md decision)
- **D-01:** `idx-journal` writes via **plain local `git` CLI** (`subprocess` add/commit/push) on the real working tree — the same mechanism `daily_engine.py` and `scripts/record_override.py` already use. This explicitly **revisits and reverses** PROJECT.md's "Journal writes via GitHub GraphQL `createCommitOnBranch`" Key Decision, which was already flagged `⚠️ Revisit — unproven design`. Its rationale ("scale-to-zero compute has no durable disk") no longer matches reality: Spike 1 (Phase 2) settled hosting as the operator's own persistent Mac, and Postgres already runs there locally (Phase 3 D-03/D-04). No GraphQL API, no second git-write code path, no new token-scoping decision.
- **D-02:** `idx-journal` operates on the **same working tree** `daily_engine.py` already commits to — not a separate clone. This means two processes (an interactive chat write and the scheduled cron commit) can genuinely race on the same tree, which is exactly the scenario JRNL-02's compare-and-swap has to survive.
- **D-03:** Concurrent writers are serialized with an **advisory file lock (`flock`) around the git write critical section, plus a local HEAD compare-and-swap** (and a per-field prior-blob check, JRNL-03) before committing. No remote CAS via GitHub's API — the race is local, so the lock and check are local. A losing writer re-reads and retries within a bound.
- **D-04:** A local commit stands on its own even if the subsequent `git push` fails — matching `daily_engine.py`'s `_push()` precedent exactly. Push failure is logged/retried, not rolled back; the tool call reports the write as successful with a "not yet pushed" note if push failed.

### Transport & auth
- **D-05:** Both servers run as **local subprocesses over stdio**, launched by Claude Code via `.mcp.json` — no network exposure, no OAuth, no public deployment. This matches the operator's-own-Mac reality directly and avoids building infrastructure (`RemoteAuthProvider`/`JWTVerifier`, public reachability) that only Phase 9's Spike 3 would need.
- **D-06:** DSVC-05's "access is authenticated" requirement is satisfied by the **stdio process boundary itself** — Claude Code's own trust of `.mcp.json` plus single-operator/single-machine reality is the authentication. No separate read-only vs. write token split; there's no realistic local leak path that would justify it right now.
- **D-07:** Phase 8 does **not** attempt an early reachability probe for Spike 3, despite the roadmap's Phase 8 notes suggesting one ("front-loads half of Spike 3"). Operator explicitly chose to leave Spike 3 fully deferred to Phase 9 — flagged as a **deferred idea**, not silently dropped (see `<deferred>`).

### idx-data tool surface
- **D-08:** **One named, typed tool per DSVC-01 concern** (not grouped/bundled tools) — matches "no general query interface" most literally and maps 1:1 onto existing Postgres tables (`ohlcv`, `flow`, `indicators`, `financials`, `announcements`, `corporate_actions`, `ownership`, `ticker_flags`, `macro`, `trigger_runs`/`triggers`, `risk_verdicts`). The blueprint §6.1 tool table is the starting signature set — `screen` is explicitly excluded (M6/weekly screener is out of scope for this milestone per PROJECT.md).
- **D-09:** `get_peers` reads **frontmatter `sector`** (from `positions/*.md` and `watchlist/*.md`) in addition to Postgres — there is no sector/peers table in `infra/schema.sql`; sector is only a free-text field on the thesis files. Since `idx-data` is read-only, reading git-tracked frontmatter alongside Postgres doesn't cross any write-boundary rule. This is a thin peer set (scoped to the 7 tracked tickers in `universe/tracked.yml`), not a real sector universe — comparable in spirit to `T_COMMODITY`'s deliberate inertness in Phase 5.
- **D-10:** `get_triggers`/`get_risk` default to the **latest `trigger_run`/`risk_verdict`** for a ticker, with an optional date parameter to pull a specific historical run — covers both "what's the state right now" and "why did this fire on the 12th" without a second tool.
- **D-11:** Every `idx-data` tool response uses a **shared response envelope** (a common Pydantic base — `as_of`, `source`, `data`, explicit nulls/gaps) rather than ad hoc per-tool shapes. This structurally enforces DSVC-02 (as-of date + source on every response) and criterion 1 (nulls explicit, not omitted) once, echoing the three-tier gap taxonomy pattern already established in `engine/brief/gaps.py`.

### `commit_decision()` write semantics (JRNL-04)
- **D-12:** `thesis_hash` / `thesis_hash_commit` on the new `PredictionRow` reference the **pre-edit HEAD** — the blob sha and commit sha of the position file *as it stood before this call*, computed via `git hash-object` on current content before any write happens. This avoids a forward reference to a commit that doesn't exist yet (no two-commit pattern needed, unlike `daily_engine.py`'s run-log row), reads naturally as "the thesis this decision was made against," and doubles as the value JRNL-03's compare-and-swap checks against.
- **D-13:** JRNL-05 ("a position update touching rating/conviction outside the transaction is rejected") is enforced by **two distinct tools, field-checked at the schema level** — `update_position(fields)` for everything else (fair_value, stop, targets, invalidators, notes) whose Pydantic model structurally excludes `rating`/`conviction`; `commit_decision(rating, conviction, reason, ...)` is the only tool that can touch them. The guarantee lives in the type system, not a runtime branch.
- **D-14:** `commit_decision()` requires a **mandatory free-text reason** parameter, mirroring OVR-01's override discipline (`record_override.py`) — no menu selection, a real sentence, feeding directly into the commit message. `PredictionRow.note` stays optional on the schema; the reason requirement is enforced by the tool, not the row.
- **D-15:** Commit messages follow the repo's existing `prefix(REQ-ID): subject` convention (`ovr(OVR-01): ...`, `ops(OPS-02): ...`) — e.g. `journal(JRNL-04): BBCA HOLD conv3 -> SELL conv4 -- T_STOP breached 2026-08-24, ...`. One-line subject, full reason text in the body. Keeps `git log` greppable by requirement ID like every other commit in this repo.

### Claude's Discretion
- Exact final tool name list and signatures for `idx-data`/`idx-journal` (e.g. whether `get_daily_triggers` keeps the blueprint's exact name, whether `get_calibration` ships in Phase 8 or waits) — blueprint §6 gives a starting signature table; DSVC-01/JRNL-01..07 are the binding requirements. Resolve any gap between the two in favor of the requirements.
- `write_analysis_artifact` / `read_analysis_artifacts` from blueprint §6.2 write to/read from `analysis/<T>/<date>/<agent>.md`, which only starts getting populated in Phase 9. Whether these ship as functional-but-empty tools in Phase 8 or are deferred entirely to Phase 9 is left to planning — noted so it isn't scope-crept in either direction by accident.
- Exact flock file path/scope and retry-bound tuning for D-03.
- Whether `idx-data` and `idx-journal` share a FastMCP process or run as two separate processes (blueprint splits them "so you can grant a session read-only access when you don't trust it to mutate state" — the read/write split itself is not up for debate, only the process topology).

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Blueprint & requirements (binding)
- `IDX_RESEARCH_BLUEPRINT.md` §6 (MCP servers) — original `idx-data`/`idx-journal` tool signature tables (§6.1, §6.2); note `record_prediction` is superseded by `commit_decision()` per PROJECT.md Key Decisions, and `screen` (§6.1) is out of scope (M6)
- `.planning/REQUIREMENTS.md` — DSVC-01..05, JRNL-01..07, INT-01..02 (exact binding requirement text for this phase)
- `.planning/ROADMAP.md` Phase 8 section — goal, success criteria, "ship idx-data before idx-journal," parallel-with-Phase-6/7 note

### Decisions this phase revisits or depends on
- `.planning/PROJECT.md` Key Decisions table — the flagged `⚠️ Revisit — unproven design` GraphQL journal-write decision (superseded by D-01 above), the `commit_decision()`-replaces-`record_prediction` decision, and the Constraints section ("no dual-write," "journal MCP unreachable → pipelines abort")
- `.planning/phases/02-idx-access-host-foundation/02-SPIKE-1-RECORD.md` — hosting decision evidence (operator's own Mac, no VM)
- `.planning/phases/03-market-data-ingestion/03-CONTEXT.md` D-03/D-04 — Postgres runs locally via Docker Compose on the same machine
- `.planning/phases/07-scheduling-delivery-operations/07-CONTEXT.md` D-04 — confirms operator's Mac as the production host, local-only notification precedent
- `.planning/phases/01-governance-policy-thesis-foundation/01-CONTEXT.md` D-31 — `security_id`/thesis continuity mechanics relevant to journal reads across `watchlist/` → `positions/` promotion

### Code precedent (existing patterns to match, not reinvent)
- `scripts/daily_engine.py` — local `git` subprocess commit/push pattern, `_push()`'s "commit stands even if push fails" precedent, the two-commit workaround for facts that don't exist pre-commit (why D-12 deliberately avoids needing that here)
- `scripts/record_override.py` — mandatory free-text reason pattern, `_commit_subject()` message convention, duplicate-guard pattern
- `engine/journal/frontmatter_io.py` — the existing single choke point for `positions/`/`watchlist/` frontmatter read/write (`read_thesis_file`/`write_thesis_file`); any new journal write tool must go through this, not a second frontmatter writer
- `engine/schema/prediction.py` — `PredictionRow` fields, incl. `thesis_hash`/`thesis_hash_commit`/`backdated` provenance fields D-12 reasons about
- `engine/brief/gaps.py` — the three-tier gap taxonomy pattern D-11's shared envelope echoes
- `infra/schema.sql` — table catalogue idx-data's tools map onto (`ohlcv`, `flow`, `index_daily`, `ticker_flags`, `announcements`, `corporate_actions`, `financials`, `ownership`, `macro`, `indicators`, `trigger_runs`, `triggers`, `risk_verdicts`)
- `docker-compose.yml` — comment already flags "Phase 8 will add the idx-data / idx-journal services here"
- `engine/config.py` — `Settings.github_token` field already reserved (comment: "Phase 8 adds an MCP token"); repurpose for whatever local auth D-06 ends up needing, not necessarily GitHub API auth now that D-01 dropped GraphQL

### Stack guidance
- `CLAUDE.md` §1/§7 — FastMCP 3.4.5 version pin, SSE-deprecated/streamable-HTTP note (moot for stdio per D-05 but relevant if D-05 is ever revisited toward localhost HTTP), `StaticTokenVerifier`/`JWTVerifier`/`RemoteAuthProvider` options (not used per D-05/D-06, kept as the documented escape hatch)

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `engine/journal/frontmatter_io.py` (`read_thesis_file`/`write_thesis_file`, ruamel-backed one-line-diff handler) — the only sanctioned frontmatter I/O; `idx-journal`'s write tools call into this, they do not reimplement it
- `engine/ledger/store.py` (`write_graded_fields`, `read_predictions`) — existing predictions.jsonl read/append primitives to build `commit_decision()`'s ledger-row half on
- `engine/schema/*.py` (`PredictionRow`, `Position` discriminated union, `OverrideEntry`) — typed contracts to reuse for MCP tool I/O validation, consistent with the project's one-Pydantic-vocabulary approach
- `infra/schema.sql` tables — direct read targets for every `idx-data` tool; no new ETL needed for Phase 8 itself
- `mcp/idx_data/`, `mcp/idx_journal/` — already scaffolded (currently empty) directories from Phase 1's repo layout; this is where the two servers land

### Established Patterns
- Local `git` subprocess commit/push, never a library-mediated remote API — `daily_engine.py` and `record_override.py` both do this; D-01/D-02 make `idx-journal` the third
- `prefix(REQ-ID): subject` commit message convention, consistent across `ops(OPS-02):`, `ovr(OVR-01):` — D-15 extends it to `journal(JRNL-04):`
- Mandatory free-text reason, no menu selection, for anything that overrides or changes a rated call — `record_override.py`'s pattern, now D-14
- Settings/config: typed `pydantic-settings` `Settings` class with `IDX_` env prefix, `extra="forbid"`, fail-fast on missing required fields (`engine/config.py`) — any new MCP-server config should extend this class, not introduce a second config mechanism

### Integration Points
- Both servers connect via `.mcp.json` at the repo root (not yet created) per D-05
- `idx-journal`'s write path touches the same working tree as `scripts/daily_engine.py` and `scripts/record_override.py` — the flock (D-03) must be shared/compatible with whatever (if anything) those scripts already do to avoid racing the journal, since none of them currently lock

</code_context>

<specifics>
## Specific Ideas

No specific UI/formatting requests — there is no UI for this phase (MCP tools consumed by a chat surface, per the roadmap). The specific, concrete asks captured above are the write-mechanism reversal (D-01) and the pre-edit-HEAD provenance resolution (D-12) — both are correctness decisions the operator weighed in on directly rather than open-ended preferences.

</specifics>

<deferred>
## Deferred Ideas

- **Early Spike 3 reachability probe** — the roadmap's Phase 8 notes suggest a lightweight scheduled-context reachability test here would "front-load half of Spike 3." Operator explicitly declined (D-07) to do this now; Spike 3 stays entirely Phase 9's scoped problem. Revisit if Phase 9 planning wants a head start.
- **Read-only vs. write token split for local auth** — considered and rejected for now (D-06) as protecting against a leak path that doesn't realistically exist on a single-operator local machine. Revisit if the transport model ever moves off stdio (e.g., toward localhost HTTP or remote).
- **Real sector/peers universe** — `get_peers` (D-09) is deliberately thin, scoped to the 7 tracked tickers' self-declared frontmatter sector. A real sector/peer dataset is M6 (screener) territory, already out of scope for this milestone.

</deferred>

---

*Phase: 08-mcp-services-idx-data-idx-journal*
*Context gathered: 2026-08-25*
