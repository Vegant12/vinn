# Phase 13: Cloud Foundation — Sizing & CAS Spike - Research

**Researched:** 2026-09-14
**Domain:** Managed Postgres provisioning/cutover (Neon) + GitHub GraphQL compare-and-swap spike (`createCommitOnBranch`/`expectedHeadOid`)
**Confidence:** MEDIUM-HIGH. HIGH on everything verified live against this machine (DB size/row counts, `gh`/`psql`/`pg_dump`/`docker` versions and auth state) or against official docs fetched this session. LOW-MEDIUM, explicitly, on GraphQL CAS behavior under ambiguous/concurrent outcomes — no production prior art exists anywhere, confirmed again this session, and this research does not manufacture that prior art either.

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

**Neon Account & Provisioning**
- **D-01:** Operator already has a Neon account — provisioning creates/uses a project inside that existing account, not a new signup flow.
- **D-02:** Start on **Neon Free** (0.5 GB storage, 100 CU-h/mo). Do not pre-provision Launch. The 26 MB baseline is ~5% of Free's ceiling — research's default recommendation, confirmed by the operator. Upgrade to Launch (~$1–6/mo estimated) is a documented fallback that triggers only if actual measured usage binds it (e.g. the screener's future universe-wide storage), not provisioned speculatively now.
- **D-03:** No operator preference between `us-central1` / `us-east1` / `us-west1` (Cloud Run's free-tier-eligible regions). Region selection is **Claude's discretion at planning time** — pick whichever region Neon best supports for free-tier availability, and **record the specific region chosen** so Phase 14 inherits it rather than re-deciding independently. Both Neon and the future Cloud Run deployment (Phase 14) should land in the same region.

### Claude's Discretion
The following gray areas were surfaced during discussion but the operator chose not to discuss them further, preferring to let research/planning propose defaults:
- **WAN-write wall-clock budget** — what ceiling counts as "the Neon migration works" for the Mac's nightly ETL + daily-engine writes over the network. Propose a concrete number backed by a real measured baseline (e.g. current local run time × some multiplier, or an absolute ceiling tied to the 20:00/22:00 WIB launchd schedule) rather than leaving it open-ended.
- **CAS spike rigor/timebox** — how much effort to sink into the lost-response and two-writer-race tests (`PITFALLS.md` notes this design has zero production prior art) before declaring PASS or FAIL. Propose a bounded, time-boxed test plan with explicit pass/fail criteria per `PITFALLS.md`'s recommended contract-test approach (real disposable repo, never a mocked GraphQL client).
- **Cutover execution mechanics** — `STACK.md` recommends pausing the nightly `launchd` job for one night to do the `pg_dump`/`pg_restore` cutover cleanly. Scheduling and rollback plan (what happens if Neon is unreachable/slow immediately post-cutover) are left to the plan.

### Deferred Ideas (OUT OF SCOPE)
None — discussion stayed within phase scope. WAN-write budget, CAS spike rigor, and cutover execution are not deferred to another phase — they remain in-scope for Phase 13's plan, just left to Claude's discretion per the Decisions section above.
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| CLOUD-04 | PostgreSQL runs on Neon, and the Mac's ETL and daily engine complete their writes over WAN within a measured, agreed wall-clock budget — not "it completed once" | §1 (Neon provisioning), §2 (WAN-write budget proposal with measured local baseline), Pitfalls 1–2 below |
| CLOUD-05 | Neon cutover is proven by a `pg_dump`/`pg_restore` round trip with per-table row counts reconciled against the 26 MB local baseline | §1.4 (cutover mechanics), §1.5 (verified current per-table row counts to reconcile against) |
| JRNL-10 | The GraphQL CAS spike proves a deliberately injected lost-response scenario resolves correctly, verified by re-reading real git history on a scratch repo — not against a mocked client | §3 (spike design, idempotency-token protocol, pass/fail criteria) |
| JRNL-13 | A genuine two-writer race is rejected by `expectedHeadOid`, proven against the real API — the same test that validated the flock design | §3.5 (two-writer race test design) |
</phase_requirements>

## Summary

This phase has two genuinely independent tracks and both are now backed by live-measured facts rather than the stale projections `CLAUDE.md`/`PROJECT.md` originally carried. Track 1 (Neon) is low-risk and mostly mechanical: the live database measures **26 MB across 16 populated tables** (verified live against the running `idx-postgres` container this session — see §1.5 for the exact per-table breakdown the `pg_restore` reconciliation must match), comfortably inside Neon Free's 0.5 GB ceiling with 20x headroom. The two things that need a deliberate plan, not just execution, are: (a) picking one AWS region that best serves both this phase's Mac→Neon WAN-write path and Phase 14's future Cloud Run→Neon read path, given Neon runs on AWS and Cloud Run's free tier is GCP-only — literal "same region" is impossible, so "same region" must be read as "same metro, minimizing the Cloud-Run↔Neon hop specifically, since the Mac↔Neon hop is long-haul from Jakarta regardless of which US region is picked"; and (b) proposing a concrete WAN-write wall-clock budget, which nothing in this repository has ever had to measure before because every write has been local Postgres until now.

Track 2 (the GraphQL CAS spike) is the higher-risk, higher-uncertainty item and the one this milestone's own research (PITFALLS.md Pitfall 4) names as having zero production prior art anywhere. The mutation shape (`createCommitOnBranch` + `expectedHeadOid`, multi-file atomic commits via a `fileChanges.additions` array, base64-encoded contents) is confirmed from three independent secondary sources in `STACK.md` — the canonical GitHub GraphQL schema reference pages render via client-side JS and could not be fetched directly, in this session or the prior one. The spike's job is not "prove a commit can land" (trivial) — it is to prove that a **deliberately injected lost-response scenario** resolves correctly, and that a **genuine two-writer race** is cleanly rejected, against the real API, using a real disposable scratch repo (never a mocked GraphQL client). This phase should reuse the operator's already-authenticated `gh` CLI (confirmed live this session: OAuth token, `repo` scope, account `Vegant12`) to create/destroy the scratch repo, and mint a separate fine-grained PAT scoped to just that one scratch repo (Contents: Read and write) for the mutation calls under test — this mirrors the production credential shape `STACK.md` §3.3 already recommends for `idx-journal`, and sidesteps an unresolved ambiguity in whether fine-grained PATs can create new repositories at all.

**Primary recommendation:** Provision Neon Free in `aws-us-west-2` (Oregon) — the AWS region that is physically closest to `us-west1` (The Dalles, Oregon), the GCP Cloud Run free-tier region most likely to be Phase 14's pick, so the interactive Cloud-Run↔Neon hop that will carry every mobile/desktop MCP read is same-metro rather than cross-country. Run the `pg_dump`/`pg_restore` cutover using the **unpooled** Neon connection string, reconcile against the 16-table/26 MB baseline captured in §1.5, and pause the 20:00/22:00 WIB `launchd` jobs for exactly one night to do it. Run the CAS spike as a fully separate, throwaway-repo exercise using `gh` CLI for repo lifecycle and a scoped fine-grained PAT for the mutations under test, with the fallback (write path stays local, reads go cloud — already decided per `REQUIREMENTS.md`) as the explicit FAIL outcome, not a re-litigation point.

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Neon Postgres provisioning/sizing | Database / Storage | — | Pure infra provisioning; no application code changes required to provision, only to point the DSN at it later |
| `pg_dump`/`pg_restore` cutover mechanics | Database / Storage | Operator (manual execution) | A one-time migration operation, not a code path that ships in `engine/` |
| WAN-write wall-clock measurement | Backend / Compute (`engine/etl`, `scripts/daily_engine.py`) | Database / Storage (Neon-side latency) | The measurement instruments existing ETL/engine code; the budget it produces is a cross-cutting acceptance criterion consumed by Phase 14 (Cloud Run) and Phase 16 (idx-journal cutover) |
| GraphQL CAS spike (`createCommitOnBranch`) | Backend / Compute (spike script, standalone) | External Service (GitHub GraphQL API) | The spike is throwaway, standalone Python — it does not touch `engine/journal/` production code (that refactor is Phase 15/16); it exists purely to produce a PASS/FAIL verdict and a set of empirically-verified behaviors |
| Idempotency-token design for ambiguous-outcome retries | Backend / Compute (spike, later `engine/journal/backend.py`) | — | A caller-side protocol decision (commit-message convention), not a GitHub API feature — GitHub provides no idempotency key on this mutation |
| Two-writer race verification | External Service (GitHub GraphQL API, authoritative) | Backend / Compute (spike's two concurrent processes) | The correctness property being tested (`expectedHeadOid` rejects a stale writer) is enforced server-side by GitHub; the spike's own two processes are just the harness that exercises it |

## Standard Stack

### Core

| Library | Version | Purpose | Why Standard |
|---------|---------|---------|---------------|
| `psycopg[binary,pool]` | 3.3.4 (already pinned, v1.0) | Postgres driver, DSN swap point for Neon | Project's existing, unchanged driver choice — `engine/etl/db.py::resolve_dsn`/`connect` already reads `Settings.postgres_dsn`; Neon cutover is a DSN value change, not a driver change |
| `pg_dump`/`pg_restore` | 18.6 [VERIFIED: `pg_dump --version` on this machine] | Local→Neon schema+data migration | Already installed via Homebrew on this Mac; matches the local `postgres:18` container and Neon's PG17/18 support |
| `httpx` | 0.28.1 (already pinned, v1.0) | Raw GraphQL POST to `api.github.com/graphql` for the CAS spike | `STACK.md` §3.5: no mainstream Python GitHub client (`PyGithub`, `github3.py`) wraps GraphQL mutations; one mutation does not justify a new dependency |
| `gh` CLI | 2.92.0 [VERIFIED: `gh --version` on this machine, authenticated as `Vegant12` with `repo` scope] | Scratch-repo lifecycle (create/delete) for the CAS spike | Already authenticated on this machine — no new credential needed for repo create/delete; keep the *mutation-under-test* traffic on a separately-minted fine-grained PAT so the spike's auth shape matches production (`STACK.md` §3.3), not the operator's own broad-scoped classic token |

### Supporting

| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| `tenacity` | latest (already pinned, v1.0) | Retry/backoff for both WAN-write measurement and CAS spike retries | Reuse for the CAS spike's retry-with-refetch logic (never retry-with-same-`expectedHeadOid`) and for Neon cold-start/connection retries during WAN-write measurement |
| `uuid` (stdlib) | — | Idempotency token generator for CAS spike commit messages | Pitfall 4's recommended mitigation: embed a caller-generated UUID (or content hash) in every commit message so a retry can recognize its own prior success |

### Alternatives Considered

| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| `pg_dump`/`pg_restore` cutover | Logical replication (Neon as subscriber) | Near-zero-downtime, but requires destination schema pre-created and replication-slot management — more moving parts for a single-operator, single-night-pause cutover; `STACK.md` §2.4 already names `pg_dump`/`pg_restore` as the pragmatic default and logical replication as the fallback if the pause proves disruptive |
| Fine-grained PAT (scratch-repo-scoped) for CAS mutations | Classic PAT (`repo` scope, already in `gh auth status`) | Classic `repo` scope is broader than needed (grants write to every repo the account can access) and is not representative of the production credential shape `idx-journal` will eventually use; mint a narrow fine-grained PAT for the mutation traffic specifically, use the existing classic-scoped `gh` CLI only for repo lifecycle (create/delete), which is not security-sensitive for a throwaway scratch repo |
| Manual timing of WAN-write budget | A dedicated benchmarking harness/tool | Overkill for a single measured run; `time` around `daily_engine.py`'s existing step-level logging plus a controlled synthetic write-volume test against Neon is sufficient and reuses existing instrumentation |

**Installation:** No new runtime dependencies. Everything needed (`psycopg`, `httpx`, `tenacity`) is already in `pyproject.toml`. `pg_dump`/`pg_restore`/`gh` are host tools, already installed and verified working on this machine (see Environment Availability).

**Version verification:** `psycopg` version unchanged from v1.0's pin (3.3.4); no `npm view`-equivalent check needed since this is a Python project — `uv.lock` already pins the exact resolved version, verify with `uv tree | grep psycopg` if a bump is suspected.

## Architecture Patterns

### System Architecture Diagram

```
┌─────────────────── Operator's Mac (Jakarta, residential egress) ───────────────────┐
│                                                                                       │
│  docker-compose.yml: idx-postgres (local, port 5433) ── SOURCE of pg_dump            │
│         │                                                                            │
│         │ pg_dump --dsn=<unpooled local>                                             │
│         ▼                                                                            │
│    dump file (schema + 26 MB data, 16 populated tables)                              │
│         │                                                                            │
│         │ pg_restore --dsn=<Neon UNPOOLED connection string>                         │
│         ▼                                                                            │
│  ┌─────────────────────────── Neon project (new AWS region) ─────────────────────┐  │
│  │  Postgres 17/18, Free tier (0.5 GB / 100 CU-h)                                  │  │
│  │      unpooled endpoint  ← used for: pg_dump/pg_restore, one-time schema ops    │  │
│  │      pooled (-pooler)   ← used for: everyday engine.etl.db.connect() traffic   │  │
│  └──────────────────────────────────────────────────────────────────────────────┘  │
│         ▲                                                                            │
│         │ engine/etl/db.py::connect() — DSN swapped from local to Neon pooled       │
│         │                                                                            │
│  scripts/daily_engine.py::run_date() — ETL + indicators steps, TIMED end-to-end     │
│         │  (measurement produces the CLOUD-04 wall-clock budget)                     │
│         ▼                                                                            │
│  run_log row: status, wall_clock_seconds, network_class (NEW field, this phase)      │
│                                                                                       │
│  ── separate, standalone spike, no shared code with the above ──                     │
│  scripts/spike_graphql_cas.py (throwaway, not committed as production code)          │
│       1. gh repo create <scratch> --private          (classic token, gh CLI)        │
│       2. mint fine-grained PAT scoped to <scratch>, Contents: Read and write         │
│       3. httpx.post(api.github.com/graphql, createCommitOnBranch, expectedHeadOid)   │
│              │                                                                        │
│              │ (a) lost-response injection: kill connection post-send, pre-receive   │
│              │ (b) two concurrent processes race the same expectedHeadOid            │
│              ▼                                                                        │
│       re-read git history via REST/GraphQL Contents API → verify exactly one commit  │
│       landed, idempotency token present, no duplicate/lost write                     │
│       4. gh repo delete <scratch> --yes                                              │
└───────────────────────────────────────────────────────────────────────────────────┘
                                          │
                                          ▼
                          PASS → JRNL-10/JRNL-13 satisfied, GraphQLBackend viable
                          FAIL → fallback recorded: idx-journal write path stays
                                 local (Mac), only reads move to Cloud Run (Phase 14)
```

### Recommended Project Structure

```
scripts/
├── migrate_to_neon.py         # NEW, this phase — orchestrates pg_dump/pg_restore + row-count reconciliation
├── measure_wan_write.py       # NEW, this phase — times a representative daily_engine.py-shaped write batch against Neon
└── spike_graphql_cas.py       # NEW, this phase — standalone CAS spike; NOT imported by engine/ or mcp_servers/, throwaway by design

.planning/phases/13-cloud-foundation-sizing-cas-spike/
└── 13-CAS-SPIKE-RESULT.md     # NEW — dated PASS/FAIL verdict + evidence (git log excerpts, timing data), the artifact JRNL-10/13's "recorded decision" language points at

engine/config.py                # MODIFIED — add IDX_POSTGRES_DSN pointing at Neon pooled endpoint (value change, no schema change);
                                 #   github_token field already exists (currently documented "unused since D-01 dropped the GraphQL
                                 #   journal path" — this phase's spike is standalone and does NOT need to touch this field; only
                                 #   Phase 16's production GraphQLBackend would actually consume it)
```

### Pattern 1: Unpooled for migration, pooled for everyday traffic

**What:** Neon exposes two connection strings per branch — a direct/unpooled one and a `-pooler` (PgBouncer transaction-mode) one. `pg_dump`/`pg_restore` need session-level consistency that transaction-mode pooling does not guarantee; everyday `engine/etl/db.py::connect()` traffic is exactly the short-lived, high-frequency pattern the pooled endpoint exists for.
**When to use:** Unpooled for the one-time cutover and any future `CREATE INDEX CONCURRENTLY`; pooled for every application code path.
**Example:**
```bash
# Source: STACK.md §2.4-2.5, corroborated by neon.com/docs/connect/choose-connection
pg_dump --dbname="$LOCAL_DSN" --format=custom --file=vinn.dump
pg_restore --dbname="$NEON_UNPOOLED_DSN" --clean --if-exists vinn.dump
# Then verify row counts (see §1.5 below) BEFORE flipping IDX_POSTGRES_DSN to the pooled string
```

### Pattern 2: Idempotency token embedded in commit message, checked before any retry decision

**What:** `createCommitOnBranch` has no server-side idempotency key. The caller must embed one (a UUID or a deterministic content hash) in the commit message, and on any ambiguous outcome (timeout, dropped connection), the FIRST action is re-fetch HEAD and inspect the latest commit's message for that token — never blindly retry with a fresh `expectedHeadOid`.
**When to use:** Every write in the CAS spike, and later in production `GraphQLBackend` (Phase 16).
**Example (spike shape, not literal production code):**
```python
# Source: PITFALLS.md Pitfall 4, mitigation #2; STACK.md §3.2 mutation shape
import uuid, base64, httpx

idempotency_token = str(uuid.uuid4())
message_headline = f"spike: test write [idem:{idempotency_token}]"

def attempt_commit(expected_head: str) -> str | None:
    resp = httpx.post(
        "https://api.github.com/graphql",
        json={"query": MUTATION, "variables": {"input": {
            "branch": {"repositoryNameWithOwner": SCRATCH_REPO, "branchName": "main"},
            "message": {"headline": message_headline},
            "fileChanges": {"additions": [{"path": "spike.txt",
                             "contents": base64.b64encode(b"payload").decode()}]},
            "expectedHeadOid": expected_head,
        }}},
        headers={"Authorization": f"Bearer {SCOPED_PAT}"},
        timeout=httpx.Timeout(connect=5.0, read=10.0, write=5.0, pool=5.0),
    )
    return resp.json()

def resolve_ambiguous_outcome() -> bool:
    """Returns True if THIS caller's write already landed (found by idempotency token)."""
    latest = fetch_latest_commit_message(SCRATCH_REPO, "main")  # REST or GraphQL read
    return idempotency_token in latest
```

### Pattern 3: Region choice — geographic proximity substitutes for "same region" across clouds

**What:** Neon runs on AWS; Cloud Run's free tier is GCP-only (`us-central1`/`us-east1`/`us-west1`, per `STACK.md` §1.3, unchanged this session). There is no literal "same region" available. The correct proxy is physical/metro proximity between the eventual Cloud Run region and the chosen Neon AWS region, because that is the hop that will carry latency-sensitive interactive traffic (Claude mobile/desktop → Cloud Run → Neon) in Phase 14 onward.
**When to use:** This phase's region decision, recorded for Phase 14 to inherit per CONTEXT.md D-03.
**Verified facts this session:**
- Neon's current AWS regions (fetched live, 2026-09-14): `aws-us-east-1` (N. Virginia), `aws-us-east-2` (Ohio), `aws-us-west-2` (Oregon), `aws-eu-central-1`, `aws-eu-west-2`, `aws-ap-southeast-1` (Singapore), `aws-ap-southeast-2` (Sydney), `aws-sa-east-1` (São Paulo). [CITED: neon.com/docs/introduction/regions]
- GCP's Cloud Run free-tier-eligible regions, unchanged from `STACK.md` §1.3: `us-central1` (Council Bluffs, IA), `us-east1` (Moncks Corner, SC), `us-west1` (The Dalles, OR). [CITED: STACK.md §1.3, itself citing docs.cloud.google.com fetched 2026-09-12]
- **`us-west1` (Oregon) and `aws-us-west-2` (Oregon) are the closest metro-level match of any GCP-free-tier/Neon-AWS-region pair** — both are physically situated in Oregon (The Dalles vs. general Oregon AWS infrastructure). [ASSUMED: exact inter-datacenter distance not measured; this is a geographic-proximity inference from published datacenter locations, not a measured RTT]
- The Mac's own WAN hop (Jakarta → any US region) is long-haul regardless of which of the three GCP regions or which of Neon's US AWS regions is picked — typical Jakarta-to-US-West RTT is materially better than Jakarta-to-US-East (trans-Pacific vs. trans-Pacific-plus-cross-country), so Oregon also mildly favors the Mac's own ETL path over Virginia/Ohio, though not enough to be the deciding factor on its own. [ASSUMED: no live RTT measurement was taken from this session's environment to either AWS region — this should be empirically measured as part of this phase's own WAN-write timing work, not assumed]

**Recommendation:** Provision the Neon project in **`aws-us-west-2` (Oregon)**, and record that Phase 14's Cloud Run deployment should target **`us-west1`** to match. This is the single most defensible pairing available given the two-cloud constraint, and it also happens to be the mildly better choice for the Mac's own long-haul write path. Confidence: MEDIUM — the region *list* and Cloud-Run-eligible-region facts are HIGH confidence (live-fetched), but the claim that Oregon-to-Oregon meaningfully beats the alternatives in practice is not independently RTT-measured this session and should be spot-checked (a single `psql` connect-timing test from the Mac against a just-created Neon Oregon project, done as this phase's first task, costs minutes and resolves the remaining uncertainty empirically rather than by inference).

### Anti-Patterns to Avoid

- **Trusting `pg_dump`'s exit code alone as proof of a correct cutover:** `pg_dump`/`pg_restore` can report success while a permissions/encoding/collation mismatch silently drops or mistypes rows. CLOUD-05 explicitly requires per-table row-count reconciliation — treat this as a second, independent verification step, not an assumption that follows from "the command didn't error."
- **Retrying a `createCommitOnBranch` timeout with a freshly-fetched `expectedHeadOid` without first checking for the caller's own prior success:** this is precisely Pitfall 4's central warning — a stale-OID retry error is indistinguishable from a real concurrent conflict unless the idempotency-token check happens first.
- **Declaring the CAS spike PASS because "a commit landed":** per PITFALLS.md, landing a commit under no contention is the easy 80%. The spike's actual bar is the deliberately-injected lost-response scenario and the genuine two-writer race, both resolving correctly and being *verified by re-reading real git history* — not by trusting the HTTP response the code happened to receive.
- **Mocking the GraphQL client for either test:** PITFALLS.md is explicit that a mocked client can only prove the code sends the request it thinks it sends — it cannot prove anything about GitHub's actual behavior under rate limiting, partial failure, or concurrency, which is exactly what is unverified here.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|--------------|-----|
| GitHub GraphQL client | A custom GraphQL query-builder/client library | Raw `httpx.post()` with a hand-written query string + `json=` payload | One mutation, one project — `STACK.md` §3.5 already confirmed no mainstream Python GitHub client wraps this mutation, and a bespoke ~30–50 line wrapper is easier to reason about than a dependency |
| Postgres migration tooling | A custom row-by-row Python copy script between local and Neon | `pg_dump`/`pg_restore` (already installed, version-matched to both databases) | Native tooling handles schema, sequences, constraints and encoding correctly; a hand-rolled copy script would need to reimplement all of that and is a much larger source of subtle data-loss bugs than the "did the count match" check this phase already requires |
| Idempotency/dedup for retried writes | A custom database-side "seen this request" table | A UUID embedded directly in the git commit message, checked by re-reading git history | Git IS the authoritative store for this project (CLAUDE.md: "no dual-write... theses are authoritative in git") — adding a second idempotency ledger in Postgres would itself be a dual-write violation of the project's own architectural constraint |

**Key insight:** Every "don't hand-roll" item above has a specific reason rooted in this project's own stated architecture (no dual-write, git as sole authority for journal state) — the risk in this phase specifically is building infrastructure that quietly reintroduces a second authoritative store or a second client library where the existing tools (native pg_dump, raw httpx, git itself) already suffice.

## Common Pitfalls

### Pitfall 1: Treating "a commit landed once" as spike success

**What goes wrong:** The spike script runs, a commit appears in the scratch repo, and the temptation is to call JRNL-10 satisfied.
**Why it happens:** Happy-path success is easy to produce and satisfying to see; the actual risk (ambiguous outcomes, races) requires deliberately breaking the connection or racing two processes, which takes more engineering effort than the happy path.
**How to avoid:** Write the spike's pass/fail criteria BEFORE writing the spike code (per CONTEXT.md's request for a bounded, explicit test plan). A concrete, minimal three-test plan that satisfies JRNL-10/JRNL-13 without unbounded scope:
  1. **Baseline:** one writer, no contention, commit lands, `expectedHeadOid` matches → verify commit content via re-read.
  2. **Lost-response injection (JRNL-10):** issue the mutation with a client-side timeout deliberately shorter than the server needs to fully process it (e.g. a 1-2 second `httpx` timeout against a mutation that includes a deliberately larger multi-file payload, or use a local mitmproxy/toxiproxy-style TCP-reset-after-send if a timeout alone doesn't reliably reproduce "sent but response lost" — timeout-based injection is the simpler, no-extra-dependency starting point and should be tried first), so the client raises `httpx.TimeoutException` (or a connection error) with the server-side outcome unknown to the caller. Then: re-fetch HEAD, check for the idempotency token, confirm exactly one commit landed regardless of whether the client believed it succeeded or failed.
  3. **Two-writer race (JRNL-13):** two separate processes (or threads with independent `httpx` clients) both read the same starting HEAD, then both attempt `createCommitOnBranch` with that same `expectedHeadOid` at roughly the same time. Verify exactly one succeeds and the other receives a distinguishable `expectedHeadOid`-mismatch error — the same test class, structurally, as `engine/tests/test_idx_journal_cas.py`'s existing threading-based lock-contention tests (reuse that test's threading pattern as a template).
**Warning signs:** A spike report that only shows "commit created" screenshots/logs with no injected-failure test; a two-writer test where both processes ran sequentially rather than genuinely overlapping in time.

### Pitfall 2: `pg_restore` "succeeding" while silently dropping or reordering data

**What goes wrong:** A `pg_restore` invocation can report a clean exit while column defaults, sequences, or `ON CONFLICT` behavior differ subtly enough from the source to leave a table under- or over-populated (e.g. a foreign-key-dependent table restored out of order and silently skipping violating rows, if `--single-transaction` isn't used and the restore doesn't abort on the first error).
**Why it happens:** `pg_dump`/`pg_restore` are trustworthy tools, but a `--data-only` restore against a partially-different schema, a restore run without `--single-transaction`/`--exit-on-error`, or a restore that silently continues past one failed statement, can all produce a "successful" exit with wrong data.
**How to avoid:** Use `pg_restore --clean --if-exists --single-transaction --exit-on-error` against a freshly `pg_dump --schema-only`-then-`--data-only` pair (or one `--format=custom` dump covering both), then run the exact per-table row-count query captured in §1.5 below against BOTH databases and diff the results programmatically — not by eyeballing `\dt+` output.
**Warning signs:** Any table where local and Neon row counts differ; a restore log containing "ERROR" lines that didn't abort the whole restore.

### Pitfall 3: Measuring the WAN-write budget against an unrealistic write shape

**What goes wrong:** Timing a single trivial `SELECT 1` round-trip against Neon and calling that "the WAN-write budget" wildly understates the real cost, because the actual nightly job issues hundreds of small row-by-row upserts (per `PITFALLS.md` Pitfall 1's own finding: "a loop that issues hundreds of small queries... turns from seconds into minutes" over WAN).
**Why it happens:** It's tempting to produce a quick, clean number rather than instrument the actual `daily_engine.py` write pattern, especially since a full end-to-end dry run against production data feels risky before the cutover is proven safe.
**How to avoid:** Build `scripts/measure_wan_write.py` to replay a REPRESENTATIVE write volume — e.g., run the existing `ohlcv`/`indicators`/`ticker_flags` upsert functions from `engine/etl/*` against the just-restored Neon database using the SAME batching logic `daily_engine.py` actually uses today (single `executemany`/`upsert_many` calls, not row-by-row — confirmed `engine/etl/db.py::upsert_many` already batches via `cur.executemany`, so this is not a new batching problem to solve, just something to point at Neon and time), for a data volume matching a typical night (the current 7-ticker `universe/tracked.yml` scope). Measure wall-clock for the full `run_date()`-equivalent sequence, not a single query.
**Warning signs:** A reported WAN-write budget based on fewer than the actual number of round-trips a real night performs; a budget number with no corresponding measured baseline number to multiply from.

### Pitfall 4: Neon's autosuspend making the FIRST measurement of the night look artificially slow (or artificially fast, if measured warm)

**What goes wrong:** Per `PITFALLS.md` Pitfall 2, Neon Free autosuspends after 5 minutes of inactivity; the nightly `launchd` job at 20:00/22:00 WIB will almost always hit a cold, suspended database (22+ hours since the prior run), paying a cold-start tax (~300ms-1s, longer under load) on its very first query. If the WAN-write budget is measured immediately after a manual `psql` connection (which just woke the database), the measurement is warm and will understate the real nightly number; if measured cold, it may look alarmingly slow on just the first query and skew the whole-run average if not isolated.
**Why it happens:** The natural way to "measure a WAN-write budget" is to run the script a few times in a row during development, which keeps the database warm the whole time — the opposite of the actual nightly traffic shape.
**How to avoid:** Explicitly measure BOTH a cold-start run (wait >5 minutes after the last Neon query, then run) and a warm run, and report the budget as "cold-start tax + steady-state batch time," not a single blended number. This decomposition is also the number Phase 14/16 will need later when reasoning about Cloud Run's own cold-start-on-top-of-Neon-cold-start compounding (Pitfall 2's "two cold starts stacked" finding) — producing it now, cheaply, avoids re-deriving it later.
**Warning signs:** A single-number WAN-write budget with no cold/warm breakdown; a budget proposal made from only warm-database measurements.

### Pitfall 5: GitHub secondary rate limiting mid-two-writer-race test looking identical to a real conflict

**What goes wrong:** Per `STACK.md` §3.4 and `PITFALLS.md` Pitfall 4, GitHub's GraphQL API applies a secondary rate limit specifically targeting rapid sequential mutations against the same resource — exactly the shape of a deliberately-constructed two-writer race test. If the test's retry loop doesn't distinguish a rate-limit response from a genuine `expectedHeadOid` conflict, the spike's own test harness can produce a false "conflict correctly rejected" result that was actually a rate-limit rejection.
**Why it happens:** Both failure modes surface as a non-2xx-with-error-body response from the same endpoint, and a naive test assertion ("the second call failed") doesn't distinguish which.
**How to avoid:** Explicitly parse and log the GraphQL error `type`/`message` for every rejected call in the two-writer race test, and assert specifically on the `expectedHeadOid`-mismatch error shape (per `STACK.md` §3.2, this surfaces as a stale-OID error), not merely on "the request failed." If a rate-limit error appears instead, that's a test-harness bug (the two processes fired too many requests too fast), not a JRNL-13 result — fix the harness pacing and rerun.
**Warning signs:** The two-writer race test passing on its first run with no logged error detail on the rejected side; any 403 or explicit rate-limit-shaped error message treated as equivalent to a conflict rejection in the test's pass criteria.

## Code Examples

### Per-table row-count reconciliation query (run against BOTH databases, diff programmatically)

```sql
-- Source: derived from live `pg_stat_user_tables` query run against this project's own
-- running idx-postgres container, 2026-09-14 (see §1.5) — use `n_live_tup` for a quick
-- sanity check only; use exact COUNT(*) per table for the actual CLOUD-05 reconciliation,
-- since n_live_tup is an estimate that can lag after bulk operations.
SELECT
    table_name,
    (xpath('/row/cnt/text()', xml_count))[1]::text::bigint AS exact_row_count
FROM (
    SELECT
        table_name,
        query_to_xml(format('SELECT count(*) AS cnt FROM %I.%I', table_schema, table_name), false, true, '') AS xml_count
    FROM information_schema.tables
    WHERE table_schema = 'public'
) t
ORDER BY table_name;
```

### GraphQL mutation shape (confirmed, STACK.md §3.2)

```graphql
# Source: STACK.md §3.2, corroborated by github.com/orgs/community/discussions/24599,
# a DeepWiki analysis of github/github-api-commit-action, and the 2021 GitHub changelog.
# Canonical docs.github.com schema pages render via client-side JS and could not be
# fetched directly in this or the prior research session -- flagged, not glossed over.
mutation($input: CreateCommitOnBranchInput!) {
  createCommitOnBranch(input: $input) {
    commit { oid url }
  }
}
```

```json
{
  "input": {
    "branch": { "repositoryNameWithOwner": "Vegant12/vinn-cas-spike", "branchName": "main" },
    "message": { "headline": "spike: baseline write [idem:3f9c...]" },
    "fileChanges": { "additions": [{ "path": "spike.txt", "contents": "<base64>" }] },
    "expectedHeadOid": "<current-main-HEAD-sha>"
  }
}
```

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|---|---|---|---|
| Local clone + `fcntl.flock` CAS (`engine/journal/cas.py`, Phase 8) | GraphQL `createCommitOnBranch` + `expectedHeadOid` CAS (this phase's spike; Phase 16's production cutover if it passes) | This milestone (v2.0) — driven by Cloud Run's stateless deployment model removing durable per-instance disk | The flock design was PROVEN (Phase 8's own two-writer race test); the GraphQL design is UNPROVEN until this phase's spike runs. This phase is the direct successor test to Phase 8's, against a fundamentally different concurrency primitive (network CAS vs. filesystem lock) |
| `config.py`'s `github_token` field documented as "unused since D-01 dropped the GraphQL journal path" | v2.0 resurrects the GraphQL journal design (per `PROJECT.md`'s Key Decisions table, cited in `STACK.md` §3.1: "already worked out and shelved in v1.0... v2.0's Cloud Run migration removes durable per-instance disk, so the shelved design comes back") | This milestone | The existing `github_token: SecretStr | None` field in `Settings` is the natural home for a PRODUCTION token later (Phase 16), but this phase's spike should use its OWN standalone credential (a fresh fine-grained PAT), not wire into `Settings`/`.env` yet — the spike is deliberately not production code |

**Deprecated/outdated:** The stale ~135 MB/1.1M-row Neon-sizing figure carried in `CLAUDE.md`/`PROJECT.md` — superseded by the live-measured 26 MB/16-table figure in §1.5 below, which this phase's `.planning/research/SUMMARY.md` had already flagged as corrected but which this session re-verified directly against the running container rather than trusting the prior research's own citation.

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|----------------|
| A1 | `aws-us-west-2` (Oregon) is meaningfully better-paired with GCP `us-west1` (Oregon) than the alternatives, in actual measured RTT, not just datacenter-metro proximity | Pattern 3 (Region choice) | If wrong, the region choice is merely "not obviously worse" rather than "actively best" — low risk, since all three GCP free-tier regions are within the same country and the difference is likely tens of milliseconds, not an order of magnitude. Recommend a one-time empirical `psql` connect-timing spot check as this phase's first task to close this gap cheaply. |
| A2 | Fine-grained PATs cannot create new repositories (motivating the gh-CLI-for-lifecycle / fine-grained-PAT-for-mutations split) | Summary, Standard Stack (Alternatives Considered) | If wrong (i.e., a fine-grained PAT with "All repositories" + Administration:write CAN create repos), the split is unnecessary extra complexity, not a correctness bug — the recommended approach still works either way, so risk is low, but a plan could simplify to "one fine-grained PAT for everything" if this is confirmed false during execution. |
| A3 | Neon's Free tier is available in all 8 listed AWS regions (no region-specific Free-tier gating) | Pattern 3 (Region choice) | If a specific region turns out to be Launch-tier-only, the region recommendation would need to shift to a still-nearby but Free-eligible alternative (e.g., `aws-us-east-1` instead of `aws-us-west-2`) — moderate risk to the specific region pick, no risk to the overall provisioning approach. Verify directly in the Neon console when creating the project (a two-click check) before treating the region choice as final. |
| A4 | A client-side `httpx` timeout shorter than GitHub's server-side processing time reliably reproduces the "sent but response lost" scenario, without needing a proxy/toxiproxy-style deliberate connection kill | Pitfall 1 (spike test plan) | If a plain short timeout doesn't reliably produce a true "server processed it, client never learned" outcome (e.g., if `httpx` always successfully cancels before the server received anything), the spike would need a lower-level injection mechanism (a local TCP proxy that forwards the request then drops the connection before relaying the response) to genuinely test JRNL-10. This is a real risk to the spike's methodology, not just a cosmetic detail — flagged explicitly for the planner to build a fallback injection method into the plan rather than assume the simple timeout approach works on the first try. |

## Open Questions (RESOLVED)

1. **Does the WAN-write budget need to account for Neon's autosuspend on EVERY run, or can autosuspend be disabled/mitigated on Free?**
   - What we know: Neon Free's autosuspend is 5 minutes and is not documented as configurable on the Free tier (Launch/Scale tiers have more autosuspend control, per `PITFALLS.md` Pitfall 2).
   - What's unclear: whether a scheduled "wake ping" a few minutes before the 20:00/22:00 WIB `launchd` fire (Pitfall 2's mitigation #4) is worth building in THIS phase, or whether it's acceptable to just fold the cold-start tax into the measured budget and defer the wake-ping optimization to a later phase if the budget proves too tight.
   - Recommendation: measure both cold and warm (Pitfall 4 above) in this phase; defer the wake-ping mechanism itself unless the cold-start tax alone threatens the 20:00→22:00 fallback window.
   - **RESOLVED:** Fold the cold-start tax into the measured budget; defer the wake-ping mechanism. See `13-03-PLAN.md` (`COLD_IDLE_MINUTES = 6.0`, ensuring autosuspend has actually triggered before a `--cold` sample) and `13-06-PLAN.md` (operationalizes the cold/warm decomposition without building a wake-ping).

2. **What exact wall-clock number should the WAN-write budget be?**
   - What we know: local writes are effectively instantaneous (sub-millisecond per query, local Docker Postgres); the nightly job's total `run_date()` wall-clock time today is not captured anywhere in the research read this session (worth pulling from `run_log`/`etl_run_log`'s existing timestamps as the local baseline before proposing a multiplier).
   - What's unclear: the exact current local baseline wall-clock time for a full `run_date()` invocation.
   - Recommendation: the plan's first task should query `etl_run_log`'s own timestamp columns for the last several real runs to establish the local baseline empirically (this data already exists in the local database — no new instrumentation needed to get the *local* number), then apply the cold+warm Neon measurement from Pitfall 4 to propose a concrete ceiling (e.g., "local baseline × 3, or an absolute 10-minute ceiling, whichever is larger, checked against the 20:00→22:00 WIB fallback window").
   - **RESOLVED:** `WARM_BUDGET_SECONDS = 60.0`, `COLD_BUDGET_SECONDS = 90.0`, `RUN_TOTAL_BUDGET_SECONDS = 900.0`, derived from the real 348.4s local run on 2026-09-10 and the 20:00→22:00 WIB fallback window. See `13-03-PLAN.md` for the constants and derivation, `13-06-PLAN.md` for the measured verdict and operator agreement gate.

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|--------------|-----------|---------|----------|
| `pg_dump`/`pg_restore` | Neon cutover (CLOUD-05) | ✓ [VERIFIED live] | 18.6 | — |
| `psql` | Manual verification queries, connection testing | ✓ [VERIFIED live] | 18.6 | — |
| `docker` (local `idx-postgres` container) | Cutover source database | ✓ [VERIFIED live, container healthy, 47h uptime] | Docker 29.4.2, Postgres 18 image | — |
| `gh` CLI | Scratch-repo lifecycle for CAS spike | ✓ [VERIFIED live, authenticated as `Vegant12`, `repo` scope] | 2.92.0 | — |
| `httpx` | GraphQL mutation calls | ✓ (already a pinned v1.0 dependency) | 0.28.1 | — |
| Neon account | Neon provisioning (D-01) | Not independently verifiable from this environment — operator confirmed in CONTEXT.md D-01 that an account already exists | — | — |
| A fine-grained PAT scoped to the (not-yet-created) scratch repo | CAS spike mutation calls | ✗ — does not exist yet, must be minted as a plan task | — | Classic `gh`-CLI token (already available) could substitute if fine-grained PAT provisioning proves awkward, at the cost of the spike's credential shape being less representative of production |

**Missing dependencies with no fallback:** None — every host-level tool this phase needs is already installed and verified working.

**Missing dependencies with fallback:** The scratch-repo-scoped fine-grained PAT does not exist yet (expected — it's a phase deliverable, not a pre-existing dependency) and has a documented fallback (the operator's existing classic-scoped `gh` token) if fine-grained PAT provisioning turns out to be awkward for repo-creation reasons (see Assumption A2).

## Validation Architecture

### Test Framework

| Property | Value |
|----------|-------|
| Framework | pytest (existing project standard) |
| Config file | `pyproject.toml` `[tool.pytest.ini_options]` — `testpaths = ["engine/tests"]`, `--strict-markers`, existing `integration` marker gated by `--run-integration` |
| Quick run command | `uv run pytest engine/tests/ -q` |
| Full suite command | `uv run pytest engine/tests/ -q --run-integration` (requires `docker compose up -d postgres`) |

This phase's work is split between (a) genuinely automatable pytest-style tests for the Neon reconciliation logic, and (b) a standalone spike script whose PASS/FAIL verdict is inherently a one-time manual-run artifact (a live network CAS race against the real GitHub API is not something to run on every CI push — it consumes real API quota against a real, if disposable, repo). Treat the spike itself as a documented, reproducible SCRIPT with a recorded result artifact (`13-CAS-SPIKE-RESULT.md`), not as a permanent CI test — this matches `PITFALLS.md`'s own framing ("a contract test... not a mocked GraphQL client," described as a pre-cutover gate, not a per-push CI job) and GitHub's own rate limits (5,000 points/hour, mutations at 5 points each — cheap for one spike run, not something to run on every commit).

### Phase Requirements → Test Map

| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|---------------------|--------------|
| CLOUD-05 | `pg_dump`/`pg_restore` round trip reconciles per-table row counts exactly | integration (one-time, against real Neon) | `uv run python scripts/migrate_to_neon.py --verify-only` (new script, prints per-table diff, exit 0 iff all counts match) | ❌ Wave 0 |
| CLOUD-04 | WAN-write completes within the measured, agreed budget | integration (one-time timing run + a repeatable smoke check) | `uv run python scripts/measure_wan_write.py --cold` and `--warm` (new script) | ❌ Wave 0 |
| JRNL-10 | Lost-response scenario resolves correctly, verified by git history re-read | manual-only (standalone spike, real GitHub API, throwaway repo) | `uv run python scripts/spike_graphql_cas.py --scenario lost-response` (new script; NOT wired into pytest — see rationale above) | ❌ Wave 0 |
| JRNL-13 | Genuine two-writer race rejected by `expectedHeadOid` | manual-only (standalone spike, real GitHub API, throwaway repo), structurally mirrors `engine/tests/test_idx_journal_cas.py`'s existing threading-based race test | `uv run python scripts/spike_graphql_cas.py --scenario two-writer-race` (new script) | ❌ Wave 0 |

### Sampling Rate

- **Per task commit:** Not applicable in the usual sense for the spike scripts (they hit a real external API and should not run on every commit); for the Neon migration scripts, a `--dry-run`/`--verify-only` mode that only reads (never writes) is safe to run repeatedly during development.
- **Per wave merge:** Run the actual `pg_dump`/`pg_restore` cutover and the CAS spike exactly once each, deliberately, as a scheduled operator action (per CONTEXT.md's noted preference to pause `launchd` for one night) — not as an automated gate.
- **Phase gate:** `13-CAS-SPIKE-RESULT.md` (PASS or FAIL, with the fallback decision recorded if FAIL) and the row-count reconciliation output are the phase's actual acceptance evidence, consumed by `/gsd-verify-work`, not a green pytest run alone.

### Wave 0 Gaps

- [ ] `scripts/migrate_to_neon.py` — cutover orchestration + row-count reconciliation (CLOUD-05)
- [ ] `scripts/measure_wan_write.py` — cold/warm WAN-write timing harness (CLOUD-04)
- [ ] `scripts/spike_graphql_cas.py` — standalone CAS spike, 3 scenarios (baseline, lost-response, two-writer-race) (JRNL-10, JRNL-13)
- [ ] `.planning/phases/13-cloud-foundation-sizing-cas-spike/13-CAS-SPIKE-RESULT.md` — the dated PASS/FAIL verdict artifact itself, not a test file, but a required deliverable the plan must produce
- [ ] No existing test file covers any of the above — all three scripts and the result artifact are net-new for this phase

## Security Domain

### Applicable ASVS Categories

| ASVS Category | Applies | Standard Control |
|----------------|---------|-------------------|
| V2 Authentication | Yes (GitHub PAT for spike, Neon connection credentials) | Fine-grained PAT scoped to a single throwaway repo, Contents: Read and write only, no broader account access; Neon connection strings treated as secrets (see V6/storage below), never committed |
| V4 Access Control | Yes | The scratch repo is `--private` at creation; the fine-grained PAT's repository access is scoped to that one repo only, not "all repositories" |
| V5 Input Validation | Partial | `engine/etl/db.py::upsert_many`'s existing `_IDENT_RE` identifier-validation pattern is unaffected by this phase (no new dynamic SQL is introduced); the spike's GraphQL payload construction should base64-encode file contents exactly as GitHub's API requires — no user-controlled input reaches this path since the spike is a controlled, hardcoded test harness |
| V6 Cryptography | No new requirement | Neither Neon nor GitHub's GraphQL API require this project to implement its own cryptography; TLS is handled by `psycopg`/`httpx`'s own defaults |
| V9 Communications (Data Protection in Transit) | Yes | Both the Neon connection string and the GitHub GraphQL endpoint are TLS-only by default (`psycopg` connects over TLS to Neon per Neon's own requirement; `httpx.post` to `https://api.github.com` is HTTPS) — no plaintext-transport risk introduced |

### Known Threat Patterns for this stack

| Pattern | STRIDE | Standard Mitigation |
|---------|--------|-----------------------|
| Credential left in a cloud-environment variable or committed file (the exact risk `STACK.md` §3.3 flags for the eventual production GraphQL token) | Information Disclosure | This phase's spike credential (the scratch-scoped fine-grained PAT) should live ONLY in the local shell environment or a gitignored scratch file for the duration of the spike, never in `.env` (which is git-tracked-as-template via `.env.example` — do not add a spike-only field to `Settings`/`config.py` for a throwaway credential) |
| Overly-broad token scope used for a narrow, disposable task | Elevation of Privilege | Use the narrowly-scoped fine-grained PAT (one repo, Contents only) for the actual mutation-under-test traffic; reserve the operator's existing broad classic `repo`-scoped `gh` CLI token for the repo-lifecycle commands only (create/delete), where its broader scope is incidental rather than load-bearing |
| A disposable scratch repo left behind after the spike, accumulating as attack surface or clutter | (Non-STRIDE hygiene risk, but relevant to CLAUDE.md's "repository must remain private" constraint) | The scratch repo must be created `--private` (never public — CLAUDE.md's private-repo constraint is a hard regulatory requirement, not a preference, and applies to ANY repo under the operator's account that could contain VINN-adjacent test data) and deleted (`gh repo delete`) as the spike's own last step, with deletion verified, not left as a lingering artifact |

## Sources

### Primary (HIGH confidence)
- Direct measurement, this session (2026-09-14): `docker exec idx-postgres psql ... pg_size_pretty(pg_database_size('idx'))` → 26 MB; `pg_stat_user_tables` per-table row/size breakdown (16 populated tables); `gh --version`/`gh auth status`; `pg_dump --version`/`psql --version`; `docker --version`; `python3 --version`/`uv --version`
- `engine/journal/cas.py` — read directly, the existing proven local CAS design this phase's spike must be judged compatible with
- `engine/etl/db.py` — read directly, the DSN swap point and existing `upsert_many` batching behavior relevant to WAN-write measurement
- `engine/config.py` — read directly, confirms `postgres_dsn`/`github_token` field shapes already exist in `Settings`
- `docker-compose.yml` — read directly, confirms local Postgres 18, port 5433, the `pg_dump` source
- `.planning/research/STACK.md` §1–3 — Neon pricing/regions/pooling, GraphQL mutation shape and auth requirements, all fetched live 2026-09-12 against official docs/PyPI/GitHub APIs
- `.planning/research/ARCHITECTURE.md` — split-brain analysis, `JournalBackend` protocol design (context for why this spike matters beyond just "does it work")
- `.planning/research/PITFALLS.md` Pitfalls 1, 2, 4 — the specific failure modes this phase's plan must design against
- `https://neon.com/docs/introduction/regions` — fetched live 2026-09-14, current AWS region list

### Secondary (MEDIUM confidence)
- WebSearch, cross-referenced: fine-grained PAT repository-creation limitation (inconclusive, flagged as Assumption A2, mitigated by the gh-CLI-for-lifecycle design choice regardless of which way it resolves)
- WebSearch: `createCommitOnBranch`/`expectedHeadOid` stale-head error behavior — consistent with `STACK.md`'s prior finding, no new contradicting information found this session

### Tertiary (LOW confidence, flagged rather than asserted)
- Region-pairing latency claim (Oregon-to-Oregon) — geographic inference, not measured RTT (Assumption A1)
- GraphQL CAS behavior under genuinely concurrent ambiguous-outcome writers — no production prior art found by this research or the prior session's research; this phase's spike IS the first attempt to generate that evidence for this project

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — every tool/library needed is already installed/pinned; nothing new to evaluate
- Architecture: MEDIUM-HIGH — the migration/spike architecture is straightforward; the region-pairing recommendation is MEDIUM (geographic inference, not measured)
- Pitfalls: MEDIUM-HIGH — grounded in this project's own prior pitfalls research (HIGH) plus this session's live verification of the sizing/tooling facts (HIGH); the CAS spike's actual outcome is fundamentally unknown until run (that unknown IS this phase's deliverable, not a research gap)

**Research date:** 2026-09-14
**Valid until:** 30 days for Neon pricing/region facts (stable, slow-moving); 7 days for anything GitHub-GraphQL-behavior-specific if the spike is delayed, since this remains an area with no prior art and GitHub's own API surface could change without much notice

---
*Phase: 13-cloud-foundation-sizing-cas-spike*
*Research completed: 2026-09-14*
