"""JRNL-11 -- GraphQLBackend unit tests against the in-memory FakeGitHub.

These are offline logic tests. The real-API proof (and the check that the fake does not drift from
GitHub) is the live contract test in 16-08.
"""
from __future__ import annotations

import datetime as dt
import json
from typing import Any

import httpx
import pytest

from engine.config import Settings
from engine.journal.backend import BackendUnavailable, CASConflict, FileChange
from engine.journal.graphql_backend import (
    RESOLVE_DELAY_SECONDS,
    AmbiguousCommitOutcome,
    GraphQLBackend,
    GraphQLCommitError,
    classify_graphql_error,
    classify_outcome,
    count_idem,
    redact,
)
from engine.journal.message import build_message, new_idem_token
from engine.journal.paths import git_blob_sha
from engine.tests.fake_github import FakeGitHub

TOKEN = "ghp_TESTSECRET"
REPO = "Vegant12/fake"

POS_A = b"---\nticker: AAAA\n---\nthesis a\n"
POS_B = b"---\nticker: BBBB\n---\nthesis b\n"
LEDGER = b'{"id": 1}\n'


def make(
    initial: dict[str, bytes] | None = None,
) -> tuple[GraphQLBackend, FakeGitHub, list[float]]:
    fake = FakeGitHub(
        REPO,
        initial
        if initial is not None
        else {"positions/AAAA.md": POS_A, "positions/BBBB.md": POS_B},
        token=TOKEN,
    )
    sleeps: list[float] = []
    backend = GraphQLBackend(
        token=TOKEN,
        repo=REPO,
        client=httpx.Client(transport=fake.transport()),
        sleep=sleeps.append,
    )
    return backend, fake, sleeps


def msg(subject: str = "update", body: str | None = None) -> tuple[str, str]:
    idem = new_idem_token()
    return build_message(subject, body, idem), idem


# ---------------------------------------------------------------- reads


def test_head_returns_branch_head() -> None:
    backend, fake, _ = make()
    assert backend.head() == fake.branch_head


def test_head_401_is_backend_unavailable_without_token() -> None:
    backend, fake, _ = make()
    fake.status_for_all = 401
    with pytest.raises(BackendUnavailable) as ei:
        backend.head()
    assert "401" in str(ei.value)
    assert TOKEN not in str(ei.value)


def test_read_head_one_query_present_and_absent() -> None:
    backend, fake, _ = make()
    head, blob = backend.read_head("positions/AAAA.md")
    assert (head, blob) == (fake.branch_head, git_blob_sha(POS_A))
    assert fake.query_log == ["JournalReadHead"]
    head2, blob2 = backend.read_head("briefs/2026-10-01.md")
    assert head2 == fake.branch_head and blob2 is None


def test_read_file_exact_bytes_and_absent() -> None:
    backend, fake, _ = make({"a.txt": b"line1\r\nline2 Rp 1.000\r\n", "u.md": "café\n".encode()})
    at = fake.branch_head
    assert backend.read_file("a.txt", at=at) == b"line1\r\nline2 Rp 1.000\r\n"
    assert backend.read_file("u.md", at=at) == "café\n".encode()
    assert backend.read_file("nope.md", at=at) is None
    assert fake.rest_requests == []


def test_read_file_truncated_uses_rest_fallback() -> None:
    big = b"x" * 5000
    backend, fake, _ = make({"big.md": big})
    fake.truncate_over_bytes = 1000
    assert backend.read_file("big.md", at=fake.branch_head) == big
    assert len(fake.rest_requests) == 1


def test_read_file_binary_uses_rest_fallback() -> None:
    raw = b"\xff\xfe\x00binary"
    backend, fake, _ = make({"b.bin": raw})
    assert backend.read_file("b.bin", at=fake.branch_head) == raw
    assert len(fake.rest_requests) == 1


def test_read_file_hash_mismatch_after_rest_raises() -> None:
    backend, fake, _ = make({"big.md": b"y" * 3000})
    fake.truncate_over_bytes = 100
    original = fake._rest

    def corrupt(request: httpx.Request) -> httpx.Response:
        resp = original(request)
        return httpx.Response(200, content=resp.content + b"!")

    fake._rest = corrupt  # type: ignore[method-assign]
    with pytest.raises(BackendUnavailable, match="hash mismatch"):
        backend.read_file("big.md", at=fake.branch_head)


def test_read_files_one_aliased_query() -> None:
    backend, fake, _ = make()
    out = backend.read_files(
        ["positions/AAAA.md", "positions/BBBB.md", "positions/ZZZZ.md"], at=fake.branch_head
    )
    assert out == {
        "positions/AAAA.md": POS_A,
        "positions/BBBB.md": POS_B,
        "positions/ZZZZ.md": None,
    }
    assert fake.query_log == ["JournalReadFiles"]


def test_read_files_chunks_over_fifty() -> None:
    files = {f"d/{i:03d}.md": f"v{i}\n".encode() for i in range(120)}
    backend, fake, _ = make(files)
    out = backend.read_files(list(files), at=fake.branch_head)
    assert out == files
    assert fake.query_log.count("JournalReadFiles") == 3


def test_list_dir_sorted_blobs_only() -> None:
    backend, fake, _ = make(
        {"positions/B.md": b"b", "positions/A.md": b"a", "positions/sub/C.md": b"c"}
    )
    at = fake.branch_head
    assert backend.list_dir("positions", at=at) == ["A.md", "B.md"]
    assert backend.list_dir("nodir", at=at) is None
    assert backend.list_dir("positions/A.md", at=at) is None


def test_last_commit_date_converted_to_jakarta() -> None:
    backend, fake, _ = make({"policy/IPS.md": b"v1"})
    fake.next_committed_date = "2026-09-29T20:30:00Z"
    fake.push_external({"policy/IPS.md": b"v2"})
    assert backend.last_commit_date("policy/IPS.md", at=fake.branch_head) == dt.date(2026, 9, 30)
    assert backend.last_commit_date("never.md", at=fake.branch_head) is None


def test_reads_validate_path_before_any_request() -> None:
    backend, fake, _ = make()
    for call in (
        lambda: backend.read_file("../x", at=fake.branch_head),
        lambda: backend.read_head("../x"),
        lambda: backend.list_dir("../x", at=fake.branch_head),
        lambda: backend.last_commit_date("../x", at=fake.branch_head),
    ):
        with pytest.raises(ValueError):
            call()
    assert fake.query_log == []


def test_paths_travel_only_in_variables() -> None:
    backend, fake, _ = make()
    backend.read_files(["positions/AAAA.md"], at=fake.branch_head)
    backend.read_head("positions/AAAA.md")
    backend.list_dir("positions", at=fake.branch_head)
    backend.last_commit_date("positions/AAAA.md", at=fake.branch_head)
    assert fake.request_bodies
    for body in fake.request_bodies:
        assert "variables" in body
        assert "positions" not in body["query"]
        assert "AAAA" not in body["query"]


def test_probe_reports_without_mutating() -> None:
    backend, fake, _ = make()
    probe = backend.probe()
    assert probe.viewer_login == "fake-user"
    assert probe.viewer_permission == "ADMIN"
    assert probe.head == fake.branch_head
    assert probe.rate_remaining is not None
    assert probe.token_expires_at == "2027-09-29 17:00:00 UTC"
    assert probe.error is None
    assert fake.mutation_count == 0


def test_probe_401_sets_error_and_does_not_raise() -> None:
    backend, fake, _ = make()
    fake.status_for_all = 401
    probe = backend.probe()
    assert probe.error is not None and "401" in probe.error
    assert TOKEN not in probe.error


def test_read_rate_limit_backs_off_then_exhausts() -> None:
    backend, fake, sleeps = make()
    fake.rate_limit_op = None
    fake.rate_limit_next = 2
    assert backend.head() == fake.branch_head
    assert sleeps == [1.0, 1.0]
    fake.rate_limit_next = 10
    with pytest.raises(BackendUnavailable, match="rate limit exhausted"):
        backend.head()


def test_from_settings_requires_token_and_uses_repo_branch() -> None:
    no_token = Settings(_env_file=None, egress_label="t")  # type: ignore[call-arg]
    with pytest.raises(ValueError, match="IDX_GITHUB_TOKEN"):
        GraphQLBackend.from_settings(no_token)
    fake = FakeGitHub("o/r", {"a": b"1"}, token="tok", branch="trunk")
    settings = Settings(  # type: ignore[call-arg]
        _env_file=None,
        egress_label="t",
        github_token="tok",  # type: ignore[arg-type]
        journal_github_repo="o/r",
        journal_github_branch="trunk",
    )
    backend = GraphQLBackend.from_settings(
        settings, client=httpx.Client(transport=fake.transport())
    )
    assert backend.head() == fake.branch_head


def test_bad_repo_rejected() -> None:
    with pytest.raises(ValueError):
        GraphQLBackend(token="t", repo="no-slash")


def test_redact_nested_and_repr() -> None:
    value = {"a": [f"x {TOKEN} y", {"b": (TOKEN,)}], "n": 3}
    out = redact(value, TOKEN)
    assert TOKEN not in json.dumps(out)
    assert out == {"a": ["x ***REDACTED*** y", {"b": ("***REDACTED***",)}], "n": 3}
    assert redact("abc", "") == "abc"
    backend, _, _ = make()
    assert TOKEN not in repr(backend)


# ---------------------------------------------------------------- classifiers

REAL_STALE = [
    {
        "type": "FORBIDDEN",
        "message": "is at 609afa4972860502ef241e390a19784395aa47ac but expected "
        "4b4ad11a361916004cc2ce66d3ef034457ca7de2",
    }
]


def _resp(
    status: int, payload: Any = None, headers: dict[str, str] | None = None
) -> httpx.Response:
    return httpx.Response(status, json=payload if payload is not None else {}, headers=headers)


def test_classify_graphql_error_cases() -> None:
    assert classify_graphql_error(REAL_STALE) == "stale_head"
    assert classify_graphql_error(
        [
            {
                "type": "RATE_LIMITED",
                "message": "secondary rate limit ... is at aaaaaaa but expected bbbbbbb",
            }
        ]
    ) == "rate_limited"
    assert classify_graphql_error(
        [{"type": "NOT_FOUND", "message": "Could not resolve to a Repository"}]
    ) == "other"
    assert (
        classify_graphql_error([{"message": "Expected branch head abc but got def"}])
        == "stale_head"
    )


def test_classify_outcome_cases() -> None:
    req = httpx.Request("POST", "https://x")
    assert classify_outcome(httpx.ReadTimeout("t", request=req), None) == "ambiguous"
    assert classify_outcome(httpx.ConnectError("c", request=req), None) == "ambiguous"
    assert classify_outcome(None, _resp(401)) == "auth_error"
    assert classify_outcome(None, _resp(403, {"message": "Resource not accessible"})) == "error"
    assert classify_outcome(None, _resp(403, {}, {"retry-after": "3"})) == "rate_limited"
    assert classify_outcome(None, _resp(403, {}, {"x-ratelimit-remaining": "0"})) == "rate_limited"
    assert classify_outcome(None, _resp(429)) == "rate_limited"
    assert classify_outcome(None, _resp(502)) == "ambiguous"
    ok = {"data": {"createCommitOnBranch": {"commit": {"oid": "a" * 40}}}}
    assert classify_outcome(None, _resp(200, ok)) == "committed"
    assert classify_outcome(None, _resp(200, {"errors": REAL_STALE})) == "rejected"
    boom = {"errors": [{"type": "X", "message": "boom"}]}
    assert classify_outcome(None, _resp(200, boom)) == "error"
    assert classify_outcome(None, None) == "error"
    unavailable = {"errors": [{"type": "SERVICE_UNAVAILABLE", "message": "Something went wrong"}]}
    assert classify_outcome(None, _resp(200, unavailable)) == "ambiguous"


def test_count_idem_uses_message_and_stop_at() -> None:
    idem = new_idem_token()
    long_headline = "x" * 200 + f" [idem:{idem}]"
    nodes = [
        {"oid": "n3", "message": long_headline},
        {"oid": "head", "message": "base"},
        {"oid": "n1", "message": f"old [idem:{idem}]"},
    ]
    assert count_idem(nodes, idem) == 2
    assert count_idem(nodes, idem, stop_at="head") == 1


# ---------------------------------------------------------------- commit


def _two_files() -> list[FileChange]:
    return [
        FileChange("positions/AAAA.md", b"new a\n"),
        FileChange("ledger/predictions.jsonl", LEDGER),
    ]


def test_single_mutation_multi_file() -> None:
    backend, fake, _ = make()
    head = fake.branch_head
    message, idem = msg("update AAAA", "Why: because\n")
    out = backend.commit(_two_files(), expected_head=head, message=message)
    assert fake.mutation_count == 1
    assert fake.query_log.count("JournalCommit") == 1
    tree = fake.commits[fake.branch_head].tree
    assert tree["positions/AAAA.md"] == b"new a\n" and tree["ledger/predictions.jsonl"] == LEDGER
    assert out == fake.branch_head[:7]
    assert backend.last_commit_oid == fake.branch_head
    mutation = next(b for b in fake.request_bodies if "JournalCommit" in b["query"])
    inp = mutation["variables"]["input"]
    assert inp["expectedHeadOid"] == head
    assert inp["message"]["headline"] == f"update AAAA [idem:{idem}]"
    assert inp["message"]["body"] == "Why: because\n"
    assert len(inp["fileChanges"]["additions"]) == 2


def test_deletion_in_commit() -> None:
    backend, fake, _ = make()
    message, _ = msg("drop")
    backend.commit(
        [FileChange("positions/BBBB.md", None)], expected_head=fake.branch_head, message=message
    )
    assert "positions/BBBB.md" not in fake.commits[fake.branch_head].tree


def test_commit_message_without_token_rejected_before_request() -> None:
    backend, fake, _ = make()
    with pytest.raises(ValueError):
        backend.commit(_two_files(), expected_head=fake.branch_head, message="no token here")
    assert fake.query_log == []


def test_commit_empty_and_illegal_path() -> None:
    backend, fake, _ = make()
    message, _ = msg()
    with pytest.raises(ValueError, match="at least one FileChange"):
        backend.commit([], expected_head=fake.branch_head, message=message)
    with pytest.raises(ValueError, match="illegal journal path"):
        backend.commit(
            [FileChange("../evil", b"x")], expected_head=fake.branch_head, message=message
        )
    assert fake.query_log == []


def test_stale_head_raises_cas_conflict() -> None:
    backend, fake, sleeps = make()
    old = fake.branch_head
    actual = fake.push_external({"other.md": b"x"})
    message, _ = msg()
    with pytest.raises(CASConflict, match=f"HEAD moved: expected {old}, now {actual}"):
        backend.commit(_two_files(), expected_head=old, message=message)
    assert fake.mutation_count == 0  # stale rejected, nothing landed
    assert fake.query_log.count("JournalCommit") == 1  # no auto-retry
    assert sleeps == []


def test_noop_sends_no_mutation() -> None:
    backend, fake, _ = make()
    message, _ = msg()
    out = backend.commit(
        [FileChange("positions/AAAA.md", POS_A), FileChange("absent.md", None)],
        expected_head=fake.branch_head,
        message=message,
    )
    assert out is None
    assert fake.mutation_count == 0 and "JournalCommit" not in fake.query_log
    assert backend.last_commit_oid is None


def test_noop_filter_keeps_only_real_changes() -> None:
    backend, fake, _ = make()
    message, _ = msg()
    backend.commit(
        [FileChange("positions/AAAA.md", POS_A), FileChange("positions/BBBB.md", b"changed\n")],
        expected_head=fake.branch_head,
        message=message,
    )
    mutation = next(b for b in fake.request_bodies if "JournalCommit" in b["query"])
    paths = [a["path"] for a in mutation["variables"]["input"]["fileChanges"]["additions"]]
    assert paths == ["positions/BBBB.md"]


def test_ambiguous_landed_resolves_without_second_mutation() -> None:
    backend, fake, sleeps = make()
    fake.drop_next_mutation_response = True
    message, _ = msg()
    out = backend.commit(_two_files(), expected_head=fake.branch_head, message=message)
    assert fake.mutation_count == 1
    assert out == fake.branch_head[:7]
    assert backend.last_commit_oid == fake.branch_head
    assert sleeps == [RESOLVE_DELAY_SECONDS]
    assert fake.query_log.count("JournalHistory") == 2


def test_ambiguous_not_landed_retries_once() -> None:
    backend, fake, sleeps = make()
    head = fake.branch_head
    fake.fail_next_mutation_before_commit = True
    message, idem = msg()
    out = backend.commit(_two_files(), expected_head=head, message=message)
    assert fake.mutation_count == 1
    assert out == fake.branch_head[:7]
    assert sum(1 for m in fake.history_messages() if f"[idem:{idem}]" in m) == 1
    assert sleeps == [RESOLVE_DELAY_SECONDS]
    assert fake.query_log.count("JournalCommit") == 2
    sent = [b for b in fake.request_bodies if "JournalCommit" in b["query"]]
    assert sent[0]["variables"] == sent[1]["variables"]
    assert sent[1]["variables"]["input"]["expectedHeadOid"] == head


def test_ambiguous_retry_after_head_moved_raises_cas_conflict() -> None:
    backend, fake, _ = make()
    old = fake.branch_head
    fake.fail_next_mutation_before_commit = True
    fake.fail_hook = lambda: fake.push_external({"other.md": b"x"})
    message, _ = msg()
    with pytest.raises(CASConflict):
        backend.commit(_two_files(), expected_head=old, message=message)
    assert fake.mutation_count == 0


def test_resend_rejected_but_first_attempt_landed_late_returns_success() -> None:
    backend, fake, _ = make()
    head = fake.branch_head
    fake.fail_next_mutation_before_commit = True
    message, idem = msg()
    original = fake._op_JournalHistory
    calls = {"n": 0}

    def late_landing(request: httpx.Request, v: dict[str, Any]) -> httpx.Response:
        calls["n"] += 1
        response = original(request, v)
        if calls["n"] == 2:  # after both resolve reads saw nothing, attempt 1 finally lands
            fake.push_external({"late.md": b"1"}, message=f"late [idem:{idem}]")
        return response

    fake._op_JournalHistory = late_landing  # type: ignore[method-assign]
    out = backend.commit(_two_files(), expected_head=head, message=message)
    assert out == fake.branch_head[:7]
    assert backend.last_commit_oid == fake.branch_head
    assert sum(1 for m in fake.history_messages() if f"[idem:{idem}]" in m) == 1


def test_ambiguous_never_lands_after_retry_raises_ambiguous_outcome() -> None:
    backend, fake, _ = make()
    original = fake._op_JournalCommit

    def always_fail(request: httpx.Request, v: dict[str, Any]) -> httpx.Response:
        raise httpx.ReadTimeout("lost", request=request)

    fake._op_JournalCommit = always_fail  # type: ignore[method-assign]
    message, idem = msg()
    with pytest.raises(AmbiguousCommitOutcome, match=f"{idem}.*may still land"):
        backend.commit(_two_files(), expected_head=fake.branch_head, message=message)
    assert fake.mutation_count == 0
    del original


def test_http200_service_unavailable_resolves_via_idem() -> None:
    backend, fake, _ = make()
    fake.next_mutation_errors = [
        {"type": "SERVICE_UNAVAILABLE", "message": "Something went wrong while executing"}
    ]
    message, idem = msg()
    out = backend.commit(_two_files(), expected_head=fake.branch_head, message=message)
    assert out == fake.branch_head[:7]
    assert fake.query_log.count("JournalHistory") >= 2
    assert sum(1 for m in fake.history_messages() if f"[idem:{idem}]" in m) == 1


def test_duplicate_token_raises() -> None:
    backend, fake, _ = make()
    fake.drop_next_mutation_response = True
    message, idem = msg()
    original = fake._op_JournalHistory
    injected = {"done": False}

    def with_duplicate(request: httpx.Request, v: dict[str, Any]) -> httpx.Response:
        if not injected["done"]:
            injected["done"] = True
            fake.push_external({"dup.md": b"1"}, message=f"duplicate [idem:{idem}]")
        return original(request, v)

    fake._op_JournalHistory = with_duplicate  # type: ignore[method-assign]
    with pytest.raises(AmbiguousCommitOutcome, match="landed 2 times"):
        backend.commit(_two_files(), expected_head=fake.branch_head, message=message)
    assert fake.mutation_count == 1


def test_unstable_count_raises() -> None:
    backend, fake, _ = make()
    fake.drop_next_mutation_response = True
    message, idem = msg()
    counter = {"n": 0}
    original = fake._op_JournalHistory

    def flaky(request: httpx.Request, v: dict[str, Any]) -> httpx.Response:
        counter["n"] += 1
        if counter["n"] == 2:
            fake.push_external({"x.md": b"1"}, message=f"sneak [idem:{idem}]")
        return original(request, v)

    fake._op_JournalHistory = flaky  # type: ignore[method-assign]
    with pytest.raises(AmbiguousCommitOutcome):
        backend.commit(_two_files(), expected_head=fake.branch_head, message=message)


def test_rate_limit_never_conflict() -> None:
    backend, fake, sleeps = make()
    fake.rate_limit_next = 2
    message, _ = msg()
    out = backend.commit(_two_files(), expected_head=fake.branch_head, message=message)
    assert out is not None and fake.mutation_count == 1
    assert sleeps == [1.0, 1.0]
    backend2, fake2, sleeps2 = make()
    fake2.rate_limit_next = 4
    message2, _ = msg()
    with pytest.raises(BackendUnavailable) as ei:
        backend2.commit(_two_files(), expected_head=fake2.branch_head, message=message2)
    assert not isinstance(ei.value, CASConflict)
    assert fake2.mutation_count == 0
    assert len(sleeps2) == 3


def test_rate_limit_backoff_bounded_by_commit_budget() -> None:
    fake = FakeGitHub(REPO, {"positions/AAAA.md": POS_A}, token=TOKEN)
    now = {"t": 0.0}
    sleeps: list[float] = []

    def sleep(wait: float) -> None:
        sleeps.append(wait)
        now["t"] += wait

    backend = GraphQLBackend(
        token=TOKEN,
        repo=REPO,
        client=httpx.Client(transport=fake.transport()),
        sleep=sleep,
        clock=lambda: now["t"],
        commit_budget_seconds=2.5,
    )
    fake.rate_limit_next = 9
    message, _ = msg()
    with pytest.raises(BackendUnavailable, match="time budget"):
        backend.commit(_two_files(), expected_head=fake.branch_head, message=message)
    assert sleeps == [1.0, 1.0]  # third 1 s sleep would pass the 2.5 s deadline
    assert fake.mutation_count == 0


def test_unknown_error_raises() -> None:
    backend, fake, _ = make()
    fake.next_mutation_errors = [{"type": "WEIRD", "message": f"surprise {TOKEN}"}]
    message, _ = msg()
    with pytest.raises(GraphQLCommitError) as ei:
        backend.commit(_two_files(), expected_head=fake.branch_head, message=message)
    assert not isinstance(ei.value, CASConflict)
    assert "surprise" in str(ei.value)
    assert TOKEN not in str(ei.value)
    assert fake.mutation_count == 0


def test_mutation_401_is_backend_unavailable() -> None:
    backend, fake, _ = make()
    original = fake._op_JournalCommit

    def unauthorized(request: httpx.Request, v: dict[str, Any]) -> httpx.Response:
        return httpx.Response(401, json={"message": "Bad credentials"})

    fake._op_JournalCommit = unauthorized  # type: ignore[method-assign]
    message, _ = msg()
    with pytest.raises(BackendUnavailable, match="401"):
        backend.commit(_two_files(), expected_head=fake.branch_head, message=message)
    del original


def test_token_never_in_exceptions() -> None:
    backend, fake, _ = make()
    messages: list[str] = []
    scenarios: list[Any] = []

    def stale() -> None:
        old = fake.branch_head
        fake.push_external({"o.md": b"1"})
        m, _ = msg()
        backend.commit(_two_files(), expected_head=old, message=m)

    def unknown() -> None:
        fake.next_mutation_errors = [{"type": "X", "message": f"leak {TOKEN}"}]
        m, _ = msg()
        backend.commit(_two_files(), expected_head=fake.branch_head, message=m)

    def limited() -> None:
        fake.rate_limit_next = 9
        m, _ = msg()
        backend.commit(_two_files(), expected_head=fake.branch_head, message=m)

    def unauth() -> None:
        fake.status_for_all = 401
        try:
            backend.head()
        finally:
            fake.status_for_all = None

    scenarios = [stale, unknown, limited, unauth]
    for scenario in scenarios:
        try:
            scenario()
        except Exception as exc:  # noqa: BLE001
            messages.append(f"{exc!s} {exc!r}")
    assert len(messages) == 4
    assert all(TOKEN not in m for m in messages)
