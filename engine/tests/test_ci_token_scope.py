"""engine/tests/test_ci_token_scope.py -- Phase 26 / DELIV-09 (D-04), closes research assumption A6.

Proves IN-PROCESS (real FastMCP server + Client, token injected through the SDK auth context
var that get_access_token() reads) that the hashed CI principal lists every tool and calls none,
while the operator path is unchanged.
"""
from __future__ import annotations

import asyncio
import functools
import hashlib
from collections.abc import Generator, Iterator
from contextlib import contextmanager

import pytest
from fastmcp import Client, FastMCP
from fastmcp.exceptions import ToolError
from fastmcp.server.auth.auth import AccessToken
from mcp.server.auth.middleware.auth_context import auth_context_var
from mcp.server.auth.middleware.bearer_auth import AuthenticatedUser

from engine.config import Settings, get_settings
from mcp_servers._common.auth import operator_only
from mcp_servers._common.ci_token import (
    CI_CLIENT_ID,
    CITokenVerifier,
    ToolScopeMiddleware,
    build_ci_verifier,
)


def _sync(fn):  # type: ignore[no-untyped-def]
    @functools.wraps(fn)
    def wrapper() -> None:
        asyncio.run(fn())

    return wrapper


_CI_TOKEN = "ci-secret-token-for-tests"
_CI_HASH = hashlib.sha256(_CI_TOKEN.encode()).hexdigest()
_OPERATOR_ID = "135119143"


@pytest.fixture(autouse=True)
def _clear_settings_cache() -> Generator[None]:
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def _settings(**overrides: object) -> Settings:
    base: dict[str, object] = {"_env_file": None, "egress_label": "test"}
    base.update(overrides)
    return Settings(**base)  # type: ignore[arg-type]


def _server() -> FastMCP:
    mcp = FastMCP(
        "t", middleware=[ToolScopeMiddleware(auth=operator_only(frozenset({_OPERATOR_ID})))]
    )

    @mcp.tool
    def alpha() -> str:
        return "a"

    @mcp.tool
    def beta() -> str:
        return "b"

    return mcp


@contextmanager
def _as(token: AccessToken | None) -> Iterator[None]:
    reset = auth_context_var.set(AuthenticatedUser(token) if token is not None else None)
    try:
        yield
    finally:
        auth_context_var.reset(reset)


def _ci_token() -> AccessToken:
    return AccessToken(
        token=_CI_TOKEN, client_id=CI_CLIENT_ID, scopes=[], expires_at=None, claims={"ci": True}
    )


def _operator_token() -> AccessToken:
    return AccessToken(
        token="op", client_id="c", scopes=[], expires_at=None, claims={"sub": _OPERATOR_ID}
    )


@_sync
async def test_ci_lists_all() -> None:
    with _as(_ci_token()):
        async with Client(_server()) as client:
            tools = await client.list_tools()
    assert sorted(t.name for t in tools) == ["alpha", "beta"]


@_sync
async def test_ci_cannot_call() -> None:
    with _as(_ci_token()):
        async with Client(_server()) as client:
            with pytest.raises(ToolError, match="list tools only"):
                await client.call_tool("alpha", {})


@_sync
async def test_operator_unchanged() -> None:
    with _as(_operator_token()):
        async with Client(_server()) as client:
            tools = await client.list_tools()
            result = await client.call_tool("alpha", {})
    assert sorted(t.name for t in tools) == ["alpha", "beta"]
    assert result.data == "a"


@_sync
async def test_stranger_token_sees_nothing_and_cannot_call() -> None:
    stranger = AccessToken(
        token="s", client_id="c", scopes=[], expires_at=None, claims={"sub": "999"}
    )
    with _as(stranger):
        async with Client(_server()) as client:
            assert await client.list_tools() == []
            with pytest.raises(ToolError):
                await client.call_tool("alpha", {})


@_sync
async def test_ci_resources_and_prompts_empty() -> None:
    with _as(_ci_token()):
        async with Client(_server()) as client:
            assert await client.list_resources() == []
            assert await client.list_prompts() == []


@_sync
async def test_wrong_token_rejected() -> None:
    verifier = CITokenVerifier(_CI_HASH)
    assert await verifier.verify_token("nope") is None
    assert await verifier.verify_token("") is None


@_sync
async def test_right_token_accepted_without_sub() -> None:
    verifier = CITokenVerifier(_CI_HASH)
    tok = await verifier.verify_token(_CI_TOKEN)
    assert tok is not None
    assert tok.client_id == CI_CLIENT_ID
    assert "sub" not in tok.claims


def test_no_hash_not_mounted() -> None:
    assert build_ci_verifier(_settings()) is None
    assert build_ci_verifier(_settings(mcp_ci_token_sha256="  ")) is None
    assert build_ci_verifier(_settings(mcp_ci_token_sha256=_CI_HASH)) is not None


def test_malformed_hash_raises_without_leaking_value() -> None:
    bad = "not-a-hash-SECRETVALUE"
    with pytest.raises(ValueError, match="IDX_MCP_CI_TOKEN_SHA256") as exc:
        build_ci_verifier(_settings(mcp_ci_token_sha256=bad))
    assert "SECRETVALUE" not in str(exc.value)


# --- Task 2: opt-in wiring in build_auth / build_middleware ---------------------------------

def _http_settings(**overrides: object) -> Settings:
    from cryptography.fernet import Fernet

    base: dict[str, object] = {
        "mcp_transport": "http",
        "mcp_base_url": "https://idx-data-1.us-west1.run.app",
        "github_oauth_client_id": "Ov23test",
        "github_oauth_client_secret": "x",
        "mcp_jwt_signing_key": "y",
        "mcp_storage_encryption_key": Fernet.generate_key().decode(),
        "mcp_allowed_github_ids": _OPERATOR_ID,
        "postgres_dsn": "postgresql://u:p@h-pooler.example/db",
    }
    base.update(overrides)
    return _settings(**base)


def test_flag_off_identity() -> None:
    from fastmcp.server.auth.providers.github import GitHubProvider
    from fastmcp.server.middleware import AuthMiddleware

    from mcp_servers._common.auth import build_auth, build_middleware

    s = _http_settings(mcp_ci_token_sha256=_CI_HASH)
    assert isinstance(build_auth("http", settings=s), GitHubProvider)
    mw = build_middleware("http", settings=s)
    assert len(mw) == 1
    assert type(mw[0]) is AuthMiddleware


@_sync
async def test_flag_on_returns_multiauth() -> None:
    from fastmcp.server.auth.auth import MultiAuth
    from fastmcp.server.auth.providers.github import GitHubProvider

    from mcp_servers._common.auth import CLAUDE_REDIRECT_URIS, build_auth, build_middleware

    s = _http_settings(mcp_ci_token_sha256=_CI_HASH)
    auth = build_auth("http", settings=s, ci_gate=True)
    assert isinstance(auth, MultiAuth)
    assert isinstance(auth.server, GitHubProvider)
    assert auth.server._allowed_client_redirect_uris == CLAUDE_REDIRECT_URIS
    assert await auth.verify_token(_CI_TOKEN) is not None
    assert await auth.verify_token("wrong") is None
    mw = build_middleware("http", settings=s, ci_gate=True)
    assert len(mw) == 1
    assert isinstance(mw[0], ToolScopeMiddleware)


def test_flag_on_missing_hash_raises() -> None:
    from mcp_servers._common.auth import build_auth

    with pytest.raises(ValueError, match="IDX_MCP_CI_TOKEN_SHA256"):
        build_auth("http", settings=_http_settings(), ci_gate=True)


def test_stdio_ci_gate_skips_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    from mcp_servers._common import auth as auth_mod

    def boom() -> None:
        raise AssertionError("get_settings called under stdio")

    monkeypatch.setattr(auth_mod, "get_settings", boom)
    assert auth_mod.build_auth("stdio", ci_gate=True) is None
    assert auth_mod.build_middleware("stdio", ci_gate=True) == []
