"""mcp_servers/_common/auth.py -- Phase 14 (CLOUD-01/02/06), shared with idx-journal in Phase 16
(D-05/D-06).

Two transports, two authentication stories:

- stdio (the default, unchanged from Phase 8): D-06's original rule holds -- the process-spawn
  boundary IS the authentication. There is no network, so there is no credential to check, and
  `build_auth`/`build_middleware` return None/[] without ever calling `get_settings()`.
- http (Cloud Run): the Cloud Run service itself runs with `--allow-unauthenticated` ingress
  (STACK.md Section 6.2 -- Cloud Run's own IAM-based auth is the wrong layer for a
  single-operator OAuth connector), so `GitHubProvider` is the ONLY authentication gate. A
  missing OAuth setting must fail loudly at startup, never silently serve an unauthenticated
  tool surface.

The operator allowlist (`operator_only`/`IDX_MCP_ALLOWED_GITHUB_IDS`) is a second, separate
control: AUTHORIZATION, not authentication. This resolves 14-CONTEXT.md's Claude's Discretion
item -- a plain GitHub OAuth App lets ANY GitHub account complete the OAuth dance and obtain a
valid token; nothing about GitHubProvider itself restricts who that token belongs to. The
allowlist check keys on the immutable numeric GitHub user id (`claims["sub"]`), never the
`login` string, because a GitHub login can be renamed and the vacated name later re-registered
by a different account -- an allowlist keyed on `login` would silently start trusting a
stranger the day that happens.

CRITICAL: never write to stdout anywhere in this package (mcp_servers/idx_data/server.py's
module docstring repeats the same rule) -- stdout is the JSON-RPC protocol stream under stdio,
and a stray write corrupts message framing with no other symptom. Use `logging` (routed to
stderr) or nothing.
"""
from __future__ import annotations

import logging
import os
from collections.abc import Callable
from typing import Literal

from fastmcp import FastMCP
from fastmcp.server.auth.auth import MultiAuth
from fastmcp.server.auth.providers.github import GitHubProvider
from fastmcp.server.middleware import AuthMiddleware, Middleware
from fastmcp.utilities.authorization import AuthContext

from engine.config import Settings, get_settings
from mcp_servers._common.ci_token import ToolScopeMiddleware, build_ci_verifier
from mcp_servers._common.client_storage import build_client_storage

Transport = Literal["stdio", "http"]

# Claude's two OAuth-connector callback hosts (claude.ai chat, claude.com routines/mobile).
# Pinned, never widened to None -- allowed_client_redirect_uris=None would accept ANY
# dynamically-registered redirect_uri (T-14-06), letting an attacker register a client whose
# redirect_uri points at a host they control. If Claude's connector ever reports a
# redirect_uri rejection, the exact URI it tried appears in the Cloud Run logs and must be
# appended to this list -- it must never be widened to None to make the error go away.
CLAUDE_REDIRECT_URIS: list[str] = [
    "https://claude.ai/api/mcp/auth_callback",
    "https://claude.com/api/mcp/auth_callback",
]

# read:user only (never the provider default ["user"], which also grants profile WRITE
# access this server has no use for and should not be able to request) -- T-14-07.
GITHUB_SCOPES: list[str] = ["read:user"]

logger = logging.getLogger(__name__)

_REQUIRED_HTTP_FIELDS: tuple[tuple[str, str], ...] = (
    ("mcp_base_url", "IDX_MCP_BASE_URL"),
    ("github_oauth_client_id", "IDX_GITHUB_OAUTH_CLIENT_ID"),
    ("github_oauth_client_secret", "IDX_GITHUB_OAUTH_CLIENT_SECRET"),
    ("mcp_jwt_signing_key", "IDX_MCP_JWT_SIGNING_KEY"),
    ("mcp_storage_encryption_key", "IDX_MCP_STORAGE_ENCRYPTION_KEY"),
    ("mcp_allowed_github_ids", "IDX_MCP_ALLOWED_GITHUB_IDS"),
)


def transport_from_env() -> Transport:
    """Read IDX_MCP_TRANSPORT straight from os.environ, never through Settings.

    stdio must never construct a Settings instance (and therefore never require a valid .env)
    just to determine that it is stdio -- that would break every existing local .mcp.json
    invocation the moment this module is imported.
    """
    raw = os.environ.get("IDX_MCP_TRANSPORT", "stdio")
    if raw not in ("stdio", "http"):
        raise ValueError(f"IDX_MCP_TRANSPORT must be 'stdio' or 'http', got {raw!r}")
    return raw  # type: ignore[return-value]


def parse_allowed_github_ids(raw: str | None) -> frozenset[str]:
    """Comma-split, strip, validate each id is all-digits. Empty or absent -> ValueError."""
    if raw is None:
        raise ValueError("IDX_MCP_ALLOWED_GITHUB_IDS is not set")
    ids = [piece.strip() for piece in raw.split(",")]
    ids = [piece for piece in ids if piece]
    if not ids:
        raise ValueError("IDX_MCP_ALLOWED_GITHUB_IDS is empty")
    for piece in ids:
        if not piece.isdigit():
            raise ValueError(
                f"IDX_MCP_ALLOWED_GITHUB_IDS entry {piece!r} is not a numeric GitHub user id"
            )
    return frozenset(ids)


def operator_only(
    allowed: frozenset[str], *, service_label: str = "idx-data"
) -> Callable[[AuthContext], bool]:
    """T-14-01: authorize a tool call only for a token whose immutable `sub` claim is allowed."""

    def check(ctx: AuthContext) -> bool:
        token = ctx.token
        sub = token.claims.get("sub") if token is not None else None
        ok = sub is not None and str(sub) in allowed
        if not ok:
            login = token.claims.get("login") if token is not None else None
            logger.warning(
                "%s authz denied: github sub=%r login=%r", service_label, sub, login
            )
        return ok

    return check


def build_auth(
    transport: Transport,
    settings: Settings | None = None,
    *,
    service_label: str = "idx-data",
    ci_gate: bool = False,
) -> GitHubProvider | MultiAuth | None:
    """stdio -> None, never calling get_settings(). http -> a fully configured GitHubProvider,
    or a ValueError at startup listing every missing IDX_ setting BY NAME ONLY -- a message
    must never include a secret value (T-14-05)."""
    if transport == "stdio":
        return None

    s = settings if settings is not None else get_settings()
    missing = [env_name for field, env_name in _REQUIRED_HTTP_FIELDS if getattr(s, field) is None]
    if missing:
        raise ValueError(
            f"{service_label} http transport requires the following settings, "
            "none of which are set: "
            + ", ".join(missing)
        )

    # Validate early (fail at startup, not on the first real request).
    parse_allowed_github_ids(s.mcp_allowed_github_ids)

    assert s.github_oauth_client_id is not None
    assert s.github_oauth_client_secret is not None
    assert s.mcp_jwt_signing_key is not None
    assert s.mcp_base_url is not None

    provider = GitHubProvider(
        client_id=s.github_oauth_client_id,
        client_secret=s.github_oauth_client_secret.get_secret_value(),
        base_url=s.mcp_base_url,
        required_scopes=GITHUB_SCOPES,
        jwt_signing_key=s.mcp_jwt_signing_key.get_secret_value(),
        client_storage=build_client_storage(s),
        allowed_client_redirect_uris=CLAUDE_REDIRECT_URIS,
        require_authorization_consent=True,
    )
    if not ci_gate:
        return provider

    # Phase 26 / D-04: also accept the hashed, list-only CI bearer token. No hash -> the gate
    # service must not silently run without its CI path (fail closed, name only).
    verifier = build_ci_verifier(s, GITHUB_SCOPES)
    if verifier is None:
        raise ValueError(
            f"{service_label} ci_gate requires IDX_MCP_CI_TOKEN_SHA256, which is not set"
        )
    return MultiAuth(server=provider, verifiers=[verifier])


def build_middleware(
    transport: Transport,
    settings: Settings | None = None,
    *,
    service_label: str = "idx-data",
    ci_gate: bool = False,
) -> list[Middleware]:
    """stdio -> [] (AuthMiddleware itself already skips all checks under stdio transport, per
    fastmcp 4.0.10, but stdio never even constructs one here). http -> the operator allowlist."""
    if transport == "stdio":
        return []
    s = settings if settings is not None else get_settings()
    allowed = parse_allowed_github_ids(s.mcp_allowed_github_ids)
    check = operator_only(allowed, service_label=service_label)
    if ci_gate:
        return [ToolScopeMiddleware(auth=check)]
    return [AuthMiddleware(auth=check)]


def serve(server: FastMCP, transport: Transport) -> None:
    """stdio -> byte-for-byte today's `server.run()`. http -> streamable HTTP on Cloud Run's
    injected $PORT, stateless because Cloud Run can restart or replace the instance between
    requests and no MCP session state should need to survive that (the one thing that DOES
    need to survive a cold start -- OAuth client/token state -- lives in client_storage.py's
    Neon-backed store instead)."""
    if transport == "stdio":
        server.run()
        return
    server.run(
        transport="http",
        host="0.0.0.0",
        port=int(os.environ.get("PORT", "8080")),
        path="/mcp",
        stateless_http=True,
        show_banner=False,
    )
