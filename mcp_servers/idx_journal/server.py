"""mcp_servers/idx_journal/server.py -- the read/write MCP server (JRNL-01..07, INT-01/02).

A SEPARATE PROCESS from idx-data, deliberately. Blueprint §6: the read/write split exists so a
session can be granted read-only access when it is not trusted to mutate state; a single process
mounting both namespaces could not be selectively disabled per session. Two .mcp.json entries
preserve that property (RESEARCH Open Question 2, resolved in plan 08-06).

This server holds NO database connection. Every fact it serves lives in git -- position
frontmatter, policy files, the prediction ledger, analysis artifacts -- so there is no pool and
no lifespan resource. That is not an oversight: adding a Postgres dependency here would make a
journal read fail when the database is down, and PROJECT.md's "no dual-write" constraint says
theses are authoritative in git and the engine reads them through the journal, never a cache.

CRITICAL: never print() anywhere in this package -- stdout is the JSON-RPC protocol stream.
"""
from __future__ import annotations

from pathlib import Path

from fastmcp import FastMCP

REPO_ROOT = Path(__file__).resolve().parents[2]

mcp = FastMCP("idx-journal")


def _register_all() -> None:
    from mcp_servers.idx_journal.tools import reads, writes

    reads.register(mcp)
    writes.register(mcp)


_register_all()


if __name__ == "__main__":
    mcp.run()
