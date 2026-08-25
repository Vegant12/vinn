"""mcp_servers/idx_journal/tools/reads.py -- placeholder, filled in by Task 2 of this plan.

Kept as a real, importable module (rather than deferring its creation) so
`mcp_servers.idx_journal.server`'s `_register_all()` -- which imports this module at process
start -- can be exercised by Task 1's own verification before Task 2 lands.
"""
from __future__ import annotations

from fastmcp import FastMCP


def register(mcp: FastMCP) -> None:
    """Overwritten by Task 2 with the seven JRNL-01/INT-01 read tools."""
