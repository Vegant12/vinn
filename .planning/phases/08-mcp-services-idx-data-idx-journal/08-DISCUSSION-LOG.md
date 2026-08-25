# Phase 8: MCP Services (idx-data, idx-journal) - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-08-25
**Phase:** 08-mcp-services-idx-data-idx-journal
**Areas discussed:** Journal write mechanism, Transport & auth model, idx-data tool surface, commit_decision() write semantics

---

## Journal write mechanism

| Option | Description | Selected |
|--------|-------------|----------|
| Local git CLI | subprocess git add/commit/push on the real working tree, matching daily_engine.py | ✓ |
| Keep GitHub GraphQL CAS | createCommitOnBranch with expectedHeadOid, as originally decided in PROJECT.md | |

**User's choice:** Local git CLI — explicitly reverses the flagged PROJECT.md "unproven design" decision.
**Notes:** Rationale for the reversal: the GraphQL design's premise (scale-to-zero compute, no durable disk) no longer matches reality now that Spike 1 settled hosting as the operator's own persistent Mac.

| Option | Description | Selected |
|--------|-------------|----------|
| Same working tree | idx-journal operates on the identical checkout daily_engine.py uses | ✓ |
| Separate clone | idx-journal keeps its own dedicated local clone | |

**User's choice:** Same working tree.

| Option | Description | Selected |
|--------|-------------|----------|
| flock + local HEAD compare-and-swap | Advisory file lock + local HEAD/blob check before committing, retry within bound | ✓ |
| Remote CAS only | expectedHeadOid against origin, no local locking | |

**User's choice:** flock + local HEAD compare-and-swap.

| Option | Description | Selected |
|--------|-------------|----------|
| Commit stands, push retried/logged | Matches daily_engine.py's _push() precedent | ✓ |
| Write only succeeds once pushed | Push treated as part of the atomic write | |

**User's choice:** Commit stands, push retried/logged.

---

## Transport & auth model

| Option | Description | Selected |
|--------|-------------|----------|
| Local stdio via .mcp.json | Zero network exposure, zero auth complexity | ✓ |
| Localhost HTTP + static bearer token | Long-lived local processes, reachable by more clients | |
| Public HTTPS + OAuth now | Front-loads Spike 3-adjacent complexity | |

**User's choice:** Local stdio via .mcp.json.

| Option | Description | Selected |
|--------|-------------|----------|
| Trust local process boundary / static token | stdio process boundary IS the auth | ✓ |
| Separate read-only token from write token | Distinct tokens even locally | |

**User's choice:** Trust the local process boundary.

| Option | Description | Selected |
|--------|-------------|----------|
| No — fully deferred to Phase 9 | Spike 3 stays entirely Phase 9's problem | ✓ |
| Do an early reachability probe here | Roadmap notes suggest this front-loads half of Spike 3 | |

**User's choice:** No — fully deferred to Phase 9.
**Notes:** Roadmap's Phase 8 notes explicitly suggest an early probe would help; user declined anyway. Captured as a deferred idea, not silently dropped.

---

## idx-data tool surface

| Option | Description | Selected |
|--------|-------------|----------|
| One tool per concern | 12-13 named tools mapping 1:1 onto DSVC-01 concerns and existing schema tables | ✓ |
| Grouped by workflow | Fewer, coarser bundled tools | |

**User's choice:** One tool per concern.

| Option | Description | Selected |
|--------|-------------|----------|
| idx-data reads frontmatter sector too | Joins Postgres with positions/watchlist sector field | ✓ |
| get_peers is a deliberate stub | Explicit "no peer universe data" response, like T_COMMODITY | |

**User's choice:** idx-data reads frontmatter sector too — thin peer set across the 7 tracked tickers.

| Option | Description | Selected |
|--------|-------------|----------|
| Latest run + optional date parameter | Default to latest, accept a date for historical lookups | ✓ |
| Latest run only | No date parameter | |

**User's choice:** Latest run + optional date parameter.

| Option | Description | Selected |
|--------|-------------|----------|
| Shared response envelope | One Pydantic base for as_of/source/data/gaps across all tools | ✓ |
| Per-tool response shapes | Each tool defines its own convention | |

**User's choice:** Shared response envelope.

---

## commit_decision() write semantics

| Option | Description | Selected |
|--------|-------------|----------|
| The pre-edit HEAD | thesis_hash/thesis_hash_commit reference state before this call | ✓ |
| The new commit this call produces | Requires a two-commit pattern like daily_engine.py's run_log | |

**User's choice:** The pre-edit HEAD.

| Option | Description | Selected |
|--------|-------------|----------|
| Two distinct tools, field-checked | update_position() structurally excludes rating/conviction; commit_decision() is the only path | ✓ |
| One tool, runtime branching | Single write_position tool with an if-branch | |

**User's choice:** Two distinct tools, field-checked.

| Option | Description | Selected |
|--------|-------------|----------|
| Yes, mandatory free-text reason | Mirrors OVR-01's override discipline | ✓ |
| No — PredictionRow's own fields are enough | Rely on the optional `note` field | |

**User's choice:** Yes, mandatory free-text reason.

| Option | Description | Selected |
|--------|-------------|----------|
| Yes — journal(JRNL-04): TICKER ... | Follows prefix(REQ-ID): subject convention already used repo-wide | ✓ |
| Free-form narrative, no fixed prefix | Breaks from existing convention | |

**User's choice:** Yes — journal(JRNL-04): TICKER rating conv change + reason summary.

---

## Claude's Discretion

- Exact final tool names/signatures beyond the blueprint §6 starting table, reconciled against DSVC-01/JRNL-01..07
- Whether `write_analysis_artifact`/`read_analysis_artifacts` ship (functionally empty) in Phase 8 or wait for Phase 9
- flock file path/scope and retry-bound tuning
- Whether idx-data and idx-journal share one FastMCP process or run as two

## Deferred Ideas

- Early Spike 3 reachability probe (roadmap suggested it, operator declined for this phase)
- Read-only vs. write token split for local auth (revisit if transport moves off stdio)
- Real sector/peers universe beyond the 7 tracked tickers (M6 screener territory, already out of scope)
