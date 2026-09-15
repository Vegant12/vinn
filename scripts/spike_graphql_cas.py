"""scripts/spike_graphql_cas.py -- Phase 13 GraphQL CAS spike for JRNL-10 and JRNL-13.

This is THROWAWAY, standalone code. It is deliberately not imported by `engine/` or
`mcp_servers/`, and it is never wired into pytest or CI, because it consumes real GitHub
API quota against a real (disposable) repository. Its bar is NOT "a commit landed" -- the
happy path is the easy 80%. The bar is a deliberately injected lost-response scenario
resolving correctly, and a genuine two-writer race being rejected, both verified by
re-reading real git history rather than by trusting the HTTP response the code happened to
receive (13-RESEARCH.md Pitfall 1).

`createCommitOnBranch` + `expectedHeadOid` as a journal CAS primitive has zero production
prior art. This script produces the first empirical evidence for this project, one way or
the other -- see 13-CAS-SPIKE-RESULT.md (plan 13-04) for the recorded verdict.

Usage:
    uv run python scripts/spike_graphql_cas.py --setup
    uv run python scripts/spike_graphql_cas.py --scenario baseline
    uv run python scripts/spike_graphql_cas.py --scenario lost-response
    uv run python scripts/spike_graphql_cas.py --scenario two-writer-race
    uv run python scripts/spike_graphql_cas.py --teardown

Requires SPIKE_GITHUB_PAT (a fine-grained PAT scoped to the scratch repo, Contents: Read
and write) in the environment for any `--scenario` run. `--setup`/`--teardown` use the
operator's already-authenticated `gh` CLI instead (repo lifecycle is not security-sensitive
for a throwaway scratch repo). SPIKE_GITHUB_PAT is deliberately NEVER read via the
project's typed Settings object -- see the Security Domain note in 13-RESEARCH.md.
"""
from __future__ import annotations

import argparse
import base64
import contextlib
import datetime as dt  # noqa: F401 -- retained for scenario timestamping in later tasks
import json
import os
import re
import socket
import socketserver
import ssl
import subprocess
import sys
import threading  # noqa: F401 -- used by scenario_two_writer_race (Task 3)
import time
import uuid
from pathlib import Path
from typing import Any

import httpx

REPO_ROOT = Path(__file__).resolve().parents[1]
PHASE_DIR = Path(".planning/phases/13-cloud-foundation-sizing-cas-spike")
DEFAULT_LOG = PHASE_DIR / "13-cas-spike-log.jsonl"

GITHUB_OWNER = "Vegant12"
DEFAULT_SCRATCH_REPO_NAME = "vinn-cas-spike"
GRAPHQL_URL = "https://api.github.com/graphql"
BRANCH = "main"
SPIKE_FILE = "spike.txt"

# CONTEXT.md left the spike's rigor/timebox to planning. These are the bounds:
MAX_MUTATIONS_TOTAL = 20  # hard cap across the whole spike; GitHub GraphQL mutations
# cost 5 points each against a 5,000 points/hour budget
MUTATION_PACE_SECONDS = 3.0  # min gap between mutations OUTSIDE the deliberate race,
# so secondary rate limiting never masquerades as a conflict (13-RESEARCH.md Pitfall 5)
RACE_ROUNDS_MAX = 3  # at most 3 race rounds ...
RACE_ROUND_GAP_SECONDS = 30.0  # ... spaced this far apart
INJECTION_ATTEMPTS_MAX = 3  # per injection mode, before escalating / declaring FAIL
IDEM_RE = re.compile(r"\[idem:([^\]]+)\]")

MUTATION = """
mutation($input: CreateCommitOnBranchInput!) {
  createCommitOnBranch(input: $input) {
    commit { oid url }
  }
}
"""

HEAD_QUERY = """
query($owner: String!, $name: String!) {
  repository(owner: $owner, name: $name) {
    ref(qualifiedName: "refs/heads/main") {
      target {
        ... on Commit {
          oid
          message
          history(first: 5) {
            nodes { oid message }
          }
        }
      }
    }
  }
}
"""


def token() -> str:
    """Read the spike's own scoped credential from the environment.

    Deliberately never reads the project's typed Settings object -- this is not a
    production credential path.
    """
    value = os.environ.get("SPIKE_GITHUB_PAT")
    if not value:
        raise SystemExit(
            "SPIKE_GITHUB_PAT is not set. Export the fine-grained PAT scoped to the scratch "
            "repo (Contents: Read and write) in this shell only. It is deliberately not "
            "wired into the project's typed Settings -- see 13-RESEARCH.md Security Domain."
        )
    return value


def redact(value: Any, secret: str) -> Any:
    """Recursively walk str/list/dict/tuple and replace every occurrence of `secret`.

    Non-str scalars pass through unchanged. An empty `secret` is a no-op (guards against a
    substring-of-everything replacement).
    """
    if not secret:
        return value
    if isinstance(value, str):
        return value.replace(secret, "***REDACTED***")
    if isinstance(value, dict):
        return {k: redact(v, secret) for k, v in value.items()}
    if isinstance(value, list):
        return [redact(v, secret) for v in value]
    if isinstance(value, tuple):
        return tuple(redact(v, secret) for v in value)
    return value


def gh(*args: str) -> str:
    """Run `gh *args`, return stripped stdout. Mirrors engine/journal/cas.py::git()."""
    return subprocess.run(
        ["gh", *args], check=True, capture_output=True, text=True
    ).stdout.strip()


def create_scratch_repo(name: str) -> str:
    """Create a PRIVATE disposable scratch repo, verify visibility, return owner/name.

    CLAUDE.md's private-repo constraint is regulatory, not a preference -- a public scratch
    repo is an abort condition, not a warning. If the post-create visibility check fails, this
    makes a best-effort attempt to delete the just-created repo BEFORE aborting -- an org policy
    override, a `gh` CLI regression, or an eventually-consistent visibility read could otherwise
    leave a real, possibly non-private, orphaned repo on the account with no automatic
    remediation. The cleanup attempt's outcome (success or failure) is reported in the abort
    message either way; a failed cleanup never masks the original visibility problem -- this
    still aborts.
    """
    gh(
        "repo",
        "create",
        f"{GITHUB_OWNER}/{name}",
        "--private",
        "--add-readme",
        "--description",
        "Disposable Phase 13 GraphQL CAS spike repo. Delete after the spike.",
    )
    raw_visibility = gh("repo", "view", f"{GITHUB_OWNER}/{name}", "--json", "visibility")
    parsed = json.loads(raw_visibility)
    if parsed != {"visibility": "PRIVATE"}:
        name_with_owner = f"{GITHUB_OWNER}/{name}"
        try:
            cleanup_ok = delete_scratch_repo(name_with_owner)
        except subprocess.CalledProcessError:
            cleanup_ok = False
        cleanup_detail = (
            "succeeded"
            if cleanup_ok
            else "FAILED -- manual `gh repo delete` required immediately"
        )
        raise SystemExit(
            f"scratch repo {name_with_owner} is not PRIVATE ({parsed}) -- aborting. "
            f"Best-effort delete after the fact: {cleanup_detail}. CLAUDE.md's private-repo "
            "constraint is regulatory: a public repo is publication."
        )
    return f"{GITHUB_OWNER}/{name}"


def delete_scratch_repo(name_with_owner: str) -> bool:
    """Delete the scratch repo and verify it no longer resolves. Returns False (report
    loudly) if the repo is still resolvable after the delete call."""
    gh("repo", "delete", name_with_owner, "--yes")
    check = subprocess.run(["gh", "repo", "view", name_with_owner], capture_output=True, text=True)
    return check.returncode != 0


def read_head(client: httpx.Client, repo: str) -> tuple[str, list[dict[str, str]]]:
    """Return (head_oid, history_nodes) for refs/heads/main.

    This is the ONLY source of `expectedHeadOid` -- never derive it from a previous
    mutation's response body (engine/journal/cas.py PITFALL 1, restated for the network).
    """
    owner, name = repo.split("/", 1)
    response = client.post(
        GRAPHQL_URL,
        json={"query": HEAD_QUERY, "variables": {"owner": owner, "name": name}},
        headers={"Authorization": f"Bearer {token()}"},
    )
    response.raise_for_status()
    payload = response.json()
    target = payload["data"]["repository"]["ref"]["target"]
    history_nodes = [
        {"oid": node["oid"], "message": node["message"]}
        for node in target["history"]["nodes"]
    ]
    return target["oid"], history_nodes


def build_mutation_variables(
    *, repo: str, branch: str, path: str, contents: bytes, headline: str, expected_head: str
) -> dict[str, Any]:
    """Build the `{"input": {...}}` structure createCommitOnBranch expects."""
    return {
        "input": {
            "branch": {"repositoryNameWithOwner": repo, "branchName": branch},
            "message": {"headline": headline},
            "fileChanges": {
                "additions": [{"path": path, "contents": base64.b64encode(contents).decode()}]
            },
            "expectedHeadOid": expected_head,
        }
    }


_MUTATION_COUNTER: dict[str, int] = {"mutations": 0}


def enforce_mutation_budget(counter: dict[str, int]) -> None:
    """Raise SystemExit once `counter['mutations']` exceeds MAX_MUTATIONS_TOTAL.

    Called inside attempt_commit's caller path for every scenario -- attempt_commit is the
    single point every scenario funnels mutations through, so enforcing the budget there
    covers baseline, lost-response and two-writer-race uniformly.
    """
    if counter["mutations"] > MAX_MUTATIONS_TOTAL:
        raise SystemExit(
            f"mutation budget exhausted ({MAX_MUTATIONS_TOTAL}); stop and inspect the log "
            "rather than burning GitHub quota"
        )


def attempt_commit(
    client: httpx.Client, variables: dict[str, Any], *, timeout: httpx.Timeout | None = None
) -> httpx.Response:
    """POST the createCommitOnBranch mutation. Does NOT raise on a GraphQL-level error body
    -- the caller classifies the outcome."""
    _MUTATION_COUNTER["mutations"] += 1
    enforce_mutation_budget(_MUTATION_COUNTER)
    resolved_timeout = (
        timeout
        if timeout is not None
        else httpx.Timeout(connect=5.0, read=10.0, write=5.0, pool=5.0)
    )
    return client.post(
        GRAPHQL_URL,
        json={"query": MUTATION, "variables": variables},
        headers={"Authorization": f"Bearer {token()}"},
        timeout=resolved_timeout,
    )


def extract_idem_token(message: str) -> str | None:
    """Extract the `[idem:...]` token from a commit message headline, or None."""
    match = IDEM_RE.search(message)
    return match.group(1) if match else None


def log_row(log_path: Path, row: dict[str, Any], secret: str) -> None:
    """Append a redacted JSONL row, flushing immediately (resumability convention from
    scripts/spike_idx_access.py)."""
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(redact(row, secret)) + "\n")
        fh.flush()


def scenario_baseline(
    client: httpx.Client, repo: str, log_path: Path, secret: str
) -> dict[str, Any]:
    """One uncontended write: read HEAD, attempt a commit, then RE-READ history and assert
    the idempotency token appears in exactly one commit message -- regardless of what the
    HTTP response said."""
    head_before, _ = read_head(client, repo)
    idem_token = str(uuid.uuid4())
    headline = f"spike: baseline write [idem:{idem_token}]"
    variables = build_mutation_variables(
        repo=repo,
        branch=BRANCH,
        path=SPIKE_FILE,
        contents=b"baseline write\n",
        headline=headline,
        expected_head=head_before,
    )
    response = attempt_commit(client, variables)
    log_row(
        log_path,
        {
            "event": "attempt",
            "scenario": "baseline",
            "idem_token": idem_token,
            "status_code": response.status_code,
            "body": response.text,
        },
        secret,
    )

    time.sleep(MUTATION_PACE_SECONDS)
    head_after, history_nodes = read_head(client, repo)
    commits_with_token = sum(
        1 for node in history_nodes if idem_token in node["message"]
    )
    outcome = "pass" if commits_with_token == 1 else "fail"
    detail = (
        "idempotency token found in exactly one commit"
        if outcome == "pass"
        else f"expected exactly one commit with the idem token, found {commits_with_token}"
    )
    result: dict[str, Any] = {
        "scenario": "baseline",
        "outcome": outcome,
        "idem_token": idem_token,
        "commits_with_token": commits_with_token,
        "head_before": head_before,
        "head_after": head_after,
        "detail": detail,
    }
    log_row(log_path, {"event": "result", **result}, secret)
    return result


def classify_graphql_error(errors: list[dict[str, Any]]) -> str:
    """Classify a GraphQL error array as "stale_head", "rate_limited" or "other".

    Match case-insensitively on the union of every error's `type` and `message`.
    Rate-limit matching runs BEFORE stale-head matching so a rate-limit body that happens
    to echo the OID cannot be misread as a conflict (13-RESEARCH.md Pitfall 5). Brought
    forward from Task 3 because Task 2's classify_outcome delegates to it and Task 2's own
    ruff gate requires no undefined names -- Task 3 adds the two-writer-race tests/wiring
    that consume this function, not its implementation.
    """
    combined = " ".join(
        f"{error.get('type', '')} {error.get('message', '')}" for error in errors
    ).lower()

    rate_limit_markers = ("rate_limit", "rate limit", "secondary rate", "abuse detection")
    if any(marker in combined for marker in rate_limit_markers):
        return "rate_limited"

    stale_markers = (
        "expectedheadoid",
        "stale_data",
        "ref cannot be updated",
        "is not the current head",
        "but expected",
    )
    if any(marker in combined for marker in stale_markers):
        return "stale_head"
    if "expected " in combined and "but got" in combined:
        return "stale_head"

    return "other"


def classify_outcome(exc: Exception | None, response: httpx.Response | None) -> str:
    """Classify a single mutation attempt's outcome.

    Returns one of "committed", "rejected", "ambiguous", "rate_limited", "http_error".

    The rate-limit check (by status code or a "secondary rate limit" body-text match) runs
    BEFORE the errors-array delegation to classify_graphql_error, so a rate-limit body that
    happens to echo the OID cannot be misread as a conflict (13-RESEARCH.md Pitfall 5).
    """
    if isinstance(exc, (httpx.TimeoutException, httpx.TransportError)):
        # The server may or may not have processed the mutation; the client cannot know --
        # this is exactly the JRNL-10 condition.
        return "ambiguous"

    if response is None:
        return "http_error"

    body_text = (response.text or "").lower()
    if response.status_code in (403, 429) or "secondary rate limit" in body_text:
        return "rate_limited"

    if response.status_code == 200:
        try:
            payload = response.json()
        except ValueError:
            return "http_error"
        commit = payload.get("data", {}).get("createCommitOnBranch") or {}
        if isinstance(commit, dict) and (commit.get("commit") or {}).get("oid"):
            return "committed"
        errors = payload.get("errors")
        if errors:
            error_class = classify_graphql_error(errors)
            if error_class == "stale_head":
                return "rejected"
            if error_class == "rate_limited":
                return "rate_limited"
            return "http_error"
        return "http_error"

    return "http_error"


def resolve_ambiguous(history_nodes: list[dict[str, str]], idem: str) -> int:
    """Count commits in `history_nodes` whose message contains the caller's idem token."""
    marker = f"[idem:{idem}]"
    return sum(1 for node in history_nodes if marker in node["message"])


class _DropHandler(socketserver.BaseRequestHandler):
    """Relay the client's bytes to the real api.github.com in full, then close both
    sockets without relaying a single response byte."""

    def handle(self) -> None:
        try:
            raw_upstream = socket.create_connection(("api.github.com", 443), timeout=10.0)
        except OSError:
            return
        try:
            ctx = ssl.create_default_context()
            with ctx.wrap_socket(raw_upstream, server_hostname="api.github.com") as upstream:
                self.request.settimeout(10.0)
                try:
                    while True:
                        chunk = self.request.recv(65536)
                        if not chunk:
                            break
                        upstream.sendall(chunk)
                except OSError:
                    pass
                # Deliberately do NOT read or relay any response bytes -- the commit
                # genuinely reaches GitHub, the client genuinely never learns the outcome.
        finally:
            with contextlib.suppress(OSError):
                self.request.close()


class ResponseDroppingProxy:
    """A stdlib TCP proxy for JRNL-10 mode tcp-proxy.

    13-RESEARCH.md A4 flags that a plain client-side timeout may cancel before the request
    is fully sent, which would test nothing. This proxy opens a genuine TLS connection to
    api.github.com, relays the client's request bytes upstream in full, then severs the
    connection before any response byte is relayed back.
    """

    def __init__(self) -> None:
        self._server: socketserver.ThreadingTCPServer | None = None
        self._thread: threading.Thread | None = None
        self.port: int = 0

    def __enter__(self) -> ResponseDroppingProxy:
        self._server = socketserver.ThreadingTCPServer(("127.0.0.1", 0), _DropHandler)
        self._server.daemon_threads = True
        self.port = self._server.server_address[1]
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()
        return self

    def __exit__(self, *exc_info: object) -> None:
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
        self._server = None
        self._thread = None


def _filler_payload(size_kib: int = 64) -> bytes:
    unit = b"0123456789abcdef"
    repeated = unit * ((size_kib * 1024) // len(unit) + 1)
    return repeated[: size_kib * 1024]


def _large_payload_variables(
    *, repo: str, branch: str, headline: str, expected_head: str, file_count: int = 12
) -> dict[str, Any]:
    """A deliberately large multi-file payload (12 x ~64 KiB) so the server needs
    measurably longer than a short client-side timeout to process the write."""
    filler = _filler_payload()
    additions = [
        {"path": f"spike-lost/{i}.txt", "contents": base64.b64encode(filler).decode()}
        for i in range(file_count)
    ]
    return {
        "input": {
            "branch": {"repositoryNameWithOwner": repo, "branchName": branch},
            "message": {"headline": headline},
            "fileChanges": {"additions": additions},
            "expectedHeadOid": expected_head,
        }
    }


def scenario_lost_response(
    client: httpx.Client, repo: str, log_path: Path, secret: str, *, mode: str
) -> dict[str, Any]:
    """Deliberately inject a lost-response outcome and resolve it by re-reading real git
    history for the caller's own idempotency token -- never by blind retry.

    mode="timeout": a short client-side read timeout against a deliberately large payload.
    mode="tcp-proxy": the mandated fallback (ResponseDroppingProxy) when a plain timeout
    cannot reliably reproduce "server processed it, client never learned" within
    INJECTION_ATTEMPTS_MAX attempts (13-RESEARCH.md Assumption A4).
    """
    head_before = ""
    head_after = ""
    idem_token = ""
    injection_attempts = 0
    injection_outcome = "committed"  # sentinel until an attempt classifies as ambiguous

    proxy: ResponseDroppingProxy | None = None
    try:
        if mode == "tcp-proxy":
            proxy = ResponseDroppingProxy()
            proxy.__enter__()

        for attempt in range(1, INJECTION_ATTEMPTS_MAX + 1):
            injection_attempts = attempt
            head_before, _ = read_head(client, repo)
            idem_token = str(uuid.uuid4())
            headline = f"spike: lost-response write [idem:{idem_token}]"
            variables = _large_payload_variables(
                repo=repo, branch=BRANCH, headline=headline, expected_head=head_before
            )

            exc: Exception | None = None
            response: httpx.Response | None = None

            if mode == "timeout":
                short_timeout = httpx.Timeout(connect=5.0, read=0.8, write=5.0, pool=5.0)
                try:
                    response = attempt_commit(client, variables, timeout=short_timeout)
                except httpx.TimeoutException as caught:
                    exc = caught
            elif mode == "tcp-proxy":
                assert proxy is not None
                proxy_client = httpx.Client(
                    base_url=f"https://127.0.0.1:{proxy.port}",
                    verify=False,
                    headers={"Host": "api.github.com"},
                )
                try:
                    try:
                        response = proxy_client.post(
                            "/graphql",
                            json={"query": MUTATION, "variables": variables},
                            headers={"Authorization": f"Bearer {token()}"},
                            timeout=httpx.Timeout(
                                connect=5.0, read=5.0, write=5.0, pool=5.0
                            ),
                        )
                    except httpx.TransportError as caught:
                        exc = caught
                finally:
                    proxy_client.close()
            else:
                raise ValueError(f"unknown lost-response mode: {mode!r}")

            injection_outcome = classify_outcome(exc, response)
            log_row(
                log_path,
                {
                    "event": "attempt",
                    "scenario": "lost-response",
                    "mode": mode,
                    "attempt": attempt,
                    "idem_token": idem_token,
                    "injection_outcome": injection_outcome,
                },
                secret,
            )
            if injection_outcome == "ambiguous":
                break
    finally:
        if proxy is not None:
            proxy.__exit__(None, None, None)

    if injection_outcome != "ambiguous":
        result: dict[str, Any] = {
            "scenario": "lost-response",
            "mode": mode,
            "outcome": "inconclusive",
            "idem_token": idem_token,
            "commits_with_token": None,
            "commits_with_token_recheck": None,
            "head_before": head_before,
            "head_after": head_after,
            "injection_attempts": injection_attempts,
            "detail": (
                f"{mode} injection did not produce an ambiguous outcome in "
                f"{INJECTION_ATTEMPTS_MAX} attempts -- inconclusive"
            ),
        }
        log_row(log_path, {"event": "result", **result}, secret)
        return result

    # Resolution protocol -- this ORDER is the whole point: re-read history FIRST, check the
    # caller's own prior success FIRST. A production caller would only retry with a FRESH
    # expectedHeadOid if count == 0; the spike records that decision, it does not blind-retry.
    time.sleep(MUTATION_PACE_SECONDS)
    head_after, history = read_head(client, repo)
    commits_with_token = resolve_ambiguous(history, idem_token)

    time.sleep(5.0)
    _, history_recheck = read_head(client, repo)
    commits_with_token_recheck = resolve_ambiguous(history_recheck, idem_token)

    if commits_with_token >= 2:
        outcome = "fail"
        detail = "duplicate write -- retry was not idempotent"
    elif commits_with_token != commits_with_token_recheck:
        outcome = "fail"
        detail = (
            f"count unstable across re-read ({commits_with_token} then "
            f"{commits_with_token_recheck}) -- possible replica-lag false lost-write"
        )
    else:
        outcome = "pass"
        detail = (
            f"idempotency token present in {commits_with_token} commit(s), "
            "stable across re-read"
        )

    result = {
        "scenario": "lost-response",
        "mode": mode,
        "outcome": outcome,
        "idem_token": idem_token,
        "commits_with_token": commits_with_token,
        "commits_with_token_recheck": commits_with_token_recheck,
        "head_before": head_before,
        "head_after": head_after,
        "injection_attempts": injection_attempts,
        "detail": detail,
    }
    log_row(log_path, {"event": "result", **result}, secret)
    return result


def _race_writer_result(
    client: httpx.Client,
    *,
    repo: str,
    name: str,
    idem_token: str,
    payload: bytes,
    expected_head: str,
    barrier: threading.Barrier,
) -> dict[str, Any]:
    """Build the mutation, wait at the barrier, attempt the commit, and classify the
    outcome. Runs on its own thread -- see scenario_two_writer_race."""
    headline = f"spike: race writer {name} [idem:{idem_token}]"
    variables = build_mutation_variables(
        repo=repo,
        branch=BRANCH,
        path=SPIKE_FILE,
        contents=payload,
        headline=headline,
        expected_head=expected_head,
    )
    barrier.wait()  # release both threads together -- makes the race genuinely overlapping
    exc: Exception | None = None
    response: httpx.Response | None = None
    try:
        response = attempt_commit(client, variables)
    except (httpx.TimeoutException, httpx.TransportError) as caught:
        exc = caught

    outcome = classify_outcome(exc, response)
    oid: str | None = None
    raw_errors: list[dict[str, Any]] = []
    error_class: str | None = None
    if response is not None:
        try:
            body = response.json()
        except ValueError:
            body = {}
        commit = (body.get("data") or {}).get("createCommitOnBranch") or {}
        oid = (commit.get("commit") or {}).get("oid")
        raw_errors = body.get("errors") or []
        if raw_errors:
            error_class = classify_graphql_error(raw_errors)

    return {
        "outcome": outcome,
        "error_class": error_class,
        "oid": oid,
        "raw_errors": raw_errors,
        "idem_token": idem_token,
    }


def scenario_two_writer_race(
    client_factory: Any, repo: str, log_path: Path, secret: str
) -> dict[str, Any]:
    """Two genuinely overlapping writers race the same `expectedHeadOid`. Exactly one must
    win; the loser's rejection must classify as stale_head, not a rate limit
    (13-RESEARCH.md Pitfall 5). Structurally mirrors
    engine/tests/test_idx_journal_cas.py::test_two_writers_one_commit's threading.Barrier
    harness.
    """
    for round_num in range(1, RACE_ROUNDS_MAX + 1):
        read_client = client_factory()
        try:
            expected_head, _ = read_head(read_client, repo)
        finally:
            read_client.close()

        idem_a = str(uuid.uuid4())
        idem_b = str(uuid.uuid4())
        barrier = threading.Barrier(2)
        results: dict[str, dict[str, Any]] = {}
        client_a = client_factory()
        client_b = client_factory()

        def _run(
            name: str,
            client: httpx.Client,
            idem_token: str,
            payload: bytes,
            _results: dict[str, dict[str, Any]] = results,
            _expected_head: str = expected_head,
            _barrier: threading.Barrier = barrier,
        ) -> None:
            _results[name] = _race_writer_result(
                client,
                repo=repo,
                name=name,
                idem_token=idem_token,
                payload=payload,
                expected_head=_expected_head,
                barrier=_barrier,
            )

        thread_a = threading.Thread(target=_run, args=("A", client_a, idem_a, b"writer-A\n"))
        thread_b = threading.Thread(target=_run, args=("B", client_b, idem_b, b"writer-B\n"))
        thread_a.start()
        thread_b.start()
        thread_a.join()
        thread_b.join()
        client_a.close()
        client_b.close()

        for name, row in results.items():
            # ALWAYS log the loser's full (redacted) error body -- never assert merely on
            # "the request failed".
            log_row(
                log_path,
                {"event": "race_attempt", "round": round_num, "writer": name, **row},
                secret,
            )

        committed = [name for name, row in results.items() if row["outcome"] == "committed"]
        losers = [name for name in results if name not in committed]

        if len(committed) == 1 and len(losers) == 1:
            loser_name = losers[0]
            loser_class = results[loser_name]["error_class"]

            if loser_class == "rate_limited":
                # A rate-limited round is a harness fault, not a JRNL-13 result -- discard
                # and retry with more pacing.
                log_row(
                    log_path,
                    {"event": "race_round_discarded", "round": round_num, "reason": "rate_limited"},
                    secret,
                )
                time.sleep(RACE_ROUND_GAP_SECONDS)
                continue

            winner_name = committed[0]
            if loser_class == "stale_head":
                verify_client = client_factory()
                try:
                    time.sleep(MUTATION_PACE_SECONDS)
                    _, history = read_head(verify_client, repo)
                finally:
                    verify_client.close()
                winner_commits = resolve_ambiguous(history, results[winner_name]["idem_token"])
                loser_commits = resolve_ambiguous(history, results[loser_name]["idem_token"])
                outcome = "pass" if winner_commits == 1 and loser_commits == 0 else "fail"
                detail = (
                    f"writer {winner_name} committed, writer {loser_name} rejected as "
                    f"stale_head; history re-read shows winner={winner_commits} "
                    f"loser={loser_commits}"
                )
            else:
                winner_commits = None
                loser_commits = None
                outcome = "fail"
                detail = (
                    f"loser {loser_name} rejected with class {loser_class!r}, "
                    "not stale_head"
                )

            result: dict[str, Any] = {
                "scenario": "two-writer-race",
                "outcome": outcome,
                "rounds": round_num,
                "winner": winner_name,
                "loser_error_class": loser_class,
                "winner_commits_with_token": winner_commits,
                "loser_commits_with_token": loser_commits,
                "detail": detail,
            }
            log_row(log_path, {"event": "result", **result}, secret)
            return result

        if len(committed) == 2:
            result = {
                "scenario": "two-writer-race",
                "outcome": "fail",
                "rounds": round_num,
                "winner": None,
                "loser_error_class": None,
                "winner_commits_with_token": None,
                "loser_commits_with_token": None,
                "detail": "both writers committed -- expectedHeadOid did not serialise",
            }
            log_row(log_path, {"event": "result", **result}, secret)
            return result

        # neither writer committed
        result = {
            "scenario": "two-writer-race",
            "outcome": "fail",
            "rounds": round_num,
            "winner": None,
            "loser_error_class": None,
            "winner_commits_with_token": None,
            "loser_commits_with_token": None,
            "detail": "neither writer committed",
        }
        log_row(log_path, {"event": "result", **result}, secret)
        return result

    # RACE_ROUNDS_MAX rounds all hit secondary rate limiting -- inconclusive, not a JRNL-13
    # result. Harness paced too fast; fix pacing and rerun rather than counting this as PASS.
    result = {
        "scenario": "two-writer-race",
        "outcome": "inconclusive",
        "rounds": RACE_ROUNDS_MAX,
        "winner": None,
        "loser_error_class": "rate_limited",
        "winner_commits_with_token": None,
        "loser_commits_with_token": None,
        "detail": (
            "harness paced too fast -- every round hit secondary rate limiting; this is "
            "NOT a JRNL-13 result"
        ),
    }
    log_row(log_path, {"event": "result", **result}, secret)
    return result


def verdict(results: dict[str, str]) -> str:
    """"PASS" iff baseline, lost-response and two-writer-race are all present and "pass".

    Mirrors scripts/spike_idx_access.py::verdict's explicit-named-criteria style -- never
    "it ran without error".
    """
    required = ("baseline", "lost-response", "two-writer-race")
    if all(results.get(key) == "pass" for key in required):
        return "PASS"
    return "FAIL"


def _parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="spike_graphql_cas.py",
        description=(
            "Phase 13 standalone GraphQL CAS spike for JRNL-10/JRNL-13 -- throwaway, never "
            "wired into pytest or CI."
        ),
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--setup", action="store_true", help="create the private scratch repo")
    group.add_argument("--teardown", action="store_true", help="delete the scratch repo")
    group.add_argument(
        "--scenario",
        choices=["baseline", "lost-response", "two-writer-race"],
        help="run one spike scenario",
    )
    parser.add_argument(
        "--repo-name", default=DEFAULT_SCRATCH_REPO_NAME, help="scratch repo name (not owner)"
    )
    parser.add_argument("--log", type=Path, default=DEFAULT_LOG, help="JSONL evidence log path")
    return parser.parse_args(argv[1:])


def main(argv: list[str]) -> int:
    args = _parse_args(argv)

    if args.setup:
        name_with_owner = create_scratch_repo(args.repo_name)
        print(f"created {name_with_owner}")
        return 0

    if args.teardown:
        name_with_owner = f"{GITHUB_OWNER}/{args.repo_name}"
        deleted = delete_scratch_repo(name_with_owner)
        print(f"deleted {name_with_owner}: {deleted}")
        return 0 if deleted else 1

    secret = token()
    repo = f"{GITHUB_OWNER}/{args.repo_name}"

    if args.scenario == "two-writer-race":
        # Each writer needs its OWN httpx.Client (client_factory) -- a shared client would
        # not exercise genuinely independent connections for the race.
        result = scenario_two_writer_race(lambda: httpx.Client(), repo, args.log, secret)
    else:
        with httpx.Client() as client:
            if args.scenario == "baseline":
                result = scenario_baseline(client, repo, args.log, secret)
            else:  # lost-response
                result = scenario_lost_response(
                    client, repo, args.log, secret, mode="timeout"
                )
                if result["outcome"] == "inconclusive":
                    log_row(
                        args.log,
                        {"event": "injection_escalated", "from": "timeout", "to": "tcp-proxy"},
                        secret,
                    )
                    result = scenario_lost_response(
                        client, repo, args.log, secret, mode="tcp-proxy"
                    )

    # An inconclusive result is a FAIL -- never report inconclusive as a pass.
    scenario_verdict = "PASS" if result["outcome"] == "pass" else "FAIL"
    log_row(
        args.log,
        {
            "event": "summary",
            "scenario": args.scenario,
            "outcome": result["outcome"],
            "verdict": scenario_verdict,
        },
        secret,
    )
    print(f"VERDICT: {scenario_verdict}")
    return 0 if scenario_verdict == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
