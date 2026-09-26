"""engine/tests/test_idx_data_http_transport.py -- Phase 14 CLOUD-01/02 local proofs.

Over real loopback HTTP, before any cloud deploy: the http import path fails loudly without
OAuth settings and wires a GitHubProvider with them; an unauthenticated request against a
GitHubProvider-protected server gets the RFC 9728 401 the exact live-deploy gate script
(scripts/verify_oauth_gate.py) checks for; and the operator allowlist admits the configured
GitHub numeric id while denying (or filtering out) any other authenticated identity.

No test in this file needs Postgres, Neon, GCP or GitHub, and none is marked integration --
every server here is served locally on an ephemeral loopback port for the duration of the test.
"""
from __future__ import annotations

import importlib.util
import os
import socket
import subprocess
import sys
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import anyio
import httpx
import pytest
import uvicorn
from fastmcp import Client, FastMCP
from fastmcp.server.auth.providers.github import GitHubProvider
from fastmcp.server.auth.providers.jwt import StaticTokenVerifier
from fastmcp.server.middleware import Middleware
from key_value.aio.stores.memory import MemoryStore

from engine.config import Settings
from mcp_servers.idx_data.auth import build_middleware

REPO_ROOT = Path(__file__).resolve().parents[2]

_GATE_SCRIPT_SPEC = importlib.util.spec_from_file_location(
    "_verify_oauth_gate_for_tests", REPO_ROOT / "scripts" / "verify_oauth_gate.py"
)
assert _GATE_SCRIPT_SPEC is not None and _GATE_SCRIPT_SPEC.loader is not None
_verify_oauth_gate = importlib.util.module_from_spec(_GATE_SCRIPT_SPEC)
_GATE_SCRIPT_SPEC.loader.exec_module(_verify_oauth_gate)
check_gate = _verify_oauth_gate.check_gate


def _free_port() -> int:
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port: int = sock.getsockname()[1]
    sock.close()
    return port


@contextmanager
def serving(app: Any, port: int) -> Iterator[str]:
    server = uvicorn.Server(
        uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning", lifespan="on")
    )
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 10
    while not server.started and time.monotonic() < deadline:
        time.sleep(0.05)
    assert server.started, "uvicorn did not start"
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        server.should_exit = True
        thread.join(timeout=10)


def _settings_with_allowed_ids(allowed_ids: str) -> Settings:
    return Settings(  # type: ignore[call-arg]
        _env_file=None,
        egress_label="test",
        mcp_transport="http",
        mcp_allowed_github_ids=allowed_ids,
    )


def _subprocess_env(tmp_path: Path, extra: dict[str, str] | None = None) -> dict[str, str]:
    env = {"PATH": os.environ["PATH"], "PYTHONPATH": str(REPO_ROOT), "HOME": str(tmp_path)}
    if extra:
        env.update(extra)
    return env


# -- import-behaviour tests (subprocess) -----------------------------------------------------


def test_stdio_import_has_no_auth(tmp_path: Path) -> None:
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "import mcp_servers.idx_data.server as s, sys; "
            "sys.exit(0 if s.mcp.auth is None else 3)",
        ],
        capture_output=True,
        text=True,
        cwd=tmp_path,
        env=_subprocess_env(tmp_path),
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout == ""


def test_http_import_fails_loud_without_oauth_settings(tmp_path: Path) -> None:
    result = subprocess.run(
        [sys.executable, "-c", "import mcp_servers.idx_data.server"],
        capture_output=True,
        text=True,
        cwd=tmp_path,
        env=_subprocess_env(
            tmp_path,
            {
                "IDX_MCP_TRANSPORT": "http",
                "IDX_EGRESS_LABEL": "test",
                "IDX_POSTGRES_DSN": "postgresql://u:p@127.0.0.1:1/db",
            },
        ),
    )
    assert result.returncode != 0
    assert "IDX_GITHUB_OAUTH_CLIENT_ID" in result.stderr
    assert "IDX_MCP_BASE_URL" in result.stderr


def _oauth_env(tmp_path: Path) -> dict[str, str]:
    from cryptography.fernet import Fernet

    return _subprocess_env(
        tmp_path,
        {
            "IDX_MCP_TRANSPORT": "http",
            "IDX_EGRESS_LABEL": "test",
            "IDX_POSTGRES_DSN": "postgresql://u:p@127.0.0.1:1/db",
            "IDX_GITHUB_OAUTH_CLIENT_ID": "dummy-client-id",
            "IDX_GITHUB_OAUTH_CLIENT_SECRET": "dummy-client-secret",
            "IDX_MCP_JWT_SIGNING_KEY": "k" * 32,
            "IDX_MCP_STORAGE_ENCRYPTION_KEY": Fernet.generate_key().decode(),
            "IDX_MCP_ALLOWED_GITHUB_IDS": "278754547",
            "IDX_MCP_BASE_URL": "http://127.0.0.1:9",
        },
    )


def test_http_import_wires_github_provider(tmp_path: Path) -> None:
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "import mcp_servers.idx_data.server as s, sys\n"
            "from fastmcp.server.auth.providers.github import GitHubProvider\n"
            "sys.exit(0 if isinstance(s.mcp.auth, GitHubProvider) else 3)\n",
        ],
        capture_output=True,
        text=True,
        cwd=tmp_path,
        env=_oauth_env(tmp_path),
    )
    assert result.returncode == 0, result.stderr


def test_spike_http_import_wires_github_provider(tmp_path: Path) -> None:
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "import mcp_servers._oauth_spike.server as s, sys\n"
            "from fastmcp.server.auth.providers.github import GitHubProvider\n"
            "sys.exit(0 if isinstance(s.mcp.auth, GitHubProvider) else 3)\n",
        ],
        capture_output=True,
        text=True,
        cwd=tmp_path,
        env=_oauth_env(tmp_path),
    )
    assert result.returncode == 0, result.stderr


# -- real loopback HTTP: the application-layer 401 gate --------------------------------------


def test_local_unauthenticated_request_gets_401_with_resource_metadata() -> None:
    port = _free_port()
    base_url = f"http://127.0.0.1:{port}"
    provider = GitHubProvider(
        client_id="test",
        client_secret="test-secret",
        base_url=base_url,
        required_scopes=["read:user"],
        jwt_signing_key="k" * 32,
        client_storage=MemoryStore(),
        allowed_client_redirect_uris=["https://claude.ai/api/mcp/auth_callback"],
    )
    mcp = FastMCP("t", auth=provider)

    @mcp.tool
    def ping() -> str:
        return "pong"

    app = mcp.http_app(path="/mcp", stateless_http=True)
    with serving(app, port) as url, httpx.Client(timeout=10) as client:
        failures = check_gate(url, client)
    assert failures == []


# -- real loopback HTTP: the operator allowlist -----------------------------------------------


def _build_allowlist_server() -> FastMCP:
    verifier = StaticTokenVerifier(
        tokens={
            "op": {"client_id": "c", "sub": "278754547", "scopes": []},
            "intruder": {"client_id": "c", "sub": "1", "scopes": []},
        }
    )
    middleware: list[Middleware] = build_middleware(
        "http", _settings_with_allowed_ids("278754547")
    )
    mcp = FastMCP("t", auth=verifier, middleware=middleware)

    @mcp.tool
    def ping() -> str:
        return "pong"

    return mcp


def test_allowlist_admits_operator() -> None:
    port = _free_port()
    app = _build_allowlist_server().http_app(path="/mcp", stateless_http=True)
    with serving(app, port) as url:

        async def _run() -> tuple[list[str], str]:
            async with Client(f"{url}/mcp", auth="op") as client:
                tools = await client.list_tools()
                result = await client.call_tool("ping", {})
                return [t.name for t in tools], str(result.data)

        names, ping_result = anyio.run(_run)

    assert "ping" in names
    assert ping_result == "pong"


def test_allowlist_denies_other_identity(
    caplog: pytest.LogCaptureFixture,
) -> None:
    import logging

    port = _free_port()
    app = _build_allowlist_server().http_app(path="/mcp", stateless_http=True)
    with serving(app, port) as url, caplog.at_level(
        logging.WARNING, logger="mcp_servers.idx_data.auth"
    ):

        async def _run() -> tuple[list[str], Exception | None]:
            async with Client(f"{url}/mcp", auth="intruder") as client:
                tools = await client.list_tools()
                error: Exception | None = None
                try:
                    await client.call_tool("ping", {})
                except Exception as exc:  # noqa: BLE001 -- observed type recorded in SUMMARY
                    error = exc
                return [t.name for t in tools], error

        names, error = anyio.run(_run)

    assert "ping" not in names
    assert error is not None
    assert "pong" not in str(error)
    assert any("idx-data authz denied" in rec.message for rec in caplog.records)


def test_no_token_denied_by_static_verifier() -> None:
    port = _free_port()
    app = _build_allowlist_server().http_app(path="/mcp", stateless_http=True)
    with serving(app, port) as url:

        async def _run() -> Exception | None:
            try:
                async with Client(f"{url}/mcp") as client:
                    await client.list_tools()
            except Exception as exc:  # noqa: BLE001 -- observed type recorded in SUMMARY
                return exc
            return None

        error = anyio.run(_run)

    assert error is not None
