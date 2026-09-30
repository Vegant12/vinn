# Phase 16: idx-journal to Cloud Run (GraphQLBackend cutover) - Context

**Gathered:** 2026-09-30
**Status:** Ready for planning

<domain>
## Phase Boundary

Deploy `idx-journal` (`mcp_servers/idx_journal/`) to Cloud Run over streamable HTTP. Its four write tools
(`update_position`, `append_event`, `commit_decision`, `write_analysis_artifact`) commit through a new
`GraphQLBackend` implementing Phase 15's `JournalBackend` contract, with no local disk and no local clone.
Every commit carries a caller-generated idempotency token in its message. A multi-file logical transaction
(thesis + event row + prediction row) lands as one `createCommitOnBranch` mutation or none.

Phase 13's CAS spike verdict is **PASS** (2026-09-15, `13-CAS-SPIKE-RESULT.md`), so the GraphQL design applies and
the ROADMAP SC #4 fallback (write path stays local) is NOT triggered.

Nothing else. Does not change the Mac's commit paths (Phase 15, done), `idx-data` (Phase 14, done), or build the
read-only mobile allowlist (Phase 26, DELIV-08).

**Requirements covered:** JRNL-11, JRNL-12.
</domain>

<decisions>
## Implementation Decisions

### Read path on Cloud Run
- **D-01:** The read tools (`get_position`, `list_positions`, `list_watchlist`, `read_policy`, `get_open_predictions`,
  `read_analysis_artifacts`, `journal_health`) read repo content through the **GitHub API** on every call: always
  fresh, no local repo state of any kind. Rejected: an ephemeral `/tmp` shallow clone (reintroduces a clone,
  contradicts SC #1) and a tarball hybrid (more code paths).
- **D-02:** Freshness rationale: a read can never be stale relative to a write the same server just made, which is
  what the CAS token handed back by `get_position` (`cas_head`, `cas_blob`) depends on.
- **D-03:** `reads.py` currently builds paths from `REPO_ROOT` and shells out to git (`read_cas_token`, `git log`).
  These must move behind `JournalBackend` (`read_head`, `read_file`, plus whatever listing/tree read the contract
  needs; extending the Protocol is in scope, Phase 15 already extended it once with `read_file`).
- **D-04:** `journal_health` (writability probe of the local lock file) has no meaning on Cloud Run. Its semantics
  for the GraphQL backend (API reachable, token valid, head readable) are left to planning.

### Auth gate
- **D-05:** Hard **GitHub username allowlist** (operator login `Vegant12`), enforced once at the server layer for every
  tool (not per-tool), on top of FastMCP `GitHubProvider` OAuth. Resolves the item Phase 14 left to discretion,
  because this server mutates theses and the prediction ledger.
- **D-06:** Fail closed: if the allowlist setting is missing/empty the server refuses to start or refuses all calls.
  Match by immutable GitHub numeric user ID where the provider exposes it, login as the human-readable form.
- **D-07:** Follow the Phase 14 pattern: throwaway/stub validation of anything new in the auth layer before the real
  deploy (D-05/D-06/D-07 of Phase 14), then replace rather than run alongside.

### Coexistence with the local Mac path
- **D-08 (amended 2026-09-30 by D-10):** Keep `.mcp.json`'s local **stdio** `idx-journal` entry for Claude Code unchanged (same spawn command, same tool surface); its *internals* move onto the shared render layer per D-10. The Cloud Run server is an
  ADDITIONAL remote path (mobile/desktop connectors, routines). Two writers exist (`LocalCloneBackend` on the Mac,
  `GraphQLBackend` on Cloud Run); this is accepted because both are CAS-guarded against `origin/main`
  (Phase 15's fetch-and-fast-forward; this phase's `expectedHeadOid`).
- **D-09:** The Mac's clone must keep fast-forwarding after Cloud Run commits land (already true: `LocalCloneBackend`
  fetches before every write). Planning must confirm no Mac-side path assumes it is the only writer.

### Operator amendments (planning session, 2026-09-30)
These override D-08 and the "no Postgres dependency" wording in code_context where they conflict.
- **D-10:** Stdio path UNIFIES on one render layer. `tools/writes.py` and `tools/reads.py` become
  backend-agnostic; the Mac stdio server writes through `LocalCloneBackend` (push-strict: a push failure
  un-lands the commit and surfaces as a `ToolError`, Phase 15 D-01) and reads at HEAD instead of the working
  tree. Deliberate behavior change: uncommitted working-tree files are invisible to stdio reads, and
  `get_position` under stdio fetches origin (via `read_head`) so the CAS tokens it hands back are commit-able.
  The `backend.py` docstring line "writes.py keeps its push-tolerant contract until Phase 16 (D-02)" is
  rewritten to record this. `_push_tolerantly` and the `pushed: false` / "committed locally but NOT pushed"
  outcome are retired.
- **D-11:** idx-journal's OAuth client/token bookkeeping persists in Neon (new KV table
  `mcp_oauth_kv_journal`, Fernet-encrypted, Phase 14 `client_storage` pattern). The server.py invariant is
  amended from "holds NO database connection" to "**no journal data lives in Postgres**" (OAuth bookkeeping
  only; journal reads/writes never touch Postgres and keep working when Neon is down, only new logins and
  token refresh degrade).
- **Credential (discretion resolved):** fine-grained PAT, Contents read/write + Metadata read on
  `Vegant12/vinn` only, in Secret Manager as `vinn-idx-journal-github-token`, injected as `IDX_GITHUB_TOKEN`.
  A second fine-grained PAT scoped to the private scratch repo `Vegant12/vinn-journal-contract` drives the
  live contract test (`vinn-journal-contract-github-token`).
- **Deploy sequence (discretion resolved, honors D-07):** no separate throwaway service (the auth code is a
  move of Phase 14's deployed module). The new items (OAuth App, KV table, service) are first validated on the
  `idx-journal` service itself in a deny-all allowlist configuration, then replaced by the real-allowlist
  revision. Cutover proof is a reversible `append_event` REVIEW row; rollback is `ingress internal`.
- **SC #4:** moot. Phase 13's spike PASSED (`13-CAS-SPIKE-RESULT.md`), so the local-only fallback is not
  shipped; this is recorded in RUNBOOK and the final plan SUMMARY as a deliberate decision.

### Claude's Discretion
Not discussed; operator chose to leave to research/planning:
- **GitHub credential for GraphQL writes** (fine-grained PAT vs GitHub App), Secret Manager naming, rotation
  tracking. Constraint carried from Phase 14: the credential must not appear in a plaintext cloud-environment
  variable (CLOUD-06), and it is a fourth secret in the PITFALLS.md rotation-sprawl list.
- **Deploy sequence and live cutover proof**: whether a stub deploy precedes the real one (Phase 14 precedent
  suggests yes for anything new), how the cutover is proven against the real repo, and the rollback to the Mac path.
- **Idempotency token format and retry policy**: token placement in the commit message and the re-read-history
  resolution protocol should follow the spike's proven shape (`[idem:<uuid>]`, re-read, count commits carrying the
  token, re-read again ~5 s later to rule out replica lag).
- **Stale-head classification**: reuse the spike's `classify_graphql_error` including the discovered
  `"is at X but expected Y"` phrasing.
</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### CAS design and spike evidence
- `.planning/phases/13-cloud-foundation-sizing-cas-spike/13-CAS-SPIKE-RESULT.md` - PASS verdict, real stale-head error wording, idempotency-token protocol
- `scripts/spike_graphql_cas.py` and `engine/tests/test_spike_graphql_cas.py` - working `createCommitOnBranch` client, error classifier, outcome resolution
- `.planning/research/ARCHITECTURE.md` Pattern 4 and "Journal CAS Interface Redesign" - `JournalBackend`/`GraphQLBackend` split
- `.planning/research/PITFALLS.md` Pitfall 4 - non-idempotent retries, single-mutation multi-file batching

### Existing contract and code to refactor
- `engine/journal/backend.py` - `FileChange`, `JournalBackend` Protocol, `LocalCloneBackend`
- `engine/journal/cas.py` - local CAS primitives the GraphQL contract must be compatible with
- `mcp_servers/idx_journal/tools/writes.py` - four write tools, `_build_transaction`, `_push_tolerantly` (replaced by this phase)
- `mcp_servers/idx_journal/tools/reads.py` - read tools currently bound to `REPO_ROOT` + git
- `mcp_servers/idx_journal/server.py`, `mcp_servers/idx_journal/health.py`

### Cloud Run + OAuth precedent
- `.planning/phases/14-idx-data-to-cloud-run-read-only/14-CONTEXT.md` - GCP project, `us-west1`, `--allow-unauthenticated` + `GitHubProvider`, Secret Manager, stub-then-real deploy
- `.planning/research/STACK.md` sections 0 and 1 - Cloud Run/OAuth mechanics
- `mcp_servers/idx_data/server.py` - the deployed server this phase mirrors for transport and auth wiring

### Requirements
- `.planning/REQUIREMENTS.md` - JRNL-11, JRNL-12, CLOUD-06
- `.planning/ROADMAP.md` Phase 16 - four success criteria
</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `JournalBackend` Protocol (`read_head`, `read_file`, `commit(changes, expected_head, message)`) - the contract `GraphQLBackend` implements; `restore_on_rollback` is a documented no-op for backends without a working tree.
- `scripts/spike_graphql_cas.py` - proven GraphQL mutation, error classification and history-reread resolution to lift into a production module.
- Phase 14's `idx_data` server: HTTP transport + `GitHubProvider` wiring, Dockerfile, Secret Manager usage.

### Established Patterns
- Multi-file transaction assembly already exists in `writes.py::_build_transaction` (thesis + event + prediction row); it must render from `backend.read_file(..., at=head)` instead of the working tree.
- Frontmatter merge/validation via Pydantic (`UpdatePositionPatch`, `frontmatter_io`) is filesystem-independent in spirit and should be preserved.
- Tools return a typed `Envelope[...]`; `CASConflict` maps to a `ToolError` via `_cas_error_to_tool_error`.

### Integration Points
- `reads.py` `REPO_ROOT`, `read_cas_token`, `git log`, `_iter_md_files`, `_safe_path` (path-traversal guard must survive the move to API reads).
- `server.py` `mcp.run()` needs the env-driven stdio-vs-HTTP+auth branch, as in `idx_data`.
- The idx-journal docstring's "no database connection" invariant is amended by D-11 to "no journal data lives in Postgres" (OAuth bookkeeping only).
</code_context>

<specifics>
## Specific Ideas

- Operator GitHub identity for the allowlist: `Vegant12`.
- Region `us-west1`, GCP project from Phase 14.
- Mac stdio `idx-journal` stays in `.mcp.json` untouched.
</specifics>

<deferred>
## Deferred Ideas

- Read-only mobile connector via written tool allowlist: Phase 26 (DELIV-08), not this phase.
- Making the Mac's stdio journal server use `GraphQLBackend`: not needed; both writers are CAS-guarded. (Push-strict for stdio is no longer deferred: adopted by D-10.)
- Switching Claude Code to the remote server: considered and declined for this phase.
</deferred>

---

*Phase: 16-idx-journal-to-cloud-run-graphqlbackend-cutover*
*Context gathered: 2026-09-30*
