"""In-memory GitHub for offline GraphQLBackend tests (JRNL-11).

Mirrors the shapes observed live in 16-PROBE-RESULT.md; 16-08 runs the same contract tests against
this fake and the real API so the two cannot drift. Observed behaviours reproduced here:

- A1: a createCommitOnBranch whose content is unchanged is ACCEPTED and creates an (empty) commit.
- A2: a Tree object returns every blob entry with its text in one response.
- A3: Blob.text truncates for large files (isTruncated true); REST raw-blob returns it all.
- A8: committedDate is UTC ("...Z").
- The real stale-head wording: "is at <actual> but expected <expected>" (type FORBIDDEN, HTTP 200).
- messageHeadline is NOT served (it truncates at 70 chars live); only `message` is.

Fault knobs let a test script lost responses, rate limits, unknown errors and truncation.
"""
from __future__ import annotations

import base64
import datetime as dt
import hashlib
import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import httpx

from engine.journal.paths import git_blob_sha

_OP_RE = re.compile(r"\s*(query|mutation)\s+(\w+)")
_GENESIS = dt.datetime(2026, 9, 29, 12, 0, 0, tzinfo=dt.UTC)


@dataclass
class FakeCommit:
    oid: str
    parent: str | None
    tree: dict[str, bytes]
    message: str
    committed_date: str  # ISO UTC, "2026-09-30T01:02:03Z"


def _tree_oid(tree: dict[str, bytes]) -> str:
    return hashlib.sha1(repr(sorted(tree.items())).encode()).hexdigest()  # noqa: S324


class FakeGitHub:
    def __init__(
        self,
        repo: str = "Vegant12/fake",
        initial: dict[str, bytes] | None = None,
        *,
        token: str = "test-token",
        branch: str = "main",
    ) -> None:
        self.repo = repo
        self.branch = branch
        self.expected_token = token
        self.commits: dict[str, FakeCommit] = {}
        self.mutation_count = 0
        self.query_log: list[str] = []
        self.request_bodies: list[dict[str, Any]] = []
        self.rest_requests: list[str] = []
        self._counter = 0
        # fault knobs
        self.drop_next_mutation_response = False
        self.fail_next_mutation_before_commit = False
        self.fail_hook: Callable[[], object] | None = None  # runs when a pre-commit failure fires
        self.rate_limit_next = 0
        self.rate_limit_op: str | None = "JournalCommit"  # None = any GraphQL operation
        self.next_mutation_errors: list[dict[str, Any]] | None = None
        self.status_for_all: int | None = None
        self.truncate_over_bytes: int | None = None
        self.next_committed_date: str | None = None
        self.rate_limit_remaining = 4990
        self.branch_head = self._make_commit(None, dict(initial or {}), "root")

    # -- commit machinery --

    def _make_commit(self, parent: str | None, tree: dict[str, bytes], message: str) -> str:
        self._counter += 1
        seed = f"{parent}{message}{sorted(tree.items())}{self._counter}"
        oid = hashlib.sha1(seed.encode()).hexdigest()  # noqa: S324
        if self.next_committed_date is not None:
            date = self.next_committed_date
            self.next_committed_date = None
        else:
            date = (_GENESIS + dt.timedelta(seconds=self._counter)).strftime("%Y-%m-%dT%H:%M:%SZ")
        self.commits[oid] = FakeCommit(oid, parent, dict(tree), message, date)
        return oid

    def push_external(self, changes: dict[str, bytes | None], message: str = "external") -> str:
        """Another writer (the Mac) advances the branch."""
        tree = dict(self.commits[self.branch_head].tree)
        for path, content in changes.items():
            if content is None:
                tree.pop(path, None)
            else:
                tree[path] = content
        self.branch_head = self._make_commit(self.branch_head, tree, message)
        return self.branch_head

    def tree_oid(self, commit_oid: str) -> str:
        """Tree id of a commit (A1: a no-op commit's tree equals its parent's)."""
        return _tree_oid(self.commits[commit_oid].tree)

    def history_messages(self) -> list[str]:
        """Commit messages on the branch, newest first."""
        return [c.message for c in self._walk(self.branch_head)]

    def _walk(self, start: str) -> list[FakeCommit]:
        out: list[FakeCommit] = []
        cur: str | None = start
        while cur is not None:
            commit = self.commits[cur]
            out.append(commit)
            cur = commit.parent
        return out

    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self._handle)

    # -- object resolution --

    def _resolve_rev(self, rev: str) -> FakeCommit | None:
        if rev == f"refs/heads/{self.branch}":
            return self.commits[self.branch_head]
        return self.commits.get(rev)

    def _blob_obj(self, data: bytes) -> dict[str, Any]:
        try:
            text = data.decode("utf-8")
            binary = False
        except UnicodeDecodeError:
            text = data.decode("utf-8", errors="replace")
            binary = True
        truncated = self.truncate_over_bytes is not None and len(data) > self.truncate_over_bytes
        return {
            "oid": git_blob_sha(data),
            "text": "" if truncated else text,
            "byteSize": len(data),
            "isTruncated": truncated,
            "isBinary": binary,
        }

    def _object(self, expression: str) -> dict[str, Any] | None:
        rev, _, path = expression.partition(":")
        commit = self._resolve_rev(rev)
        if commit is None:
            return None
        if path in commit.tree:
            return self._blob_obj(commit.tree[path])
        prefix = path.rstrip("/") + "/" if path else ""
        children: dict[str, str] = {}
        for p in commit.tree:
            if p.startswith(prefix):
                rest = p[len(prefix) :]
                head, sep, _ = rest.partition("/")
                children[head] = "tree" if sep else "blob"
        if not children:
            return None
        entries: list[dict[str, Any]] = []
        for name in sorted(children):
            entry: dict[str, Any] = {"name": name, "type": children[name]}
            if children[name] == "blob":
                entry["object"] = self._blob_obj(commit.tree[prefix + name])
            entries.append(entry)
        return {"entries": entries}

    # -- HTTP --

    def _json(self, payload: dict[str, Any], status: int = 200) -> httpx.Response:
        return httpx.Response(
            status,
            json=payload,
            headers={"x-ratelimit-remaining": str(self.rate_limit_remaining)},
        )

    def _handle(self, request: httpx.Request) -> httpx.Response:
        assert request.headers.get("authorization") == f"Bearer {self.expected_token}", (
            "request missing the expected bearer token"
        )
        if self.status_for_all is not None:
            return httpx.Response(self.status_for_all, json={"message": "Bad credentials"})
        if request.method == "GET":
            return self._rest(request)
        body = json.loads(request.content)
        self.request_bodies.append(body)
        query = str(body["query"])
        variables: dict[str, Any] = body.get("variables") or {}
        match = _OP_RE.match(query)
        assert match is not None, f"unparseable operation: {query[:40]!r}"
        op = match.group(2)
        self.query_log.append(op)
        if self.rate_limit_next > 0 and self.rate_limit_op in (None, op):
            self.rate_limit_next -= 1
            return httpx.Response(
                403,
                json={"message": "You have exceeded a secondary rate limit"},
                headers={"retry-after": "1", "x-ratelimit-remaining": "0"},
            )
        handler = getattr(self, f"_op_{op}", None)
        assert handler is not None, f"unknown operation {op}"
        result: httpx.Response = handler(request, variables)
        return result

    def _rest(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        self.rest_requests.append(path)
        m = re.fullmatch(rf"/repos/{re.escape(self.repo)}/git/blobs/([0-9a-f]{{40}})", path)
        assert m is not None, f"unexpected REST path {path}"
        assert request.headers.get("accept") == "application/vnd.github.raw+json"
        for commit in self.commits.values():
            for data in commit.tree.values():
                if git_blob_sha(data) == m.group(1):
                    return httpx.Response(200, content=data)
        return httpx.Response(404, json={"message": "Not Found"})

    def _repo_ok(self, variables: dict[str, Any]) -> bool:
        return f"{variables.get('owner')}/{variables.get('name')}" == self.repo

    def _not_found(self) -> httpx.Response:
        return self._json(
            {
                "data": {"repository": None},
                "errors": [{"type": "NOT_FOUND", "message": "Could not resolve to a Repository"}],
            }
        )

    # -- query operations --

    def _op_JournalHead(self, request: httpx.Request, v: dict[str, Any]) -> httpx.Response:
        if not self._repo_ok(v):
            return self._not_found()
        return self._json(
            {"data": {"repository": {"ref": {"target": {"oid": self.branch_head}}}}}
        )

    def _op_JournalReadHead(self, request: httpx.Request, v: dict[str, Any]) -> httpx.Response:
        if not self._repo_ok(v):
            return self._not_found()
        obj = self._object(str(v["expr"]))
        blob = {"oid": obj["oid"]} if obj is not None and "oid" in obj else None
        return self._json(
            {
                "data": {
                    "repository": {
                        "ref": {"target": {"oid": self.branch_head}},
                        "object": blob if blob is not None else None,
                    }
                }
            }
        )

    def _op_JournalReadFiles(self, request: httpx.Request, v: dict[str, Any]) -> httpx.Response:
        if not self._repo_ok(v):
            return self._not_found()
        repo: dict[str, Any] = {}
        i = 0
        while f"e{i}" in v:
            obj = self._object(str(v[f"e{i}"]))
            repo[f"f{i}"] = obj if obj is not None and "oid" in obj else None
            i += 1
        return self._json({"data": {"repository": repo}})

    def _op_JournalListDir(self, request: httpx.Request, v: dict[str, Any]) -> httpx.Response:
        if not self._repo_ok(v):
            return self._not_found()
        obj = self._object(str(v["expr"]))
        if obj is not None and "oid" in obj:
            obj = {}  # a Blob does not match `... on Tree`
        return self._json({"data": {"repository": {"object": obj}}})

    def _op_JournalHistory(self, request: httpx.Request, v: dict[str, Any]) -> httpx.Response:
        if not self._repo_ok(v):
            return self._not_found()
        nodes = [
            {"oid": c.oid, "message": c.message}
            for c in self._walk(self.branch_head)[: int(v["n"])]
        ]
        return self._json(
            {"data": {"repository": {"ref": {"target": {"history": {"nodes": nodes}}}}}}
        )

    def _op_JournalLastCommitDate(
        self, request: httpx.Request, v: dict[str, Any]
    ) -> httpx.Response:
        if not self._repo_ok(v):
            return self._not_found()
        commit = self._resolve_rev(str(v["at"]))
        if commit is None:
            return self._json({"data": {"repository": {"object": None}}})
        path = str(v["path"])
        nodes: list[dict[str, str]] = []
        for c in self._walk(commit.oid):
            parent_tree = self.commits[c.parent].tree if c.parent else {}
            if c.tree.get(path) != parent_tree.get(path):
                nodes.append({"committedDate": c.committed_date})
                break
        return self._json(
            {"data": {"repository": {"object": {"history": {"nodes": nodes}}}}}
        )

    def _op_JournalProbe(self, request: httpx.Request, v: dict[str, Any]) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "data": {
                    "viewer": {"login": "fake-user"},
                    "repository": {
                        "viewerPermission": "ADMIN",
                        "ref": {"target": {"oid": self.branch_head}},
                    },
                    "rateLimit": {
                        "remaining": self.rate_limit_remaining,
                        "resetAt": "2026-10-01T05:00:00Z",
                    },
                }
            },
            headers={"github-authentication-token-expiration": "2027-09-29 17:00:00 UTC"},
        )

    # -- mutation --

    def _op_JournalCommit(self, request: httpx.Request, v: dict[str, Any]) -> httpx.Response:
        if self.fail_next_mutation_before_commit:
            self.fail_next_mutation_before_commit = False
            if self.fail_hook is not None:
                self.fail_hook()
            raise httpx.ReadTimeout("not landed", request=request)
        if self.next_mutation_errors is not None:
            errors = self.next_mutation_errors
            self.next_mutation_errors = None
            return self._json({"data": {"createCommitOnBranch": None}, "errors": errors})
        inp: dict[str, Any] = v["input"]
        assert inp["branch"]["repositoryNameWithOwner"] == self.repo
        expected = str(inp["expectedHeadOid"])
        if expected != self.branch_head:
            return self._json(
                {
                    "data": {"createCommitOnBranch": None},
                    "errors": [
                        {
                            "type": "FORBIDDEN",
                            "message": f"is at {self.branch_head} but expected {expected}",
                        }
                    ],
                }
            )
        tree = dict(self.commits[self.branch_head].tree)
        changes: dict[str, Any] = inp.get("fileChanges") or {}
        for addition in changes.get("additions") or []:
            tree[addition["path"]] = base64.b64decode(addition["contents"])
        for deletion in changes.get("deletions") or []:
            tree.pop(deletion["path"], None)
        msg = inp["message"]
        message = msg["headline"] + (f"\n\n{msg['body']}" if msg.get("body") else "")
        # An unchanged tree is accepted and still creates a commit (A1: no-op is NOT rejected).
        oid = self._make_commit(self.branch_head, tree, message)
        self.branch_head = oid
        self.mutation_count += 1
        if self.drop_next_mutation_response:
            self.drop_next_mutation_response = False
            raise httpx.ReadTimeout("dropped", request=request)
        return self._json(
            {
                "data": {
                    "createCommitOnBranch": {
                        "commit": {"oid": oid, "url": f"https://github.com/{self.repo}/commit/{oid}"}
                    }
                }
            }
        )
