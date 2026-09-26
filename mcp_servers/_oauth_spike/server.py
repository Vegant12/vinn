"""mcp_servers/_oauth_spike/server.py -- Phase 14 D-05 throwaway OAuth-pattern stub.

Deployed only as the Cloud Run service ``vinn-oauth-spike``, and torn down (D-07) once D-06's
OAuth pattern -- application-layer 401 plus operator allowlist, proven over real HTTP -- has
been confirmed against a live deploy in plan 14-06/14-07. Its entire reason to exist is to let
that proof happen against a disposable service *before* the real idx-data server (plan 14-08)
is exposed to the public internet.

It deliberately uses the IDENTICAL auth wiring as idx-data (RESEARCH.md Pitfall 2 --
"spike-validate a pattern with different code than what ships" is exactly the trap this avoids):
the same `transport_from_env`/`build_auth`/`build_middleware`/`serve` calls from
mcp_servers.idx_data.auth, including the Postgres-backed client_storage (a distinct table,
``mcp_oauth_kv_spike`` by default via IDX_MCP_OAUTH_KV_TABLE, so the spike's OAuth state never
collides with idx-data's own ``mcp_oauth_kv`` table in the same Neon database). Because the
wiring is byte-for-byte shared, whatever this spike proves (or fails to prove) transfers
directly to the real deploy -- a green spike with different code would prove nothing.

It has no DB pool of its own and serves no market data -- `ping`/`whoami` are its entire
surface, deliberately trivial so the only thing under test is the OAuth/authorization path,
not any business logic.

Resolution of 14-CONTEXT.md's Claude's Discretion item: rather than deleting this package after
D-07's teardown, it is kept in the repo as the reusable pattern-proof fixture for Phase 16's
idx-journal (write-capable), which should be spike-validated the same way before its own public
Cloud Run exposure.

CRITICAL: never write to stdout anywhere in this package -- see mcp_servers/idx_data/auth.py's
module docstring for why.
"""
from __future__ import annotations

from fastmcp import FastMCP
from fastmcp.server.dependencies import get_access_token

from mcp_servers.idx_data.auth import build_auth, build_middleware, serve, transport_from_env

_TRANSPORT = transport_from_env()

mcp = FastMCP(
    "vinn-oauth-spike",
    auth=build_auth(_TRANSPORT),
    middleware=build_middleware(_TRANSPORT),
)


@mcp.tool
def ping() -> str:
    """Liveness probe for the OAuth spike."""
    return "pong"


@mcp.tool
def whoami() -> dict[str, str | None]:
    """Return the authenticated GitHub login and numeric id (sub) the server sees."""
    token = get_access_token()
    if token is None:
        return {"login": None, "sub": None}
    login = token.claims.get("login")
    sub = token.claims.get("sub")
    return {
        "login": None if login is None else str(login),
        "sub": None if sub is None else str(sub),
    }


if __name__ == "__main__":
    serve(mcp, _TRANSPORT)
