"""engine/tests/test_journal_health.py -- JRNL-07 (plan 08-05, Task 2).

"An unreachable journal aborts the pipeline rather than producing unpersistable analysis"
(REQUIREMENTS.md) / PROJECT.md's Availability constraint. mcp_servers/idx_journal/health.py is
the half idx-journal itself can guarantee: check_journal() probes without writing, and
assert_journal_writable() raises rather than returning when the journal cannot persist.
"""
from __future__ import annotations

import dataclasses
import datetime as dt
import time
from collections.abc import Generator
from pathlib import Path

import httpx
import pytest

from engine.config import get_settings
from engine.journal.backend import LocalCloneBackend
from engine.journal.cas import journal_lock, lock_path_for
from engine.journal.graphql_backend import GraphQLBackend
from engine.tests.conftest import git as scratch_git
from engine.tests.fake_github import FakeGitHub
from mcp_servers.idx_journal.health import (
    JournalHealth,
    JournalUnavailable,
    assert_journal_writable,
    check_journal,
    check_journal_backend,
    check_journal_graphql,
)


@pytest.fixture(autouse=True)
def _stub_settings_env(monkeypatch: pytest.MonkeyPatch) -> Generator[None]:
    """check_journal probes journal_lock with an explicit probe_timeout, never
    Settings.journal_lock_timeout_seconds -- but Settings must still resolve for any other
    module-level get_settings() call. This repo ships no .env (OPS-08/D-06)."""
    monkeypatch.setenv("IDX_EGRESS_LABEL", "test")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def _seed_healthy_repo(repo: Path) -> None:
    (repo / "positions").mkdir(parents=True, exist_ok=True)
    (repo / "positions" / "BBCA.md").write_text(
        "---\nticker: BBCA\n---\nSynthetic seed.\n", encoding="utf-8", newline="\n"
    )
    scratch_git(repo, "add", "positions/BBCA.md")
    scratch_git(repo, "commit", "-qm", "seed BBCA.md")


# --- 1. a healthy repo is writable with no reasons and a real HEAD sha ---


def test_healthy_repo_is_writable_with_no_reasons(scratch_repo: Path) -> None:
    _seed_healthy_repo(scratch_repo)

    health = check_journal(scratch_repo)

    assert health.writable is True
    assert health.reasons == []
    assert health.head is not None
    assert len(health.head) == 40
    int(health.head, 16)  # hex


# --- 2. a directory that is not a git repo is unwritable, naming that ---


def test_not_a_git_repo_is_unwritable(tmp_path: Path) -> None:
    not_a_repo = tmp_path / "plain_dir"
    not_a_repo.mkdir()

    health = check_journal(not_a_repo)

    assert health.writable is False
    assert any("not a git working tree" in r for r in health.reasons)


# --- 3. a lock held by another party is unwritable and answers fast ---


def test_lock_held_is_unwritable_and_answers_fast(scratch_repo: Path) -> None:
    _seed_healthy_repo(scratch_repo)

    with journal_lock(scratch_repo, timeout=5.0):
        started = time.monotonic()
        health = check_journal(scratch_repo, probe_timeout=0.1)
        elapsed = time.monotonic() - started

    assert health.writable is False
    assert health.lock_free is False
    assert any(str(lock_path_for(scratch_repo)) in r for r in health.reasons)
    assert elapsed < 1.0


# --- 4. a malformed ledger is unwritable, naming the ledger ---


def test_malformed_ledger_is_unwritable(scratch_repo: Path) -> None:
    _seed_healthy_repo(scratch_repo)
    ledger_dir = scratch_repo / "ledger"
    ledger_dir.mkdir()
    (ledger_dir / "predictions.jsonl").write_text("not-json\n", encoding="utf-8", newline="\n")

    health = check_journal(scratch_repo)

    assert health.writable is False
    assert health.ledger_readable is False
    assert any("predictions.jsonl" in r for r in health.reasons)


# --- 5. a missing positions/ directory is unwritable ---


def test_missing_positions_dir_is_unwritable(scratch_repo: Path) -> None:
    health = check_journal(scratch_repo)

    assert health.writable is False
    assert health.positions_dir_present is False
    assert any("positions/" in r for r in health.reasons)


# --- 6. check_journal never writes: git status and commit count are unchanged ---


def test_check_journal_never_writes(scratch_repo: Path) -> None:
    _seed_healthy_repo(scratch_repo)
    before_status = scratch_git(scratch_repo, "status", "--porcelain")
    before_count = scratch_git(scratch_repo, "log", "--format=%H").splitlines()

    check_journal(scratch_repo)

    after_status = scratch_git(scratch_repo, "status", "--porcelain")
    after_count = scratch_git(scratch_repo, "log", "--format=%H").splitlines()
    assert after_status == before_status
    assert after_count == before_count


# --- 7. assert_journal_writable raises listing every reason at once ---


def test_assert_raises_and_lists_every_reason(scratch_repo: Path) -> None:
    scratch_git(scratch_repo, "init", "-q")  # already a repo via scratch_repo fixture
    ledger_dir = scratch_repo / "ledger"
    ledger_dir.mkdir()
    (ledger_dir / "predictions.jsonl").write_text("not-json\n", encoding="utf-8", newline="\n")
    scratch_git(scratch_repo, "add", "ledger/predictions.jsonl")
    scratch_git(scratch_repo, "commit", "-qm", "seed malformed ledger, no positions/")

    with pytest.raises(JournalUnavailable) as exc_info:
        assert_journal_writable(scratch_repo)

    message = str(exc_info.value)
    assert "positions/" in message
    assert "predictions.jsonl" in message


# --- 8. assert_journal_writable returns None on a healthy repo ---


def test_assert_returns_none_when_healthy(scratch_repo: Path) -> None:
    _seed_healthy_repo(scratch_repo)

    # Success is the absence of a raise -- assert_journal_writable's only contract is "does not
    # raise on a healthy repo" (it returns None, which mypy will not let us assign or compare).
    assert_journal_writable(scratch_repo)


# --- 9. JournalHealth forbids unknown extra keys (Pydantic contract) ---


def test_journal_health_forbids_extra_keys() -> None:
    with pytest.raises(Exception):  # noqa: B017,PT011 -- pydantic ValidationError
        JournalHealth(
            writable=True,
            repo_root="/tmp/x",
            head=None,
            branch=None,
            lock_path="/tmp/x/.git/idx-journal.lock",
            lock_free=True,
            positions_dir_present=True,
            ledger_readable=True,
            ledger_rows=0,
            reasons=[],
            unexpected_field="nope",  # type: ignore[call-arg]
        )


# --- 10. the module never issues add/commit/push git arguments ---


def test_module_source_never_writes() -> None:
    import mcp_servers.idx_journal.health as health_module

    source = Path(health_module.__file__).read_text(encoding="utf-8")
    assert '"commit"' not in source
    assert '"add"' not in source
    assert '"push"' not in source


# --- 11. GraphQL backend health (Phase 16, D-04) ---

def _graphql(
    initial: dict[str, bytes] | None = None,
) -> tuple[FakeGitHub, GraphQLBackend]:
    fake = FakeGitHub(
        initial=initial
        if initial is not None
        else {"positions/BBCA.md": b"---\nticker: BBCA\n---\n", "ledger/predictions.jsonl": b""}
    )
    client = httpx.Client(transport=fake.transport())
    return fake, GraphQLBackend(token="test-token", repo=fake.repo, client=client)


def test_graphql_healthy_probe() -> None:
    fake, backend = _graphql()
    health = check_journal_graphql(backend)
    assert health.writable, health.reasons
    assert health.backend == "graphql"
    assert health.repo_root is None
    assert health.lock_path is None
    assert health.lock_free is None
    assert health.head == fake.branch_head
    assert health.branch == "main"
    assert health.positions_dir_present
    assert health.ledger_readable
    assert health.ledger_rows == 0
    assert health.viewer_login == "fake-user"
    assert health.reasons == []
    assert fake.mutation_count == 0


def test_graphql_401_is_unwritable() -> None:
    fake, backend = _graphql()
    fake.status_for_all = 401
    health = check_journal_graphql(backend)
    assert not health.writable
    assert any("GitHub API" in r and "401" in r for r in health.reasons)
    assert fake.mutation_count == 0


def _patched_probe(
    backend: GraphQLBackend, monkeypatch: pytest.MonkeyPatch, **changes: object
) -> None:
    real = backend.probe()
    patched = dataclasses.replace(real, **changes)  # type: ignore[arg-type]
    monkeypatch.setattr(backend, "probe", lambda **_kw: patched)


def test_graphql_read_only_permission_is_unwritable(monkeypatch: pytest.MonkeyPatch) -> None:
    _fake, backend = _graphql()
    _patched_probe(backend, monkeypatch, viewer_permission="READ")
    health = check_journal_graphql(backend)
    assert not health.writable
    expected = f"token lacks write permission on {backend.repo} (viewerPermission=READ)"
    assert expected in health.reasons


def test_graphql_missing_permission_only_warns(monkeypatch: pytest.MonkeyPatch) -> None:
    _fake, backend = _graphql()
    _patched_probe(backend, monkeypatch, viewer_permission=None)
    health = check_journal_graphql(backend)
    assert health.writable
    assert any(w.startswith("viewerPermission unavailable") for w in health.warnings)


def test_graphql_missing_positions_dir() -> None:
    _fake, backend = _graphql({"ledger/predictions.jsonl": b""})
    health = check_journal_graphql(backend)
    assert not health.writable
    assert "positions/ is missing" in health.reasons


def test_graphql_malformed_ledger() -> None:
    _fake, backend = _graphql(
        {"positions/BBCA.md": b"x", "ledger/predictions.jsonl": b"not json\n"}
    )
    health = check_journal_graphql(backend)
    assert not health.writable
    assert any(r.startswith("ledger/predictions.jsonl:") for r in health.reasons)
    assert not health.ledger_readable


def test_graphql_rate_budget_and_expiry(monkeypatch: pytest.MonkeyPatch) -> None:
    fake, backend = _graphql()
    fake.rate_limit_remaining = 50
    health = check_journal_graphql(backend)
    assert not health.writable
    assert any(r.startswith("GitHub GraphQL rate budget nearly exhausted") for r in health.reasons)

    fake2, backend2 = _graphql()
    soon = (dt.datetime.now(dt.UTC) + dt.timedelta(days=3)).strftime("%Y-%m-%d %H:%M:%S UTC")
    _patched_probe(backend2, monkeypatch, token_expires_at=soon)
    health2 = check_journal_graphql(backend2)
    assert health2.writable
    assert any(w.startswith("IDX_GITHUB_TOKEN expires") for w in health2.warnings)
    assert fake2.mutation_count == 0


def test_assert_writable_graphql_one_request_never_mutates() -> None:
    fake, backend = _graphql()
    assert_journal_writable(backend)
    assert fake.query_log == ["JournalProbe"]
    assert fake.mutation_count == 0


def test_assert_writable_graphql_raises_with_reasons() -> None:
    fake, backend = _graphql()
    fake.status_for_all = 401
    with pytest.raises(JournalUnavailable, match="journal is not writable: GitHub API"):
        assert_journal_writable(backend)


def test_local_backend_and_path_dispatch(scratch_repo: Path) -> None:
    _seed_healthy_repo(scratch_repo)
    assert_journal_writable(scratch_repo)
    assert_journal_writable(LocalCloneBackend(scratch_repo))
    assert check_journal_backend(LocalCloneBackend(scratch_repo)).backend == "local"


def test_check_journal_backend_rejects_unknown() -> None:
    with pytest.raises(TypeError):
        check_journal_backend(object())  # type: ignore[arg-type]
