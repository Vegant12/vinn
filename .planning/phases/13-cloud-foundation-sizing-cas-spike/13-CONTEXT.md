# Phase 13: Cloud Foundation — Sizing & CAS Spike - Context

**Gathered:** 2026-09-14
**Status:** Ready for planning

<domain>
## Phase Boundary

Two independent, non-parallelizable-with-later-phases tracks, per `ROADMAP.md`:

1. **Neon sizing & cutover** — provision Neon Postgres, size it against the measured 26 MB local baseline (not the stale ~135 MB/1.1M-row projection), prove a `pg_dump`/`pg_restore` round trip reconciles per-table row counts exactly, and measure the Mac's ETL/daily-engine WAN-write wall-clock cost against an agreed budget.
2. **GraphQL CAS spike** — a standalone spike against a disposable scratch GitHub repo proving (or explicitly disproving) that `createCommitOnBranch` + `expectedHeadOid` correctly resolves a deliberately injected lost-response scenario and rejects a genuine two-writer race. The fallback if it fails is already decided (see Prior Decisions below) — this phase's job is to produce the PASS/FAIL evidence, not to re-litigate the fallback.

Nothing else. This phase does not move `idx-data`/`idx-journal` to Cloud Run (Phase 14/16), does not touch the Mac's own commit paths (Phase 15), and does not build any TA/screener/reflection feature.

</domain>

<decisions>
## Implementation Decisions

### Neon Account & Provisioning
- **D-01:** Operator already has a Neon account — provisioning creates/uses a project inside that existing account, not a new signup flow.
- **D-02:** Start on **Neon Free** (0.5 GB storage, 100 CU-h/mo). Do not pre-provision Launch. The 26 MB baseline is ~5% of Free's ceiling — research's default recommendation, confirmed by the operator. Upgrade to Launch (~$1–6/mo estimated) is a documented fallback that triggers only if actual measured usage binds it (e.g. the screener's future universe-wide storage), not provisioned speculatively now.
- **D-03:** No operator preference between `us-central1` / `us-east1` / `us-west1` (Cloud Run's free-tier-eligible regions). Region selection is **Claude's discretion at planning time** — pick whichever region Neon best supports for free-tier availability, and **record the specific region chosen** so Phase 14 inherits it rather than re-deciding independently. Both Neon and the future Cloud Run deployment (Phase 14) should land in the same region.

### Claude's Discretion
The following gray areas were surfaced during discussion but the operator chose not to discuss them further, preferring to let research/planning propose defaults:
- **WAN-write wall-clock budget** — what ceiling counts as "the Neon migration works" for the Mac's nightly ETL + daily-engine writes over the network (`SUMMARY.md`'s open item #10: "the acceptance criterion... should be agreed as a measured wall-clock budget, not 'it completed once in testing'"). Propose a concrete number backed by a real measured baseline (e.g. current local run time × some multiplier, or an absolute ceiling tied to the 20:00/22:00 WIB launchd schedule) rather than leaving it open-ended.
- **CAS spike rigor/timebox** — how much effort to sink into the lost-response and two-writer-race tests (`PITFALLS.md` notes this design has zero production prior art) before declaring PASS or FAIL. Propose a bounded, time-boxed test plan with explicit pass/fail criteria per `PITFALLS.md`'s recommended contract-test approach (real disposable repo, never a mocked GraphQL client).
- **Cutover execution mechanics** — `STACK.md` recommends pausing the nightly `launchd` job for one night to do the `pg_dump`/`pg_restore` cutover cleanly. Scheduling and rollback plan (what happens if Neon is unreachable/slow immediately post-cutover) are left to the plan.

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Neon sizing & migration mechanics
- `.planning/research/STACK.md` §2 ("Managed Postgres — Neon") — pricing/tiers, region and connection-pooling guidance, `pg_dump`/`pg_restore` vs logical-replication cutover mechanics (use the **unpooled** connection string for `pg_dump`, pooled for everyday MCP traffic)
- `.planning/research/SUMMARY.md` — Phase 13 rationale (first section under "Phase 1" in the phase-by-phase breakdown) and the "Notes for Requirements Definition" open-item #10 (WAN-write budget)
- `.planning/research/ARCHITECTURE.md` §"Neon Postgres" row in the component table — sizing new `ta_*` tables against the free tier ceiling

### GraphQL CAS spike
- `.planning/research/ARCHITECTURE.md` — `JournalBackend` protocol design, `LocalCloneBackend`/`GraphQLBackend` split, split-brain analysis (why `expectedHeadOid` alone is insufficient once the Mac keeps writing locally too — relevant context even though Phase 15's actual fix is out of scope here)
- `.planning/research/PITFALLS.md` Pitfall 4 ("Retrying a GraphQL commit mutation is not idempotent...") — the specific ambiguous-outcome failure mode this spike must probe, and its recommended mitigations (idempotency tokens, single-mutation multi-file batching, contract test against a real disposable repo, explicit two-writer-race test)
- `engine/journal/cas.py` — the existing, proven local flock-based CAS design (`read_cas_token`, `cas_check`, `journal_lock`) that the GraphQL spike's contract should be judged against/compatible with

### Requirements & prior decisions
- `.planning/REQUIREMENTS.md` — CLOUD-04, CLOUD-05, JRNL-10, JRNL-13 (this phase's requirements); "Operator Decisions Recorded at Definition" table — the CAS spike fallback ("writes stay local, reads go cloud" if JRNL-10 fails) and the "Universe TA storage: Hybrid" decision were **already made** at requirements time and must not be re-litigated in this phase
- `.planning/ROADMAP.md` §"Phase 13: Cloud Foundation — Sizing & CAS Spike" — the five success criteria this phase's plan must satisfy

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `engine/journal/cas.py` — the existing local CAS primitive (`read_cas_token`, `pre_edit_blob_sha`, `cas_check`, `journal_lock`). Not reused directly by the GraphQL spike (no filesystem in Cloud Run), but its documented pitfalls (check-then-lock TOCTOU, capturing tokens at read time not from a half-edited working file) are the exact class of bug the GraphQL spike must independently avoid.
- `engine/etl/db.py` — existing Postgres connection helper; the DSN swap point for the Neon cutover.
- `engine/config.py`'s typed `Settings` (OPS-08: fail-fast, `.env` outside version control, `extra="forbid"`) — extend with a Neon DSN setting rather than inventing a new config pattern.

### Established Patterns
- `psycopg[binary,pool]` with `psycopg_pool.ConnectionPool` is already the project's driver choice — Neon's pooled (`-pooler`) endpoint slots in without a new dependency.
- `(source, run_key)` idempotency keys already exist in `etl_run_log` — the same discipline should extend to any Neon WAN-write retry logic and to the CAS spike's idempotency-token design (per PITFALLS.md Pitfall 4).

### Integration Points
- `docker-compose.yml`'s local Postgres 18 is the `pg_dump` source for the cutover.
- `engine/etl/db.py` and both MCP servers' DB connection points are where the DSN changes from local to Neon take effect.

</code_context>

<specifics>
## Specific Ideas

No specific implementation examples given beyond the decisions above — operator deferred WAN-write budget, spike rigor, and cutover mechanics to research/planning's judgment, informed by the named research docs.

</specifics>

<deferred>
## Deferred Ideas

None — discussion stayed within phase scope. (WAN-write budget, CAS spike rigor, and cutover execution are not deferred to another phase — they remain in-scope for Phase 13's plan, just left to Claude's discretion per the Decisions section above.)

</deferred>

---

*Phase: 13-cloud-foundation-sizing-cas-spike*
*Context gathered: 2026-09-14*
