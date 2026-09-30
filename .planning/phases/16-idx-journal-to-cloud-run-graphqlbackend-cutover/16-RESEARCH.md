# Phase 16: idx-journal to Cloud Run (GraphQLBackend cutover) - Research

**Researched:** 2026-09-30
**Domain:** GitHub GraphQL `createCommitOnBranch` as a journal CAS backend; FastMCP HTTP + GitHub OAuth on Cloud Run; refactor of file-path-bound read/write tools to a backend contract
**Confidence:** MEDIUM-HIGH (write/CAS/idempotency design is HIGH, proven by the Phase 13 spike on the real API; GraphQL *read* query shapes and a few GitHub behaviors are ASSUMED and must be confirmed by a live contract test in Wave 0)

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions
- **D-01:** The read tools (`get_position`, `list_positions`, `list_watchlist`, `read_policy`, `get_open_predictions`, `read_analysis_artifacts`, `journal_health`) read repo content through the **GitHub API** on every call: always fresh, no local repo state of any kind. Rejected: an ephemeral `/tmp` shallow clone (reintroduces a clone, contradicts SC #1) and a tarball hybrid (more code paths).
- **D-02:** Freshness rationale: a read can never be stale relative to a write the same server just made, which is what the CAS token handed back by `get_position` (`cas_head`, `cas_blob`) depends on.
- **D-03:** `reads.py` currently builds paths from `REPO_ROOT` and shells out to git (`read_cas_token`, `git log`). These must move behind `JournalBackend` (`read_head`, `read_file`, plus whatever listing/tree read the contract needs; extending the Protocol is in scope, Phase 15 already extended it once with `read_file`).
- **D-04:** `journal_health` (writability probe of the local lock file) has no meaning on Cloud Run. Its semantics for the GraphQL backend (API reachable, token valid, head readable) are left to planning.
- **D-05:** Hard **GitHub username allowlist** (operator login `Vegant12`), enforced once at the server layer for every tool (not per-tool), on top of FastMCP `GitHubProvider` OAuth. Resolves the item Phase 14 left to discretion, because this server mutates theses and the prediction ledger.
- **D-06:** Fail closed: if the allowlist setting is missing/empty the server refuses to start or refuses all calls. Match by immutable GitHub numeric user ID where the provider exposes it, login as the human-readable form.
- **D-07:** Follow the Phase 14 pattern: throwaway/stub validation of anything new in the auth layer before the real deploy (D-05/D-06/D-07 of Phase 14), then replace rather than run alongside.
- **D-08:** Keep `.mcp.json`'s local **stdio** `idx-journal` for Claude Code unchanged. The Cloud Run server is an ADDITIONAL remote path (mobile/desktop connectors, routines). Two writers exist (`LocalCloneBackend` on the Mac, `GraphQLBackend` on Cloud Run); accepted because both are CAS-guarded against `origin/main` (Phase 15's fetch-and-fast-forward; this phase's `expectedHeadOid`).
- **D-09:** The Mac's clone must keep fast-forwarding after Cloud Run commits land (already true: `LocalCloneBackend` fetches before every write). Planning must confirm no Mac-side path assumes it is the only writer.

### Claude's Discretion
- GitHub credential for GraphQL writes (fine-grained PAT vs GitHub App), Secret Manager naming, rotation tracking. Constraint carried from Phase 14: the credential must not appear in a plaintext cloud-environment variable (CLOUD-06), and it is a fourth secret in the PITFALLS.md rotation-sprawl list.
- Deploy sequence and live cutover proof: whether a stub deploy precedes the real one, how the cutover is proven against the real repo, and the rollback to the Mac path.
- Idempotency token format and retry policy: token placement in the commit message and the re-read-history resolution protocol should follow the spike's proven shape (`[idem:<uuid>]`, re-read, count commits carrying the token, re-read again ~5 s later to rule out replica lag).
- Stale-head classification: reuse the spike's `classify_graphql_error` including the discovered `"is at X but expected Y"` phrasing.

### Deferred Ideas (OUT OF SCOPE)
- Read-only mobile connector via written tool allowlist: Phase 26 (DELIV-08), not this phase.
- Making the Mac's stdio journal server use `GraphQLBackend`/push-strict: not needed; both writers are CAS-guarded.
- Switching Claude Code to the remote server: considered and declined for this phase.
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| JRNL-11 | `idx-journal` ships a `GraphQLBackend` implementing `JournalBackend`, and every journal commit carries a caller-generated idempotency token in its message | Standard Stack (httpx, no new deps); Pattern 1 (backend), Pattern 2 (token + ambiguous-outcome resolution), Pattern 5 (read methods), Pitfalls 1-4; spike code in `scripts/spike_graphql_cas.py` is the lift-and-harden source |
| JRNL-12 | A multi-file logical transaction (thesis + event row + prediction row) commits as one GraphQL mutation or none | Pattern 3 (render-then-commit; `commit_decision` builds all bytes before one `backend.commit` with N `FileChange`s); Pitfall 5 (no split calls); test that counts mutations issued |
</phase_requirements>

## Summary

The spike (Phase 13, PASS) already proved everything risky about the write path: `createCommitOnBranch` with `expectedHeadOid` rejects a stale head (`FORBIDDEN`, message `"is at X but expected Y"`), and a lost response is resolvable by re-reading history for an `[idem:<uuid>]` token. Phase 16 is therefore mostly a **refactor and hardening job**, not a research-risk job: (1) lift the spike client into `engine/journal/graphql_backend.py` as `GraphQLBackend`; (2) extend the `JournalBackend` Protocol with the read methods `reads.py` needs; (3) rewrite `writes.py` and `reads.py` from "path on disk + git subprocess" to "render bytes, call backend"; (4) wire HTTP transport, OAuth and the allowlist by reusing Phase 14's `auth.py` pattern; (5) deploy and prove it live.

The biggest planning traps are not in GraphQL. They are: (a) `writes.py` and `reads.py` are shared by the stdio Mac server and the Cloud Run server, so the refactor must keep stdio working (and CONTEXT is ambiguous on whether stdio moves onto `LocalCloneBackend`; see Open Question 1); (b) `expectedHeadOid` guards the **whole branch head**, not one file, so any unrelated commit (the Mac's daily brief) makes a tool call's tokens stale, which is stricter than the old head+blob check; (c) idx-journal's OAuth state needs persistent storage across `min-instances=0` cold starts, which collides with the module docstring's "no database connection" invariant (Open Question 2); (d) GitHub read replica lag means D-02's "reads are never stale" is not literally guaranteed by GitHub, though safety is unaffected because the CAS is enforced at write time.

**Primary recommendation:** Build `GraphQLBackend` by hardening the spike (httpx, GraphQL variables only, pace/backoff via tenacity, spike classifier + regex), make `writes.py`/`reads.py` backend-agnostic (pure "render bytes" functions plus a `get_backend()` factory keyed on transport), use a **fine-grained PAT** (Contents read/write on `Vegant12/vinn` only) stored in Secret Manager and injected as `IDX_GITHUB_TOKEN`, reuse `auth.py`/`client_storage.py` via a shared module with a separate OAuth App and KV table, and gate cutover behind a real-repo contract test (extend `test_journal_backend.py`'s `backend_factory` with a `graphql` param against a disposable private repo).

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Thesis/ledger/artifact rendering (frontmatter merge, event row, prediction row) | API / Backend (tool layer, pure functions) | — | Pure validation/rendering must run identically regardless of where bytes land (ARCHITECTURE.md "one abstraction") |
| Atomic multi-file commit + CAS | API / Backend (`GraphQLBackend`) | GitHub (authoritative ref) | `expectedHeadOid` is enforced by GitHub; the backend only classifies outcomes |
| Ambiguous-outcome resolution (idempotency token) | API / Backend (`GraphQLBackend`) | GitHub history | Runs inside one tool call; stateless across calls |
| Repo reads (files, dirs, head, last-commit date) | API / Backend (`GraphQLBackend` read methods) | GitHub | D-01: no local state |
| Authentication (OAuth) and authorization (allowlist) | API / Backend (FastMCP middleware) | GitHub OAuth App | Server-layer, once, for every tool (D-05) |
| OAuth client/token bookkeeping persistence | Database / Storage (Neon KV table, Fernet) | — | Must survive Cloud Run cold starts (Phase 14 precedent) |
| Credential storage | Cloud (Secret Manager) | — | CLOUD-06: never a plaintext env var |
| Mac writes | Local clone (`LocalCloneBackend`) | origin/main | D-08: unchanged, CAS-guarded by fetch + ancestry + push |

## Standard Stack

### Core
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| httpx | >=0.28.1,<1 (already in pyproject) | GraphQL client for `GraphQLBackend` | Already a dependency; spike used it; STACK.md says httpx for non-Cloudflare hosts. `[VERIFIED: pyproject.toml, scripts/spike_graphql_cas.py]` |
| fastmcp | >=4.0.8,<5 (already) | HTTP transport, `GitHubProvider`, `AuthMiddleware` | Phase 14 already deployed this exact stack. `[VERIFIED: mcp_servers/idx_data/auth.py]` |
| tenacity | >=9.1.4,<10 (already) | Backoff on rate-limited / transient outcomes | Already a dependency; PITFALLS Pitfall 4 item 4 requires backoff that respects rate-limit signals. `[VERIFIED: pyproject.toml]` |
| py-key-value-aio[postgresql] + cryptography | already | Fernet-encrypted OAuth KV in Neon | Reused unchanged from `client_storage.py`. `[VERIFIED: pyproject.toml]` |
| python-frontmatter + ruamel.yaml | already | Frontmatter render from bytes | `frontmatter.loads(text, handler=HANDLER)` is the in-memory equivalent of `read_thesis_file`; keeps STATE-05 one-line-diff property. `[VERIFIED: engine/journal/frontmatter_io.py]` `[ASSUMED: frontmatter.loads accepts handler= kwarg identically to load, per python-frontmatter API; confirm by test]` |

No new third-party dependency is needed. Do NOT add PyGithub/gidgethub/gql: the surface is two queries and one mutation.

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| Fine-grained PAT | GitHub App (installation token, 1h expiry) | App gives short-lived tokens and finer audit but needs an RS256 JWT mint + token refresh loop + private key in Secret Manager: real extra code and a second moving part. PAT is what the spike proved. Recommend PAT; revisit if rotation sprawl hurts. |
| GraphQL reads | REST Contents API | REST contents has a 1 MB inline limit and needs one call per file; GraphQL can fetch a whole directory with blob text in one query. Use GraphQL for everything (one auth, one client, one rate-limit model). |
| Neon-backed OAuth KV | Ephemeral disk store | Loses connector registration on every cold start with `min-instances=0`; unacceptable. |

**Installation:** none (`uv sync` unchanged).

## Architecture Patterns

### System Architecture Diagram

```
Claude mobile/desktop/routine
        | HTTPS + OAuth (GitHub)             Mac Claude Code (stdio, unchanged)
        v                                            |
 Cloud Run: idx-journal (us-west1, /mcp)             v
   FastMCP GitHubProvider (authn)             idx-journal stdio process
   AuthMiddleware(operator_only ids) (authz)   -> LocalCloneBackend (clone+flock+push)
        |                                            |
        v                                            |
  tools/reads.py  tools/writes.py  <-- same code, backend chosen by transport
        |  render bytes (pure)   |
        v                        v
   backend.read_* / list_dir   backend.commit(changes, expected_head, message[idem])
        |                        |
        +-----> GraphQLBackend --+---> api.github.com/graphql
                 |  classify: committed | stale_head | rate_limited | ambiguous
                 |  ambiguous -> reread history(idem) -> reread +5s -> resolve
                 v
        GitHub origin/main  <----- Mac clone fetch-and-fast-forward (Phase 15)
        (single authoritative ref; expectedHeadOid = CAS)

 Secret Manager -> IDX_GITHUB_TOKEN (PAT), OAuth client secret, JWT key, Fernet key
 Neon (mcp_oauth_kv_journal) <- OAuth client/token bookkeeping only
```

### Recommended Project Structure
```
engine/journal/
├── backend.py            # Protocol (extended) + LocalCloneBackend (add read-side methods)
├── graphql_backend.py    # NEW: GraphQLBackend, classify_*, idempotency helpers
├── message.py            # NEW (optional): build_message(headline, body, idem) + IDEM_RE
└── paths.py              # NEW: validate_repo_path() shared by reads/writes/backends
mcp_servers/idx_journal/
├── server.py             # env branch: stdio vs http+auth (mirror idx_data)
├── auth.py               # thin wrapper or shared import (see Pattern 6)
├── backends.py           # NEW: get_backend() factory, cached per process
├── health.py             # split: local probe vs graphql probe
└── tools/{reads,writes}.py  # backend-agnostic
```

### Pattern 1: `GraphQLBackend` implements the extended `JournalBackend`
**What:** Lift `attempt_commit`, `build_mutation_variables`, `classify_graphql_error`, `classify_outcome`, `resolve_ambiguous` from `scripts/spike_graphql_cas.py` into a production class. Keep the spike script working (its tests import it) or re-point its imports; do not delete evidence-bearing spike code.
**Contract mapping:**
- `read_head(cas_path) -> (head_oid, blob_oid|None)`: one GraphQL query for `repository.ref(qualifiedName:"refs/heads/<branch>").target{... on Commit{oid}}` plus `object(expression:"refs/heads/<branch>:<path>"){oid}`. Never derive a head from a mutation response (spike `read_head` docstring / cas.py PITFALL 1).
- `read_file(path, *, at) -> bytes|None`: `object(expression: $expr){... on Blob{text isBinary byteSize oid}}` with `$expr = "<oid>:<path>"` passed as a **variable**. Absent object -> `None`. Check `isTruncated`/`byteSize` and raise loudly rather than return partial text `[ASSUMED: Blob exposes isTruncated; confirm]`.
- `commit(changes, *, expected_head, message, restore_on_rollback=False)`: build `fileChanges{additions:[{path,contents:base64}], deletions:[{path}]}`, single mutation. `restore_on_rollback` is a documented no-op.
- No-op detection: GitHub will happily create a commit whose tree equals the parent `[ASSUMED]`. The local backend returns `None` on an empty staged diff, and tools return `committed:false, note:"no_change"`. The backend must read current blobs at `expected_head` (one batched query), compare bytes (or compute blob oids locally), drop unchanged `FileChange`s, and return `None` if none remain.
- Return value: Protocol says "short sha or None". Return `oid[:7]` to match, but let the backend also expose `last_commit_oid` (full) so tools can hand back new CAS tokens.
**New CAS tokens after a write:** `new_cas_head` = the mutation's returned `commit.oid`; `new_cas_blob` = locally computed git blob sha1 of the bytes written: `sha1(b"blob %d\0" % len(b) + b)`. This avoids a read-after-write that could hit replica lag, and is verifiable in the live contract test (compare to a re-read after >=5 s). `[ASSUMED: identical to git hash-object; standard git object hashing, add a unit test against `git hash-object`]`.

### Pattern 2: Idempotency token and ambiguous-outcome protocol (proven shape)
- Token generated **once per logical tool call** (`uuid4()` at tool entry), never per attempt. Message: `<headline>\n\n<body>` with `[idem:<uuid>]` appended to the headline (the spike's exact placement; `IDEM_RE = \[idem:([^\]]+)\]`). Headline is currently `journal(REQ): TICKER ... -- <100-char reason>`; budget the length (GitHub shows ~72 chars but stores more). If headline length is a concern, a body trailer line is functionally equal because `history.nodes.message` returns the full message, but that deviates from what the spike proved; prefer headline placement. Recommend a single helper `build_message(subject, body, idem)` used by every tool and by `LocalCloneBackend` callers so SC #2 ("every journal commit") holds for both writers.
- Outcomes (spike `classify_outcome`): `committed`, `rejected` (stale_head), `rate_limited`, `ambiguous` (timeout / transport error), `http_error`.
- `ambiguous`: read `history(first: N)` down to `expected_head` (spike used `first:5`; use ~20 and stop at expected head so a busy branch cannot push the token out of the window), count commits containing the marker; sleep ~5 s; re-read and require the same count (replica lag). `count==1` stable -> success, return that commit. `count==0` stable -> did not land: retry **once** with the same `expected_head` and same token (if the head moved meanwhile, the retry returns stale_head, which is now a genuine conflict). `count>=2` -> raise a loud invariant error (should be impossible: same expectedHeadOid can advance only once).
- `stale_head`: raise `CASConflict` (existing exception; `_cas_error_to_tool_error` unchanged). Classifier must include the spike's `"but expected"` fix, and per the spike result should also match regex `is at (\S+) but expected (\S+)`. Rate-limit detection runs first (spike Pitfall 5).
- `rate_limited`: exponential backoff honoring `Retry-After` / `x-ratelimit-reset`, bounded (tenacity), then raise a distinct `JournalUnavailable`-style error. Never conflate with conflict.
- HTTP timeouts: spike used connect 5 / read 10 / write 5. Keep read timeout modest for reads, and make the mutation timeout an explicit named constant; the Cloud Run request timeout (300 s) must exceed worst-case (initial attempt + 5 s sleep x2 + retry).

### Pattern 3: Render-then-commit tool refactor (JRNL-12)
`writes.py` today mutates files in `apply_write()` closures. Replace with pure functions of `(bytes_at_head) -> bytes` and exactly one `backend.commit` per tool call:
- `update_position`: `read_file(positions/T.md, at=head)` -> `frontmatter.loads` (HANDLER) -> merge patch -> `PositionAdapter.validate_python` -> dump to bytes (mirror `write_thesis_file`'s trailing-newline rule) -> one `FileChange`.
- `append_event`: same, with `_append_event_row` on `post.content`.
- `commit_decision`: `_build_transaction` already computes merged frontmatter, event row and `PredictionRow` before any write. Change it to read via the backend at the CAS head and return bytes for three logical edits: thesis file, ledger append, into a **single** `backend.commit([FileChange(thesis), FileChange(ledger)], ...)`. (The event row lives inside the thesis file, so a "thesis + event + prediction" transaction is two files.) Ledger append must become a pure text function (`existing_text + line + "\n"`, using `parse_predictions` for validation and the duplicate-id check) since `append_prediction(path,row)` is filesystem-bound; add `render_appended_prediction(text, row, *, source) -> str` next to `render_graded_fields` in `engine/ledger/store.py` and reuse it in `append_prediction`.
- `write_analysis_artifact`: siblings for R3 come from `list_dir` + `read_file`; the file is a whole-file overwrite. No CAS tokens from the caller: tool does `head,_ = backend.read_head(rel_path)`, renders, commits; on `CASConflict` it may re-read and retry up to `Settings.journal_cas_max_attempts` (a fresh path has no content dependency, mirroring `write_with_cas`'s `on_retry`).
- The other three tools keep `max_attempts=1` semantics: caller re-reads and retries (unchanged contract).
- Review rule (from PITFALLS): a test that wraps the HTTP transport and asserts **exactly one mutation** per `commit_decision` call. Path validation (`_safe_path`) becomes a pure string validator (`PurePosixPath`: not absolute, no `..`, not under `.git`) shared by tools and both backends; `LocalCloneBackend._validate_paths` already contains this logic; extract it.

### Pattern 4: Head-wide CAS is stricter than the old head+blob CAS
`expectedHeadOid` fails if **anything** landed on `main`, including the Mac's daily brief commit, an unrelated ticker's update, or another connector call. The old design also required HEAD equality (`cas_check` compares head then blob), so semantics are equivalent, but on Cloud Run the window between `get_position` and `update_position` spans two separate MCP calls with human/LLM latency, so spurious `stale_head` becomes more frequent. Do **not** auto-retry inside the backend for tools carrying caller tokens (their patches were composed against specific content). Do return an actionable error ("re-read with get_position; another commit landed") and document in RUNBOOK. Optional optimisation (recommend deferring): on `stale_head`, if the blob at `cas_path` still equals `expected_blob` and no other rendered file's source changed, re-render and retry; skip unless the live cutover proves collisions are common.

### Pattern 5: Read methods (Protocol extension, D-03)
Add to the Protocol (both backends implement):
- `head() -> str` (ref oid only; for `journal_health`, `PositionDoc.cas_head` when blob absent),
- `list_dir(path, *, at) -> list[str]` (names of `*.md` etc.),
- `read_files(paths, *, at) -> dict[str, bytes|None]` batched (one GraphQL query with aliases; `list_positions`/`list_watchlist`/R3 siblings would otherwise be N calls),
- `last_commit_date(path, *, at) -> dt.date|None` (replaces `git log -1 --format=%cs`, used by `_policy_as_of`; GraphQL `history(first:1, path:$p){nodes{committedDate}}`; note the date-zone semantics: `%cs` is committer date in the committer's local zone, `committedDate` is UTC ISO; compare on a test fixture and pin the behavior).
Directory-with-content in one query: `object(expression:"<oid>:positions"){... on Tree{entries{name type object{... on Blob{text oid}}}}}` `[ASSUMED: TreeEntry.object is queryable this way; confirm in live test]`. Take head and tree in the same query so the listing is one consistent snapshot.
`reads.py` tools become: get head once, read at that oid, hand cas_head/blob from the same snapshot. `read_cas_token` semantics (raises CASConflict if path absent at HEAD) must be preserved for `get_position`.
`LocalCloneBackend` gains the same read methods implemented with git at a rev (`git ls-tree`, `git show`, `git log`). Reads must NOT fetch or take the lock (unlike `read_head`), so stdio reads stay offline-capable and fast; verify that `read_head` used for CAS tokens is still the Phase 15 fetch-and-ff path or a lighter `head()` per decision below. Caveat: reading "at HEAD" instead of the working tree changes stdio semantics for uncommitted files (a thesis file created but not yet committed becomes invisible). Confirm acceptable (Open Question 1).

### Pattern 6: HTTP transport, OAuth and allowlist (reuse Phase 14)
- `mcp_servers/idx_data/auth.py` already implements everything D-05/D-06 require: `IDX_MCP_ALLOWED_GITHUB_IDS`, numeric-id match on `claims["sub"]`, fail-closed `parse_allowed_github_ids`, pinned Claude redirect URIs, scope `read:user`, `AuthMiddleware(operator_only(...))` at server level (one middleware, every tool). CONTEXT says "login `Vegant12`"; the immutable id is `135119143` (in `infra/cloud_run.json`). Use the id (already the Phase 14 design; login is log-only). `[VERIFIED: infra/cloud_run.json, auth.py]`
- Do not copy the file. Move `transport_from_env`, `parse_allowed_github_ids`, `operator_only`, `build_auth`, `build_middleware`, `serve`, `CLAUDE_REDIRECT_URIS`, `GITHUB_SCOPES` to `mcp_servers/_common/auth.py` parameterized by a `service_label` (error/log strings currently say "idx-data"); leave `mcp_servers/idx_data/auth.py` as a re-export so existing tests keep importing it (`engine/tests/test_idx_data_auth.py`). Alternative: import directly from `mcp_servers.idx_data.auth` (smaller diff, awkward dependency direction). Recommend the shared module.
- `server.py` for idx-journal: `_TRANSPORT = transport_from_env()`; `FastMCP("idx-journal", auth=build_auth(...), middleware=build_middleware(...))`; `serve(mcp, _TRANSPORT)`. **Keep stdio byte-for-byte**, and keep the `-m` spawn guard (`test_idx_journal_server_startup.py`): no tools module may import from `server.py`; the backend factory lives in `backends.py`.
- Separate GitHub OAuth App for idx-journal (callback = `https://idx-journal-323878773208.us-west1.run.app/auth/callback` per `base_url()`); a second `services["idx-journal"]` entry in `infra/cloud_run.json` with `secret_prefix: vinn-idx-journal`, its own three secrets (client secret, JWT key, Fernet key) and its own `oauth_kv_table` (`mcp_oauth_kv_journal`). Do not share JWT/Fernet keys across services.
- Stateless HTTP (`stateless_http=True`) is already set in `serve`; correct for journal too (no MCP session state).
- `--max-instances=1` from `deploy_argv` stays; it does not make GitHub read-after-write consistent, and CAS does not depend on it.

### Anti-Patterns to Avoid
- **Three sequential mutations for thesis/event/prediction:** reintroduces a partial-write window (Pitfall 5). One mutation.
- **Blind retry on timeout:** always resolve via history first.
- **Deriving the next `expectedHeadOid` from the previous mutation's response:** only from a fresh `read_head` at the start of the next logical operation (but the *returned* tokens for the caller's follow-up write are fine and documented as "what I wrote").
- **String-building the GraphQL query with paths/tickers:** use variables (`$expr`, `$path`); paths are caller-influenced even behind the Ticker pattern.
- **`print()` anywhere** (stdout is the protocol stream under stdio; Cloud Logging under HTTP). Log with `logging`, and never log the PAT or an `Authorization` header (spike had a `redact()` helper; lift it).
- **Auto-retry on `stale_head` inside `commit` for token-carrying tools.**
- **Mocked GraphQL client as the only proof of CAS** (Pitfall 4 item 5).

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| OAuth 2.1 + DCR + token issuance | Custom auth | FastMCP `GitHubProvider` (already deployed in Phase 14) | Already proven; pinned redirect URIs; fail-closed |
| Allowlist authz | Per-tool checks | `AuthMiddleware(operator_only(ids))` once | D-05 explicitly says once at server layer |
| Backoff | Ad-hoc sleep loops | tenacity | Already a dep; must respect rate-limit signals |
| Frontmatter round-trip | New YAML dumper | `engine/journal/frontmatter_io.HANDLER` | STATE-05 one-line-diff; only sanctioned writer. Add `render_thesis_bytes(post)` beside `write_thesis_file` and make `write_thesis_file` call it so there is still a single serialization path |
| Ledger row append/validation | New JSONL code | `parse_predictions` + a new pure `render_appended_prediction` in `store.py` | Preserves the one-trailing-newline invariant and duplicate-id check |
| Git blob hash | Shelling to git | `hashlib.sha1(b"blob N\0"+data)` with a `git hash-object` parity test | No clone on Cloud Run |
| GraphQL conflict detection | New parser | Spike `classify_graphql_error` + regex from real wording | Real wording was discovered empirically (Phase 13) |
| Deploy tooling | New scripts | Extend `scripts/deploy_cloud_run.py`, `verify_oauth_gate.py`, `verify_no_plaintext_secrets.py`, `provision_cloud_run_db_role.py` | Phase 14 precedent; tested in `test_cloud_run_deploy_scripts.py` |

## Runtime State Inventory

Not a rename/migration phase (no string rename). Deployment-adjacent state that this phase creates or touches:

| Category | Items Found | Action Required |
|----------|-------------|------------------|
| Stored data | New Neon table `mcp_oauth_kv_journal` (OAuth bookkeeping only); no thesis data in Postgres | Extend `provision_cloud_run_db_role.py` `KV_TABLES` (it currently hardcodes `mcp_oauth_kv`, `mcp_oauth_kv_spike`) and re-run; role gets CREATE/index/CRUD on the new table only |
| Live service config | New Cloud Run service `idx-journal`; new GitHub OAuth App; new PAT | Create OAuth App, record `github_oauth_client_id` in `infra/cloud_run.json` (deploy script refuses an empty id) |
| OS-registered state | None (Mac stdio entry in `.mcp.json` unchanged, D-08) | None (verified: `.mcp.json` read) |
| Secrets/env vars | New: `vinn-idx-journal-{github-oauth-client-secret,jwt-signing-key,storage-encryption-key,github-token}`; env `IDX_GITHUB_TOKEN` (already a `Settings.github_token` field, currently "unused since D-01") | Add rows to `infra/SECRETS.md` (fourth-secret rotation sprawl); change the existing `IDX_GITHUB_TOKEN` row (currently "candidate for deletion") since Cloud Run now uses it (Mac `.env` copy can still be deleted); `deploy_argv` currently hardcodes the secret list in `secrets_flag()`, make it per-service |
| Build artifacts | Same Docker image, `IDX_MCP_MODULE=mcp_servers.idx_journal.server`; `.dockerignore`/`.gcloudignore` already exclude `positions/`, `watchlist/` (good: no stale thesis copy) | None; note `policy/` IS in the image but reads must NOT use it (D-01: read policy from GitHub) |

## Common Pitfalls

### Pitfall 1: Replica lag makes "always fresh" false
**What goes wrong:** Right after a write, a GraphQL read can return the previous head/blob. D-02 states reads can never be stale relative to the server's own writes; GitHub does not guarantee that (the spike needed a second re-read 5 s later specifically to rule out replica lag).
**Why:** GitHub read replicas.
**How to avoid:** Return post-write tokens from the mutation response + local blob hash (Pattern 1) rather than re-reading. Safety is preserved either way: a stale read yields an older `expectedHeadOid`, which the write rejects as `stale_head` (fails safe). Document as a known limit; a caller retry after a few seconds succeeds.
**Warning signs:** `stale_head` immediately after this server's own commit.

### Pitfall 2: Spurious stale_head from unrelated commits
See Pattern 4. Mac daily engine commits (daily brief, run_log, graded ledger) land on the same branch. Time daily-engine window vs. any scheduled routine writes; document in RUNBOOK.

### Pitfall 3: `journal_health` semantics and `assert_journal_writable`
Every write tool calls `assert_journal_writable(REPO_ROOT)` first. On the GraphQL backend this must become an API probe: `viewer{login}` (token valid), `repository(...){viewerPermission}` in `{WRITE, MAINTAIN, ADMIN}`, `ref` head readable, `positions/` tree present, ledger parses, plus `rateLimit{remaining resetAt}` and a threshold reason. `JournalHealth` has local-only fields (`repo_root`, `lock_path`, `lock_free`); make them optional/None for GraphQL (it is `extra="forbid"`, so add a `backend: Literal["local","graphql"]` field and relax types; check `test_journal_health.py`). Health must probe only, never mutate (no test commit). Every call costs rate-limit points; keep `assert_journal_writable` to one cheap query on the write path and do the full probe only in `journal_health`. Unreachable API -> `JournalUnavailable` (PROJECT.md availability constraint: abort rather than produce unpersistable analysis).

### Pitfall 4: Idempotency token collisions with deterministic commit content
Do not derive the token from content (a legitimately repeated identical decision would be mistaken for its own earlier landing). `uuid4` per logical call, generated before the first attempt.

### Pitfall 5: Splitting the transaction
See Anti-Patterns. Also `commit_decision` must build everything (including reading ledger at head) **before** the mutation; a failure between renders must leave zero side effects (trivially true with no working tree; the byte-snapshot restore logic in `apply_write` disappears).

### Pitfall 6: OAuth storage vs. "no database connection" invariant
`GitHubProvider` `client_storage` needs persistence across cold starts. Options: (a) Neon KV table (Phase 14 design; needs `IDX_POSTGRES_DSN` on the journal service, and the DSN secret `vinn-idx-data-postgres-dsn` is already shared config); (b) in-memory (every cold start forces connector re-auth; `min-instances=0` makes that daily). Recommend (a) and amend server.py's docstring: "no journal *data* in Postgres; OAuth bookkeeping only." CONTEXT code_context says "no Postgres dependency should stay true"; this is a real conflict, flagged as Open Question 2. Journal data path must still work when Neon is down (only new logins/token refresh degrade), which should be stated and tested.

### Pitfall 7: `read_policy` conviction-scale parsing needs bytes
`load_conviction_scale(path)` takes a filesystem path and `_policy_as_of` uses `stat().st_mtime`. Refactor `load_conviction_scale` into `parse_conviction_scale(text, *, source)` + a path wrapper (as done for `parse_predictions`). The `policy/` dir exists in the Docker image but is a stale copy: do not read it.

### Pitfall 8: Classifier drift / GitHub changing error wording
The spike's first classifier missed real wording. Ship unit tests with the real captured string, and treat an **unrecognized** GraphQL error as `other` -> raise (never as a conflict, never as success). The live contract test (below) will catch drift.

### Pitfall 9: Branch protection / rulesets
`createCommitOnBranch` on a protected `main` (required PRs, required status checks, signed-commit requirements) could reject the write. Could not verify protection on `Vegant12/vinn` from this environment (the `gh` calls returned 404, likely token scope/private-repo access; the spike repo was a fresh unprotected repo). Add a Wave 0 check: read protection/rulesets for `main` with the operator's own `gh` and record the result. Commits created through the API are authored/committed by the token owner and GitHub-signed; note if a "require signed commits" ruleset exists (should pass) `[ASSUMED]`.

### Pitfall 10: Cloud Run request budget and concurrency
Worst-case one tool call: mutation (10 s) + history reread + 5 s + reread + 5 s? + retry mutation + confirm reread. Keep < Cloud Run `--timeout=300`. Multiple concurrent tool calls in one instance are fine (CAS on GitHub side); do not add in-process locks as a substitute.

### Pitfall 11: Body newlines and message size
`message.headline` must not contain newlines; put the `journal(...)` body in `message.body`. Commit body currently carries git trailers (`Prediction-Id`, `Thesis-Hash`, ...); keep them in `body` so `git log` remains searchable (JRNL-06). Local commits currently use `-m subject -m body`, which yields the same shape.

### Pitfall 12: Rate budget
GraphQL primary limit is a points budget (the spike notes 5,000 points/hour and 5 points per mutation `[CITED: scripts/spike_graphql_cas.py comment]`); secondary limits target rapid sequential mutations. Pace any script (verification/contract tests) at >=3 s between mutations like the spike (`MUTATION_PACE_SECONDS`); the production write rate is a handful per day.

## Code Examples

### Message assembly and token
```python
# Source: scripts/spike_graphql_cas.py (proven shape), Phase 13 CAS-SPIKE-RESULT.md
IDEM_RE = re.compile(r"\[idem:([^\]]+)\]")

def build_message(subject: str, body: str | None, idem: str) -> tuple[str, str | None]:
    headline = f"{' '.join(subject.split())} [idem:{idem}]"   # no newlines in headline
    return headline, body
```

### Mutation variables (single mutation, N files)
```python
def build_variables(repo, branch, changes, headline, body, expected_head):
    adds = [{"path": c.path, "contents": base64.b64encode(c.content).decode()}
            for c in changes if c.content is not None]
    dels = [{"path": c.path} for c in changes if c.content is None]
    return {"input": {
        "branch": {"repositoryNameWithOwner": repo, "branchName": branch},
        "message": {"headline": headline, **({"body": body} if body else {})},
        "fileChanges": {"additions": adds, "deletions": dels},
        "expectedHeadOid": expected_head,
    }}
```

### Stale-head classification (hardened)
```python
_STALE_RE = re.compile(r"is at [0-9a-f]{7,40} but expected [0-9a-f]{7,40}", re.I)
# Order: rate-limit markers first, then _STALE_RE / spike stale_markers, else "other".
```

### Blob git hash (no git on Cloud Run)
```python
def git_blob_sha(data: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()
```

### Read a directory with contents (to confirm live)
```graphql
query($owner:String!,$name:String!,$expr:String!,$ref:String!){
  repository(owner:$owner,name:$name){
    ref(qualifiedName:$ref){target{... on Commit{oid}}}
    object(expression:$expr){... on Tree{entries{name type object{... on Blob{oid text}}}}}
  }
}
```

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| Local clone + flock + `write_with_cas` (Phase 8) | `JournalBackend` Protocol: `LocalCloneBackend` (Mac) + `GraphQLBackend` (Cloud Run) | Phase 15 (local) / Phase 16 (graphql) | tools render bytes; no working-tree mutation |
| Push-tolerant local commits in `writes.py` | `LocalCloneBackend` push-rollback (Phase 15 D-01) | Phase 15 | writes.py still push-tolerant until this phase (`backend.py` docstring says "until Phase 16 (D-02)") |
| Assumed conflict wording | `"is at X but expected Y"` | Phase 13 spike | classifier must include it |

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | `createCommitOnBranch` creates an empty-diff commit rather than erroring when content is unchanged, so the backend must pre-diff | Pattern 1 | If it errors instead, classify that error as no-op; low impact (behavior test in Wave 0) |
| A2 | GraphQL `Tree.entries[].object` with `... on Blob{text}` returns file contents in one query | Pattern 5 | Falls back to N `object(expression:)` aliases in one query; small refactor |
| A3 | `Blob.isTruncated`/`byteSize` exist and truncation applies only to very large blobs (ledger will grow) | Pattern 1 | Ledger reads could silently truncate; must check in Wave 0 and fail loudly |
| A4 | `frontmatter.loads(text, handler=HANDLER)` parity with `load(path, handler=HANDLER)` and a no-op round trip is byte-identical | Standard Stack | STATE-05 one-line-diff could regress; covered by existing round-trip tests once pointed at bytes |
| A5 | Git blob sha of bytes written equals GitHub's blob oid for the new file (no CRLF/attribute filtering by API) | Pattern 1 | Wrong `new_cas_blob`; verified by live test comparing to a >=5 s re-read |
| A6 | Fine-grained PAT with Contents RW on the single repo suffices for reads, mutation and `viewer`/`viewerPermission` probes | Standard Stack / Pitfall 3 | Health probe may need adjusting; the spike proved write + read for a scratch repo `[VERIFIED: 13-CAS-SPIKE-RESULT.md]` but not `viewerPermission` |
| A7 | No branch protection/ruleset on `Vegant12/vinn` `main` that would reject API commits | Pitfall 9 | Cutover blocked; operator must check (could not verify here) |
| A8 | `%cs` (git log) and GraphQL `committedDate` yield the same date for `_policy_as_of` | Pattern 5 | Off-by-one `as_of` date near midnight UTC vs Jakarta; pin with a test or use the Jakarta conversion consistently |
| A9 | GitHub API commits are GitHub-signed/verified as the token owner | Pitfall 9 | Only matters if a signature ruleset exists |

## Open Questions (RESOLVED)

1. **Does the stdio (Mac) idx-journal move onto the refactored `writes.py` with `LocalCloneBackend`, or keep the legacy `write_with_cas` + `_push_tolerantly` path?**
   - RESOLVED: CONTEXT D-10 (unify on one render layer; stdio via LocalCloneBackend, read-at-HEAD).
   - Known: `writes.py`/`reads.py` are shared by both transports. `backend.py`'s docstring says push-tolerant behavior stays "until Phase 16 (D-02)". CONTEXT "Deferred" says making the Mac stdio server push-strict/GraphQL is "not needed"; D-08 says the stdio server stays unchanged.
   - Unclear: whether "unchanged" forbids switching stdio writes to `LocalCloneBackend` (which un-lands a commit on push failure, D-01 of Phase 15) and reads to `git show HEAD:` semantics.
   - Recommendation: one render layer, two backends (the ARCHITECTURE "one abstraction, not two divergent code paths" rule, and SC #2 requires the idempotency token on "every journal commit"). For stdio, choose `LocalCloneBackend` for writes. If the operator wants push-tolerant behavior kept, add a small stdio-only adapter that catches `PushRolledBack` and reports `pushed:false`... but that contradicts D-01 (un-landed commit) so it is not free. Planner should ask the operator (or default to unified + `LocalCloneBackend` and record it as a decision).

2. **OAuth KV persistence vs. "no database connection".** Recommend Neon KV (Pitfall 6) and amend the invariant wording; needs operator acknowledgement (the journal service then holds the Neon DSN secret, even though journal data never touches Postgres).
   - RESOLVED: CONTEXT D-11 (Neon KV mcp_oauth_kv_journal; invariant = no journal data lives in Postgres).

3. **PAT expiry policy and rotate-by date.** Fine-grained PATs are created with an expiry the operator picks (assumed up to 1 year `[ASSUMED]`). Recommend 90-day or 1-year expiry with a `rotate-by` row in `infra/SECRETS.md` and a `journal_health` reason when `GitHub-Authentication-Token-Expiration` (returned as a response header on REST/GraphQL for fine-grained PATs `[ASSUMED]`) is within N days; cheap and prevents silent expiry.
   - RESOLVED: rotate-by rows in infra/SECRETS.md (plans 16-04/12/13) and 14-day expiry warning in journal_health (16-07).

4. **Live cutover proof and rollback.** Recommend: stub deploy first (D-07) only for anything new in auth — the OAuth/allowlist code is a reuse of deployed code, so a full stub may be skipped; still, run `verify_oauth_gate.py` and a denied-user negative test. Prove writes on the real repo with a **reversible** operation (`append_event` of a `REVIEW` row on a real ticker, then confirm on the Mac clone that fetch fast-forwards and `git log` shows the `[idem:...]` token). Rollback = delete/`ingress none` the Cloud Run service (`deploy_cloud_run.py delete|ingress`); the Mac stdio path is untouched, and an accidental bad commit is corrected by a forward-fix commit (never force-push, GOV-04).
   - RESOLVED: plans 16-12 (deny-all deploy) and 16-13 (reversible proof, ingress rollback drill).

5. **Does the operator want the live GraphQL contract test in CI or as a manual pre-cutover gate?** It needs a PAT and a disposable private repo; secrets in GitHub Actions on a private repo are fine, but the project's evidence style is "live-observed". Recommend a marker-gated test (`@pytest.mark.live`-style via the existing `--run-integration` pattern, new marker registered because `--strict-markers` is on) that self-skips without `SPIKE_GITHUB_PAT`-style env and creates/deletes its own scratch repo like `scripts/spike_graphql_cas.py`.
   - RESOLVED: plan 16-08 (live-marker gated contract test, manual pre-cutover gate).

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| GCP project `vinn-idx`, region `us-west1`, runtime SA `vinn-mcp-runtime` | Cloud Run deploy | assumed live from Phase 14 `[VERIFIED: infra/cloud_run.json]` | — | — |
| `gcloud` CLI | deploy | not probed | — | operator runs |
| `gh` CLI (authenticated) | create scratch repo, OAuth-app/protection checks | present; repo-scoped API calls to `Vegant12/vinn` returned 404 in this session | — | operator runs locally with proper scope |
| Fine-grained PAT (Contents RW on `Vegant12/vinn`) | GraphQLBackend on Cloud Run | not created | — | none; blocking (operator browser step, like Task 2 in Phase 13) |
| New GitHub OAuth App for idx-journal | GitHubProvider | not created | — | none; blocking (operator browser step) |
| Neon + `idx_data_ro` role | OAuth KV | available (Phase 14) | — | in-memory storage (degraded) |
| Disposable private GitHub scratch repo | live contract test | creatable via `gh` (needs `delete_repo` scope for teardown, already granted per spike) | — | — |

**Missing with no fallback (operator actions the plan must checkpoint):** PAT creation, OAuth App creation (both browser).

## Validation Architecture

### Test Framework
| Property | Value |
|----------|-------|
| Framework | pytest >= 9.1.1 (`--strict-markers`, `testpaths=engine/tests`) |
| Config file | `pyproject.toml` `[tool.pytest.ini_options]` |
| Quick run command | `uv run pytest engine/tests/test_journal_backend.py engine/tests/test_graphql_backend.py engine/tests/test_idx_journal_writes.py engine/tests/test_idx_journal_reads.py engine/tests/test_idx_journal_auth.py engine/tests/test_idx_journal_server_startup.py -x -q` |
| Full suite command | `uv run pytest -x` plus `uv run ruff check engine/ mcp_servers/ && uv run mypy` |

### Phase Requirements -> Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| JRNL-11 | `GraphQLBackend` satisfies the contract C1-C8 | contract (fake HTTP transport for logic) + live (real scratch repo) | `pytest engine/tests/test_journal_backend.py -k graphql` | param needs adding (Wave 0) |
| JRNL-11 | Every commit message carries `[idem:<uuid>]`; same token across retries of one call | unit | `pytest engine/tests/test_graphql_backend.py::test_idem_token_in_headline` | Wave 0 |
| JRNL-11 | Lost response resolved via history reread (count==1 stable -> success; count==0 -> single retry; >=2 -> error) | unit with httpx.MockTransport | `pytest ...::test_ambiguous_*` | Wave 0 |
| JRNL-11 | Real stale wording classified `stale_head`; rate limit checked first; unknown -> `other` raises | unit (captured strings from 13-CAS-SPIKE-RESULT.md) | `pytest ...::test_classify_*` | reuse/extend `test_spike_graphql_cas.py` |
| JRNL-11 | Genuine two-writer race: one winner, loser `CASConflict`, history shows winner only | live | `pytest ... --run-live -k race` | Wave 0 (marker) |
| JRNL-12 | `commit_decision` issues exactly ONE mutation containing both changed files; failure leaves zero commits | unit (count POSTs to mutation) + live | `pytest engine/tests/test_idx_journal_writes.py -k commit_decision_single_mutation` | Wave 0 |
| JRNL-12 | Rendered bytes equal what the local path produced (thesis, ledger) for identical inputs | unit (existing writes tests parametrized over both backends via fake GitHub) | `pytest engine/tests/test_idx_journal_writes.py` | exists, needs backend param |
| SC #1 | No local disk/clone: server module imports without `REPO_ROOT` use in http mode; tools work with `positions/` absent from FS | unit (chdir to empty tmp dir, GraphQL fake) | `pytest engine/tests/test_idx_journal_http_backend.py` | Wave 0 |
| D-03 | Path traversal guard: `..`, absolute, `.git/` rejected for reads and writes | unit | `pytest ...::test_path_validation` | Wave 0 |
| D-05/06 | Allowlist denies non-listed sub; empty/missing setting fails closed at startup | unit (mirror `test_idx_data_auth.py`) | `pytest engine/tests/test_idx_journal_auth.py` | Wave 0 |
| D-08/09 | stdio startup unchanged (`python -m ...` spawn); Mac clone fast-forwards after a remote commit | existing startup test + `LocalCloneBackend` two-clone test (exists as L-tests) | `pytest engine/tests/test_idx_journal_server_startup.py engine/tests/test_journal_backend.py -k local` | exists |
| D-04 | `journal_health` GraphQL probe: reasons for bad token / no write permission / unreadable head; probes never mutate | unit (fake transport asserts zero mutations) | `pytest engine/tests/test_journal_health.py -k graphql` | Wave 0 |
| CLOUD-06 | PAT and other secrets absent from plaintext env | script (existing `verify_no_plaintext_secrets.py --service idx-journal`) | manual/live | exists |
| Cutover | OAuth gate 401 + resource metadata; denied user; real write via connector; Mac clone fast-forwards | manual/live, evidence recorded | `verify_oauth_gate.py https://idx-journal-323878773208.us-west1.run.app` | exists |

### Sampling Rate
- **Per task commit:** the quick command plus `ruff` + `mypy`.
- **Per wave merge:** `uv run pytest -x`.
- **Phase gate:** full suite green plus live evidence (contract test against a scratch repo, OAuth gate, one real write from a remote connector, Mac fast-forward confirmed), consistent with the project's evidence bar.

### Wave 0 Gaps
- [ ] `engine/tests/test_graphql_backend.py` (unit: fake `httpx.MockTransport`; classifier, token, ambiguous resolution, no-op detection, blob-hash parity vs `git hash-object`)
- [ ] `engine/tests/test_journal_backend.py`: add `graphql` to `backend_factory` params (comment in the file already anticipates it) backed by a live scratch repo; register a new marker (e.g. `live`) in `pyproject.toml` since `--strict-markers` is on
- [ ] `engine/tests/test_idx_journal_auth.py` and `test_idx_journal_http_backend.py`
- [ ] A reusable fake GitHub (in-memory repo implementing the two queries and the mutation with `expectedHeadOid` semantics) so tool-level tests run offline; validate the fake against the live contract test so it cannot drift
- [ ] Live probes to settle A1, A2, A3, A5, A6, A7 before writing the tool refactor

## Security Domain

### Applicable ASVS Categories
| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2 Authentication | yes | FastMCP `GitHubProvider` (OAuth), pinned redirect URIs, `read:user` scope only |
| V3 Session Management | yes | Stateless HTTP; FastMCP-issued JWT with dedicated `jwt_signing_key`; Fernet-encrypted KV |
| V4 Access Control | yes | `AuthMiddleware(operator_only(numeric ids))`, fail closed on empty/missing setting |
| V5 Input Validation | yes | Pydantic models already on every tool; `Ticker` pattern; pure path validator; GraphQL variables (no interpolation) |
| V6 Cryptography | yes | Fernet (existing `cryptography`), Secret Manager; never hand-rolled |
| V7/V8 Logging & data protection | yes | Redact `Authorization`; never log PAT, JWT, DSN (spike's `redact()`, T-14-05 pattern) |

### Known Threat Patterns
| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| Any GitHub account completes OAuth and calls write tools | Elevation of Privilege | Allowlist on immutable numeric `sub` (T-14-01 pattern) at server level |
| Over-scoped PAT leaks -> write to any repo | Elevation | Fine-grained PAT, single repo, Contents RW only, no admin; Secret Manager; rotation row |
| Path traversal via ticker/date/report_path into GraphQL expression | Tampering | Variable-bound expression + `PurePosixPath` validation + existing Ticker/`report_path` regex |
| Wildcard redirect URI | Spoofing | Keep `allowed_client_redirect_uris` pinned (never None) |
| Replay/duplicate commit after ambiguous outcome | Tampering/Repudiation | Idempotency token + history resolution |
| Secret in plaintext env var | Information Disclosure | `--set-secrets`; `verify_no_plaintext_secrets.py --service idx-journal` |
| Unauthenticated ingress | Spoofing | `--allow-unauthenticated` is intentional; the app-layer 401 is proved by `verify_oauth_gate.py` |
| Publication of rated calls (regulatory) | (project constraint) | Repo stays private; PAT restricted to it; the connector is single-operator only |
| Prompt-injection through analysis artifact content causing a write | Tampering | Existing schema gates (`AnalysisArtifact._hard_rules`, no free-form paths, no rating fields on `update_position`) unchanged |

## Project Constraints (from CLAUDE.md)
- Python 3.13, FastMCP, plain PostgreSQL, git-backed state; theses are authoritative in git, engine reads them through the journal MCP, never a Postgres cache (no dual-write).
- Availability: if the journal MCP is unreachable, LLM pipelines abort rather than produce analysis they cannot persist (health/`JournalUnavailable` must fail loudly, never success-shaped).
- Analysts may not emit ratings; R-tier introduces no uncited facts (schema gates must survive the refactor unchanged).
- Repository must remain private; output never shared.
- Infra under $50/month (Cloud Run free tier, Neon free); GraphQL rate budget must not be burned by health probes.
- Never `print()` in MCP packages (stdout is the protocol stream).
- Follow GSD workflow; no direct repo edits outside a GSD command.
- Frontmatter writes only via `frontmatter_io` (single writer; one-line-diff property).

## Sources

### Primary (HIGH confidence)
- `.planning/phases/13-cloud-foundation-sizing-cas-spike/13-CAS-SPIKE-RESULT.md`: PASS verdict, real stale wording, idempotency protocol (read in full)
- `scripts/spike_graphql_cas.py`: mutation shape, `classify_graphql_error`, `classify_outcome`, `resolve_ambiguous`, pacing constants
- `engine/journal/backend.py`, `engine/journal/cas.py`, `engine/journal/frontmatter_io.py`, `engine/ledger/store.py`
- `mcp_servers/idx_journal/{server,health}.py`, `tools/{reads,writes}.py`
- `mcp_servers/idx_data/{server,auth,client_storage}.py`, `scripts/deploy_cloud_run.py`, `infra/cloud_run.json`, `infra/SECRETS.md`, `Dockerfile`, `.dockerignore`
- `.planning/research/PITFALLS.md` Pitfall 4; `.planning/research/ARCHITECTURE.md` Pattern 4 / Journal CAS Interface Redesign
- `CLAUDE.md`, `.planning/REQUIREMENTS.md`, `16-CONTEXT.md`

### Secondary (MEDIUM confidence)
- GitHub GraphQL schema behavior for `Tree.entries.object`, `Blob.text/isTruncated`, `history(path:)`, `viewerPermission`: training knowledge; a WebFetch of docs.github.com's GraphQL reference returned only a category index and could not confirm field details this session

### Tertiary (LOW confidence)
- PAT max lifetime and the token-expiration response header (Open Question 3); no-op commit behavior (A1)

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH, no new dependencies; everything already deployed or spiked
- Architecture (write path, CAS, idempotency): HIGH, proven on the real API in Phase 13
- Read path (GraphQL query shapes, truncation, date semantics): MEDIUM, ASSUMED items A2, A3, A5, A8 need Wave 0 live probes
- Pitfalls: HIGH for code-derived ones (shared stdio/http tools, OAuth KV vs DB invariant, head-wide CAS), MEDIUM for GitHub-behavior ones (replica lag, protection rules)

**Research date:** 2026-09-30
**Valid until:** 2026-10-30 (GitHub API stable; re-verify FastMCP 4.x auth API if `fastmcp` is bumped)
