"""mcp_servers/idx_journal/backends.py -- the single backend seam for idx-journal (JRNL-11).

Mirrors scripts/daily_engine.py::_journal_backend: one env var (IDX_MCP_TRANSPORT) picks the
writer. stdio -> LocalCloneBackend over the operator's clone; http (Cloud Run) -> GraphQLBackend
built from Settings. Tools call `get_backend()` and never know which one they hold; tests inject
any backend through `set_backend_factory`.

A FRESH backend is returned per call because `last_commit_oid` is per-instance state and FastMCP
may run sync tools concurrently in a thread pool. Under http every instance shares one
`httpx.Client` (thread-safe) so connections are pooled.

The stdio default never calls get_settings(): a stdio run needs no .env beyond what it needs today.

Import-cycle rule (tools/writes.py): this module never imports server.py or the tool modules.
"""
from __future__ import annotations

import functools
from collections.abc import Callable
from pathlib import Path
from typing import Literal

import httpx

from engine.config import Settings, get_settings
from engine.journal.backend import JournalBackend, LocalCloneBackend
from engine.journal.graphql_backend import READ_TIMEOUT, GraphQLBackend
from mcp_servers._common.auth import transport_from_env

REPO_ROOT: Path = Path(__file__).resolve().parents[2]

BackendKind = Literal["local", "graphql"]

_factory: Callable[[], JournalBackend] | None = None


def set_backend_factory(factory: Callable[[], JournalBackend] | None) -> None:
    """Test seam. None restores the transport-selected default."""
    global _factory
    _factory = factory


@functools.lru_cache(maxsize=1)
def _shared_http_client() -> httpx.Client:
    return httpx.Client(timeout=READ_TIMEOUT)


def get_backend() -> JournalBackend:
    if _factory is not None:
        return _factory()
    if transport_from_env() == "http":
        return GraphQLBackend.from_settings(get_settings(), client=_shared_http_client())
    return LocalCloneBackend(REPO_ROOT)  # REPO_ROOT read at call time


def backend_kind(backend: JournalBackend) -> BackendKind:
    return "graphql" if isinstance(backend, GraphQLBackend) else "local"


def validate_http_settings(settings: Settings) -> None:
    """Fail closed under http (D-06): the PAT must exist. Names the env var only, never a value."""
    if settings.github_token is None:
        raise ValueError(
            "idx-journal http transport requires IDX_GITHUB_TOKEN (fine-grained PAT with "
            f"Contents read/write on {settings.journal_github_repo}), which is not set"
        )
