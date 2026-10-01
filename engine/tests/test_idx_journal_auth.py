"""engine/tests/test_idx_journal_auth.py -- Phase 16 / JRNL-11.

Proves the shared auth layer (mcp_servers/_common/auth.py) under the idx-journal label.

D-05: the operator allowlist is enforced once, at the server layer, on top of GitHubProvider.
D-06: fail closed -- an empty/missing IDX_MCP_ALLOWED_GITHUB_IDS aborts startup, and matching
is on the immutable numeric GitHub id (`sub`); the login is log-only.

Offline: the asyncpg pool behind client_storage is lazy, so no Postgres or network is needed.
"""
from __future__ import annotations

import logging
from collections.abc import Generator

import pytest
from cryptography.fernet import Fernet
from fastmcp.server.auth.auth import AccessToken
from fastmcp.server.auth.providers.github import GitHubProvider
from fastmcp.server.middleware import AuthMiddleware
from fastmcp.utilities.authorization import AuthContext

from engine.config import Settings, get_settings
from mcp_servers._common.auth import (
    CLAUDE_REDIRECT_URIS,
    build_auth,
    build_middleware,
    operator_only,
    parse_allowed_github_ids,
)

_LABEL = "idx-journal"
_OPERATOR_ID = "135119143"


@pytest.fixture(autouse=True)
def _clear_settings_cache() -> Generator[None]:
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def _make_settings(**overrides: object) -> Settings:
    base: dict[str, object] = {
        "_env_file": None,
        "egress_label": "test",
        "mcp_transport": "http",
        "mcp_base_url": "https://idx-journal-323878773208.us-west1.run.app",
        "github_oauth_client_id": "Ov23test",
        "github_oauth_client_secret": "x",
        "mcp_jwt_signing_key": "y",
        "mcp_storage_encryption_key": Fernet.generate_key().decode(),
        "mcp_allowed_github_ids": _OPERATOR_ID,
        "mcp_oauth_kv_table": "mcp_oauth_kv_journal",
        "postgres_dsn": "postgresql://u:p@h-pooler.example/db",
    }
    base.update(overrides)
    return Settings(**base)  # type: ignore[arg-type]


def _ctx(claims: dict[str, object] | None) -> AuthContext:
    if claims is None:
        return AuthContext(token=None, component=None)  # type: ignore[arg-type]
    token = AccessToken(
        token="t",
        client_id="c",
        scopes=[],
        expires_at=None,
        resource=None,
        subject=None,
        claims=claims,
    )
    return AuthContext(token=token, component=None)  # type: ignore[arg-type]


def test_empty_allowlist_fails_closed() -> None:
    settings = _make_settings(mcp_allowed_github_ids="")
    with pytest.raises(ValueError, match="IDX_MCP_ALLOWED_GITHUB_IDS is empty"):
        build_middleware("http", settings=settings, service_label="idx-journal")


def test_missing_allowlist_fails_closed_and_names_service() -> None:
    settings = _make_settings(mcp_allowed_github_ids=None)
    with pytest.raises(ValueError) as exc_info:
        build_auth("http", settings=settings, service_label="idx-journal")
    message = str(exc_info.value)
    assert message.startswith("idx-journal http transport requires")
    assert "IDX_MCP_ALLOWED_GITHUB_IDS" in message


def test_login_names_are_rejected_numeric_ids_only() -> None:
    with pytest.raises(ValueError):
        parse_allowed_github_ids("Vegant12")


def test_operator_only_matches_numeric_sub_not_login() -> None:
    check = operator_only(frozenset({_OPERATOR_ID}), service_label="idx-journal")
    assert check(_ctx({"sub": _OPERATOR_ID, "login": "Vegant12"})) is True
    # A renamed or reused login never authorizes without the matching numeric id.
    assert check(_ctx({"sub": "999", "login": "Vegant12"})) is False
    assert check(_ctx(None)) is False


def test_denial_log_names_the_journal(caplog: pytest.LogCaptureFixture) -> None:
    check = operator_only(frozenset({_OPERATOR_ID}), service_label="idx-journal")
    with caplog.at_level(logging.WARNING):
        assert check(_ctx({"sub": "999", "login": "stranger"})) is False
    messages = [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING]
    assert any(m.startswith("idx-journal authz denied: github sub=") for m in messages)


def test_stdio_never_reads_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    def _boom() -> Settings:
        raise AssertionError("get_settings() must never be called under stdio")

    monkeypatch.setattr("mcp_servers._common.auth.get_settings", _boom)
    assert build_auth("stdio", service_label="idx-journal") is None
    assert build_middleware("stdio", service_label="idx-journal") == []


def test_journal_provider_pins_redirect_uris_and_scope() -> None:
    settings = _make_settings()
    provider = build_auth("http", settings=settings, service_label="idx-journal")
    assert isinstance(provider, GitHubProvider)
    assert getattr(provider, "_allowed_client_redirect_uris") == CLAUDE_REDIRECT_URIS  # noqa: B009
    assert list(provider.required_scopes) == ["read:user"]


def test_journal_middleware_is_single_auth_middleware() -> None:
    middleware = build_middleware(
        "http", settings=_make_settings(), service_label="idx-journal"
    )
    assert len(middleware) == 1
    assert isinstance(middleware[0], AuthMiddleware)
