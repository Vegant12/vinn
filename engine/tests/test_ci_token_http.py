"""engine/tests/test_ci_token_http.py -- Phase 26 / DELIV-09 gap fix.

Goes through the REAL streamable-HTTP path (real build_auth(ci_gate=True) -> MultiAuth ->
RequireAuthMiddleware scope check), which the in-process auth_context_var tests bypass. The CI
token must pass the HTTP-layer required-scope check yet remain list-only.
"""
from __future__ import annotations

import asyncio
import functools
import hashlib
import json
from typing import Any

import httpx
import pytest
from cryptography.fernet import Fernet
from fastmcp import FastMCP

from engine.config import Settings, get_settings
from mcp_servers._common.auth import build_auth, build_middleware

_CI_TOKEN = "ci-secret-token-for-http-tests"
_CI_HASH = hashlib.sha256(_CI_TOKEN.encode()).hexdigest()
_HEADERS = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}
_INIT = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {
        "protocolVersion": "2025-03-26",
        "capabilities": {},
        "clientInfo": {"name": "t", "version": "0"},
    },
}


def _sync(fn):  # type: ignore[no-untyped-def]
    @functools.wraps(fn)
    def wrapper() -> None:
        asyncio.run(fn())

    return wrapper


@pytest.fixture(autouse=True)
def _clear_settings_cache() -> Any:
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def _app() -> Any:
    s = Settings(
        _env_file=None,  # type: ignore[call-arg]
        egress_label="test",
        mcp_transport="http",
        mcp_base_url="https://idx-journal-ro.example.run.app",
        github_oauth_client_id="Ov23test",
        github_oauth_client_secret="x",  # type: ignore[arg-type]
        mcp_jwt_signing_key="y",  # type: ignore[arg-type]
        mcp_storage_encryption_key=Fernet.generate_key().decode(),  # type: ignore[arg-type]
        mcp_allowed_github_ids="135119143",
        postgres_dsn="postgresql://u:p@h-pooler.example/db",  # type: ignore[arg-type]
        mcp_ci_token_sha256=_CI_HASH,
    )
    mcp = FastMCP(
        "t",
        auth=build_auth("http", settings=s, ci_gate=True),
        middleware=build_middleware("http", settings=s, ci_gate=True),
    )

    @mcp.tool
    def alpha() -> str:
        return "a"

    return mcp.http_app(path="/mcp", stateless_http=True)


def _rpc(method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": 2, "method": method, "params": params or {}}


def _body(resp: httpx.Response) -> dict[str, Any]:
    text = resp.text
    for line in text.splitlines():
        if line.startswith("data:"):
            return json.loads(line[5:].strip())  # type: ignore[no-any-return]
    return json.loads(text)  # type: ignore[no-any-return]


async def _post(
    client: httpx.AsyncClient, payload: dict[str, Any], token: str | None
) -> httpx.Response:
    headers = dict(_HEADERS)
    if token is not None:
        headers["Authorization"] = f"Bearer {token}"
    return await client.post("/mcp", json=payload, headers=headers)


@_sync
async def test_ci_token_passes_http_auth_lists_but_cannot_call() -> None:
    app = _app()
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
            init = await _post(c, _INIT, _CI_TOKEN)
            assert init.status_code == 200, init.text

            listed = await _post(c, _rpc("tools/list"), _CI_TOKEN)
            assert listed.status_code == 200, listed.text
            names = [t["name"] for t in _body(listed)["result"]["tools"]]
            assert names == ["alpha"]

            call = _rpc("tools/call", {"name": "alpha", "arguments": {}})
            called = await _post(c, call, _CI_TOKEN)
            # MCP surfaces the denial as a JSON-RPC error or an isError result, never a success.
            body = _body(called)
            denied = "error" in body or body.get("result", {}).get("isError") is True
            assert denied, called.text
            assert "list tools only" in called.text


@_sync
async def test_wrong_and_missing_bearer_get_401() -> None:
    app = _app()
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
            assert (await _post(c, _INIT, "wrong")).status_code == 401
            assert (await _post(c, _INIT, None)).status_code == 401
