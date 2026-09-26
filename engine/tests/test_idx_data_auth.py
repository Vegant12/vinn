"""engine/tests/test_idx_data_auth.py -- Phase 14 / CLOUD-01, CLOUD-02, CLOUD-06.

Offline unit coverage for mcp_servers/idx_data/auth.py and client_storage.py. No test in this
file needs Postgres, network, or `--run-integration` -- `build_auth`'s asyncpg pool is created
lazily (PostgreSQLStore._create_pool is only ever called on first real use), so constructing a
GitHubProvider here never opens a connection.
"""
from __future__ import annotations

import os
from collections.abc import Generator
from pathlib import Path

import pytest
from cryptography.fernet import Fernet
from fastmcp.server.auth.auth import AccessToken
from fastmcp.server.auth.providers.github import GitHubProvider
from fastmcp.server.middleware import AuthMiddleware
from fastmcp.utilities.authorization import AuthContext

from engine.config import Settings, get_settings, load_settings
from mcp_servers.idx_data.auth import (
    CLAUDE_REDIRECT_URIS,
    GITHUB_SCOPES,
    build_auth,
    build_middleware,
    operator_only,
    parse_allowed_github_ids,
    transport_from_env,
)
from mcp_servers.idx_data.client_storage import asyncpg_dsn, build_client_storage

_TEST_FERNET_KEY = Fernet.generate_key().decode()


@pytest.fixture(autouse=True)
def _clear_settings_cache() -> Generator[None]:
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def _make_settings(**overrides: object) -> Settings:
    base: dict[str, object] = {
        "_env_file": None,
        "egress_label": "test",
        "postgres_dsn": "postgresql://u:p@localhost:5432/db",
    }
    base.update(overrides)
    return Settings(**base)  # type: ignore[arg-type]


def _fully_populated_settings() -> Settings:
    return _make_settings(
        mcp_base_url="https://idx-data-abc123-uc.a.run.app",
        github_oauth_client_id="client-id-123",
        github_oauth_client_secret="SENTINEL-SECRET-VALUE",
        mcp_jwt_signing_key="a-jwt-signing-key",
        mcp_storage_encryption_key=_TEST_FERNET_KEY,
        mcp_allowed_github_ids="278754547",
    )


def _access_token(claims: dict[str, object] | None) -> AccessToken:
    return AccessToken(
        token="t",
        client_id="c",
        scopes=[],
        expires_at=None,
        resource=None,
        subject=None,
        claims=claims or {},
    )


# -- parse_allowed_github_ids --------------------------------------------------------------


def test_parse_allowed_github_ids_single() -> None:
    assert parse_allowed_github_ids("278754547") == frozenset({"278754547"})


def test_parse_allowed_github_ids_multiple_with_whitespace() -> None:
    assert parse_allowed_github_ids(" 1, 2 ") == frozenset({"1", "2"})


@pytest.mark.parametrize("raw", [None, "", " , ", "abc", "12a"])
def test_parse_allowed_github_ids_rejects_invalid(raw: str | None) -> None:
    with pytest.raises(ValueError):
        parse_allowed_github_ids(raw)


# -- operator_only --------------------------------------------------------------------------


def test_operator_only_allows_matching_sub() -> None:
    check = operator_only(frozenset({"278754547"}))
    ctx = AuthContext(token=_access_token({"sub": "278754547"}), component=None)  # type: ignore[arg-type]
    assert check(ctx) is True


def test_operator_only_denies_mismatched_sub() -> None:
    check = operator_only(frozenset({"278754547"}))
    ctx = AuthContext(token=_access_token({"sub": "999"}), component=None)  # type: ignore[arg-type]
    assert check(ctx) is False


def test_operator_only_denies_none_token() -> None:
    check = operator_only(frozenset({"278754547"}))
    ctx = AuthContext(token=None, component=None)  # type: ignore[arg-type]
    assert check(ctx) is False


def test_operator_only_denies_missing_sub_claim() -> None:
    check = operator_only(frozenset({"278754547"}))
    ctx = AuthContext(token=_access_token({"login": "someone"}), component=None)  # type: ignore[arg-type]
    assert check(ctx) is False


# -- transport_from_env -----------------------------------------------------------------------


def test_transport_from_env_defaults_to_stdio(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("IDX_MCP_TRANSPORT", raising=False)
    assert transport_from_env() == "stdio"


def test_transport_from_env_reads_http(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("IDX_MCP_TRANSPORT", "http")
    assert transport_from_env() == "http"


@pytest.mark.parametrize("value", ["sse", "HTTP2"])
def test_transport_from_env_rejects_unknown(
    monkeypatch: pytest.MonkeyPatch, value: str
) -> None:
    monkeypatch.setenv("IDX_MCP_TRANSPORT", value)
    with pytest.raises(ValueError):
        transport_from_env()


# -- build_auth ---------------------------------------------------------------------------


def test_build_auth_stdio_returns_none_without_settings(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    called = False

    def _boom() -> Settings:
        nonlocal called
        called = True
        raise AssertionError("get_settings() must never be called under stdio")

    monkeypatch.setattr("mcp_servers.idx_data.auth.get_settings", _boom)
    assert build_auth("stdio", settings=None) is None
    assert called is False


def test_build_auth_http_missing_all_fields_lists_every_name() -> None:
    settings = _make_settings()
    with pytest.raises(ValueError) as exc_info:
        build_auth("http", settings=settings)
    message = str(exc_info.value)
    for name in (
        "IDX_MCP_BASE_URL",
        "IDX_GITHUB_OAUTH_CLIENT_ID",
        "IDX_GITHUB_OAUTH_CLIENT_SECRET",
        "IDX_MCP_JWT_SIGNING_KEY",
        "IDX_MCP_STORAGE_ENCRYPTION_KEY",
        "IDX_MCP_ALLOWED_GITHUB_IDS",
    ):
        assert name in message


def test_build_auth_http_error_never_leaks_secret_value() -> None:
    settings = _make_settings(github_oauth_client_secret="SENTINEL-SECRET-VALUE")
    with pytest.raises(ValueError) as exc_info:
        build_auth("http", settings=settings)
    assert "SENTINEL" not in str(exc_info.value)


def test_build_auth_http_fully_populated_returns_provider() -> None:
    settings = _fully_populated_settings()
    provider = build_auth("http", settings=settings)
    assert isinstance(provider, GitHubProvider)


# -- build_middleware -----------------------------------------------------------------------


def test_build_middleware_stdio_is_empty() -> None:
    assert build_middleware("stdio") == []


def test_build_middleware_http_returns_auth_middleware() -> None:
    settings = _fully_populated_settings()
    middleware = build_middleware("http", settings=settings)
    assert len(middleware) == 1
    assert isinstance(middleware[0], AuthMiddleware)


# -- module-level constants -------------------------------------------------------------------


def test_claude_redirect_uris_pinned() -> None:
    assert CLAUDE_REDIRECT_URIS == [
        "https://claude.ai/api/mcp/auth_callback",
        "https://claude.com/api/mcp/auth_callback",
    ]


def test_github_scopes_is_read_only() -> None:
    assert GITHUB_SCOPES == ["read:user"]


# -- client_storage.asyncpg_dsn ---------------------------------------------------------------


def test_asyncpg_dsn_strips_channel_binding() -> None:
    dsn = "postgresql://u:p@h-pooler.neon.tech/db?sslmode=require&channel_binding=require"
    assert asyncpg_dsn(dsn) == "postgresql://u:p@h-pooler.neon.tech/db?sslmode=require"


def test_asyncpg_dsn_leaves_sslmode_only_dsn_untouched() -> None:
    dsn = "postgresql://u:p@h-pooler.neon.tech/db?sslmode=require"
    assert asyncpg_dsn(dsn) == dsn


# -- client_storage.build_client_storage --------------------------------------------------


def test_build_client_storage_missing_key_raises() -> None:
    settings = _make_settings()
    with pytest.raises(ValueError) as exc_info:
        build_client_storage(settings)
    assert "IDX_MCP_STORAGE_ENCRYPTION_KEY" in str(exc_info.value)


def test_build_client_storage_opens_no_connection() -> None:
    settings = _make_settings(mcp_storage_encryption_key=_TEST_FERNET_KEY)
    storage = build_client_storage(settings)
    assert storage is not None


# -- .env loads the 8 new keys without extra_forbidden ---------------------------------------


def test_env_file_with_all_phase_14_keys_loads(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(
        "IDX_EGRESS_LABEL=operator-macbook\n"
        "IDX_MCP_TRANSPORT=http\n"
        "IDX_MCP_BASE_URL=https://idx-data-abc-uc.a.run.app\n"
        "IDX_GITHUB_OAUTH_CLIENT_ID=cid\n"
        "IDX_GITHUB_OAUTH_CLIENT_SECRET=csecret\n"
        "IDX_MCP_JWT_SIGNING_KEY=jwtkey\n"
        f"IDX_MCP_STORAGE_ENCRYPTION_KEY={_TEST_FERNET_KEY}\n"
        "IDX_MCP_ALLOWED_GITHUB_IDS=278754547\n"
        "IDX_MCP_OAUTH_KV_TABLE=mcp_oauth_kv\n",
        encoding="utf-8",
        newline="\n",
    )
    if os.name == "posix":
        os.chmod(env_file, 0o600)
    settings = load_settings(env_file=env_file)
    assert settings.mcp_transport == "http"
    assert settings.mcp_allowed_github_ids == "278754547"
