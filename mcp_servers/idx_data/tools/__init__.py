"""mcp_servers/idx_data/tools/ -- one module per concern group of idx-data tools.

Each module exposes a `register(mcp: FastMCP) -> None` function that declares its tools
inside it, so every tool stays importable in isolation while being registered exactly once
from mcp_servers/idx_data/server.py::_register_all.
"""
from __future__ import annotations
