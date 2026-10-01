"""JRNL-08 -- JournalBackend contract + LocalCloneBackend split-brain behaviour.

The contract tests (C1-C8 and the backend-agnostic R-tests) only touch the JournalBackend surface
and read "what landed" from an `OriginView`. They run on THREE params: `local` (bare repo),
`fake` (in-memory FakeGitHub) and `graphql` (the real GitHub API against the private scratch repo,
`--run-live`). The graphql param is the real-API proof (Phase 13's 13-CAS-SPIKE-RESULT.md precedent:
real remote, never a mocked client) and it also pins FakeGitHub to reality: the same assertions pass
on both. The L-tests are LocalCloneBackend-only.

Every "origin contains X" assertion is read from the origin itself through `OriginView`, never from
the backend's return value -- the same "re-derive from real history" rule the CAS spike used.
"""
from __future__ import annotations

import contextlib
import datetime as dt
import os
import subprocess
import time
from collections.abc import Generator
from pathlib import Path
from typing import Any, Protocol
from zoneinfo import ZoneInfo

import httpx
import pytest

from engine.config import get_settings
from engine.journal.backend import (
    FileChange,
    JournalDiverged,
    LocalCloneBackend,
    PushRolledBack,
    RollbackRefused,
)
from engine.journal.cas import CASConflict, JournalLockUnavailable, journal_lock
from engine.journal.graphql_backend import GRAPHQL_URL, GraphQLBackend
from engine.journal.message import build_message, new_idem_token
from engine.journal.paths import git_blob_sha
from engine.tests.conftest import git, second_clone, wire_origin
from engine.tests.fake_github import FakeGitHub

BACKEND_SRC = Path(__file__).resolve().parents[1] / "journal" / "backend.py"
LIVE_REPO_DEFAULT = "Vegant12/vinn-journal-contract"
LIVE_PAT_ENV = "JOURNAL_CONTRACT_GITHUB_PAT"
LIVE_REPO_ENV = "JOURNAL_CONTRACT_REPO"
MUTATION_PACE_SECONDS = 3.0  # spike MUTATION_PACE_SECONDS: secondary-rate-limit courtesy
REPLICA_LAG_SECONDS = 5.0
_JAKARTA = ZoneInfo("Asia/Jakarta")


@pytest.fixture(autouse=True)
def _stub_settings_env(monkeypatch: pytest.MonkeyPatch) -> Generator[None]:
    monkeypatch.setenv("IDX_EGRESS_LABEL", "test")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


class _FastLockSettings:
    journal_lock_timeout_seconds = 0.1
    journal_cas_max_attempts = 3


def msg(subject: str = "m") -> tuple[str, str]:
    """(message, idem token) with a fresh token -- GraphQLBackend refuses token-less messages."""
    token = new_idem_token()
    return build_message(subject, None, token), token


# --- origin views: how a test reads "what landed" without going through the backend under test ---


class OriginView(Protocol):
    def tip(self) -> str: ...
    def log(self) -> list[str]: ...  # "<oid> <headline>", newest first
    def file(self, path: str) -> bytes | None: ...
    def count_with(self, marker: str) -> int: ...
    def push_external(self, path: str, content: bytes) -> str: ...  # another writer
    def pace(self) -> None: ...  # call before every mutation
    def pin_next_commit_date(self, monkeypatch: pytest.MonkeyPatch, iso_utc: str) -> bool: ...


class LocalOriginView:
    def __init__(self, bare: Path, tmp: Path) -> None:
        self.bare = bare
        self._tmp = tmp
        self._n = 0

    def tip(self) -> str:
        return git(self.bare, "rev-parse", "main").strip()

    def log(self) -> list[str]:
        return git(self.bare, "log", "--format=%H %s", "main").splitlines()

    def file(self, path: str) -> bytes | None:
        proc = subprocess.run(
            ["git", "show", f"main:{path}"], cwd=self.bare, capture_output=True, check=False
        )
        return proc.stdout if proc.returncode == 0 else None

    def count_with(self, marker: str) -> int:
        out = git(self.bare, "log", "--format=%B%x1e", "main")
        return sum(1 for body in out.split("\x1e") if marker in body)

    def push_external(self, path: str, content: bytes) -> str:
        self._n += 1
        clone = second_clone(self.bare, self._tmp / f"ext{self._n}")
        (clone / path).parent.mkdir(parents=True, exist_ok=True)
        (clone / path).write_bytes(content)
        git(clone, "add", path)
        git(clone, "commit", "-qm", f"external {self._n}")
        git(clone, "push", "-q", "origin", "main")
        return git(clone, "rev-parse", "HEAD").strip()

    def pace(self) -> None:
        return None

    def pin_next_commit_date(self, monkeypatch: pytest.MonkeyPatch, iso_utc: str) -> bool:
        monkeypatch.setenv("GIT_COMMITTER_DATE", iso_utc)
        return True


class FakeOriginView:
    def __init__(self, fake: FakeGitHub) -> None:
        self.fake = fake

    def tip(self) -> str:
        return self.fake.branch_head

    def log(self) -> list[str]:
        return [
            f"{c.oid} {c.message.partition(chr(10))[0]}"
            for c in self.fake._walk(self.fake.branch_head)
        ]

    def file(self, path: str) -> bytes | None:
        return self.fake.commits[self.fake.branch_head].tree.get(path)

    def count_with(self, marker: str) -> int:
        return sum(1 for m in self.fake.history_messages() if marker in m)

    def push_external(self, path: str, content: bytes) -> str:
        return self.fake.push_external({path: content})

    def pace(self) -> None:
        return None

    def pin_next_commit_date(self, monkeypatch: pytest.MonkeyPatch, iso_utc: str) -> bool:
        self.fake.next_committed_date = iso_utc
        return True


_VIEW_LOG_QUERY = """
query ViewLog($owner: String!, $name: String!, $ref: String!, $n: Int!) {
  repository(owner: $owner, name: $name) {
    ref(qualifiedName: $ref) {
      target { oid ... on Commit { history(first: $n) { nodes { oid message } } } }
    }
  }
}
"""

_VIEW_FILE_QUERY = """
query ViewFile($owner: String!, $name: String!, $expr: String!) {
  repository(owner: $owner, name: $name) {
    object(expression: $expr) { ... on Blob { oid text isTruncated isBinary } }
  }
}
"""


class GitHubOriginView:
    """Reads the real repo with its OWN httpx client and plain GraphQL, never through the backend
    under test. Sleeps REPLICA_LAG_SECONDS before the first read after a write (replica lag)."""

    def __init__(self, repo: str, token: str, branch: str = "main") -> None:
        self.repo = repo
        self._owner, _, self._name = repo.partition("/")
        self._token = token
        self._branch = branch
        self._client = httpx.Client(timeout=httpx.Timeout(20.0))
        self._dirty = False
        self._external: GraphQLBackend | None = None

    def _q(self, query: str, variables: dict[str, Any]) -> dict[str, Any]:
        if self._dirty:
            time.sleep(REPLICA_LAG_SECONDS)
            self._dirty = False
        resp = self._client.post(
            GRAPHQL_URL,
            json={
                "query": query,
                "variables": {"owner": self._owner, "name": self._name, **variables},
            },
            headers={"Authorization": f"Bearer {self._token}", "User-Agent": "vinn-contract-view"},
        )
        resp.raise_for_status()
        payload = resp.json()
        assert not payload.get("errors"), "GitHub GraphQL error in OriginView"
        data: dict[str, Any] = payload["data"]
        return data

    def _history(self, n: int = 100) -> list[dict[str, str]]:
        data = self._q(_VIEW_LOG_QUERY, {"ref": f"refs/heads/{self._branch}", "n": n})
        nodes = data["repository"]["ref"]["target"]["history"]["nodes"]
        return [{"oid": str(x["oid"]), "message": str(x["message"])} for x in nodes]

    def tip(self) -> str:
        data = self._q(_VIEW_LOG_QUERY, {"ref": f"refs/heads/{self._branch}", "n": 1})
        return str(data["repository"]["ref"]["target"]["oid"])

    def log(self) -> list[str]:
        return [f"{n['oid']} {n['message'].partition(chr(10))[0]}" for n in self._history()]

    def file(self, path: str) -> bytes | None:
        data = self._q(_VIEW_FILE_QUERY, {"expr": f"refs/heads/{self._branch}:{path}"})
        obj = data["repository"]["object"]
        if not obj or "oid" not in obj:
            return None
        assert not obj["isTruncated"] and not obj["isBinary"]
        raw = str(obj["text"]).encode("utf-8")
        assert git_blob_sha(raw) == obj["oid"]
        return raw

    def count_with(self, marker: str) -> int:
        return sum(1 for n in self._history() if marker in n["message"])

    def push_external(self, path: str, content: bytes) -> str:
        if self._external is None:
            self._external = GraphQLBackend(
                token=self._token, repo=self.repo, branch=self._branch, client=httpx.Client()
            )
        self.pace()
        head = self._external.head()
        message, _ = msg("external")
        sha = self._external.commit(
            [FileChange(path, content)], expected_head=head, message=message
        )
        assert sha is not None
        self._dirty = True
        return sha

    def pace(self) -> None:
        time.sleep(MUTATION_PACE_SECONDS)
        self._dirty = True

    def pin_next_commit_date(self, monkeypatch: pytest.MonkeyPatch, iso_utc: str) -> bool:
        return False


def live_credentials() -> tuple[str, str]:
    token = os.environ.get(LIVE_PAT_ENV)
    if not token:
        pytest.skip(f"{LIVE_PAT_ENV} unset")
    repo = os.environ.get(LIVE_REPO_ENV, LIVE_REPO_DEFAULT)
    assert repo != "Vegant12/vinn", "live contract tests must never target the production repo"
    return token, repo


def _local_pair(scratch_repo: Path) -> tuple[LocalCloneBackend, LocalOriginView]:
    (scratch_repo / "a.txt").write_bytes(b"v1\n")
    git(scratch_repo, "add", "a.txt")
    git(scratch_repo, "commit", "-qm", "add a.txt")
    bare = wire_origin(scratch_repo)
    return LocalCloneBackend(scratch_repo), LocalOriginView(bare, scratch_repo.parent / "externals")


@pytest.fixture(params=["local", "fake", pytest.param("graphql", marks=pytest.mark.live)])
def backend_factory(
    request: pytest.FixtureRequest, tmp_path: Path
) -> tuple[Any, OriginView]:
    """(backend, view): view reads what actually landed on the origin. a.txt is seeded to v1."""
    if request.param == "local":
        scratch: Path = request.getfixturevalue("scratch_repo")
        return _local_pair(scratch)
    if request.param == "fake":
        fake = FakeGitHub(initial={"a.txt": b"v1\n"})
        backend = GraphQLBackend(
            token="test-token",
            repo=fake.repo,
            client=httpx.Client(transport=fake.transport()),
            sleep=lambda _s: None,
            resolve_delay_seconds=0.0,
        )
        return backend, FakeOriginView(fake)
    token, repo = live_credentials()
    live = GraphQLBackend(token=token, repo=repo, client=httpx.Client())
    view = GitHubOriginView(repo, token)
    head = live.head()
    if live.read_file("a.txt", at=head) != b"v1\n":
        view.pace()
        message, _ = msg("seed a.txt")
        live.commit([FileChange("a.txt", b"v1\n")], expected_head=head, message=message)
    return live, view


@pytest.fixture
def local(scratch_repo: Path) -> tuple[LocalCloneBackend, Path, Path]:
    """LocalCloneBackend-only fixture (L-tests): independent of the fake/graphql params."""
    backend, view = _local_pair(scratch_repo)
    return backend, backend.repo_root, view.bare


def _origin_tip(bare: Path) -> str:
    return git(bare, "rev-parse", "main").strip()


def _origin_log(bare: Path) -> list[str]:
    return git(bare, "log", "--format=%H %s", "main").splitlines()


def _head(repo: Path) -> str:
    return git(repo, "rev-parse", "HEAD").strip()


def _count(repo: Path) -> int:
    return len(git(repo, "log", "--format=%H").splitlines())


def _push_from_second(bare: Path, dest: Path, name: str = "other.txt", msg: str = "other") -> str:
    clone = second_clone(bare, dest)
    (clone / name).write_bytes(b"x\n")
    git(clone, "add", name)
    git(clone, "commit", "-qm", msg)
    git(clone, "push", "-q", "origin", "main")
    return git(clone, "rev-parse", "HEAD").strip()


def _install_reject_hook(bare: Path) -> Path:
    hook = bare / "hooks" / "pre-receive"
    hook.write_text("#!/bin/sh\necho rejected-by-test >&2\nexit 1\n", encoding="utf-8")
    hook.chmod(0o755)
    return hook


# --- contract tests (backend-agnostic: local, fake, graphql) ---


def test_c1_read_head_returns_head_and_blob(backend_factory: tuple[Any, OriginView]) -> None:
    backend, view = backend_factory
    head, blob = backend.read_head("a.txt")
    assert head == view.tip()
    assert len(head) == 40 and head == head.lower()
    assert blob == git_blob_sha(b"v1\n")


def test_c2_read_head_absent_path_is_none(backend_factory: tuple[Any, OriginView]) -> None:
    backend, _ = backend_factory
    head, blob = backend.read_head("missing.txt")
    assert len(head) == 40
    assert blob is None


def test_c3_commit_lands_on_origin(backend_factory: tuple[Any, OriginView]) -> None:
    backend, view = backend_factory
    head, _ = backend.read_head("a.txt")
    message, token = msg()
    view.pace()
    sha = backend.commit([FileChange("a.txt", b"v2\n")], expected_head=head, message=message)
    assert sha
    assert view.tip().startswith(sha)
    assert view.file("a.txt") == b"v2\n"
    assert view.count_with(token) == 1


def test_c4_identical_bytes_is_noop(backend_factory: tuple[Any, OriginView]) -> None:
    backend, view = backend_factory
    head, _ = backend.read_head("a.txt")
    before = len(view.log())
    message, token = msg()
    assert (
        backend.commit([FileChange("a.txt", b"v1\n")], expected_head=head, message=message) is None
    )
    assert len(view.log()) == before
    assert view.count_with(token) == 0


def test_c5_stale_expected_head_conflicts(backend_factory: tuple[Any, OriginView]) -> None:
    backend, view = backend_factory
    head, _blob = backend.read_head("a.txt")
    view.push_external("sneaky.txt", b"s\n")
    before = len(view.log())
    message, token = msg()
    view.pace()
    with pytest.raises(CASConflict):
        backend.commit([FileChange("a.txt", b"v2\n")], expected_head=head, message=message)
    assert view.file("a.txt") == b"v1\n"
    assert view.count_with(token) == 0
    assert len(view.log()) == before


def test_c6_delete_via_none_content(backend_factory: tuple[Any, OriginView]) -> None:
    backend, view = backend_factory
    head, _ = backend.read_head("a.txt")
    message, _token = msg("rm")
    view.pace()
    assert backend.commit([FileChange("a.txt", None)], expected_head=head, message=message)
    assert view.file("a.txt") is None


def test_c7_read_file_exact_bytes_or_none(backend_factory: tuple[Any, OriginView]) -> None:
    backend, _ = backend_factory
    head, _blob = backend.read_head("a.txt")
    assert backend.read_file("a.txt", at=head) == b"v1\n"
    assert backend.read_file("missing.txt", at=head) is None


@pytest.mark.parametrize("bad", ["/abs/path.txt", "../escape.txt", "a/../../b.txt", ".git/config"])
def test_c8_bad_paths_rejected_before_lock(
    backend_factory: tuple[Any, OriginView], bad: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    backend, view = backend_factory
    head, _blob = backend.read_head("a.txt")
    before = len(view.log())
    message, _token = msg()
    if isinstance(backend, LocalCloneBackend):
        monkeypatch.setattr("engine.journal.cas.get_settings", lambda: _FastLockSettings())
        # lock is held: only a pre-lock ValueError (not JournalLockUnavailable) is acceptable
        guard: contextlib.AbstractContextManager[object] = journal_lock(
            backend.repo_root, timeout=5.0
        )
    else:
        guard = contextlib.nullcontext()
    with guard, pytest.raises(ValueError):
        backend.commit([FileChange(bad, b"x")], expected_head=head, message=message)
    assert len(view.log()) == before


# --- LocalCloneBackend-specific ---


def test_l1_read_head_fast_forwards(
    local: tuple[LocalCloneBackend, Path, Path], tmp_path: Path
) -> None:
    backend, repo, bare = local
    new = _push_from_second(bare, tmp_path / "c2")
    head, _ = backend.read_head("a.txt")
    assert head == new
    assert _head(repo) == new


def test_l2_origin_moved_between_read_and_commit(
    local: tuple[LocalCloneBackend, Path, Path], tmp_path: Path
) -> None:
    backend, repo, bare = local
    head, _ = backend.read_head("a.txt")
    _push_from_second(bare, tmp_path / "c2")
    before = _count(repo)
    with pytest.raises(CASConflict, match="origin/main moved"):
        backend.commit([FileChange("a.txt", b"v2\n")], expected_head=head, message="m")
    assert _count(repo) == before
    assert _head(repo) == head


def test_l3_local_ahead_is_allowed(local: tuple[LocalCloneBackend, Path, Path]) -> None:
    backend, repo, bare = local
    (repo / "pre.txt").write_bytes(b"p\n")
    git(repo, "add", "pre.txt")
    git(repo, "commit", "-qm", "local-only")
    head, _ = backend.read_head("a.txt")
    assert backend.commit([FileChange("a.txt", b"v2\n")], expected_head=head, message="new")
    log = _origin_log(bare)
    assert any(line.endswith(" local-only") for line in log)
    assert any(line.endswith(" new") for line in log)


def test_l4_divergence_raises(
    local: tuple[LocalCloneBackend, Path, Path], tmp_path: Path
) -> None:
    backend, repo, bare = local
    (repo / "pre.txt").write_bytes(b"p\n")
    git(repo, "add", "pre.txt")
    git(repo, "commit", "-qm", "local-only")
    _push_from_second(bare, tmp_path / "c2")
    with pytest.raises(JournalDiverged, match="diverged"):
        backend.read_head("a.txt")


def test_l5_push_failure_rolls_back_mixed(local: tuple[LocalCloneBackend, Path, Path]) -> None:
    backend, repo, bare = local
    head, _ = backend.read_head("a.txt")
    tip = _origin_tip(bare)
    _install_reject_hook(bare)
    with pytest.raises(PushRolledBack):
        backend.commit([FileChange("a.txt", b"v2\n")], expected_head=head, message="m")
    assert _head(repo) == head
    subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=repo, check=True)
    assert (repo / "a.txt").read_bytes() == b"v2\n"
    assert _origin_tip(bare) == tip


def test_l6_retry_after_rollback(local: tuple[LocalCloneBackend, Path, Path]) -> None:
    backend, _repo, bare = local
    head, _ = backend.read_head("a.txt")
    hook = _install_reject_hook(bare)
    with pytest.raises(PushRolledBack):
        backend.commit([FileChange("a.txt", b"v2\n")], expected_head=head, message="retry-me")
    hook.unlink()
    head, _ = backend.read_head("a.txt")
    assert backend.commit([FileChange("a.txt", b"v2\n")], expected_head=head, message="retry-me")
    assert sum(1 for line in _origin_log(bare) if line.endswith(" retry-me")) == 1


def test_l7_lost_response_keeps_commit(
    local: tuple[LocalCloneBackend, Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    backend, repo, bare = local
    head, _ = backend.read_head("a.txt")
    real_push = backend._push

    def lost(full_sha: str) -> None:
        real_push(full_sha)
        raise subprocess.CalledProcessError(1, ["git", "push"], stderr="simulated lost response")

    monkeypatch.setattr(backend, "_push", lost)
    sha = backend.commit([FileChange("a.txt", b"v2\n")], expected_head=head, message="kept")
    assert sha
    assert _head(repo) != head
    assert sum(1 for line in _origin_log(bare) if line.endswith(" kept")) == 1


def test_l8_rollback_refused_when_head_moved(
    local: tuple[LocalCloneBackend, Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    backend, repo, _bare = local
    head, _ = backend.read_head("a.txt")

    def racing(full_sha: str) -> None:
        git(repo, "commit", "-q", "--allow-empty", "-m", "on-top")
        raise subprocess.CalledProcessError(1, ["git", "push"], stderr="boom")

    monkeypatch.setattr(backend, "_push", racing)
    with pytest.raises(RollbackRefused):
        backend.commit([FileChange("a.txt", b"v2\n")], expected_head=head, message="m")
    assert git(repo, "log", "-1", "--format=%s").strip() == "on-top"


def test_l9_lock_held_refuses(
    local: tuple[LocalCloneBackend, Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    backend, repo, _bare = local
    head, _ = backend.read_head("a.txt")
    monkeypatch.setattr("engine.journal.cas.get_settings", lambda: _FastLockSettings())
    before = _count(repo)
    with journal_lock(repo, timeout=5.0):
        with pytest.raises(JournalLockUnavailable):
            backend.read_head("a.txt")
        with pytest.raises(JournalLockUnavailable):
            backend.commit([FileChange("a.txt", b"v2\n")], expected_head=head, message="m")
    assert _count(repo) == before


def test_l10_commits_only_its_own_paths(local: tuple[LocalCloneBackend, Path, Path]) -> None:
    backend, repo, _bare = local
    (repo / "other.txt").write_bytes(b"staged\n")
    git(repo, "add", "other.txt")
    head, _ = backend.read_head("a.txt")
    backend.commit([FileChange("a.txt", b"v2\n")], expected_head=head, message="m")
    assert git(repo, "show", "--name-only", "--format=", "HEAD").split() == ["a.txt"]
    assert git(repo, "diff", "--cached", "--name-only").split() == ["other.txt"]


def test_l11_no_network_under_lock_and_no_new_filelock() -> None:
    src = BACKEND_SRC.read_text(encoding="utf-8")
    assert "FileLock(" not in src
    lines = src.splitlines()
    for i, line in enumerate(lines):
        if "with journal_lock(" not in line or line.lstrip().startswith(("#", '"', "`")):
            continue
        indent = len(line) - len(line.lstrip())
        for body in lines[i + 1 :]:
            if body.strip() and len(body) - len(body.lstrip()) <= indent:
                break
            if body.lstrip().startswith("#"):
                continue
            for banned in ('"fetch"', '"push"', "_fetch(", "_push("):
                assert banned not in body, f"{banned} under journal_lock: {body.strip()}"


def test_l12_restore_on_rollback_restores_worktree(
    local: tuple[LocalCloneBackend, Path, Path]
) -> None:
    backend, repo, bare = local
    (repo / "keep.txt").write_bytes(b"k1\n")
    git(repo, "add", "keep.txt")
    git(repo, "commit", "-qm", "add keep")
    git(repo, "push", "-q", "origin", "main")
    head, _ = backend.read_head("a.txt")
    (repo / "keep.txt").write_bytes(b"k2-uncommitted\n")
    _install_reject_hook(bare)
    with pytest.raises(PushRolledBack):
        backend.commit(
            [FileChange("a.txt", b"v2\n"), FileChange("brand-new.txt", b"n\n")],
            expected_head=head,
            message="m",
            restore_on_rollback=True,
        )
    assert _head(repo) == head
    assert (repo / "a.txt").read_bytes() == b"v1\n"
    assert not (repo / "brand-new.txt").exists()
    assert (repo / "keep.txt").read_bytes() == b"k2-uncommitted\n"
    status = git(repo, "status", "--porcelain", "--untracked-files=no").splitlines()
    assert status == [" M keep.txt"]


# --- Phase 16 read contract (R1-R8) ---


def test_r1_head_does_not_fetch(
    local: tuple[LocalCloneBackend, Path, Path], tmp_path: Path
) -> None:
    backend, repo, bare = local
    before = backend.head()
    new = _push_from_second(bare, tmp_path / "c2")
    assert backend.head() == before == _head(repo)
    assert len(before) == 40 and before == before.lower()
    head, _ = backend.read_head("a.txt")  # fetch + ff
    assert head == new
    assert backend.head() == new


def test_r2_reads_ignore_lock(local: tuple[LocalCloneBackend, Path, Path]) -> None:
    backend, repo, _bare = local
    head = backend.head()
    with journal_lock(repo, timeout=0.1):
        assert backend.head() == head
        assert backend.list_dir("nope", at=head) is None
        assert backend.read_file("a.txt", at=head) == b"v1\n"
        assert backend.last_commit_date("a.txt", at=head) is not None


def test_r3_read_files_batch(backend_factory: tuple[Any, OriginView]) -> None:
    backend, _ = backend_factory
    head = backend.head()
    assert backend.read_files(["a.txt", "missing.txt"], at=head) == {
        "a.txt": b"v1\n",
        "missing.txt": None,
    }


def test_r4_list_dir_blobs_only(backend_factory: tuple[Any, OriginView]) -> None:
    backend, view = backend_factory
    head = backend.head()
    message, _token = msg("positions")
    view.pace()
    backend.commit(
        [
            FileChange("contract/r4/BBCA.md", b"b\n"),
            FileChange("contract/r4/AAAA.md", b"a\n"),
            FileChange("contract/r4/sub/x.md", b"x\n"),
        ],
        expected_head=head,
        message=message,
    )  # None on the second and later live runs (identical bytes): the tree is idempotent
    head = backend.head()
    assert backend.list_dir("contract/r4", at=head) == ["AAAA.md", "BBCA.md"]
    assert backend.list_dir("contract/nope", at=head) is None
    assert backend.list_dir("a.txt", at=head) is None  # a file, not a tree


def test_r5_list_dir_committed_only(local: tuple[LocalCloneBackend, Path, Path]) -> None:
    backend, repo, _bare = local
    (repo / "positions").mkdir()
    (repo / "positions" / "OLD.md").write_bytes(b"o\n")
    git(repo, "add", "positions")
    git(repo, "commit", "-qm", "old")
    (repo / "positions" / "NEW.md").write_bytes(b"n\n")  # untracked: invisible (D-10)
    assert backend.list_dir("positions", at=backend.head()) == ["OLD.md"]


def test_r6_last_commit_date_jakarta(
    backend_factory: tuple[Any, OriginView], monkeypatch: pytest.MonkeyPatch
) -> None:
    backend, view = backend_factory
    head = backend.head()
    pinned = view.pin_next_commit_date(monkeypatch, "2026-09-29T20:30:00+00:00")
    message, _token = msg("dated")
    view.pace()
    lo = dt.datetime.now(_JAKARTA).date()
    backend.commit(
        [FileChange("contract/dated.txt", os.urandom(8).hex().encode() + b"\n")],
        expected_head=head,
        message=message,
    )
    hi = dt.datetime.now(_JAKARTA).date()
    head = backend.head()
    got = backend.last_commit_date("contract/dated.txt", at=head)
    if pinned:
        assert got == dt.date(2026, 9, 30)  # 20:30 UTC is 03:30 next day in Jakarta
    else:
        assert got in {lo, hi}
    assert backend.last_commit_date("never-touched.txt", at=head) is None


@pytest.mark.parametrize("bad", ["../x", "/abs", ".git/config"])
def test_r7_read_paths_validated(backend_factory: tuple[Any, OriginView], bad: str) -> None:
    backend, _ = backend_factory
    head = backend.head()
    with pytest.raises(ValueError, match="illegal journal path"):
        backend.list_dir(bad, at=head)
    with pytest.raises(ValueError, match="illegal journal path"):
        backend.read_file(bad, at=head)
    with pytest.raises(ValueError, match="illegal journal path"):
        backend.read_files([bad], at=head)
    with pytest.raises(ValueError, match="illegal journal path"):
        backend.last_commit_date(bad, at=head)


def test_r8_last_commit_oid(backend_factory: tuple[Any, OriginView]) -> None:
    backend, view = backend_factory
    assert backend.last_commit_oid is None
    head, _ = backend.read_head("a.txt")
    message, _token = msg()
    view.pace()
    assert backend.commit([FileChange("a.txt", b"v2\n")], expected_head=head, message=message)
    assert backend.last_commit_oid == view.tip()
    assert backend.last_commit_oid is not None and len(backend.last_commit_oid) == 40
    head, _ = backend.read_head("a.txt")
    message, _token = msg()
    again = backend.commit([FileChange("a.txt", b"v2\n")], expected_head=head, message=message)
    assert again is None
    assert backend.last_commit_oid is None


def test_l_dirty_paths(local: tuple[LocalCloneBackend, Path, Path]) -> None:
    backend, repo, _bare = local
    (repo / "positions").mkdir()
    (repo / "positions" / "BBCA.md").write_bytes(b"b\n")
    git(repo, "add", "positions")
    git(repo, "commit", "-qm", "pos")
    paths = ["positions/BBCA.md", "a.txt"]
    assert backend.dirty_paths(paths) == []
    (repo / "positions" / "BBCA.md").write_bytes(b"edited\n")
    assert backend.dirty_paths(paths) == ["positions/BBCA.md"]
    git(repo, "add", "positions/BBCA.md")  # staged still counts
    assert backend.dirty_paths(paths) == ["positions/BBCA.md"]
    (repo / "untracked.md").write_bytes(b"u\n")
    assert backend.dirty_paths([*paths, "untracked.md"]) == ["positions/BBCA.md", "untracked.md"]
