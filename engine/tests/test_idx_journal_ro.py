"""engine/tests/test_idx_journal_ro.py -- Phase 26 / DELIV-08.

The read-only journal service has no write tools (absence, not a filter), the CI list-only path
is opt-in on both read services, and the mobile allowlist is bound to what the code registers.
Offline: no Postgres, no network.
"""
from __future__ import annotations

import asyncio
from collections.abc import Generator
from pathlib import Path

import pytest
from cryptography.fernet import Fernet

from engine.config import Settings, get_settings
from mcp_servers._common.auth import build_auth

REPO = Path(__file__).resolve().parents[2]

READ_TOOLS = {
    "get_position",
    "list_positions",
    "list_watchlist",
    "read_policy",
    "get_open_predictions",
    "read_analysis_artifacts",
    "journal_health",
    "get_lessons",
}
WRITE_TOOLS = {
    "update_position",
    "append_event",
    "write_analysis_artifact",
    "commit_decision",
    "write_lessons",
}


@pytest.fixture(autouse=True)
def _clear_settings_cache() -> Generator[None]:
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def _names(server: object) -> set[str]:
    tools = asyncio.run(server.list_tools())  # type: ignore[attr-defined]
    return {t.name for t in tools}


def test_ro_registers_exactly_the_read_tools() -> None:
    from mcp_servers.idx_journal_ro.server import mcp

    assert _names(mcp) == READ_TOOLS


def test_ro_has_no_write_tools() -> None:
    from mcp_servers.idx_journal_ro.server import mcp

    assert _names(mcp) & WRITE_TOOLS == set()


def test_ro_source_never_imports_writes() -> None:
    src = (REPO / "mcp_servers" / "idx_journal_ro" / "server.py").read_text()
    for line in src.splitlines():
        stripped = line.strip()
        if stripped.startswith(("import ", "from ")):
            assert "writes" not in stripped
    assert "reads.register(mcp)" in src
    assert "ci_gate=True" in src


def _http_settings(**overrides: object) -> Settings:
    base: dict[str, object] = {
        "_env_file": None,
        "egress_label": "test",
        "mcp_transport": "http",
        "mcp_base_url": "https://idx-journal-ro.example.run.app",
        "github_oauth_client_id": "Ov23test",
        "github_oauth_client_secret": "x",
        "mcp_jwt_signing_key": "y",
        "mcp_storage_encryption_key": Fernet.generate_key().decode(),
        "mcp_allowed_github_ids": "135119143",
        "mcp_oauth_kv_table": "mcp_oauth_kv_journal_ro",
        "postgres_dsn": "postgresql://u:p@h-pooler.example/db",
    }
    base.update(overrides)
    return Settings(**base)  # type: ignore[arg-type]


def test_http_without_ci_hash_fails_closed_naming_variable() -> None:
    with pytest.raises(ValueError, match="IDX_MCP_CI_TOKEN_SHA256"):
        build_auth(
            "http", settings=_http_settings(), service_label="idx-journal-ro", ci_gate=True
        )


def test_http_without_pat_fails_closed_naming_variable() -> None:
    from mcp_servers.idx_journal.backends import validate_http_settings

    with pytest.raises(ValueError, match="IDX_GITHUB_TOKEN") as exc:
        validate_http_settings(_http_settings(github_token=None))
    assert "ghp_" not in str(exc.value)


def test_http_missing_oauth_settings_names_variables() -> None:
    with pytest.raises(ValueError, match="IDX_GITHUB_OAUTH_CLIENT_ID"):
        build_auth(
            "http",
            settings=_http_settings(github_oauth_client_id=None),
            service_label="idx-journal-ro",
            ci_gate=True,
        )


def test_idx_data_imports_under_stdio_and_opts_into_ci_gate() -> None:
    from mcp_servers.idx_data.server import mcp

    assert len(_names(mcp)) == 18
    src = (REPO / "mcp_servers" / "idx_data" / "server.py").read_text()
    assert src.count("ci_gate=True") == 2


def _load_generator() -> object:
    import importlib.util

    path = REPO / "scripts" / "gen_tool_allowlist.py"
    spec = importlib.util.spec_from_file_location("gen_tool_allowlist", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_allowlist_matches_registered_tools() -> None:
    import yaml

    gen = _load_generator()
    data = yaml.safe_load((REPO / "policy" / "mobile-tool-allowlist.yml").read_text())
    ro = data["services"]["idx-journal-ro"]
    dat = data["services"]["idx-data"]
    forbidden = data["forbidden"]

    assert ro and dat and forbidden
    assert sorted(ro) == gen.journal_ro_tools()  # type: ignore[attr-defined]
    assert sorted(dat) == gen.idx_data_tools()  # type: ignore[attr-defined]
    assert sorted(forbidden) == gen.write_tools()  # type: ignore[attr-defined]
    assert (len(ro), len(dat), len(forbidden)) == (8, 18, 5)
    assert set(forbidden) == WRITE_TOOLS
    assert set(forbidden).isdisjoint(ro) and set(forbidden).isdisjoint(dat)


def test_allowlist_file_is_not_drifted() -> None:
    gen = _load_generator()
    current = (REPO / "policy" / "mobile-tool-allowlist.yml").read_text()
    assert current == gen.build_content()  # type: ignore[attr-defined]


def _deploy_module() -> object:
    import importlib.util

    path = REPO / "scripts" / "deploy_cloud_run.py"
    spec = importlib.util.spec_from_file_location("deploy_cloud_run_ro", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_cloud_run_config_declares_idx_journal_ro() -> None:
    import json

    dcr = _deploy_module()
    cfg = json.loads((REPO / "infra" / "cloud_run.json").read_text())
    svc = cfg["services"]["idx-journal-ro"]
    assert svc["module"] == "mcp_servers.idx_journal_ro.server"
    assert svc["oauth_kv_table"] == "mcp_oauth_kv_journal_ro"
    flag = dcr.secrets_flag(cfg, "idx-journal-ro")  # type: ignore[attr-defined]
    assert "IDX_GITHUB_TOKEN=vinn-idx-journal-ro-github-token:latest" in flag
    assert "IDX_MCP_CI_TOKEN_SHA256=vinn-mcp-ci-token-sha256:latest" in flag
    assert "IDX_MCP_CI_TOKEN_SHA256=vinn-mcp-ci-token-sha256:latest" in dcr.secrets_flag(  # type: ignore[attr-defined]
        cfg, "idx-data"
    )


def test_provisioner_knows_ro_kv_table() -> None:
    import importlib.util

    path = REPO / "scripts" / "provision_cloud_run_db_role.py"
    spec = importlib.util.spec_from_file_location("provision_ro", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert "mcp_oauth_kv_journal_ro" in module.KV_TABLES
