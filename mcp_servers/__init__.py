"""Top-level package for both MCP servers in Phase 8: idx_data (read-only) and idx_journal
(read + gated write).

Named mcp_servers/ rather than blueprint §4's mcp/ because a top-level package named `mcp`
shadows the installed MCP SDK that fastmcp imports, and breaks `import fastmcp` with a
misleading "FastMCP server support is not installed" error.
"""
