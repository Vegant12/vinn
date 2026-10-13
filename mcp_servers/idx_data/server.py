"""mcp_servers/idx_data/server.py -- the read-only MCP server (DSVC-01..05).

Launched as a local stdio subprocess by Claude Code via .mcp.json (D-05), and also served over
streamable HTTP on Cloud Run when IDX_MCP_TRANSPORT=http (Phase 14 CLOUD-01/02). One env var
branches transport, auth and middleware inside this single file -- never two divergent server
modules (STACK.md's read-only/read-write split is about the two *services*, idx-data vs.
idx-journal, not a stdio/http fork within one of them).

D-06, updated for both transports:
- stdio (the default, unchanged from Phase 8): the process-spawn boundary IS the
  authentication. There is no network, so there is nothing for FastMCP's auth machinery to
  gate, and `build_auth`/`build_middleware` return None/[] without ever calling
  `get_settings()`.
- http (Cloud Run, CLOUD-01/02): the server is reachable from the public internet, the Cloud
  Run service itself runs with `--allow-unauthenticated` ingress (STACK.md Section 6.2 -- IAM
  is the wrong layer for a single-operator OAuth connector), so `GitHubProvider` (built by
  `mcp_servers.idx_data.auth.build_auth`) is the SOLE authentication layer, and
  `AuthMiddleware(operator_only(...))` (built by `build_middleware`) is the authorization layer
  on top of it -- see mcp_servers/idx_data/auth.py for the full design rationale.

CRITICAL: never print() anywhere in this package. stdout is the JSON-RPC protocol stream; a
stray write corrupts message framing and the client reports a connect failure with no other
symptom. Use logging (which FastMCP routes to stderr) or nothing. This still holds under HTTP
-- log via `logging`, which reaches stderr and Cloud Logging.
"""
from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastmcp import FastMCP

from mcp_servers.idx_data.auth import build_auth, build_middleware, serve, transport_from_env
from mcp_servers.idx_data.db import POOL_KEY, open_pool


@asynccontextmanager
async def lifespan(server: FastMCP) -> AsyncIterator[dict[str, object]]:
    pool = open_pool()
    try:
        yield {POOL_KEY: pool}
    finally:
        pool.close()


_TRANSPORT = transport_from_env()

mcp = FastMCP(
    "idx-data",
    lifespan=lifespan,
    auth=build_auth(_TRANSPORT, ci_gate=True),
    middleware=build_middleware(_TRANSPORT, ci_gate=True),
)


def _register_all() -> None:
    from mcp_servers.idx_data.tools import (
        corporate,
        fundamental_ratios,
        manual_kpis,
        market,
        peers,
        technical,
        triggers_risk,
    )

    market.register(mcp)
    corporate.register(mcp)
    fundamental_ratios.register(mcp)
    manual_kpis.register(mcp)
    peers.register(mcp)
    technical.register(mcp)
    triggers_risk.register(mcp)


_register_all()


if __name__ == "__main__":
    serve(mcp, _TRANSPORT)
