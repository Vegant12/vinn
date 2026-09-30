# Phase 16: idx-journal to Cloud Run (GraphQLBackend cutover) - Pattern Map

**Mapped:** 2026-09-30
**Files analyzed:** 19 (9 new, 10 modified)
**Analogs found:** 19 / 19 (all have an in-repo analog; two are partial)

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match Quality |
|-------------------|------|-----------|----------------|---------------|
| `engine/journal/graphql_backend.py` (NEW) | service (backend) | request-response + CAS commit | `scripts/spike_graphql_cas.py` (logic) + `engine/journal/backend.py::LocalCloneBackend` (interface) | exact (lift and harden) |
| `engine/journal/backend.py` (MOD: Protocol read methods + LocalCloneBackend read side) | service / contract | file-I/O | itself (`read_file`, added in Phase 15) | exact |
| `engine/journal/message.py` (NEW, optional) | utility | transform | `scripts/spike_graphql_cas.py::IDEM_RE` and `extract_idem_token` | role-match |
| `engine/journal/paths.py` (NEW) | utility | transform | `LocalCloneBackend._validate_paths` (backend.py:100-107) | exact (extract) |
| `engine/journal/frontmatter_io.py` (MOD: `render_thesis_bytes`, `parse_thesis_bytes`) | utility | transform | `write_thesis_file` / `read_thesis_file` (lines 51-62) | exact |
| `engine/ledger/store.py` (MOD: `render_appended_prediction`, `parse_conviction_scale`) | utility | transform | `render_graded_fields` + `write_graded_fields` split (lines 92-147) | exact |
| `mcp_servers/idx_journal/backends.py` (NEW) | provider (factory) | config | `scripts/daily_engine.py::_journal_backend` seam (line 347) | role-match |
| `mcp_servers/idx_journal/tools/writes.py` (MOD) | controller (MCP tools) | CRUD, one atomic commit | `scripts/daily_engine.py` lines 915-940 (read_head, read_file at head, render, backend.commit) | exact for the render/commit flow |
| `mcp_servers/idx_journal/tools/reads.py` (MOD) | controller (MCP tools) | request-response read | itself + `daily_engine.py::_ledger_rows_at_head` (line 360) | exact |
| `mcp_servers/idx_journal/health.py` (MOD: graphql probe) | service | request-response | itself (`check_journal`, `assert_journal_writable`) | exact |
| `mcp_servers/idx_journal/server.py` (MOD) | config (entrypoint) | request-response | `mcp_servers/idx_data/server.py` | exact |
| `mcp_servers/_common/auth.py` (NEW, moved from idx_data) | middleware / config | request-response | `mcp_servers/idx_data/auth.py` | exact (move + parameterize label) |
| `mcp_servers/idx_data/auth.py` (MOD: re-export) | config | n/a | itself | exact |
| `mcp_servers/idx_journal/auth.py` (NEW, thin wrapper, optional) | config | n/a | `mcp_servers/idx_data/auth.py` | exact |
| `scripts/deploy_cloud_run.py` (MOD: per-service secrets) | config (deploy tooling) | batch | itself (`secrets_flag`, `deploy_argv`, lines 139-177) | exact |
| `infra/cloud_run.json` (MOD: `idx-journal` service entry) | config | n/a | `idx-data` entry | exact |
| `scripts/provision_cloud_run_db_role.py` (MOD: `KV_TABLES`) | config (provisioning) | batch | itself (line 48) | exact |
| `engine/tests/test_graphql_backend.py` (NEW) | test | request-response | `engine/tests/test_spike_graphql_cas.py` | exact |
| `engine/tests/test_journal_backend.py` (MOD: add `graphql` param) | test | contract | itself (`backend_factory`, lines 47-55) | exact |
| `engine/tests/test_idx_journal_auth.py` (NEW) | test | request-response | `engine/tests/test_idx_data_auth.py` | exact |
| `engine/tests/test_idx_journal_http_backend.py` (NEW) | test | request-response | `engine/tests/test_idx_journal_writes.py` / `_reads.py` (plus fake GitHub transport) | role-match |
| `engine/tests/test_journal_health.py` (MOD: graphql cases) | test | request-response | itself | exact |
| `infra/SECRETS.md` (MOD) | doc/config | n/a | existing rows in that file | exact |

## Pattern Assignments

### `engine/journal/graphql_backend.py` (service, request-response + CAS commit)

**Analog A (logic):** `scripts/spike_graphql_cas.py`. **Analog B (interface to satisfy):** `engine/journal/backend.py::JournalBackend` and `LocalCloneBackend`.

**Imports pattern** (backend.py:21-29, spike lines 30-48):
```python
from __future__ import annotations

import base64
import re
import time
import uuid
from collections.abc import Sequence

import httpx

from engine.journal.backend import FileChange
from engine.journal.cas import CASConflict
```
Do not import from `scripts/`. Lift the code; keep the spike script and `test_spike_graphql_cas.py` working.

**Constants to lift** (spike lines 56-76, 68):
```python
GRAPHQL_URL = "https://api.github.com/graphql"
IDEM_RE = re.compile(r"\[idem:([^\]]+)\]")

MUTATION = """
mutation($input: CreateCommitOnBranchInput!) {
  createCommitOnBranch(input: $input) {
    commit { oid url }
  }
}
"""
```

**Mutation variables** (spike lines 211-224). Extend to N files, deletions and body, as in RESEARCH "Code Examples":
```python
return {
    "input": {
        "branch": {"repositoryNameWithOwner": repo, "branchName": branch},
        "message": {"headline": headline},
        "fileChanges": {
            "additions": [{"path": path, "contents": base64.b64encode(contents).decode()}]
        },
        "expectedHeadOid": expected_head,
    }
}
```

**Timeouts** (spike lines 251-255). Make this a named module constant:
```python
httpx.Timeout(connect=5.0, read=10.0, write=5.0, pool=5.0)
```

**Error classification** (spike lines 333-363). Copy the ordering: rate-limit first, then stale-head, else `other`. Add the regex from RESEARCH (`is at <sha> but expected <sha>`). An unrecognized error must raise. It is never a conflict and never a success.
```python
rate_limit_markers = ("rate_limit", "rate limit", "secondary rate", "abuse detection")
if any(marker in combined for marker in rate_limit_markers):
    return "rate_limited"
stale_markers = ("expectedheadoid", "stale_data", "ref cannot be updated",
                 "is not the current head", "but expected")
```

**Outcome classification** (spike lines 366-405). Timeout or `TransportError` means `ambiguous`. 403/429 means `rate_limited`. The `commit.oid` is present means `committed`. `stale_head` means `rejected`. Change the spike's fall-through `http_error` for an unclassified GraphQL error so it raises.
```python
if isinstance(exc, (httpx.TimeoutException, httpx.TransportError)):
    return "ambiguous"
...
commit = payload.get("data", {}).get("createCommitOnBranch") or {}
if isinstance(commit, dict) and (commit.get("commit") or {}).get("oid"):
    return "committed"
```

**Ambiguous resolution** (spike lines 408-411, 601-626). Production shape: reread history, count, sleep about 5 s, reread, require a stable count.
```python
def resolve_ambiguous(history_nodes, idem: str) -> int:
    marker = f"[idem:{idem}]"
    return sum(1 for node in history_nodes if marker in node["message"])
```
Decision table: `count==1` stable is success. `count==0` stable means retry once with the same `expected_head` and the same token. `count>=2` raises an invariant error. An unstable count is treated as a failure.

**Head is read, never derived** (spike `read_head`, lines 189-208): "This is the ONLY source of `expectedHeadOid`". Pass the target ref and path through GraphQL variables, never string interpolation. Query shape from spike `HEAD_QUERY` (lines 78-94).

**Redaction** (spike lines 113-129). Lift `redact()` and never log the `Authorization` header or the PAT.

**Interface to satisfy** (backend.py:64-85):
```python
def read_head(self, cas_path: str) -> tuple[str, str | None]: ...
def read_file(self, path: str, *, at: str) -> bytes | None: ...
def commit(self, changes: Sequence[FileChange], *, expected_head: str,
           message: str, restore_on_rollback: bool = False) -> str | None: ...
```
Stale head must raise `CASConflict`, the same exception `LocalCloneBackend.commit` raises (backend.py:197-198):
```python
raise CASConflict(f"HEAD moved: expected {expected_head.lower()}, now {head}")
```
Path validation before any network call, from `LocalCloneBackend._validate_paths` (backend.py:100-107). Empty `changes` raises `ValueError`. `commit` returns `None` on a no-op and the short sha otherwise (`LocalCloneBackend` returns `short`). `restore_on_rollback` is a documented no-op.

**Message split.** The local backend takes one `message` string passed to `git commit -m`. The GraphQL backend must split headline and body at the first newline. Headline carries `[idem:<uuid>]`, matching the spike placement (spike line 287: `f"spike: baseline write [idem:{idem_token}]"`).

**Blob hash for new CAS tokens** (RESEARCH): `hashlib.sha1(b"blob %d\0" % len(b) + b).hexdigest()`. Add a parity test against `git hash-object`.

---

### `engine/journal/backend.py` (contract, file-I/O)

**Analog:** itself. Phase 15 already extended the Protocol once (docstring lines 68-72). Follow the same style. Add read-side methods (`head`, `list_dir`, `read_files`, `last_commit_date`) to `JournalBackend` and to `LocalCloneBackend`.

**Local read pattern to copy** (backend.py:169-182). Only "path absent at rev" maps to `None`, any other git failure surfaces:
```python
proc = subprocess.run(["git", "show", f"{at}:{path}"], cwd=self.repo_root, capture_output=True)
if proc.returncode != 0:
    stderr = proc.stderr.decode("utf-8", "replace")
    if "does not exist in" in stderr or "exists on disk, but not in" in stderr:
        return None
    raise subprocess.CalledProcessError(proc.returncode, proc.args, output=proc.stdout, stderr=stderr)
return proc.stdout
```
Listing: `git ls-tree` at a rev. Date: `git log -1 --format=%cs` (currently in `reads.py::_policy_as_of`, line 207). Local read methods must not fetch or take the lock, unlike `read_head` (backend.py:159-167).

**Caveat for planner:** `read_head` on `LocalCloneBackend` fetches and fast-forwards under the lock. `get_position` in stdio mode currently reads the working tree, so moving to read-at-HEAD changes behaviour for uncommitted files. This is RESEARCH Open Question 1. Record a decision.

---

### `engine/journal/paths.py` (utility, transform)

**Analog:** `LocalCloneBackend._validate_paths` (backend.py:100-107). Extract as a pure function and call it from both backends and from the tools:
```python
p = PurePosixPath(change.path)
if p.is_absolute() or ".." in p.parts or (p.parts and p.parts[0] == ".git"):
    raise ValueError(f"illegal journal path: {change.path!r}")
```
This replaces both duplicated `_safe_path` helpers (`reads.py:168-178`, `writes.py:71-75`), which resolve against `REPO_ROOT` and so cannot survive the move to API reads. Tools convert the `ValueError` to `ToolError(f"path escapes repository root: {rel_path}")` to keep the existing message.

---

### `engine/journal/frontmatter_io.py` (utility, transform)

**Analog:** itself, lines 48-62. Add bytes-level twins so there is still exactly one serialization path (STATE-05 one-line-diff):
```python
HANDLER = RuamelYAMLHandler()

def write_thesis_file(post, path):
    text = frontmatter.dumps(post, handler=HANDLER)
    if not text.endswith("\n"):
        text += "\n"          # CRITICAL: dumps() strips the final newline
    Path(path).write_text(text, encoding="utf-8", newline="\n")
```
Refactor to `render_thesis_bytes(post) -> bytes` (holds the trailing-newline rule) and `parse_thesis_bytes(data: bytes) -> Post` (`frontmatter.loads(data.decode("utf-8"), handler=HANDLER)`). Make `write_thesis_file` and `read_thesis_file` call them. RESEARCH assumption A4 (`loads` accepts `handler=`) needs a test.

---

### `engine/ledger/store.py` (utility, transform)

**Analog:** the `render_graded_fields` / `write_graded_fields` pure-core plus thin-wrapper split (lines 92-147), and `parse_predictions` / `read_predictions` (lines 46-89). Apply the same split three times.

1. `render_appended_prediction(text, row, *, source) -> str`, refactored out of `append_prediction` (lines 150-177). Keep the duplicate-id check and the re-validation through `PredictionRow.model_validate(row.model_dump(mode="json"))`:
```python
existing = parse_predictions(text, source=source)
if any(r.id == row.id for r in existing):
    raise ValueError(f"prediction id {row.id} already exists in {source}")
validated = PredictionRow.model_validate(row.model_dump(mode="json"))
return text + validated.model_dump_json() + "\n"
```
`append_prediction` then reads the file, calls this, and writes. An empty or absent ledger is `""`.

2. `parse_conviction_scale(text, *, source)` split out of `load_conviction_scale` (line 198). Needed because `read_policy` currently calls it with a path (`reads.py:369`).

**Render-at-head consumer pattern** (`scripts/daily_engine.py:924-935`, the Phase 15 precedent to copy into `writes.py`):
```python
backend = _journal_backend(repo_root)
head, _ = backend.read_head(rel)
base = backend.read_file(rel, at=head)
content, changed = store.render_graded_fields(...)
backend.commit([FileChange(rel, content.encode("utf-8"))], expected_head=head, message=...)
```
and `_ledger_rows_at_head` (line 360-366) for the read side.

---

### `mcp_servers/idx_journal/tools/writes.py` (controller, CRUD one atomic commit)

**Analog:** itself (the existing tool bodies, models and subject/body helpers are kept) plus `daily_engine.py` lines 915-940 for the new flow.

**Keep unchanged:** `UpdatePositionPatch`, `CommitDecisionParams`, `WriteResult`, `DecisionResult`, `ArtifactWriteResult`, `_render_event_row`, `_append_event_row`, `_update_subject`, `_event_subject`, `_decision_subject`, `_decision_body`, `_artifact_subject`, `_merge_error`, `_cas_error_to_tool_error`, `EventType`. JRNL-05 lives in the type system. Do not touch `extra="forbid"`.

**Error mapping to preserve** (writes.py:220-224, 597-600):
```python
except CASConflict as exc:
    raise _cas_error_to_tool_error(exc) from exc
```
Replace `except JournalLockUnavailable` for the GraphQL path with the new rate-limit and unavailable error type. Keep it for `LocalCloneBackend`.

**Replace `_safe_path`** (writes.py:71-75) with the pure validator from `engine/journal/paths.py`.

**Replace, per tool:**
- `update_position` (lines 548-636): `assert_journal_writable(REPO_ROOT)` becomes a backend-aware probe. `abs_path.exists()` becomes `backend.read_file(rel_path, at=expected_head)` returning `None`. Merge logic (`dict(post.metadata) | patch.set_fields()`, `PositionAdapter.validate_python`) is kept verbatim but on `parse_thesis_bytes(...)`. One `FileChange(rel_path, render_thesis_bytes(post))`. Drop `_push_tolerantly` (lines 186-205) and `read_cas_token` after commit. Return `new_cas_head` from the commit and `new_cas_blob` from the local blob hash. `pushed` becomes `True` whenever a commit is returned.
- `append_event` (654-730): same, with `_append_event_row(post.content, row)`.
- `commit_decision` (857-952): `_build_transaction(repo, params)` (lines 366-483) takes a backend and reads the thesis at `params.expected_head`. Its head/blob fast-fail (lines 385-394) is kept, comparing against `backend.read_head(rel_path)`. It also returns the ledger bytes. The snapshot and restore logic in `apply_write` (lines 872-895) is deleted. Exactly one call, and RESEARCH says a test must assert one mutation:
  ```python
  backend.commit(
      [FileChange(rel_path, render_thesis_bytes(post)),
       FileChange("ledger/predictions.jsonl", ledger_text.encode("utf-8"))],
      expected_head=params.expected_head, message=..., )
  ```
  Keep the "empty staged diff is an anomaly" `ToolError` (lines 920-926): `commit` returning `None` here must still raise.
- `write_analysis_artifact` (760-846): siblings come from `backend.list_dir(...)` plus `read_files(...)` instead of `abs_path.parent.glob("*.md")` (lines 770-783). Keep `verify_synthesis(...)` and its `ToolError` unchanged. `overwrote = backend.read_file(...) is not None`. There are no caller tokens, so do `head, _ = backend.read_head(rel_path)`, then commit. On `CASConflict` this tool alone may retry up to `Settings.journal_cas_max_attempts`.

**Idempotency token**: `idem = str(uuid4())` once at tool entry (`uuid4` is already imported at writes.py:25). Pass it into the single message builder, and the same token to every retry of that call. Keep git trailers in the body (`_decision_body`, lines 506-516), never in the headline.

**Import-cycle rule** (writes.py:50-61): never import from `server.py`. The backend factory must live in `mcp_servers/idx_journal/backends.py`. `test_idx_journal_server_startup.py` guards this.

---

### `mcp_servers/idx_journal/tools/reads.py` (controller, request-response)

**Analog:** itself. Keep every payload model (`PositionDoc`, `PositionSummary`, ..., lines 95-160), `PolicyName`, `_POLICY_PATHS` (fixed dict, no traversal surface, T-08-20), and `_opt_str/_opt_int/_opt_float`.

**Replace, mapping to the backend:**
- `REPO_ROOT` and `_safe_path` (65, 168-178): remove. Use the pure validator.
- `get_position` (224-261): `path.exists()` becomes `read_head(rel_path)` giving `(head, blob)`, then `read_file(rel_path, at=head)`. The absent case still returns `Envelope(as_of=None, source=SRC_FRONTMATTER, data=None)`. The `read_cas_token` semantics (raise if path absent at HEAD, line 241-243) are kept: `CASConflict` becomes `ToolError(str(exc))`. Read head once and read at that oid, so `cas_head` and `cas_blob` are one snapshot.
- `_iter_md_files` (197-201): becomes `backend.list_dir(dir_name, at=head)` filtered to `*.md`, then a batched `read_files`. `list_positions` and `list_watchlist` keep their loops over parsed frontmatter.
- `read_policy` (363-381): `path.read_text` becomes `read_file(rel_path, at=head)`. `load_conviction_scale(path)` becomes `parse_conviction_scale(text, source=...)`. Do not read the `policy/` copy baked in the Docker image.
- `_policy_as_of` (204-212): `git log -1 --format=%cs` becomes `backend.last_commit_date(rel_path, at=head)`; the `st_mtime` fallback is dropped. Pin the date-zone behaviour (assumption A8) in a test.
- `get_open_predictions` (390-398): `read_predictions(ledger_path)` becomes `parse_predictions(text or "", source="ledger/predictions.jsonl")`. Keep `except LedgerFormatError as exc: raise ToolError(str(exc))`.
- `read_analysis_artifacts` (411-440): `directory.is_dir()` becomes `list_dir` returning something. `path.relative_to(REPO_ROOT)` becomes the repo-relative string directly.
- `journal_health` (443-449): calls the backend-aware probe.

---

### `mcp_servers/idx_journal/health.py` (service, request-response)

**Analog:** itself. Keep the accumulate-all-reasons discipline (lines 58-62) and the invariants: never mutate, and `assert_journal_writable` raises `JournalUnavailable` (never a success-shaped return, lines 128-134).
```python
class JournalHealth(BaseModel):
    model_config = ConfigDict(extra="forbid")
    writable: bool
    repo_root: str
    head: str | None
    branch: str | None
    lock_path: str
    lock_free: bool
    ...
    reasons: list[str]  # empty iff writable
```
Changes: add `backend: Literal["local","graphql"]`. Make `repo_root`, `lock_path` and `lock_free` optional (the model is `extra="forbid"`, so it needs a deliberate schema edit; check `test_journal_health.py`). Add `check_journal_graphql(backend)` with probes for `viewer{login}`, `viewerPermission`, head readable, `positions/` present, and the ledger parsing via `parse_predictions`, plus `rateLimit`. The write path uses one cheap query only.

---

### `mcp_servers/idx_journal/server.py` (config, request-response)

**Analog:** `mcp_servers/idx_data/server.py` (lines 26-76). Copy the transport branch. Drop the lifespan and pool, since journal holds no Postgres connection for journal data.
```python
from mcp_servers.idx_data.auth import build_auth, build_middleware, serve, transport_from_env
...
_TRANSPORT = transport_from_env()

mcp = FastMCP(
    "idx-data",
    lifespan=lifespan,
    auth=build_auth(_TRANSPORT),
    middleware=build_middleware(_TRANSPORT),
)
...
if __name__ == "__main__":
    serve(mcp, _TRANSPORT)
```
For journal: `FastMCP("idx-journal", auth=build_auth(_TRANSPORT, ...), middleware=build_middleware(_TRANSPORT, ...))`, and `serve(mcp, _TRANSPORT)` replaces `mcp.run()` (current line 38). Stdio behaviour stays byte-for-byte: `build_auth` returns `None` and `build_middleware` returns `[]` without calling `get_settings()`. Keep `_register_all()` importing tools lazily. Update the docstring's "NO database connection" paragraph (lines 8-12) to "no journal data in Postgres; OAuth bookkeeping only" (RESEARCH Open Question 2, needs operator acknowledgement).

---

### `mcp_servers/_common/auth.py` (middleware/config, request-response)

**Analog:** `mcp_servers/idx_data/auth.py`, all 178 lines. Move, do not copy. Symbols: `Transport`, `CLAUDE_REDIRECT_URIS`, `GITHUB_SCOPES`, `_REQUIRED_HTTP_FIELDS`, `transport_from_env`, `parse_allowed_github_ids`, `operator_only`, `build_auth`, `build_middleware`, `serve`.

Excerpts to preserve:
```python
# fail closed (lines 85-98)
if raw is None: raise ValueError("IDX_MCP_ALLOWED_GITHUB_IDS is not set")
...
if not piece.isdigit(): raise ValueError(...)

# server-layer authz, numeric sub (lines 101-113)
def check(ctx: AuthContext) -> bool:
    token = ctx.token
    sub = token.claims.get("sub") if token is not None else None
    ok = sub is not None and str(sub) in allowed

# GitHubProvider wiring (lines 139-148)
return GitHubProvider(
    client_id=..., client_secret=s.github_oauth_client_secret.get_secret_value(),
    base_url=s.mcp_base_url, required_scopes=GITHUB_SCOPES,
    jwt_signing_key=..., client_storage=build_client_storage(s),
    allowed_client_redirect_uris=CLAUDE_REDIRECT_URIS, require_authorization_consent=True,
)

# serve (lines 170-177)
server.run(transport="http", host="0.0.0.0", port=int(os.environ.get("PORT", "8080")),
           path="/mcp", stateless_http=True, show_banner=False)
```
Parameterize only the `"idx-data"` strings in log and error messages (lines 110, 127) with a `service_label` argument. Never widen `allowed_client_redirect_uris` to `None`. The allowlist value is the numeric id `135119143` (from `infra/cloud_run.json`), not the login `Vegant12`. `mcp_servers/idx_data/auth.py` becomes a re-export so `engine/tests/test_idx_data_auth.py` imports still resolve. Note `build_client_storage` is in `mcp_servers/idx_data/client_storage.py` and reads `settings.mcp_oauth_kv_table` (line 75), which is what makes a separate journal KV table a config change.

---

### `scripts/deploy_cloud_run.py` (config/deploy, batch)

**Analog:** itself. `secrets_flag` (lines 139-151) hardcodes four secret pairs. Add a per-service extra pair for the journal service, sourced from the service config:
```python
pairs = [
    ("IDX_POSTGRES_DSN", f"{cfg['postgres_dsn_secret']}:latest"),
    ("IDX_GITHUB_OAUTH_CLIENT_SECRET", f"{prefix}-github-oauth-client-secret:latest"),
    ("IDX_MCP_JWT_SIGNING_KEY", f"{prefix}-jwt-signing-key:latest"),
    ("IDX_MCP_STORAGE_ENCRYPTION_KEY", f"{prefix}-storage-encryption-key:latest"),
]
```
Append `("IDX_GITHUB_TOKEN", f"{prefix}-github-token:latest")` for `idx-journal` only. Never emit `--set-env-vars` (CLOUD-06). `deploy_argv` (154-177) stays otherwise unchanged. Tests live in `test_cloud_run_deploy_scripts.py`. Update them alongside.

### `infra/cloud_run.json` (config)

**Analog:** the `idx-data` entry:
```json
"idx-data": {
  "module": "mcp_servers.idx_data.server",
  "secret_prefix": "vinn-idx-data",
  "github_oauth_client_id": "Ov23liNWdKArU2O7o15Y",
  "allowed_github_ids": "135119143",
  "oauth_kv_table": "mcp_oauth_kv"
}
```
New `idx-journal` entry: module `mcp_servers.idx_journal.server`, `secret_prefix` `vinn-idx-journal`, `oauth_kv_table` `mcp_oauth_kv_journal`, same `allowed_github_ids`, and a `github_oauth_client_id` from a NEW OAuth App (deploy script refuses empty).

### `scripts/provision_cloud_run_db_role.py` (config)

**Analog:** line 48: `KV_TABLES: tuple[str, ...] = ("mcp_oauth_kv", "mcp_oauth_kv_spike")`. Add `"mcp_oauth_kv_journal"`.

---

### `engine/tests/test_graphql_backend.py` (test, request-response)

**Analog:** `engine/tests/test_spike_graphql_cas.py`. Pattern: build a synthetic `httpx.Response`/`httpx.Request` and call the classifier directly:
```python
request = httpx.Request("POST", "https://api.github.com/graphql")
response = httpx.Response(
    200,
    json={"data": {"createCommitOnBranch": {"commit": {"oid": "abc123", "url": "u"}}}},
    request=request,
)
assert sgc.classify_outcome(None, response) == "committed"
```
Use `httpx.MockTransport` for the ambiguous-resolution and single-mutation-count tests. Include the captured real stale wording from `13-CAS-SPIKE-RESULT.md`, `test_idem_token_in_headline`, `test_ambiguous_*`, and a blob-hash parity test against `git hash-object`.

### `engine/tests/test_journal_backend.py` (test, contract)

**Analog:** itself, `backend_factory` (lines 47-55), whose docstring already anticipates this phase:
```python
@pytest.fixture(params=["local"])
def backend_factory(request, scratch_repo) -> tuple[Any, Path]:
    """(backend, origin_view): origin_view is the bare repo whose `main` log tests read."""
    assert request.param == "local"
```
Add `"graphql"` behind a new `live` marker (`--strict-markers` is on, so register it in `pyproject.toml`). It self-skips without the PAT env. Keep the "read what landed from origin, never the return value" rule (module docstring lines 8-9). The `local` fixture (58-62) asserts `isinstance(backend, LocalCloneBackend)`, so L-tests stay local-only.

### `engine/tests/test_idx_journal_auth.py` (test)

**Analog:** `engine/tests/test_idx_data_auth.py` lines 1-50: the `_clear_settings_cache` autouse fixture, `_make_settings(**overrides)` with `_env_file=None`, and `Fernet.generate_key()`. Cover fail-closed empty and missing allowlist, numeric `sub` match, stdio returning `None`/`[]` without touching settings, and pinned redirect URIs. No network or Postgres is needed (the asyncpg pool is lazy).

### `engine/tests/test_idx_journal_http_backend.py` (test)

**Analog:** `test_idx_journal_writes.py` / `test_idx_journal_reads.py` (parametrize existing cases over a fake GitHub). No existing in-repo in-memory GitHub fake exists, so build one on `httpx.MockTransport` (see No Analog Found). Assert: chdir to an empty tmp dir and tools still work (SC #1), and `commit_decision` issues exactly one mutation.

---

## Shared Patterns

### Fail loudly, never success-shaped (availability constraint)
**Source:** `mcp_servers/idx_journal/health.py:128-134`
**Apply to:** every write tool and the graphql health probe
```python
health = check_journal(repo)
if not health.writable:
    raise JournalUnavailable("journal is not writable: " + "; ".join(health.reasons))
```

### CAS conflict to ToolError
**Source:** `mcp_servers/idx_journal/tools/writes.py:220-224`
**Apply to:** all three CAS-carrying tools
```python
def _cas_error_to_tool_error(exc: CASConflict) -> ToolError:
    return ToolError(f"CASConflict: {exc}; re-read with get_position and retry with the new cas_head/cas_blob")
```
Add that head-wide `expectedHeadOid` means a commit anywhere on `main` invalidates the tokens (RESEARCH Pattern 4).

### Envelope return
**Source:** `writes.py:602-617` / `reads.py:248-261`. `Envelope(as_of=..., source=SRC_COMMIT | SRC_FRONTMATTER | ..., data=Model(...))`. Keep the `no_change` shape (`committed=False`, `sha=None`, `note="no_change: ..."`) when `backend.commit` returns `None`.

### No stdout writes
**Source:** module docstrings of `server.py:14`, `writes.py:15`, `auth.py:23`. Use `logging` only. Never log the PAT, `Authorization`, JWT or DSN (use the lifted `redact()`).

### Import-cycle guard
**Source:** `writes.py:50-61`, `reads.py:53-65`. Tool modules must never import `mcp_servers.idx_journal.server`. Shared state goes in `backends.py`.

### Single frontmatter and ledger serializers
**Source:** `engine/journal/frontmatter_io.py` (`HANDLER`), `engine/ledger/store.py` (`parse_predictions` and the `render_*` cores). No second writer anywhere.

### Backend seam for injection
**Source:** `scripts/daily_engine.py:347` (`_journal_backend(repo_root)`) so tests can inject a backend. Mirror as `get_backend()` in `mcp_servers/idx_journal/backends.py`, cached per process, keyed on `transport_from_env()`: http gives `GraphQLBackend`, stdio gives `LocalCloneBackend(REPO_ROOT)`.

### Settings
**Source:** `engine/config.py:51` `github_token: SecretStr | None` (`IDX_GITHUB_TOKEN`, currently unused), `:103-104` `mcp_allowed_github_ids`, `mcp_oauth_kv_table`. `GraphQLBackend` reads the token through `Settings.github_token.get_secret_value()` (unlike the spike, which deliberately bypassed Settings). Repo owner, name and branch need new settings or constants (`Vegant12` and the repo name, `main`).

## No Analog Found

| File / concern | Role | Data Flow | Reason |
|----------------|------|-----------|--------|
| In-memory fake GitHub (queries + `createCommitOnBranch` with `expectedHeadOid` semantics) | test fixture | request-response | Nothing like it exists; spike tests only build single responses. Build on `httpx.MockTransport`, validate against the live contract test so it cannot drift. |
| GraphQL read queries (`Tree.entries[].object`, `Blob.text/isTruncated`, `history(path:)`, `viewerPermission`) | service | request-response | Spike only queried `ref.target.history{oid message}` (spike lines 78-94). Shapes are ASSUMED (A2, A3, A8); settle with Wave 0 live probes before the tool refactor. |
| Batched `read_files`/`list_dir` on the Protocol | contract | file-I/O | Nothing batched exists. `read_file` (backend.py:169) is the only content read. |
| Rate-limit backoff with `Retry-After` | utility | request-response | tenacity is a dependency but has no in-repo use to copy for this. Follow the spike's `MUTATION_PACE_SECONDS = 3.0` pacing for scripts. |

## Metadata

**Analog search scope:** `engine/journal/`, `engine/ledger/`, `mcp_servers/idx_journal/`, `mcp_servers/idx_data/`, `scripts/` (spike, daily_engine, deploy, provision), `engine/tests/`, `infra/`, `engine/config.py`
**Files scanned:** about 20 read in full or in part
**Pattern extraction date:** 2026-09-30
