# ruff: noqa: E501
"""scripts/probe_graphql_journal.py -- Phase 16 live probes for GraphQLBackend assumptions.

Standalone, throwaway-style harness (never imported by `engine/` or `mcp_servers/`, never
wired into pytest/CI). It settles research assumptions A1, A2, A3, A5, A6, A8 and A9 from
16-RESEARCH.md against the private scratch repo `Vegant12/vinn-journal-contract`
(A7, branch protection, is checked with `gh api` by the operator).

Usage:
    JOURNAL_CONTRACT_GITHUB_PAT="$(gcloud secrets versions access latest \
        --secret=vinn-journal-contract-github-token --project=vinn-idx)" \
        uv run python scripts/probe_graphql_journal.py --repo Vegant12/vinn-journal-contract

    JOURNAL_PROD_GITHUB_PAT="$(gcloud secrets versions access latest \
        --secret=vinn-idx-journal-github-token --project=vinn-idx)" \
        uv run python scripts/probe_graphql_journal.py --repo Vegant12/vinn \
        --mode production-readonly

The PAT is read only from the environment, never printed, and every logged value passes
through `redact()`. All GraphQL paths/oids/refs travel as variables, never interpolated.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import time
import uuid
from pathlib import Path
from typing import Any

import httpx

GRAPHQL_URL = "https://api.github.com/graphql"
REST_URL = "https://api.github.com"
BRANCH = "main"
MAX_MUTATIONS = 8
MUTATION_PACE_SECONDS = 3.0
DEFAULT_OUT = Path(
    ".planning/phases/16-idx-journal-to-cloud-run-graphqlbackend-cutover/16-probe-log.jsonl"
)
LARGE_BYTES = 3_145_728

MUTATION = """
mutation($input: CreateCommitOnBranchInput!) {
  createCommitOnBranch(input: $input) {
    commit { oid url tree { oid } parents(first: 1) { nodes { oid tree { oid } } } }
  }
}
"""

HEAD_QUERY = """
query($owner: String!, $name: String!, $ref: String!) {
  repository(owner: $owner, name: $name) {
    ref(qualifiedName: $ref) { target { oid } }
  }
}
"""

_STATE: dict[str, Any] = {"mutations": 0, "token": "", "mode": "scratch", "client": None}
_HEADERS_SEEN: dict[str, str] = {}


def token_env_name(mode: str) -> str:
    return "JOURNAL_PROD_GITHUB_PAT" if mode == "production-readonly" else "JOURNAL_CONTRACT_GITHUB_PAT"


def get_token(mode: str) -> str:
    name = token_env_name(mode)
    value = os.environ.get(name)
    if not value:
        raise SystemExit(f"{name} is not set. Populate it from Secret Manager in this shell only.")
    return value


def redact(value: Any, secret: str) -> Any:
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


def _client() -> httpx.Client:
    client = _STATE["client"]
    if client is None:
        client = httpx.Client(timeout=httpx.Timeout(connect=5.0, read=30.0, write=10.0, pool=5.0))
        _STATE["client"] = client
    return client


def _record_headers(response: httpx.Response) -> None:
    for header in ("github-authentication-token-expiration", "x-ratelimit-remaining"):
        if header in response.headers:
            _HEADERS_SEEN[header] = response.headers[header]


def post(query: str, variables: dict[str, Any]) -> httpx.Response:
    """POST a GraphQL document. Always sends variables; never interpolates paths."""
    response = _client().post(
        GRAPHQL_URL,
        json={"query": query, "variables": variables},
        headers={"Authorization": f"Bearer {_STATE['token']}"},
    )
    _record_headers(response)
    return response


def mutate(variables: dict[str, Any]) -> httpx.Response:
    """The single mutation funnel. Forbidden in production-readonly mode."""
    if _STATE["mode"] == "production-readonly":
        raise RuntimeError("production-readonly: mutations forbidden")
    if _STATE["mutations"] >= MAX_MUTATIONS:
        raise SystemExit(f"mutation cap MAX_MUTATIONS={MAX_MUTATIONS} reached; stop and inspect")
    _STATE["mutations"] += 1
    time.sleep(MUTATION_PACE_SECONDS)
    return post(MUTATION, variables)


def gql(query: str, variables: dict[str, Any]) -> dict[str, Any]:
    response = post(query, variables)
    try:
        body = response.json()
    except ValueError:
        return {"http_status": response.status_code, "non_json": response.text[:200]}
    body["http_status"] = response.status_code
    return body


def read_head(repo: str) -> str:
    owner, name = repo.split("/", 1)
    body = gql(HEAD_QUERY, {"owner": owner, "name": name, "ref": f"refs/heads/{BRANCH}"})
    return str(body["data"]["repository"]["ref"]["target"]["oid"])


def commit_vars(
    repo: str,
    head: str,
    headline: str,
    additions: list[tuple[str, bytes]],
) -> dict[str, Any]:
    return {
        "input": {
            "branch": {"repositoryNameWithOwner": repo, "branchName": BRANCH},
            "message": {"headline": headline},
            "fileChanges": {
                "additions": [
                    {"path": p, "contents": base64.b64encode(c).decode()} for p, c in additions
                ]
            },
            "expectedHeadOid": head,
        }
    }


def git_blob_sha1(data: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()  # noqa: S324


def blob_query_vars(repo: str, expr: str) -> dict[str, Any]:
    owner, name = repo.split("/", 1)
    return {"owner": owner, "name": name, "expr": expr}


BLOB_QUERY = """
query($owner: String!, $name: String!, $expr: String!) {
  repository(owner: $owner, name: $name) {
    object(expression: $expr) {
      oid
      ... on Blob { byteSize isTruncated isBinary text }
    }
  }
}
"""


def probe_a1_noop_commit(repo: str) -> dict[str, Any]:
    """A1: does createCommitOnBranch accept a commit identical to the existing tree?"""
    head = read_head(repo)
    headline = ("x" * (220 - len(" [idem:00000000-0000-0000-0000-000000000000]"))) + (
        f" [idem:{uuid.uuid4()}]"
    )
    body = mutate(commit_vars(repo, head, headline, [("a.txt", b"v1\n")])).json()
    errors = body.get("errors")
    commit = ((body.get("data") or {}).get("createCommitOnBranch") or {}).get("commit")
    evidence: dict[str, Any] = {"headline_len": len(headline), "errors": errors}
    if commit is None:
        return {"id": "A1", "verdict": "REFUTED", "evidence": {**evidence, "note": "GitHub errored on no-op"}}
    parent = (commit["parents"]["nodes"] or [{}])[0]
    evidence.update(
        {
            "commit_created": True,
            "commit_oid": commit["oid"],
            "tree_oid": commit["tree"]["oid"],
            "parent_tree_oid": (parent.get("tree") or {}).get("oid"),
            "tree_identical": commit["tree"]["oid"] == (parent.get("tree") or {}).get("oid"),
        }
    )
    time.sleep(2)
    hist = gql(
        """
        query($owner: String!, $name: String!, $ref: String!) {
          repository(owner: $owner, name: $name) {
            ref(qualifiedName: $ref) {
              target { ... on Commit { history(first: 1) { nodes { oid messageHeadline message } } } }
            }
          }
        }
        """,
        {"owner": repo.split("/")[0], "name": repo.split("/")[1], "ref": f"refs/heads/{BRANCH}"},
    )
    nodes = hist["data"]["repository"]["ref"]["target"]["history"]["nodes"]
    evidence["headline_intact"] = bool(nodes) and nodes[0]["messageHeadline"] == headline
    evidence["observed_headline_len"] = len(nodes[0]["messageHeadline"]) if nodes else None
    # CONFIRMED = a no-op commit IS accepted (backend must pre-diff to avoid empty commits).
    return {"id": "A1", "verdict": "CONFIRMED", "evidence": evidence}


def probe_a2_tree_entries(repo: str) -> dict[str, Any]:
    """A2: can one Tree query return every blob's text under a directory?"""
    head = read_head(repo)
    query = """
    query($owner: String!, $name: String!, $expr: String!) {
      repository(owner: $owner, name: $name) {
        object(expression: $expr) {
          ... on Tree {
            entries { name type object { ... on Blob { oid text byteSize isTruncated isBinary } } }
          }
        }
      }
    }
    """
    body = gql(query, blob_query_vars(repo, f"{head}:positions"))
    obj = ((body.get("data") or {}).get("repository") or {}).get("object") or {}
    entries = obj.get("entries") or []
    texts = {e["name"]: (e.get("object") or {}).get("text") for e in entries}
    ok = all(texts.get(n) for n in ("AAAA.md", "BBBB.md"))
    return {
        "id": "A2",
        "verdict": "CONFIRMED" if ok else "REFUTED",
        "evidence": {"entry_names": sorted(texts), "text_lengths": {k: len(v or "") for k, v in texts.items()}, "errors": body.get("errors")},
    }


def probe_a3_truncation(repo: str) -> dict[str, Any]:
    """A3: does Blob.text truncate for a 3 MiB file, and does REST raw recover it?"""
    head = read_head(repo)
    body = gql(BLOB_QUERY, blob_query_vars(repo, f"{head}:big/large.txt"))
    obj = ((body.get("data") or {}).get("repository") or {}).get("object") or {}
    text = obj.get("text")
    evidence: dict[str, Any] = {
        "byteSize": obj.get("byteSize"),
        "isTruncated": obj.get("isTruncated"),
        "text_len": len(text) if text is not None else None,
        "errors": body.get("errors"),
    }
    if obj.get("oid"):
        owner, name = repo.split("/", 1)
        rest = _client().get(
            f"{REST_URL}/repos/{owner}/{name}/git/blobs/{obj['oid']}",
            headers={
                "Authorization": f"Bearer {_STATE['token']}",
                "Accept": "application/vnd.github.raw+json",
            },
        )
        _record_headers(rest)
        evidence["rest_status"] = rest.status_code
        evidence["rest_bytes"] = len(rest.content)
        evidence["rest_full"] = len(rest.content) == LARGE_BYTES
    verdict = "CONFIRMED" if obj.get("isTruncated") is True else "REFUTED"
    return {"id": "A3", "verdict": verdict, "evidence": evidence}


def probe_a5_blob_oid_parity(repo: str) -> dict[str, Any]:
    """A5: does git blob sha1 of locally-held bytes equal the GraphQL blob oid?"""
    head = read_head(repo)
    crlf = b"line1\r\nline2\r\n"
    utf8 = "Rp 1.000 — ü\n".encode()
    mutate(
        commit_vars(repo, head, f"probe A5 parity [idem:{uuid.uuid4()}]", [("parity/crlf.txt", crlf), ("parity/utf8.txt", utf8)])
    )
    time.sleep(5)
    head = read_head(repo)
    evidence: dict[str, Any] = {}
    ok = True
    for path, data in (("parity/crlf.txt", crlf), ("parity/utf8.txt", utf8)):
        body = gql(BLOB_QUERY, blob_query_vars(repo, f"{head}:{path}"))
        obj = ((body.get("data") or {}).get("repository") or {}).get("object") or {}
        expected = git_blob_sha1(data)
        text = obj.get("text")
        evidence[path] = {
            "oid_match": obj.get("oid") == expected,
            "text_bytes_match": text is not None and text.encode("utf-8") == data,
        }
        ok = ok and evidence[path]["oid_match"] and evidence[path]["text_bytes_match"]
    return {"id": "A5", "verdict": "CONFIRMED" if ok else "REFUTED", "evidence": evidence}


def probe_a6_permissions(repo: str) -> dict[str, Any]:
    """A6: is viewerPermission usable (WRITE/MAINTAIN/ADMIN) under this fine-grained PAT?"""
    owner, name = repo.split("/", 1)
    query = """
    query($o: String!, $n: String!) {
      viewer { login databaseId }
      repository(owner: $o, name: $n) { viewerPermission nameWithOwner }
      rateLimit { remaining resetAt cost }
    }
    """
    body = gql(query, {"o": owner, "n": name})
    data = body.get("data") or {}
    perm = (data.get("repository") or {}).get("viewerPermission")
    return {
        "id": "A6",
        "verdict": "CONFIRMED" if perm in {"WRITE", "MAINTAIN", "ADMIN"} else "REFUTED",
        "evidence": {
            "viewerPermission": perm,
            "viewer_login": (data.get("viewer") or {}).get("login"),
            "rateLimit": data.get("rateLimit"),
            "token_expiration_header": _HEADERS_SEEN.get("github-authentication-token-expiration"),
            "errors": body.get("errors"),
        },
    }


def probe_a8_committed_date(repo: str) -> dict[str, Any]:
    """A8: raw committedDate string and its UTC offset."""
    head = read_head(repo)
    query = """
    query($owner: String!, $name: String!, $expr: String!) {
      repository(owner: $owner, name: $name) {
        object(expression: $expr) {
          ... on Commit { history(first: 1, path: "a.txt") { nodes { committedDate } } }
        }
      }
    }
    """
    body = gql(query, blob_query_vars(repo, head))
    nodes = (((body.get("data") or {}).get("repository") or {}).get("object") or {}).get("history", {}).get("nodes") or []
    raw = nodes[0]["committedDate"] if nodes else None
    offset = None
    if raw:
        offset = "Z" if raw.endswith("Z") else raw[-6:]
    return {
        "id": "A8",
        "verdict": "CONFIRMED" if raw else "INCONCLUSIVE",
        "evidence": {"committedDate": raw, "utc_offset": offset, "errors": body.get("errors")},
    }


def probe_a9_signature(repo: str) -> dict[str, Any]:
    """A9: signature/author/committer shape of the latest API-created commit."""
    head = read_head(repo)
    query = """
    query($owner: String!, $name: String!, $expr: String!) {
      repository(owner: $owner, name: $name) {
        object(expression: $expr) {
          ... on Commit {
            signature { isValid state signer { login } }
            author { name email }
            committer { name email }
          }
        }
      }
    }
    """
    body = gql(query, blob_query_vars(repo, head))
    obj = ((body.get("data") or {}).get("repository") or {}).get("object") or {}
    return {
        "id": "A9",
        "verdict": "CONFIRMED" if obj else "INCONCLUSIVE",
        "evidence": {
            "signature": obj.get("signature"),
            "author": obj.get("author"),
            "committer": obj.get("committer"),
            "errors": body.get("errors"),
        },
    }


def append_log(path: Path, row: dict[str, Any], secret: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(redact(row, secret), sort_keys=True) + "\n")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", required=True, help="OWNER/NAME")
    parser.add_argument("--mode", choices=["scratch", "production-readonly"], default="scratch")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()

    secret = get_token(args.mode)
    _STATE["token"] = secret
    _STATE["mode"] = args.mode

    if args.mode == "production-readonly":
        probes = [probe_a6_permissions]
    else:
        probes = [
            probe_a6_permissions,
            probe_a2_tree_entries,
            probe_a3_truncation,
            probe_a1_noop_commit,
            probe_a5_blob_oid_parity,
            probe_a8_committed_date,
            probe_a9_signature,
        ]

    summary: list[str] = []
    for probe in probes:
        try:
            result = probe(args.repo)
        except Exception as exc:  # noqa: BLE001 -- a probe failure is evidence, not a crash
            result = {"id": probe.__name__, "verdict": "INCONCLUSIVE", "evidence": {"exception": repr(exc)}}
        row = {**result, "repo": args.repo, "mode": args.mode, "mutations_so_far": _STATE["mutations"]}
        append_log(args.out, row, secret)
        summary.append(f"{result['id']}: {result['verdict']}")

    try:
        head_oid: str | None = read_head(args.repo)
    except (TypeError, KeyError):
        head_oid = None  # repo not visible to this token; A6 evidence already logged
    head_row = {"id": "HEAD", "repo": args.repo, "mode": args.mode,
                "head_oid": head_oid, "mutations": _STATE["mutations"]}
    append_log(args.out, head_row, secret)
    print("\n".join(summary))
    print(f"mutations sent: {_STATE['mutations']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
