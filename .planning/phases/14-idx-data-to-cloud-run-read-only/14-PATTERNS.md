# Phase 14: idx-data to Cloud Run (read-only) - Pattern Map

**Mapped:** 2026-09-26
**Files analyzed:** 10 (create/modify)
**Analogs found:** 8 / 10 (2 have no in-repo analog — first-of-kind: Dockerfile, gcloud deploy shell script)

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match Quality |
|---|---|---|---|---|
| `mcp_servers/idx_data/server.py` (modify) | controller (MCP tool-registration entrypoint) | request-response | itself, pre-modification (`mcp_servers/idx_journal/server.py` for a second reference point) | exact — modifying in place |
| `mcp_servers/idx_data/auth.py` (new) | middleware/config (auth provider builder) | request-response | `engine/config.py` (`Settings`/typed config discipline) + FastMCP `GitHubProvider` docs | role-match |
| `mcp_servers/idx_data/client_storage.py` (new) | service (persistent KV store wrapper) | CRUD (KV get/set against Postgres) | `mcp_servers/idx_data/db.py` (`open_pool`/DSN-resolution pattern) | role-match |
| `mcp_servers/_oauth_spike/server.py` (new, throwaway) | controller (minimal FastMCP app) | request-response | `mcp_servers/idx_data/server.py` (structure), simplified | role-match |
| `Dockerfile` (new, first in repo) | config (container build) | file-I/O / batch (build-time) | none in repo | no analog — use RESEARCH.md §"Dockerfile" verbatim, adapted to this repo's entrypoint convention |
| `.dockerignore` (new) | config | — | `.gitignore` (exclusion-list conventions: `var/raw`, `.env`, `__pycache__`) | role-match (adjacent config file, not same tool) |
| `scripts/verify_oauth_gate.sh` (new) | test/utility (smoke script) | request-response (curl against deployed HTTP endpoint) | `scripts/run_daily.sh` (shell script conventions: `set -eu`, `REPO_ROOT` resolution, exec at the end) | role-match |
| `scripts/verify_no_plaintext_secrets.sh` (new) | test/utility (smoke script) | batch (gcloud describe + jq assertion) | `scripts/run_daily.sh` (same shell conventions) + `scripts/check_ci_phase5.py` (assertion/exit-code discipline, different language) | role-match |
| `pyproject.toml` (modify — fastmcp version bump + new deps) | config | — | itself, `dependencies` list (existing `"fastmcp>=3.4.5,<4"` line) | exact |
| `engine/tests/test_idx_data_auth.py` (new, implied) | test | request-response | `engine/tests/test_idx_data_cold_start.py` (subprocess + `fastmcp.Client` pattern for exercising the server end-to-end) | role-match |

## Pattern Assignments

### `mcp_servers/idx_data/server.py` (controller, request-response — modify in place)

**Analog:** itself (pre-modification), read in full at `mcp_servers/idx_data/server.py:1-54`

**Current shape to preserve** (imports, lifespan, `_register_all`, entrypoint):
```python
from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastmcp import FastMCP

from mcp_servers.idx_data.db import POOL_KEY, open_pool


@asynccontextmanager
async def lifespan(server: FastMCP) -> AsyncIterator[dict[str, object]]:
    pool = open_pool()
    try:
        yield {POOL_KEY: pool}
    finally:
        pool.close()


mcp = FastMCP("idx-data", lifespan=lifespan)


def _register_all() -> None:
    from mcp_servers.idx_data.tools import (
        corporate,
        fundamental_ratios,
        market,
        peers,
        triggers_risk,
    )

    market.register(mcp)
    corporate.register(mcp)
    fundamental_ratios.register(mcp)
    peers.register(mcp)
    triggers_risk.register(mcp)


_register_all()


if __name__ == "__main__":
    mcp.run()
```

**What changes (per RESEARCH.md Pattern 1, D-06 in CONTEXT.md):**
- Add `auth=build_auth()` to the `FastMCP(...)` constructor call.
- Branch `mcp.run()` on `IDX_MCP_TRANSPORT` env var (default `"stdio"`) inside the `if __name__ == "__main__":` block — do NOT split into two files (RESEARCH.md's own Anti-Pattern: "Splitting server.py into two files ... instead of one env-branched file").
- Update the module docstring's D-06 line (currently: "the process-spawn boundary IS the authentication") to reflect the new HTTP+auth path — CONTEXT.md's canonical_refs explicitly calls this out as a required docstring update, not optional cleanup.
- **CRITICAL constraint carries forward unchanged**: never `print()` in this package (docstring line 7-9) — verify FastMCP's HTTP-transport logging behavior does not silently reintroduce a stdout hazard before assuming this constraint is stdio-only.

**Error handling / fail-fast pattern to reuse from `engine/config.py`:** required env vars (`IDX_GITHUB_OAUTH_CLIENT_ID`, `IDX_CLOUD_RUN_BASE_URL`, etc.) should raise loudly at import/startup time, exactly like `resolve_dsn()` in `engine/etl/db.py:34-42` raises `ValueError` on an unset DSN rather than defaulting silently.

---

### `mcp_servers/idx_data/auth.py` (new — middleware/config)

**Analog A (config discipline):** `engine/config.py:24-85` (`Settings` class) — typed, `extra="forbid"`, no silent defaults for secrets, `SecretStr` for anything sensitive.

**Analog B (concrete constructor shape):** RESEARCH.md §"Pattern 1" code example — treat as the primary source since no in-repo FastMCP-auth precedent exists yet.

**Pattern to follow — fail-fast on missing required env, `SecretStr`-style handling is not directly available (Settings model doesn't cover Cloud Run env vars) so read via `os.environ[...]` (raises `KeyError` loudly) not `os.environ.get(...)`:**
```python
# mirrors engine/config.py's "no default value on purpose" discipline (lines 51-52, 66-70)
import os
from fastmcp.server.auth.providers.github import GitHubProvider

def build_auth() -> GitHubProvider | None:
    if os.environ.get("IDX_MCP_TRANSPORT") != "http":
        return None  # stdio: process-spawn boundary IS the auth (existing server.py docstring)
    from mcp_servers.idx_data.client_storage import build_client_storage
    return GitHubProvider(
        client_id=os.environ["IDX_GITHUB_OAUTH_CLIENT_ID"],
        client_secret=os.environ["IDX_GITHUB_OAUTH_CLIENT_SECRET"],
        base_url=os.environ["IDX_CLOUD_RUN_BASE_URL"],
        jwt_signing_key=os.environ["IDX_JWT_SIGNING_KEY"],
        client_storage=build_client_storage(),
        allowed_scopes=["read:user"],  # RESEARCH.md Open Question 3 — minimum scope needed
    )
```

**Access-control addition (Claude's Discretion item, RESEARCH.md §7, recommended default — apply):**
```python
from fastmcp.server.dependencies import get_access_token
from fastmcp.exceptions import ToolError

ALLOWED_GITHUB_LOGINS = frozenset({"Vegant12"})  # operator's own GitHub username

def assert_operator() -> None:
    token = get_access_token()
    login = token.claims.get("login")
    if login not in ALLOWED_GITHUB_LOGINS:
        raise ToolError(f"GitHub user {login!r} is not authorized for this server")
```
Call this at the top of each of the 5 existing tool modules (`market.py`, `corporate.py`, `fundamental_ratios.py`, `peers.py`, `triggers_risk.py`) unless FastMCP 4.0.x exposes a middleware hook (verify at implementation time — RESEARCH.md Assumption A2).

---

### `mcp_servers/idx_data/client_storage.py` (new — service, CRUD against Postgres)

**Analog:** `mcp_servers/idx_data/db.py:27-28` (`open_pool` — DSN resolution via `engine.etl.db.resolve_dsn()`, no silent fallback)

**Imports/DSN-resolution pattern to copy:**
```python
# mcp_servers/idx_data/db.py lines 18-28
import psycopg
from fastmcp import Context
from psycopg_pool import ConnectionPool

from engine.etl.db import resolve_dsn

def open_pool() -> ConnectionPool[psycopg.Connection[tuple[Any, ...]]]:
    return ConnectionPool(resolve_dsn(), min_size=1, max_size=4, open=True)
```

**Apply the same DSN-resolution discipline to the new file** — do not read `IDX_NEON_DSN_POOLED` with `os.environ.get(...)` and a fallback; either reuse `engine.etl.db.resolve_dsn()` if the pooled DSN field already exists on `Settings` (`engine/config.py:71` — `neon_dsn_pooled`), or fail loudly if the field is absent from `Settings` for the Cloud Run context.

**Shape from RESEARCH.md Pattern 2 (verify constructor signature against installed `py-key-value-aio` source before relying on it — RESEARCH.md Open Question 2 flags this as unverified):**
```python
import os
from cryptography.fernet import Fernet
from key_value.aio.wrappers.encryption import FernetEncryptionWrapper
from key_value.aio.stores.postgresql import PostgresStore  # verify import path at implementation time

def build_client_storage() -> FernetEncryptionWrapper:
    return FernetEncryptionWrapper(
        key_value=PostgresStore(dsn=os.environ["IDX_NEON_DSN_POOLED"]),
        fernet=Fernet(os.environ["IDX_STORAGE_ENCRYPTION_KEY"]),
    )
```

**No-caching discipline to carry forward:** `mcp_servers/idx_data/db.py`'s docstring (lines 1-7) states "No query result, no row, no derived value is ever cached in module state." The new `client_storage.py` is a deliberate, narrow exception (it exists specifically to persist OAuth client state across cold starts) — document this exception explicitly in the new file's docstring so it doesn't read as a violation of the established DSVC-04 discipline.

---

### `mcp_servers/_oauth_spike/server.py` (new, throwaway stub)

**Analog:** `mcp_servers/idx_data/server.py` (simplified) — same `FastMCP(...)`, same auth wiring reused from `auth.py`/`client_storage.py` (RESEARCH.md Pitfall 2: the spike MUST use the same Postgres-backed `client_storage`, not an in-memory shortcut, or it proves nothing).

**Core pattern (one dummy tool, no DB pool needed):**
```python
from __future__ import annotations

from fastmcp import FastMCP

from mcp_servers.idx_data.auth import build_auth  # reuse identical auth wiring

mcp = FastMCP("oauth-spike", auth=build_auth())


@mcp.tool()
def ping() -> str:
    return "pong"


if __name__ == "__main__":
    import os

    port = int(os.environ.get("PORT", "8080"))
    mcp.run(transport="http", host="0.0.0.0", port=port)
```
Whether this file is committed permanently or written-and-discarded is an open discretion item per CONTEXT.md — either way, the auth wiring inside it must be byte-for-byte the same call shape as the real `idx-data` server's, since RESEARCH.md's whole point of D-05/D-06 is "this becomes the template SC #3 repeats."

---

### `Dockerfile` (new — first in repo, no analog)

**Source:** RESEARCH.md §"Dockerfile" code example, adapted to this repo's actual invocation convention.

**Verify entrypoint against `.mcp.json`'s existing invocation** (`.mcp.json`):
```json
"args": ["run", "--no-sync", "python", "-m", "mcp_servers.idx_data.server"]
```
So the Docker `CMD` should match this module-invocation style (`python -m mcp_servers.idx_data.server`), not invent a different entry-point convention:
```dockerfile
FROM python:3.13-slim

COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev

COPY . .

ENV PYTHONUNBUFFERED=1
ENV IDX_MCP_TRANSPORT=http

CMD ["uv", "run", "python", "-m", "mcp_servers.idx_data.server"]
```
**Do not hardcode `PORT`** — Cloud Run injects it; `server.py`'s HTTP branch must read `os.environ["PORT"]` (RESEARCH.md's explicit warning, "load-bearing").

---

### `.dockerignore` (new)

**Analog:** repo's existing `.gitignore` (read it for the exclusion list — `var/raw`, `.env`, `__pycache__`, `.venv`) — reuse the same exclusion vocabulary rather than inventing a new one, since the same files that must never enter git must also never enter the build context.

---

### `scripts/verify_oauth_gate.sh` (new)

**Analog:** `scripts/run_daily.sh` (full file read above) — shell conventions to copy:
- `set -eu` at top
- `REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"` for path resolution independent of invocation cwd
- Fail loudly with a specific fix instruction on a precondition failure (mirrors the `.venv` check pattern at `scripts/run_daily.sh` lines 20-25)
- `exec` the final command rather than backgrounding it

**Core content:** RESEARCH.md's curl recipe (§"curl-based objective proof of unauthenticated rejection"):
```sh
#!/bin/sh
set -eu

SPIKE_URL="${1:?usage: verify_oauth_gate.sh <deployed-url>}"

STATUS_AND_HEADER="$(curl -s -D - -o /dev/null -X POST "$SPIKE_URL/mcp" \
  -H 'Content-Type: application/json' \
  -d '{"jsonrpc":"2.0","method":"tools/list","id":1}' \
  | grep -i -E '^(HTTP|WWW-Authenticate)')"

echo "$STATUS_AND_HEADER"
echo "$STATUS_AND_HEADER" | grep -q '401' || { echo "FATAL: expected 401, got:" >&2; echo "$STATUS_AND_HEADER" >&2; exit 1; }
echo "$STATUS_AND_HEADER" | grep -qi 'WWW-Authenticate' || { echo "FATAL: missing WWW-Authenticate header" >&2; exit 1; }
```
Reusable across both the spike and the real deploy (pass the URL as `$1`) — this is the "template SC #3 repeats" CONTEXT.md D-06 describes.

---

### `scripts/verify_no_plaintext_secrets.sh` (new)

**Analog:** `scripts/run_daily.sh` for shell conventions; `scripts/check_ci_phase5.py` for the assert-and-exit-nonzero-on-failure discipline (different language, same shape — read it for the pattern of "print what failed, then `sys.exit(1)`").

**Core content (RESEARCH.md §"Phase Requirements → Test Map", CLOUD-06 row):**
```sh
#!/bin/sh
set -eu
SERVICE="${1:-idx-data}"
REGION="${2:-us-west1}"

BAD="$(gcloud run services describe "$SERVICE" --region="$REGION" --format=json \
  | jq -r '.spec.template.spec.containers[0].env[]? | select(.value != null) | select(.name | test("SECRET|DSN|KEY|PASSWORD"; "i")) | .name')"

if [ -n "$BAD" ]; then
  echo "FATAL: the following sensitive-looking env vars are set as plaintext, not secretKeyRef:" >&2
  echo "$BAD" >&2
  exit 1
fi
echo "OK: no plaintext secret-like env vars found on $SERVICE"
```

---

### `pyproject.toml` (modify)

**Analog:** itself — existing `dependencies` list, `pyproject.toml:21` (`"fastmcp>=3.4.5,<4"`).

**Change:** bump to `"fastmcp>=4.0.8,<5"` (RESEARCH.md's central version-gap finding), add `"py-key-value-aio[postgresql]"` and confirm `cryptography` is present (likely already a transitive dep — pin explicitly per RESEARCH.md if not). Follow the existing comment convention in the dependencies list (e.g. line 16's "Phase 8 additions: ..." comment) — add a "Phase 14 addition: ..." comment above the new lines documenting why (persistent OAuth client_storage across Cloud Run cold starts).

---

### `engine/tests/test_idx_data_auth.py` (new, implied by phase scope — regression coverage for the fastmcp upgrade + auth wiring)

**Analog:** `engine/tests/test_idx_data_cold_start.py` (full file structure read above) — reuse:
- `fastmcp.Client` + subprocess pattern for exercising the server end-to-end without a live Cloud Run deploy
- `pytest.mark.integration` for anything requiring a live Postgres, kept OFF the default `pytestmark` so the default `uv run pytest -q` suite still runs fast (per that file's own stated 08-04-PLAN.md requirement)
- Import-time smoke assertions (e.g., "importing `mcp_servers.idx_data.server` under `IDX_MCP_TRANSPORT=stdio` does not require `IDX_GITHUB_OAUTH_CLIENT_ID` to be set") mirror the existing file's "no module-level result cache" style of static/import-time checks

**RESEARCH.md's explicit task ordering to encode in this test file:** "upgrade fastmcp to >=4.0.8, re-run the existing MCP test suite, confirm no breaking changes" is meant to happen BEFORE any auth code lands — this test file should therefore be extended in two commits: first a pure-upgrade regression pass (existing tests green under 4.0.8, no new test file yet), then this new file added alongside `auth.py`/`client_storage.py`.

---

## Shared Patterns

### Config / fail-fast discipline
**Source:** `engine/config.py:24-60` (`Settings` class docstring: "No default value on purpose -- an unset DSN must fail at the call site rather than silently connecting to some other database")
**Apply to:** `auth.py`, `client_storage.py` — every required Cloud Run env var (`IDX_GITHUB_OAUTH_CLIENT_ID/SECRET`, `IDX_CLOUD_RUN_BASE_URL`, `IDX_JWT_SIGNING_KEY`, `IDX_STORAGE_ENCRYPTION_KEY`, `IDX_NEON_DSN_POOLED`) must be read via `os.environ[...]` (raises loudly) not `.get()` with a fallback, matching this project's established "fail loudly, never silently degrade" discipline (echoed again in RESEARCH.md Pitfall 3's framing of a missing secret binding as "actually the *good* failure mode").

### DSN / connection-pool resolution
**Source:** `mcp_servers/idx_data/db.py:27-28` + `engine/etl/db.py:34-42` (`resolve_dsn`)
**Apply to:** `client_storage.py` — do not hand-roll a second DSN-reading path; either extend `Settings` with the field needed or call `resolve_dsn()`-equivalent logic, never a bare unchecked `os.environ["..."]` string interpolated into a connection string without the same "fail loudly on unset" gate.

### Shell script conventions
**Source:** `scripts/run_daily.sh` (full file)
**Apply to:** `scripts/verify_oauth_gate.sh`, `scripts/verify_no_plaintext_secrets.sh` — `set -eu`, `REPO_ROOT` resolution via `dirname "$0"`, loud failure with a fix instruction, `exec` for the terminal command.

### No-stdout-pollution constraint (verify before assuming lifted)
**Source:** `mcp_servers/idx_data/server.py` docstring lines 7-9
**Apply to:** `server.py`'s HTTP branch, `_oauth_spike/server.py` — do not assume FastMCP's HTTP transport is exempt from this constraint without checking; if any new code in this phase adds a `print()` for debugging, remove it before merge regardless of transport.

### Secret injection via `--set-secrets`, never `--set-env-vars`
**Source:** RESEARCH.md §"gcloud project/deploy sequence" (no in-repo analog — first Cloud Run deploy in the project)
**Apply to:** the (not-yet-written, likely PLAN-embedded rather than a repo file) `gcloud run deploy` command for both `vinn-oauth-spike` and the real `idx-data` service — this is the literal mechanism CLOUD-06 requires; `scripts/verify_no_plaintext_secrets.sh` exists specifically to catch a regression here.

## No Analog Found

| File | Role | Data Flow | Reason |
|---|---|---|---|
| `Dockerfile` | config | file-I/O (build-time) | First containerization of any part of VINN — no existing Dockerfile anywhere in the repo (confirmed via repo-wide search). Use RESEARCH.md's code example verbatim, adapted only for the `CMD` invocation style to match `.mcp.json`'s existing `python -m mcp_servers.idx_data.server` convention. |
| `gcloud` deploy commands (embedded in PLAN.md, not a repo file) | config | batch | No prior GCP deploy exists for this project (Phase 13 was sizing/spike research only, no live deploy). RESEARCH.md's "gcloud project/deploy sequence" code block is the only source; treat it as verified-but-unexecuted and confirm each flag against `gcloud run deploy --help` at implementation time. |

## Metadata

**Analog search scope:** `mcp_servers/` (both `idx_data` and `idx_journal`), `engine/config.py`, `engine/etl/db.py`, `scripts/` (all `.py` and `.sh` files), `engine/tests/test_idx_data_*.py`, `pyproject.toml`, `.mcp.json`, repo root (Dockerfile search — none found)
**Files scanned:** ~35 (full `mcp_servers/` tree, `scripts/` tree, `engine/config.py`, `engine/etl/db.py`, 5 `test_idx_data_*` test files, `pyproject.toml` dependency block, `.mcp.json`)
**Pattern extraction date:** 2026-09-26
