"""mcp_servers/idx_data/client_storage.py -- re-export shim (impl in mcp_servers/_common)."""
from __future__ import annotations

from mcp_servers._common.client_storage import (
    NeonPooledKVBackend,
    asyncpg_dsn,
    build_client_storage,
)

__all__ = ["NeonPooledKVBackend", "asyncpg_dsn", "build_client_storage"]
