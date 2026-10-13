"""mcp_servers/_common/ci_token.py -- Phase 26 / DELIV-09 (D-04).

A static, hashed, LIST-ONLY bearer token for the CI tool-surface gate.

The stock fastmcp AuthMiddleware FILTERS tools/list by the same check that guards calls, so a
non-operator token would see an empty list. `ToolScopeMiddleware` keys on the CI client id
instead: the CI principal sees the UNFILTERED list and is denied every call/read/prompt.

The server stores only the SHA-256 hex of the token (IDX_MCP_CI_TOKEN_SHA256), never the token,
and compares in constant time. No hash configured -> no verifier is mounted (fail closed).

CRITICAL: never print() here (stdout is the stdio JSON-RPC stream); log tool NAMES only, never
arguments, tokens or hash values.
"""
from __future__ import annotations

import hashlib
import hmac
import logging
import re
from collections.abc import Sequence
from typing import Any

import mcp_types as mt
from fastmcp.exceptions import AuthorizationError
from fastmcp.prompts.base import Prompt, PromptResult
from fastmcp.resources.base import Resource, ResourceResult
from fastmcp.resources.template import ResourceTemplate
from fastmcp.server.auth.auth import AccessToken, TokenVerifier
from fastmcp.server.dependencies import get_access_token
from fastmcp.server.middleware import AuthMiddleware
from fastmcp.server.middleware.middleware import CallNext, MiddlewareContext
from fastmcp.tools.base import Tool, ToolResult

from engine.config import Settings

logger = logging.getLogger(__name__)

CI_CLIENT_ID = "vinn-ci-toollist"
_DENY_MSG = "ci principal may list tools only"
_HEX64 = re.compile(r"^[0-9a-f]{64}$")


class CITokenVerifier(TokenVerifier):
    """Accepts exactly one bearer token, identified by its SHA-256 (never stored in clear)."""

    def __init__(self, sha256_hex: str, scopes: Sequence[str] = ()) -> None:
        super().__init__()
        # Scopes the minted token carries. They must cover the provider's required_scopes or the
        # MCP SDK's HTTP-layer RequireAuthMiddleware 403s the CI token (insufficient_scope)
        # before ToolScopeMiddleware runs. This does NOT widen the CI principal: ToolScopeMiddleware
        # keys on CI_CLIENT_ID, not scopes, and still denies every call/read/prompt.
        self._scopes = list(scopes)
        normalized = sha256_hex.strip().lower()
        if not _HEX64.match(normalized):
            raise ValueError("IDX_MCP_CI_TOKEN_SHA256 must be a 64-char hex SHA-256 digest")
        self._sha256_hex = normalized

    async def verify_token(self, token: str) -> AccessToken | None:
        digest = hashlib.sha256(token.encode()).hexdigest()
        if not hmac.compare_digest(digest, self._sha256_hex):
            return None
        # No `sub` claim: operator_only() therefore denies this principal on its own.
        return AccessToken(
            token=token,
            client_id=CI_CLIENT_ID,
            scopes=list(self._scopes),
            expires_at=None,
            claims={"ci": True},
        )


def build_ci_verifier(
    settings: Settings, scopes: Sequence[str] = ()
) -> CITokenVerifier | None:
    """None when no hash is configured (fail closed: verifier not mounted). `scopes` must be the
    auth provider's required_scopes (passed in by auth.py to avoid a circular import)."""
    raw = settings.mcp_ci_token_sha256
    if raw is None or not raw.strip():
        return None
    return CITokenVerifier(raw, scopes)


def _is_ci() -> bool:
    token = get_access_token()
    return token is not None and token.client_id == CI_CLIENT_ID


class ToolScopeMiddleware(AuthMiddleware):
    """AuthMiddleware that lets the CI principal list tools but nothing else."""

    async def on_list_tools(
        self,
        context: MiddlewareContext[mt.ListToolsRequest],
        call_next: CallNext[mt.ListToolsRequest, Sequence[Tool]],
    ) -> Sequence[Tool]:
        if _is_ci():
            return await call_next(context)
        return await super().on_list_tools(context, call_next)

    async def on_call_tool(
        self,
        context: MiddlewareContext[mt.CallToolRequestParams],
        call_next: CallNext[mt.CallToolRequestParams, ToolResult],
    ) -> ToolResult:
        if _is_ci():
            raise AuthorizationError(_DENY_MSG)
        logger.info("tool call: %s", context.message.name)
        return await super().on_call_tool(context, call_next)

    async def on_read_resource(
        self,
        context: MiddlewareContext[mt.ReadResourceRequestParams],
        call_next: CallNext[mt.ReadResourceRequestParams, ResourceResult],
    ) -> ResourceResult:
        if _is_ci():
            raise AuthorizationError(_DENY_MSG)
        return await super().on_read_resource(context, call_next)

    async def on_get_prompt(
        self,
        context: MiddlewareContext[mt.GetPromptRequestParams],
        call_next: CallNext[mt.GetPromptRequestParams, PromptResult],
    ) -> PromptResult:
        if _is_ci():
            raise AuthorizationError(_DENY_MSG)
        return await super().on_get_prompt(context, call_next)

    async def on_list_resources(
        self,
        context: MiddlewareContext[mt.ListResourcesRequest],
        call_next: CallNext[mt.ListResourcesRequest, Sequence[Resource]],
    ) -> Sequence[Resource]:
        if _is_ci():
            return []
        return await super().on_list_resources(context, call_next)

    async def on_list_prompts(
        self,
        context: MiddlewareContext[mt.ListPromptsRequest],
        call_next: CallNext[mt.ListPromptsRequest, Sequence[Prompt]],
    ) -> Sequence[Prompt]:
        if _is_ci():
            return []
        return await super().on_list_prompts(context, call_next)

    async def on_list_resource_templates(
        self,
        context: MiddlewareContext[mt.ListResourceTemplatesRequest],
        call_next: CallNext[mt.ListResourceTemplatesRequest, Sequence[ResourceTemplate]],
    ) -> Sequence[ResourceTemplate]:
        if _is_ci():
            return []
        return await super().on_list_resource_templates(context, call_next)


__all__: list[Any] = [
    "CI_CLIENT_ID",
    "CITokenVerifier",
    "ToolScopeMiddleware",
    "build_ci_verifier",
]
