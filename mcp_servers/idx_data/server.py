"""mcp_servers/idx_data/server.py -- the read-only MCP server (DSVC-01..05).

Launched as a local stdio subprocess by Claude Code via .mcp.json (D-05). D-06: the
process-spawn boundary IS the authentication -- FastMCP's StaticTokenVerifier/JWTVerifier/
RemoteAuthProvider machinery is HTTP-transport-only and does not apply to stdio.

CRITICAL: never print() anywhere in this package. stdout is the JSON-RPC protocol stream; a
stray write corrupts message framing and the client reports a connect failure with no other
symptom. Use logging (which FastMCP routes to stderr) or nothing.
"""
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
