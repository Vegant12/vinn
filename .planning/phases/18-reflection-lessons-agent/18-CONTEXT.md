# Phase 18: Reflection & Lessons Agent - Context

**Gathered:** 2026-10-03
**Status:** Ready for planning

<domain>
## Phase Boundary

An R-tier reflection agent reads thesis diffs (git history of `positions/`), `ledger/overrides.jsonl` and stored R3 artifacts, and writes `policy/lessons.md`. Scope is process-conformance only. Lessons reach R-tier judgment on future runs, every lesson separates OBSERVATION from HYPOTHESIS and cites resolvable artifacts, generalisation is gated by an operator-set occurrence floor, and the file is bannered with the live graded-prediction count (0 today) and guarded by a CI language ban. No calibration, hit-rate or alpha work (REFL-03/04 stay deferred).

</domain>

<decisions>
## Implementation Decisions

### Agent shape and trigger
- **D-01:** New standalone R-tier agent in `.claude/agents/` with its own tool allowlist: read-only on thesis diffs, overrides and R3 artifacts; write limited to `lessons.md`. `r3` is not modified.
- **D-02:** Runs on demand via an operator-run script (like `scripts/record_override.py`). No scheduler dependency (launchd job is currently unloaded), no unattended token spend.
- **D-03:** `lessons.md` writes go through the idx-journal MCP (CAS/no-dual-write discipline from Phases 15/16), not direct file writes.

### Lesson format and citation
- **D-04:** Each lesson is a fenced YAML block (id, observation, hypothesis, citations[], instance_count, first_seen, last_seen, status) validated by a Pydantic model in CI, matching the repo's schema-first pattern.
- **D-05:** Citations are resolvable references: git commit SHA + path for thesis diffs, an `overrides.jsonl` row id/date, or an analysis artifact path. CI verifies each resolves to a real object.
- **D-06:** Scope is conformance patterns only (e.g. thesis edited without falsifier update, override without reason quality, R3 artifact missing citations). Nothing about price outcomes; override-theme clustering is excluded.

### Occurrence floor and staleness
- **D-07:** The minimum-occurrence floor is an operator constant in `policy/IPS.md` frontmatter (default 3), read by code.
- **D-08:** Below the floor, patterns are recorded as unpromoted OBSERVATIONs with counts, no HYPOTHESIS, and are not injected.
- **D-09:** Lessons are superseded, never deleted: retired entries stay in the file marked `superseded` with a reason; git history is the audit trail.

### Injection and CI language ban
- **D-10:** Lessons are injected into `r3` via `read_policy` (the only R-tier agent that exists; D3 does not). The contract is written so a future D3 reuses the same read path.
- **D-11:** Only floor-met, non-superseded lessons are injected, with a cap on count/size so the prompt cannot grow unbounded.
- **D-12:** A pytest check scans `lessons.md` for probability / hit-rate / win-rate / percent-correct style language against a term list held in a policy file (tunable without a code edit). The banner's graded-prediction count must match the live ledger count.

### Claude's Discretion
- Exact Pydantic field names, the cap value, banned-term list contents, script name, and agent prompt wording.

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Requirements and roadmap
- `.planning/ROADMAP.md` §Phase 18 — goal and success criteria
- `.planning/REQUIREMENTS.md` §Reflection and Lessons — REFL-01/02/05/06/07 (REFL-03/04 deferred)
- `IDX_RESEARCH_BLUEPRINT.md` — lessons.md role (lines ~170, 510, 616, 709, 985), architectural rules (A-tier no ratings; R-tier cites A-tier)

### Inputs and conventions
- `ledger/README.md` §overrides.jsonl — override log schema, append-only rules
- `engine/schema/override.py` — `OverrideEntry` schema
- `scripts/record_override.py` — operator-script precedent
- `.claude/agents/r3.md` — existing R-tier agent contract and tool allowlist pattern
- `policy/lessons.md` — current empty stub with injection point
- `policy/IPS.md` — home for the occurrence-floor constant
- `engine/tests/test_policy_docs.py` — existing policy CI check precedent

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `mcp__idx-journal__read_policy` / write path: injection read and journal-mediated write
- `engine/schema/*` Pydantic models: pattern for lesson schema
- `engine/tests/test_policy_docs.py`: CI precedent for policy-file checks

### Established Patterns
- Schema-first validation in CI; append-only ledger discipline; operator scripts under `scripts/`

### Integration Points
- `.claude/agents/r3.md` (reads lessons), `policy/IPS.md` (floor), `ledger/predictions.jsonl` (graded count for banner)

</code_context>

<specifics>
## Specific Ideas

No specific requirements beyond the decisions above.

</specifics>

<deferred>
## Deferred Ideas

- Override-theme clustering (why D3 rejections were overridden): excluded to avoid implied performance claims; revisit when calibration exists.
- Wiring lessons into a D3 decision agent: contract defined now, wiring when D3 exists.
- Scheduled/event-driven reflection runs: after the launchd pipeline is repaired.

</deferred>

---

*Phase: 18-reflection-lessons-agent*
*Context gathered: 2026-10-03*

## Planning-time Resolutions (2026-10-03, operator-confirmed)

- **R-01 (amends D-01/D-10):** Add a `get_lessons` idx-journal tool that filters floor-met, non-superseded lessons and caps count/size (D-11). `r3` receives a minimal prompt line plus `get_lessons` allowlist entry. D-01's "r3 not modified" is relaxed to this narrow edit only.
- **R-02:** `scripts/run_reflection.py` pre-assembles git-history evidence (thesis diffs, overrides, R3 artifacts). The agent writes prose only; a CAS-write `write_lessons` tool persists it. Counts, floor checks and banner are computed by code. No Protocol/GraphQL history methods.
