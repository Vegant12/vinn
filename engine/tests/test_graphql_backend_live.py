"""JRNL-11/JRNL-12 -- GraphQLBackend proofs on the REAL GitHub API (Pitfall 4 item 5).

Opt-in: `--run-live` plus JOURNAL_CONTRACT_GITHUB_PAT. Targets JOURNAL_CONTRACT_REPO (default
Vegant12/vinn-journal-contract, the private scratch repo) and refuses the production repo. Without
the flag every test here is skipped and the default suite stays offline.

    JOURNAL_CONTRACT_GITHUB_PAT=<scratch PAT> uv run pytest \\
        engine/tests/test_journal_backend.py engine/tests/test_graphql_backend_live.py --run-live -q

Every mutation is paced at 3.0 s except the two deliberately racing writers (T-16-40).
"""
from __future__ import annotations

import os
import threading
import time
from collections.abc import Iterator

import httpx
import pytest

from engine.journal.backend import FileChange
from engine.journal.cas import CASConflict
from engine.journal.graphql_backend import GraphQLBackend
from engine.journal.paths import git_blob_sha
from engine.tests.test_journal_backend import (
    REPLICA_LAG_SECONDS,
    GitHubOriginView,
    live_credentials,
    msg,
)

pytestmark = pytest.mark.live

MAX_RACE_ROUNDS = 3
RACE_ROUND_GAP_SECONDS = 30.0


class _Transport(httpx.BaseTransport):
    """Forwards to the real transport, counts mutations; can drop the first mutation response."""

    def __init__(self, *, drop_first_mutation: bool = False) -> None:
        self._inner = httpx.HTTPTransport()
        self._drop = drop_first_mutation
        self.mutations = 0
        self.dropped = 0

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        is_mutation = b"mutation JournalCommit" in request.content
        response = self._inner.handle_request(request)
        if is_mutation:
            self.mutations += 1
            if self._drop and self.dropped == 0:
                response.read()  # the server DID process it; the caller just never hears
                response.close()
                self.dropped += 1
                raise httpx.ReadTimeout("dropped by test", request=request)
        return response

    def close(self) -> None:
        self._inner.close()


def _backend(token: str, repo: str, transport: httpx.BaseTransport | None = None) -> GraphQLBackend:
    client = httpx.Client(transport=transport) if transport else httpx.Client()
    return GraphQLBackend(token=token, repo=repo, client=client)


def _race_commit(
    barrier: threading.Barrier,
    results: dict[str, object],
    name: str,
    backend: GraphQLBackend,
    expected: str,
    message: str,
    payload: bytes,
) -> None:
    barrier.wait()
    try:
        results[name] = backend.commit(
            [FileChange("race/r.txt", payload)], expected_head=expected, message=message
        )
    except Exception as exc:  # noqa: BLE001 - the outcome is the assertion
        results[name] = exc


@pytest.fixture
def creds() -> tuple[str, str]:
    return live_credentials()


@pytest.fixture
def view(creds: tuple[str, str]) -> Iterator[GitHubOriginView]:
    token, repo = creds
    yield GitHubOriginView(repo, token)


def test_live_two_writer_race(creds: tuple[str, str], view: GitHubOriginView) -> None:
    token, repo = creds
    backend_a = _backend(token, repo)
    backend_b = _backend(token, repo)
    for round_no in range(1, MAX_RACE_ROUNDS + 1):
        view.pace()
        expected = backend_a.head()
        msg_a, tok_a = msg("race A")
        msg_b, tok_b = msg("race B")
        barrier = threading.Barrier(2)
        results: dict[str, object] = {}

        threads = [
            threading.Thread(
                target=_race_commit,
                args=(barrier, results, "a", backend_a, expected, msg_a,
                      f"A round {round_no} {tok_a}\n".encode()),
            ),
            threading.Thread(
                target=_race_commit,
                args=(barrier, results, "b", backend_b, expected, msg_b,
                      f"B round {round_no} {tok_b}\n".encode()),
            ),
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        winners = {k: v for k, v in results.items() if isinstance(v, str)}
        losers = {k: v for k, v in results.items() if isinstance(v, CASConflict)}
        if len(winners) == 1 and len(losers) == 1:
            (win_name, sha), (lose_name, exc) = next(iter(winners.items())), next(
                iter(losers.items())
            )
            assert f"HEAD moved: expected {expected}" in str(exc)
            tokens = {"a": tok_a, "b": tok_b}
            time.sleep(REPLICA_LAG_SECONDS)
            assert view.count_with(tokens[win_name]) == 1
            assert view.count_with(tokens[lose_name]) == 0
            print(f"RACE round={round_no} winner={win_name} sha={sha} expected={expected[:7]}")
            return
        print(f"RACE round={round_no} undecided: {results!r}")
        time.sleep(RACE_ROUND_GAP_SECONDS)
    pytest.fail(f"no single-winner outcome in {MAX_RACE_ROUNDS} rounds")


def test_live_lost_response_resolves_once(creds: tuple[str, str], view: GitHubOriginView) -> None:
    token, repo = creds
    transport = _Transport(drop_first_mutation=True)
    backend = _backend(token, repo, transport)
    head = backend.head()
    message, idem = msg("lost response")
    view.pace()
    sha = backend.commit(
        [FileChange("lost/l.txt", f"lost {idem}\n".encode())], expected_head=head, message=message
    )
    assert sha is not None
    assert transport.dropped == 1
    assert transport.mutations == 1, "the landed commit must be found, not resent"
    assert view.count_with(idem) == 1
    print(f"LOST sha={sha} idem_count=1 mutations={transport.mutations}")


def test_live_blob_parity(creds: tuple[str, str], view: GitHubOriginView) -> None:
    token, repo = creds
    backend = _backend(token, repo)
    data = "Rp 1.000 — ü\n".encode() + b"line\n"
    local_oid = git_blob_sha(data)
    head = backend.head()
    message, _idem = msg("blob parity")
    view.pace()
    # None on re-runs: identical bytes are pre-diffed away, which is itself the contract
    backend.commit([FileChange("parity/p.md", data)], expected_head=head, message=message)
    time.sleep(REPLICA_LAG_SECONDS)
    _head, remote_oid = backend.read_head("parity/p.md")
    assert remote_oid == local_oid
    assert view.file("parity/p.md") == data
    print(f"PARITY local={local_oid} remote={remote_oid}")


def test_live_multi_file_single_mutation(creds: tuple[str, str], view: GitHubOriginView) -> None:
    token, repo = creds
    transport = _Transport()
    backend = _backend(token, repo, transport)
    head = backend.head()
    message, idem = msg("multi file")
    old_pos = backend.read_file("positions/AAAA.md", at=head) or b""
    old_ledger = backend.read_file("ledger/predictions.jsonl", at=head) or b""
    new_pos = old_pos + f"edited {idem}\n".encode()
    new_ledger = old_ledger + f'{{"idem": "{idem}"}}\n'.encode()
    before = len(view.log())
    mutations_before = transport.mutations
    view.pace()
    sha = backend.commit(
        [
            FileChange("positions/AAAA.md", new_pos),
            FileChange("ledger/predictions.jsonl", new_ledger),
        ],
        expected_head=head,
        message=message,
    )
    assert sha is not None
    assert transport.mutations - mutations_before == 1
    time.sleep(REPLICA_LAG_SECONDS)
    assert len(view.log()) == before + 1
    assert view.tip().startswith(sha)
    assert view.file("positions/AAAA.md") == new_pos
    assert view.file("ledger/predictions.jsonl") == new_ledger
    print(f"MULTI sha={sha} mutations=1 files=2")


def test_live_stale_after_external_commit(creds: tuple[str, str], view: GitHubOriginView) -> None:
    token, repo = creds
    backend = _backend(token, repo)
    head = backend.head()
    view.push_external("stale/external.txt", f"ext {os.urandom(4).hex()}\n".encode())
    time.sleep(REPLICA_LAG_SECONDS)
    before = len(view.log())
    message, idem = msg("stale")
    view.pace()
    with pytest.raises(CASConflict, match="HEAD moved"):
        backend.commit(
            [FileChange("stale/s.txt", f"s {idem}\n".encode())], expected_head=head, message=message
        )
    time.sleep(REPLICA_LAG_SECONDS)
    assert view.count_with(idem) == 0
    assert len(view.log()) == before
