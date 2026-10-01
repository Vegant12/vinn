"""mcp_servers/idx_journal/server.py -- the read/write MCP server (JRNL-01..07, INT-01/02).

A SEPARATE PROCESS from idx-data, deliberately. Blueprint §6: the read/write split exists so a
session can be granted read-only access when it is not trusted to mutate state; a single process
mounting both namespaces could not be selectively disabled per session. Two .mcp.json entries
preserve that property (RESEARCH Open Question 2, resolved in plan 08-06).

No journal data lives in Postgres. Every fact this server serves lives in git (position
frontmatter, policy, the prediction ledger, analysis artifacts), read and written through a
JournalBackend (LocalCloneBackend over stdio, GraphQLBackend over http on Cloud Run). The ONE
Postgres use is OAuth client/token bookkeeping under http (table mcp_oauth_kv_journal,
Fernet-encrypted, mcp_servers/_common/client_storage.py; D-11). Journal reads and writes never
touch it and keep working when Neon is down; only new connector logins and token refresh degrade.

Transport (D-06, same shape as idx-data): IDX_MCP_TRANSPORT selects stdio (default; the process
spawn boundary is the authentication) or http (Cloud Run). Under http GitHubProvider is the sole
authentication layer and AuthMiddleware(operator_only(...)) the authorization layer, both labelled
idx-journal and applied ONCE at the server layer (D-05) so no tool can forget the numeric-id
allowlist. Startup fails closed if IDX_GITHUB_TOKEN or any OAuth/allowlist setting is missing.

CRITICAL: never print() anywhere in this package -- stdout is the JSON-RPC protocol stream.
"""
from __future__ import annotations

from pathlib import Path

from fastmcp import FastMCP

from mcp_servers._common.auth import build_auth, build_middleware, serve, transport_from_env

REPO_ROOT = Path(__file__).resolve().parents[2]  # kept: tests import it

_TRANSPORT = transport_from_env()
if _TRANSPORT == "http":
    from engine.config import get_settings
    from mcp_servers.idx_journal.backends import validate_http_settings

    validate_http_settings(get_settings())

mcp = FastMCP(
    "idx-journal",
    auth=build_auth(_TRANSPORT, service_label="idx-journal"),
    middleware=build_middleware(_TRANSPORT, service_label="idx-journal"),
)


def _register_all() -> None:
    from mcp_servers.idx_journal.tools import reads, writes

    reads.register(mcp)
    writes.register(mcp)


_register_all()


if __name__ == "__main__":
    serve(mcp, _TRANSPORT)
