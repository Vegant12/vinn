"""mcp_servers/idx_data/auth.py -- re-export shim.

The implementation moved to mcp_servers/_common/auth.py in Phase 16 so idx-journal shares it.
This module re-exports the public surface so existing imports and tests resolve.
"""
from __future__ import annotations

from engine.config import get_settings
from mcp_servers._common.auth import (
    CLAUDE_REDIRECT_URIS,
    GITHUB_SCOPES,
    Transport,
    build_auth,
    build_middleware,
    operator_only,
    parse_allowed_github_ids,
    serve,
    transport_from_env,
)

__all__ = [
    "CLAUDE_REDIRECT_URIS",
    "GITHUB_SCOPES",
    "Transport",
    "build_auth",
    "build_middleware",
    "get_settings",
    "operator_only",
    "parse_allowed_github_ids",
    "serve",
    "transport_from_env",
]
