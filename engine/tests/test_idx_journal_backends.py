"""engine/tests/test_idx_journal_backends.py -- JRNL-11 (plan 16-07): the backend seam."""
from __future__ import annotations

import subprocess
import sys
from collections.abc import Generator
from pathlib import Path

import pytest
from pydantic import SecretStr

from engine.config import Settings, get_settings
from engine.journal.backend import LocalCloneBackend
from engine.journal.graphql_backend import GraphQLBackend
from engine.tests.fake_github import FakeGitHub
from mcp_servers.idx_journal import backends

REPO = Path(__file__).resolve().parents[2]


@pytest.fixture(autouse=True)
def _clean(monkeypatch: pytest.MonkeyPatch) -> Generator[None]:
    monkeypatch.delenv("IDX_MCP_TRANSPORT", raising=False)
    monkeypatch.setenv("IDX_EGRESS_LABEL", "test")
    backends.set_backend_factory(None)
    get_settings.cache_clear()
    yield
    backends.set_backend_factory(None)
    get_settings.cache_clear()


def test_default_is_local_clone_at_call_time(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    first = backends.get_backend()
    assert isinstance(first, LocalCloneBackend)
    assert first.repo_root == backends.REPO_ROOT
    monkeypatch.setattr(backends, "REPO_ROOT", tmp_path)
    redirected = backends.get_backend()
    assert isinstance(redirected, LocalCloneBackend)
    assert redirected.repo_root == tmp_path


def test_fresh_instance_per_call() -> None:
    assert backends.get_backend() is not backends.get_backend()


def test_factory_injection_and_restore() -> None:
    fake = LocalCloneBackend(Path("/nonexistent-injected"))
    backends.set_backend_factory(lambda: fake)
    assert backends.get_backend() is fake
    backends.set_backend_factory(None)
    assert backends.get_backend() is not fake


def test_http_builds_graphql_backend_from_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("IDX_MCP_TRANSPORT", "http")
    monkeypatch.setenv("IDX_GITHUB_TOKEN", "test-token")
    monkeypatch.setenv("IDX_JOURNAL_GITHUB_REPO", "Vegant12/fake")
    get_settings.cache_clear()
    backend = backends.get_backend()
    assert isinstance(backend, GraphQLBackend)
    assert "Vegant12/fake" in repr(backend)
    assert backends.backend_kind(backend) == "graphql"


def test_backend_kind_local() -> None:
    assert backends.backend_kind(LocalCloneBackend(Path("/x"))) == "local"


def test_backend_kind_graphql_with_fake() -> None:
    fake = FakeGitHub()
    import httpx

    backend = GraphQLBackend(
        token="test-token", repo=fake.repo, client=httpx.Client(transport=fake.transport())
    )
    assert backends.backend_kind(backend) == "graphql"


def test_validate_http_settings_requires_pat_without_leaking() -> None:
    with pytest.raises(ValueError) as err:
        backends.validate_http_settings(Settings(egress_label="test", github_token=None))
    assert "IDX_GITHUB_TOKEN" in str(err.value)
    backends.validate_http_settings(
        Settings(egress_label="test", github_token=SecretStr("s3cret-value"))
    )


def test_backends_module_does_not_import_server() -> None:
    code = (
        "import sys, mcp_servers.idx_journal.backends;"
        "assert 'mcp_servers.idx_journal.server' not in sys.modules;"
        "assert not any(m.startswith('mcp_servers.idx_journal.tools') for m in sys.modules)"
    )
    result = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, cwd=REPO, timeout=60
    )
    assert result.returncode == 0, result.stderr
