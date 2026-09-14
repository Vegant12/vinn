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
import datetime as dt  # noqa: F401 -- retained for scenario timestamping in later tasks
import json
import os
import re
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
    repo is an abort condition, not a warning.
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
        raise SystemExit(
            f"scratch repo {GITHUB_OWNER}/{name} is not PRIVATE ({parsed}) -- aborting. "
            "CLAUDE.md's private-repo constraint is regulatory: a public repo is publication."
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


def attempt_commit(
    client: httpx.Client, variables: dict[str, Any], *, timeout: httpx.Timeout | None = None
) -> httpx.Response:
    """POST the createCommitOnBranch mutation. Does NOT raise on a GraphQL-level error body
    -- the caller classifies the outcome."""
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

    with httpx.Client() as client:
        if args.scenario == "baseline":
            result = scenario_baseline(client, repo, args.log, secret)
            print(f"VERDICT: {'PASS' if result['outcome'] == 'pass' else 'FAIL'}")
            return 0 if result["outcome"] == "pass" else 1

        # lost-response and two-writer-race are wired in Tasks 2/3.
        raise SystemExit(f"scenario {args.scenario!r} is not yet implemented")


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
