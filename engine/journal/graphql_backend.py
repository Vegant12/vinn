"""engine/journal/graphql_backend.py -- JRNL-11. GraphQLBackend: the JournalBackend that talks to
GitHub's GraphQL API with no local disk and no clone, for idx-journal on Cloud Run.

Lifted and hardened from the Phase 13 spike (scripts/spike_graphql_cas.py, PASS), never imported
from it. Rules carried over from 16-RESEARCH Patterns 1/2/5:

- "Head is read, never derived": `expectedHeadOid` always comes from a read, never from a previous
  mutation's response (cas.py PITFALL 1, restated for the network).
- Every path, oid and ref travels in GraphQL `variables`; query text is static apart from
  index-generated alias names (T-16-24). `validate_repo_path` runs before every request.
- Blob reads are verified: `git_blob_sha(bytes)` must equal GitHub's blob oid, and a truncated,
  binary or re-encoded blob falls back to the REST raw-blob route (Blob.text truncates at 512,000
  chars, 16-PROBE-RESULT A3). Partial text is never returned.
- A no-op `createCommitOnBranch` is ACCEPTED by GitHub and creates an empty commit (A1 REFUTED), so
  `commit` pre-diffs against the blobs at `expected_head` and returns None without a mutation.
- The idempotency token is read from `message`, never `messageHeadline` (truncated to 70 chars).
- committedDate is UTC; dates are converted to Asia/Jakarta (A8).
"""
from __future__ import annotations

import base64
import datetime as dt
import logging
import re
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Literal
from zoneinfo import ZoneInfo

import httpx
from tenacity import (
    RetryCallState,
    Retrying,
    retry_if_exception_type,
    stop_after_attempt,
)

from engine.config import Settings
from engine.journal.backend import BackendUnavailable, CASConflict, FileChange
from engine.journal.message import require_idem_token, split_message
from engine.journal.paths import git_blob_sha, validate_repo_path

__all__ = [
    "GRAPHQL_URL",
    "HISTORY_DEPTH",
    "MUTATION_TIMEOUT",
    "RATE_LIMIT_MAX_SLEEP_SECONDS",
    "RATE_LIMIT_RETRIES",
    "READ_TIMEOUT",
    "RESOLVE_DELAY_SECONDS",
    "AmbiguousCommitOutcome",
    "GraphQLBackend",
    "GraphQLCommitError",
    "GraphQLProbe",
    "classify_graphql_error",
    "classify_outcome",
    "count_idem",
    "redact",
]

log = logging.getLogger(__name__)

GRAPHQL_URL = "https://api.github.com/graphql"
REST_BLOB_URL = "https://api.github.com/repos/{owner}/{name}/git/blobs/{oid}"
READ_TIMEOUT = httpx.Timeout(connect=5.0, read=10.0, write=5.0, pool=5.0)
MUTATION_TIMEOUT = httpx.Timeout(connect=5.0, read=30.0, write=10.0, pool=5.0)
RESOLVE_DELAY_SECONDS = 5.0
COMMIT_BUDGET_SECONDS = 240.0  # stays under the 300 s Cloud Run request limit
HISTORY_DEPTH = 20
RATE_LIMIT_RETRIES = 3
RATE_LIMIT_MAX_SLEEP_SECONDS = 60.0
_READ_FILES_CHUNK = 50
_JAKARTA = ZoneInfo("Asia/Jakarta")

_STALE_RE = re.compile(r"is at ([0-9a-f]{7,40}) but expected ([0-9a-f]{7,40})", re.IGNORECASE)
_AMBIGUOUS_ERROR_MARKERS = (
    "service_unavailable",
    "timeout",
    "timed out",
    "something went wrong",
    "internal",
)
_RATE_LIMIT_MARKERS = ("rate_limit", "rate limit", "secondary rate", "abuse detection")

_HEAD_QUERY = """
query JournalHead($owner: String!, $name: String!, $ref: String!) {
  repository(owner: $owner, name: $name) {
    ref(qualifiedName: $ref) { target { oid } }
  }
}
"""

_READ_HEAD_QUERY = """
query JournalReadHead($owner: String!, $name: String!, $ref: String!, $expr: String!) {
  repository(owner: $owner, name: $name) {
    ref(qualifiedName: $ref) { target { oid } }
    object(expression: $expr) { ... on Blob { oid } }
  }
}
"""

_LIST_DIR_QUERY = """
query JournalListDir($owner: String!, $name: String!, $expr: String!) {
  repository(owner: $owner, name: $name) {
    object(expression: $expr) { ... on Tree { entries { name type } } }
  }
}
"""

_LAST_COMMIT_DATE_QUERY = """
query JournalLastCommitDate($owner: String!, $name: String!, $at: String!, $path: String!) {
  repository(owner: $owner, name: $name) {
    object(expression: $at) {
      ... on Commit { history(first: 1, path: $path) { nodes { committedDate } } }
    }
  }
}
"""

_PROBE_QUERY = """
query JournalProbe($owner: String!, $name: String!, $ref: String!) {
  viewer { login }
  repository(owner: $owner, name: $name) {
    viewerPermission
    ref(qualifiedName: $ref) { target { oid } }
  }
  rateLimit { remaining resetAt }
}
"""

_HISTORY_QUERY = """
query JournalHistory($owner: String!, $name: String!, $ref: String!, $n: Int!) {
  repository(owner: $owner, name: $name) {
    ref(qualifiedName: $ref) {
      target { ... on Commit { history(first: $n) { nodes { oid message } } } }
    }
  }
}
"""

_MUTATION = """
mutation JournalCommit($input: CreateCommitOnBranchInput!) {
  createCommitOnBranch(input: $input) { commit { oid url } }
}
"""


class AmbiguousCommitOutcome(RuntimeError):
    """A lost mutation response could not be resolved: the idempotency token landed twice or more,
    the count was unstable between two reads, or history was unreadable. Loud invariant failure --
    never treated as success or as a plain retry."""


class GraphQLCommitError(RuntimeError):
    """Unrecognized GraphQL/HTTP error on the commit mutation. Never a conflict, never success."""


@dataclass(frozen=True)
class GraphQLProbe:
    viewer_login: str | None
    viewer_permission: str | None
    head: str | None
    rate_remaining: int | None
    rate_reset_at: str | None
    token_expires_at: str | None
    error: str | None


class _RateLimited(Exception):  # noqa: N818 - control-flow signal, not an error type
    def __init__(self, wait: float) -> None:
        super().__init__(f"rate limited, wait {wait}s")
        self.wait = wait


def redact(value: object, secret: str) -> object:
    """Recursively replace every occurrence of `secret` in str/list/dict/tuple values."""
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


def _redact_str(value: str, secret: str) -> str:
    out = redact(value, secret)
    assert isinstance(out, str)
    return out


def classify_graphql_error(
    errors: list[dict[str, Any]],
) -> Literal["stale_head", "rate_limited", "other"]:
    """Classify a GraphQL error array. Rate-limit markers are checked FIRST so a rate-limit body
    that echoes an oid cannot be misread as a conflict (13-RESEARCH Pitfall 5). The real stale
    wording (13-CAS-SPIKE-RESULT) is "is at <actual> but expected <expected>", type FORBIDDEN."""
    combined = " ".join(f"{e.get('type', '')} {e.get('message', '')}" for e in errors).lower()
    if any(marker in combined for marker in _RATE_LIMIT_MARKERS):
        return "rate_limited"
    stale_markers = (
        "expectedheadoid",
        "stale_data",
        "ref cannot be updated",
        "is not the current head",
        "but expected",
    )
    if any(marker in combined for marker in stale_markers) or _STALE_RE.search(combined):
        return "stale_head"
    if "expected " in combined and "but got" in combined:
        return "stale_head"
    return "other"


def _response_rate_limited(response: httpx.Response) -> bool:
    if response.status_code == 429:
        return True
    if response.status_code == 403:
        if "retry-after" in response.headers:
            return True
        if response.headers.get("x-ratelimit-remaining") == "0":
            return True
        body = (response.text or "").lower()
        return any(marker in body for marker in _RATE_LIMIT_MARKERS)
    return False


def classify_outcome(
    exc: Exception | None, response: httpx.Response | None
) -> Literal["committed", "rejected", "ambiguous", "rate_limited", "auth_error", "error"]:
    """Classify one mutation attempt. A transport/timeout error or a 5xx is "ambiguous" (the server
    may have processed it). A 403 is a rate limit only with rate-limit signals (hardening over the
    spike, which treated every 403 as one); otherwise it is "error"."""
    if isinstance(exc, (httpx.TimeoutException, httpx.TransportError)):
        return "ambiguous"
    if response is None:
        return "error"
    if response.status_code == 401:
        return "auth_error"
    if _response_rate_limited(response):
        return "rate_limited"
    if response.status_code >= 500:
        return "ambiguous"
    if response.status_code != 200:
        return "error"
    try:
        payload = response.json()
    except ValueError:
        return "error"
    if not isinstance(payload, dict):
        return "error"
    commit = (payload.get("data") or {}).get("createCommitOnBranch") or {}
    if isinstance(commit, dict) and (commit.get("commit") or {}).get("oid"):
        return "committed"
    errors = payload.get("errors")
    if errors:
        kind = classify_graphql_error(errors)
        if kind == "stale_head":
            return "rejected"
        if kind == "rate_limited":
            return "rate_limited"
        combined = " ".join(f"{e.get('type', '')} {e.get('message', '')}" for e in errors).lower()
        if any(marker in combined for marker in _AMBIGUOUS_ERROR_MARKERS):
            return "ambiguous"  # server-side failure: the mutation may have been applied
    return "error"


def _idem_matches(
    nodes: Sequence[Mapping[str, str]], idem: str, stop_at: str | None
) -> list[str]:
    marker = f"[idem:{idem}]"
    found: list[str] = []
    for node in nodes:
        if stop_at is not None and node["oid"] == stop_at:
            break
        if marker in node["message"]:
            found.append(node["oid"])
    return found


def count_idem(
    history_nodes: Sequence[Mapping[str, str]], idem: str, *, stop_at: str | None = None
) -> int:
    """Number of history nodes (newest first) whose full `message` carries the idem token, stopping
    (exclusive) at the node whose oid is `stop_at`. Reads `message`, never `messageHeadline`."""
    return len(_idem_matches(history_nodes, idem, stop_at))


def _rate_limit_wait(response: httpx.Response) -> float:
    wait = 1.0
    retry_after = response.headers.get("retry-after")
    reset = response.headers.get("x-ratelimit-reset")
    if retry_after is not None:
        try:
            wait = float(retry_after)
        except ValueError:
            wait = 1.0
    elif reset is not None:
        try:
            wait = float(reset) - time.time()
        except ValueError:
            wait = 1.0
    return min(max(wait, 1.0), RATE_LIMIT_MAX_SLEEP_SECONDS)


def _wait_from_exception(state: RetryCallState) -> float:
    exc = state.outcome.exception() if state.outcome is not None else None
    return exc.wait if isinstance(exc, _RateLimited) else 1.0


class GraphQLBackend:
    """JournalBackend over GitHub GraphQL. Holds no working tree: `restore_on_rollback` is a no-op.

    Worst-case wall time of one `commit`, which must stay under the Cloud Run 300 s request limit:
    the pre-diff read is at most 4 x 10 s (3 rate-limit retries; each sleep is capped at 60 s but
    reads and the mutation can stack their backoffs, so every sleep is bounded by a per-commit
    deadline of COMMIT_BUDGET_SECONDS: past it the commit fails fast). The ambiguous path
    is 2 x 30 s (mutation read timeout) + 4 x 10 s (two history reads before and after the retry)
    + 2 x 5 s resolve delay = 110 s plus the pre-diff, so ambiguous resolution alone fits well
    inside 300 s; rate-limit sleeps (<= 3 x 60 s) apply only on the rate-limited path, which does
    not also go through ambiguous resolution on the same attempt.
    """

    def __init__(
        self,
        *,
        token: str,
        repo: str,
        branch: str = "main",
        client: httpx.Client | None = None,
        sleep: Callable[[float], None] = time.sleep,
        resolve_delay_seconds: float = RESOLVE_DELAY_SECONDS,
        clock: Callable[[], float] = time.monotonic,
        commit_budget_seconds: float = COMMIT_BUDGET_SECONDS,
    ) -> None:
        owner, sep, name = repo.partition("/")
        if not sep or not owner or not name or "/" in name:
            raise ValueError(f"repo must be 'owner/name', got {repo!r}")
        self._token = token
        self._repo = repo
        self._owner = owner
        self._name = name
        self._branch = branch
        self._ref = f"refs/heads/{branch}"
        self._client = client if client is not None else httpx.Client(timeout=READ_TIMEOUT)
        self._sleep = sleep
        self._clock = clock
        self._commit_budget = commit_budget_seconds
        self._deadline: float | None = None
        self._resolve_delay = resolve_delay_seconds
        self._token_expires_at: str | None = None
        self.last_commit_oid: str | None = None

    @property
    def branch(self) -> str:
        return self._branch

    @property
    def repo(self) -> str:
        return self._repo

    def __repr__(self) -> str:
        return f"GraphQLBackend(repo={self._repo!r}, branch={self._branch!r})"

    @classmethod
    def from_settings(
        cls, settings: Settings, *, client: httpx.Client | None = None
    ) -> GraphQLBackend:
        if settings.github_token is None:
            raise ValueError(
                "IDX_GITHUB_TOKEN is not set; idx-journal's GraphQLBackend needs a fine-grained "
                f"PAT with Contents read/write on {settings.journal_github_repo}"
            )
        return cls(
            token=settings.github_token.get_secret_value(),
            repo=settings.journal_github_repo,
            branch=settings.journal_github_branch,
            client=client,
        )

    # -- transport --

    def _headers(self, accept: str = "application/vnd.github+json") -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self._token}",
            "Accept": accept,
            "User-Agent": "vinn-idx-journal",
        }

    def _raw_post(
        self, query: str, variables: dict[str, Any], timeout: httpx.Timeout
    ) -> httpx.Response:
        response = self._client.post(
            GRAPHQL_URL,
            json={"query": query, "variables": variables},
            headers=self._headers(),
            timeout=timeout,
        )
        expiry = response.headers.get("github-authentication-token-expiration")
        if expiry:
            self._token_expires_at = expiry
        return response

    def _post_once(
        self, query: str, variables: dict[str, Any], timeout: httpx.Timeout
    ) -> dict[str, Any]:
        try:
            response = self._raw_post(query, variables, timeout)
        except (httpx.TimeoutException, httpx.TransportError) as exc:
            raise BackendUnavailable(
                f"GitHub GraphQL unreachable: {type(exc).__name__}"
            ) from None
        if response.status_code == 401:
            raise BackendUnavailable("GitHub rejected IDX_GITHUB_TOKEN (401)")
        if _response_rate_limited(response):
            raise _RateLimited(_rate_limit_wait(response))
        if response.status_code != 200:
            raise BackendUnavailable(
                f"GitHub GraphQL HTTP {response.status_code}: "
                f"{_redact_str(response.text[:200], self._token)}"
            )
        try:
            payload = response.json()
        except ValueError:
            raise BackendUnavailable("GitHub GraphQL returned a non-JSON body") from None
        errors = payload.get("errors")
        if errors:
            if classify_graphql_error(errors) == "rate_limited":
                raise _RateLimited(_rate_limit_wait(response))
            messages = "; ".join(str(e.get("message", "")) for e in errors)
            raise BackendUnavailable(
                f"GitHub GraphQL error: {_redact_str(messages[:300], self._token)}"
            )
        data = payload.get("data")
        if not isinstance(data, dict):
            raise BackendUnavailable("GitHub GraphQL response carried no data")
        return data

    def _post(
        self,
        query: str,
        variables: dict[str, Any],
        *,
        timeout: httpx.Timeout = READ_TIMEOUT,
    ) -> dict[str, Any]:
        """A READ round-trip with bounded rate-limit backoff. Exhaustion is BackendUnavailable."""
        retrying = Retrying(
            stop=stop_after_attempt(RATE_LIMIT_RETRIES + 1),
            retry=retry_if_exception_type(_RateLimited),
            wait=_wait_from_exception,
            sleep=self._sleep_within_budget,
            reraise=True,
        )
        try:
            result: dict[str, Any] = retrying(self._post_once, query, variables, timeout)
        except _RateLimited:
            raise BackendUnavailable("GitHub rate limit exhausted after retries") from None
        return result

    def _sleep_within_budget(self, wait: float) -> None:
        """Sleep, unless the per-commit deadline would pass first (then fail fast rather than be
        killed mid-commit by the Cloud Run request timeout)."""
        if self._deadline is not None and self._clock() + wait > self._deadline:
            raise BackendUnavailable("commit time budget exhausted; aborting before timeout")
        self._sleep(wait)

    def _repo_vars(self) -> dict[str, Any]:
        return {"owner": self._owner, "name": self._name}

    def _repository(self, data: dict[str, Any]) -> dict[str, Any]:
        repository = data.get("repository")
        if not isinstance(repository, dict):
            raise BackendUnavailable(f"repository {self._repo} not visible to the token")
        return repository

    # -- reads --

    def _head_from(self, repository: dict[str, Any]) -> str:
        ref = repository.get("ref")
        if not isinstance(ref, dict) or not isinstance(ref.get("target"), dict):
            raise BackendUnavailable(f"branch {self._branch} not found in {self._repo}")
        return str(ref["target"]["oid"])

    def head(self) -> str:
        data = self._post(_HEAD_QUERY, {**self._repo_vars(), "ref": self._ref})
        return self._head_from(self._repository(data))

    def read_head(self, cas_path: str) -> tuple[str, str | None]:
        validate_repo_path(cas_path)
        data = self._post(
            _READ_HEAD_QUERY,
            {**self._repo_vars(), "ref": self._ref, "expr": f"{self._ref}:{cas_path}"},
        )
        repository = self._repository(data)
        obj = repository.get("object")
        blob_oid = str(obj["oid"]) if isinstance(obj, dict) and obj.get("oid") else None
        return self._head_from(repository), blob_oid

    def _rest_blob(self, oid: str) -> bytes:
        url = REST_BLOB_URL.format(owner=self._owner, name=self._name, oid=oid)
        try:
            response = self._client.get(
                url,
                headers=self._headers("application/vnd.github.raw+json"),
                timeout=READ_TIMEOUT,
            )
        except (httpx.TimeoutException, httpx.TransportError) as exc:
            raise BackendUnavailable(
                f"GitHub REST blob read failed: {type(exc).__name__}"
            ) from None
        if response.status_code != 200:
            raise BackendUnavailable(f"GitHub REST blob read HTTP {response.status_code}")
        content = response.content
        if git_blob_sha(content) != oid:
            raise BackendUnavailable(f"blob {oid} content hash mismatch")
        return content

    def _blob_bytes(self, obj: Mapping[str, Any]) -> bytes:
        oid = str(obj["oid"])
        text = obj.get("text")
        if not obj.get("isTruncated") and not obj.get("isBinary") and isinstance(text, str):
            data = text.encode("utf-8")
            if git_blob_sha(data) == oid:
                return data
        return self._rest_blob(oid)

    def read_file(self, path: str, *, at: str) -> bytes | None:
        return self.read_files([path], at=at)[path]

    def read_files(self, paths: Sequence[str], *, at: str) -> dict[str, bytes | None]:
        for p in paths:
            validate_repo_path(p)
        unique = list(dict.fromkeys(paths))
        out: dict[str, bytes | None] = {}
        for start in range(0, len(unique), _READ_FILES_CHUNK):
            chunk = unique[start : start + _READ_FILES_CHUNK]
            decls = "".join(f", $e{i}: String!" for i in range(len(chunk)))
            fields = " ".join(
                f"f{i}: object(expression: $e{i}) "
                "{ ... on Blob { oid text byteSize isTruncated isBinary } }"
                for i in range(len(chunk))
            )
            query = (
                f"query JournalReadFiles($owner: String!, $name: String!{decls}) "
                f"{{ repository(owner: $owner, name: $name) {{ {fields} }} }}"
            )
            variables: dict[str, Any] = self._repo_vars()
            for i, p in enumerate(chunk):
                variables[f"e{i}"] = f"{at}:{p}"
            repository = self._repository(self._post(query, variables))
            for i, p in enumerate(chunk):
                obj = repository.get(f"f{i}")
                out[p] = self._blob_bytes(obj) if isinstance(obj, dict) and obj.get("oid") else None
        return {p: out[p] for p in paths}

    def list_dir(self, path: str, *, at: str) -> list[str] | None:
        validate_repo_path(path)
        data = self._post(_LIST_DIR_QUERY, {**self._repo_vars(), "expr": f"{at}:{path}"})
        obj = self._repository(data).get("object")
        if not isinstance(obj, dict) or not isinstance(obj.get("entries"), list):
            return None
        return sorted(str(e["name"]) for e in obj["entries"] if e.get("type") == "blob")

    def last_commit_date(self, path: str, *, at: str) -> dt.date | None:
        """Asia/Jakarta calendar date of the last commit touching `path` reachable from `at`
        (committedDate is UTC, 16-PROBE-RESULT A8)."""
        validate_repo_path(path)
        data = self._post(_LAST_COMMIT_DATE_QUERY, {**self._repo_vars(), "at": at, "path": path})
        obj = self._repository(data).get("object")
        if not isinstance(obj, dict):
            return None
        nodes = (obj.get("history") or {}).get("nodes") or []
        if not nodes:
            return None
        stamp = str(nodes[0]["committedDate"]).replace("Z", "+00:00")
        return dt.datetime.fromisoformat(stamp).astimezone(_JAKARTA).date()

    def probe(self, *, full: bool = False) -> GraphQLProbe:
        """One cheap authenticated read for health checks. Never raises, never mutates.
        `full` adds no query here; health reads positions/ and the ledger via the read methods."""
        del full
        try:
            data = self._post(_PROBE_QUERY, {**self._repo_vars(), "ref": self._ref})
        except BackendUnavailable as exc:
            return GraphQLProbe(None, None, None, None, None, self._token_expires_at, str(exc))
        repository = data.get("repository") or {}
        ref = repository.get("ref") or {}
        rate = data.get("rateLimit") or {}
        return GraphQLProbe(
            viewer_login=(data.get("viewer") or {}).get("login"),
            viewer_permission=repository.get("viewerPermission"),
            head=(ref.get("target") or {}).get("oid"),
            rate_remaining=rate.get("remaining"),
            rate_reset_at=rate.get("resetAt"),
            token_expires_at=self._token_expires_at,
            error=None,
        )

    # -- write --

    def _history(self) -> list[dict[str, str]]:
        data = self._post(
            _HISTORY_QUERY,
            {**self._repo_vars(), "ref": self._ref, "n": HISTORY_DEPTH},
        )
        ref = self._repository(data).get("ref") or {}
        nodes = ((ref.get("target") or {}).get("history") or {}).get("nodes") or []
        return [{"oid": str(n["oid"]), "message": str(n["message"])} for n in nodes]

    def _resolve_ambiguous(self, idem: str, expected_head: str) -> list[str]:
        """Count the token in history twice, `resolve_delay_seconds` apart. Returns the matching
        commit oids; raises AmbiguousCommitOutcome when history is unreadable or the count moved."""
        try:
            first = _idem_matches(self._history(), idem, expected_head)
            self._sleep_within_budget(self._resolve_delay)
            second = _idem_matches(self._history(), idem, expected_head)
        except BackendUnavailable as exc:
            raise AmbiguousCommitOutcome(
                f"commit outcome unknown and history unreadable: {exc}"
            ) from None
        if len(first) != len(second):
            raise AmbiguousCommitOutcome(
                f"idempotency token {idem} count unstable across reads ({len(first)} then "
                f"{len(second)}); outcome unknown"
            )
        return second

    def _changed(
        self, changes: Sequence[FileChange], expected_head: str
    ) -> list[FileChange]:
        """Pre-diff (16-PROBE-RESULT A1): drop additions identical to the blob at `expected_head`
        and deletions of absent paths. GitHub would otherwise accept a no-op as an empty commit."""
        current = self.read_files([c.path for c in changes], at=expected_head)
        return [
            c
            for c in changes
            if (c.content is not None and current[c.path] != c.content)
            or (c.content is None and current[c.path] is not None)
        ]

    def commit(
        self,
        changes: Sequence[FileChange],
        *,
        expected_head: str,
        message: str,
        restore_on_rollback: bool = False,
    ) -> str | None:
        """One `createCommitOnBranch` per logical attempt, carrying every FileChange.

        Returns the 7-char short oid, or None for a no-op. Stale head -> CASConflict (never
        retried: the caller composed its content against that head). Rate limit -> bounded
        backoff, then BackendUnavailable (never a conflict). Lost response -> resolved by counting
        the `[idem:<uuid4>]` token in history; at most one resend with the same variables.
        `restore_on_rollback` is a no-op: there is no working tree.
        """
        del restore_on_rollback
        if not changes:
            raise ValueError("commit requires at least one FileChange")
        for change in changes:
            validate_repo_path(change.path)
        idem = require_idem_token(message)
        headline, body = split_message(message)
        self.last_commit_oid = None
        self._deadline = self._clock() + self._commit_budget
        try:
            return self._commit_within_budget(changes, expected_head, idem, headline, body)
        finally:
            self._deadline = None

    def _commit_within_budget(
        self,
        changes: Sequence[FileChange],
        expected_head: str,
        idem: str,
        headline: str,
        body: str | None,
    ) -> str | None:
        head = expected_head.lower()
        effective = self._changed(changes, head)
        if not effective:
            log.info("journal commit no-op idem=%s", idem)
            return None
        additions = [
            {"path": c.path, "contents": base64.b64encode(c.content).decode("ascii")}
            for c in effective
            if c.content is not None
        ]
        deletions = [{"path": c.path} for c in effective if c.content is None]
        file_changes: dict[str, Any] = {}
        if additions:
            file_changes["additions"] = additions
        if deletions:
            file_changes["deletions"] = deletions
        commit_message: dict[str, str] = {"headline": headline}
        if body:
            commit_message["body"] = body
        variables: dict[str, Any] = {
            "input": {
                "branch": {"repositoryNameWithOwner": self._repo, "branchName": self._branch},
                "message": commit_message,
                "fileChanges": file_changes,
                "expectedHeadOid": head,
            }
        }
        return self._send_mutation(variables, idem, head)

    def _send_mutation(self, variables: dict[str, Any], idem: str, head: str) -> str:
        rate_retries = 0
        resent = False
        while True:
            exc: Exception | None = None
            response: httpx.Response | None = None
            try:
                response = self._raw_post(_MUTATION, variables, MUTATION_TIMEOUT)
            except (httpx.TimeoutException, httpx.TransportError) as caught:
                exc = caught
            outcome = classify_outcome(exc, response)
            log.info("journal commit outcome=%s idem=%s", outcome, idem)
            if outcome == "committed":
                assert response is not None
                oid = str(response.json()["data"]["createCommitOnBranch"]["commit"]["oid"])
                self.last_commit_oid = oid
                return oid[:7]
            if outcome == "rejected":
                assert response is not None
                actual = "unknown"
                for error in response.json().get("errors") or []:
                    found = _STALE_RE.search(str(error.get("message", "")))
                    if found:
                        actual = found.group(1).lower()
                        break
                if resent:
                    # The first attempt may have landed late and moved the head under the resend.
                    landed = self._resolve_ambiguous(idem, head)
                    if len(landed) == 1:
                        self.last_commit_oid = landed[0]
                        return landed[0][:7]
                    if len(landed) >= 2:
                        raise AmbiguousCommitOutcome(
                            f"idempotency invariant violated: token {idem} landed "
                            f"{len(landed)} times"
                        )
                raise CASConflict(f"HEAD moved: expected {head}, now {actual}")
            if outcome == "rate_limited":
                assert response is not None
                if rate_retries >= RATE_LIMIT_RETRIES:
                    raise BackendUnavailable("GitHub rate limit exhausted; commit not sent")
                rate_retries += 1
                self._sleep_within_budget(_rate_limit_wait(response))
                continue
            if outcome == "auth_error":
                raise BackendUnavailable("GitHub rejected IDX_GITHUB_TOKEN (401)")
            if outcome == "error":
                if response is None:
                    raise GraphQLCommitError("commit failed with no response")
                raise GraphQLCommitError(
                    _redact_str(
                        f"unrecognized GitHub response (HTTP {response.status_code}): "
                        f"{response.text[:300]}",
                        self._token,
                    )
                )
            # ambiguous: the server may or may not have applied it
            landed = self._resolve_ambiguous(idem, head)
            if len(landed) == 1:
                self.last_commit_oid = landed[0]
                return landed[0][:7]
            if len(landed) >= 2:
                raise AmbiguousCommitOutcome(
                    f"idempotency invariant violated: token {idem} landed {len(landed)} times"
                )
            if resent:
                raise AmbiguousCommitOutcome(
                    f"commit {idem} unresolved after one resend; it may still land -- "
                    "inspect history before retrying"
                )
            resent = True
