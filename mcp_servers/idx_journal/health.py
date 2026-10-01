"""mcp_servers/idx_journal/health.py -- JRNL-07.

"An unreachable journal aborts the pipeline rather than producing unpersistable analysis"
(REQUIREMENTS.md), and PROJECT.md's Availability constraint says the same thing: "If the journal
MCP is unreachable, LLM pipelines abort rather than produce analysis they cannot persist."

Phase 8 owns two halves of that. This module is the half idx-journal itself can guarantee:
  1. Every write tool calls assert_journal_writable() BEFORE it computes anything, so a journal
     that cannot persist refuses at the door instead of failing after the caller has already
     spent tokens.
  2. Failure is an exception (JournalUnavailable), never a success-shaped Envelope. A caller
     cannot read a refusal as a completed write.
The other half -- an orchestrator that calls journal_health() before dispatching analysis and
aborts on a false -- is Phase 9's PIPE-17 contract, and is documented in RUNBOOK.md rather than
enforced here, because there is no orchestrator to enforce it against yet.

D-04 (Phase 16): health is backend-aware. On the GraphQL backend (Cloud Run) a lock file has no
meaning, so health means: the API is reachable, the token is valid, the token has write permission
on the repo, the branch head is readable, positions/ exists, ledger/predictions.jsonl parses, and
the GraphQL rate budget is not nearly spent. Probes cost rate-limit points, so the write path
(assert_journal_writable) issues exactly ONE JournalProbe query, and journal_health runs the full
probe (head tree reads of positions/ and the ledger as well).

This module never writes. It probes.
"""
from __future__ import annotations

import datetime as dt
import subprocess
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from engine.journal.backend import BackendUnavailable, JournalBackend, LocalCloneBackend
from engine.journal.cas import JournalLockUnavailable, journal_lock, lock_path_for
from engine.journal.graphql_backend import GraphQLBackend
from engine.ledger.store import LedgerFormatError, parse_predictions, read_predictions

_WRITE_PERMISSIONS = frozenset({"WRITE", "MAINTAIN", "ADMIN"})
_RATE_FLOOR = 100
_EXPIRY_WARN_DAYS = 14


class JournalUnavailable(RuntimeError):
    """The journal cannot persist a write right now. Abort; do not produce analysis."""


class JournalHealth(BaseModel):
    """Local-only fields (repo_root, lock_path, lock_free) are None on the graphql backend (D-04:
    a lock file has no meaning on Cloud Run)."""

    model_config = ConfigDict(extra="forbid")

    writable: bool
    backend: Literal["local", "graphql"] = "local"
    repo_root: str | None = None
    head: str | None = None  # 40-hex HEAD sha, None when unresolvable
    branch: str | None = None
    lock_path: str | None = None
    lock_free: bool | None = None
    positions_dir_present: bool
    ledger_readable: bool
    ledger_rows: int | None
    viewer_login: str | None = None
    viewer_permission: str | None = None
    rate_limit_remaining: int | None = None
    token_expires_at: str | None = None
    warnings: list[str] = Field(default_factory=list)
    reasons: list[str]  # empty iff writable


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=repo, check=True, capture_output=True, text=True
    ).stdout.strip()


def check_journal(repo: Path, *, probe_timeout: float = 0.25) -> JournalHealth:
    """Probe -- never write -- whether `repo` can accept a commit right now.

    Every probe runs, accumulating `reasons` rather than short-circuiting: a caller debugging a
    broken journal wants every reason at once, not the first one found. `probe_timeout` is
    deliberately independent of Settings.journal_lock_timeout_seconds (the WRITE timeout) -- a
    health check must answer fast even when the write path is configured to wait much longer.
    """
    reasons: list[str] = []
    head: str | None = None
    branch: str | None = None
    lock_free = False
    ledger_readable = True
    ledger_rows: int | None = None

    is_git_repo = True
    try:
        _git(repo, "rev-parse", "--show-toplevel")
    except (subprocess.CalledProcessError, OSError):
        is_git_repo = False
        reasons.append(f"{repo} is not a git working tree")

    if is_git_repo:
        try:
            head = _git(repo, "rev-parse", "HEAD").lower()
        except subprocess.CalledProcessError:
            reasons.append("HEAD is unresolvable (empty repository?)")

        try:
            branch = _git(repo, "rev-parse", "--abbrev-ref", "HEAD")
            if branch == "HEAD":
                reasons.append(
                    "HEAD is detached; a commit here would not advance any branch"
                )
        except subprocess.CalledProcessError:
            branch = None

        try:
            with journal_lock(repo, timeout=probe_timeout):
                pass
            lock_free = True
        except JournalLockUnavailable:
            lock_free = False
            reasons.append(f"another writer holds {lock_path_for(repo)}")

    positions_dir_present = (repo / "positions").is_dir()
    if not positions_dir_present:
        reasons.append("positions/ is missing")

    ledger_path = repo / "ledger" / "predictions.jsonl"
    try:
        rows = read_predictions(ledger_path)
        ledger_readable = True
        ledger_rows = len(rows)
    except LedgerFormatError as exc:
        ledger_readable = False
        ledger_rows = None
        reasons.append(f"ledger/predictions.jsonl: {exc}")

    return JournalHealth(
        writable=not reasons,
        backend="local",
        repo_root=str(repo),
        head=head,
        branch=branch,
        lock_path=str(lock_path_for(repo)),
        lock_free=lock_free,
        positions_dir_present=positions_dir_present,
        ledger_readable=ledger_readable,
        ledger_rows=ledger_rows,
        reasons=reasons,
    )


def _parse_expiry(raw: str) -> dt.datetime | None:
    """GitHub serves e.g. '2027-09-29 17:00:00 UTC'."""
    text = raw.strip()
    if text.endswith(" UTC"):
        text = text[: -len(" UTC")]
    try:
        parsed = dt.datetime.fromisoformat(text)
    except ValueError:
        return None
    return parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=dt.UTC)


def check_journal_graphql(backend: GraphQLBackend, *, full: bool = True) -> JournalHealth:
    """Probe -- never mutate -- whether the GraphQL backend can accept a commit right now.

    `full=False` is the write-path gate: it spends exactly one GraphQL query (JournalProbe) and
    does NOT read positions/ or the ledger (positions_dir_present/ledger_readable are reported
    True and ledger_rows None) to save rate budget. `full=True` (journal_health) also reads both
    at the probed head.
    """
    probe = backend.probe()
    reasons: list[str] = []
    warnings: list[str] = []
    positions_present = True
    ledger_readable = True
    ledger_rows: int | None = None

    if probe.error:
        reasons.append(f"GitHub API: {probe.error}")
    elif probe.head is None:
        reasons.append("branch head unreadable")

    if not probe.error:
        if probe.viewer_permission is None:
            warnings.append(
                "viewerPermission unavailable for this token; write permission is proven "
                "only by a real commit"
            )
        elif probe.viewer_permission not in _WRITE_PERMISSIONS:
            reasons.append(
                f"token lacks write permission on {backend.repo} "
                f"(viewerPermission={probe.viewer_permission})"
            )
        if probe.rate_remaining is not None and probe.rate_remaining < _RATE_FLOOR:
            reasons.append(
                f"GitHub GraphQL rate budget nearly exhausted "
                f"({probe.rate_remaining} points left; resets at {probe.rate_reset_at})"
            )
    if probe.token_expires_at:
        expiry = _parse_expiry(probe.token_expires_at)
        if expiry is not None and expiry - dt.datetime.now(dt.UTC) <= dt.timedelta(
            days=_EXPIRY_WARN_DAYS
        ):
            warnings.append(f"IDX_GITHUB_TOKEN expires {probe.token_expires_at}")

    if full and probe.head is not None:
        try:
            positions_present = backend.list_dir("positions", at=probe.head) is not None
        except BackendUnavailable as exc:
            positions_present = False
            reasons.append(f"GitHub API: {exc}")
        if not positions_present and not any(r.startswith("GitHub API") for r in reasons):
            reasons.append("positions/ is missing")
        try:
            raw = backend.read_file("ledger/predictions.jsonl", at=probe.head)
            rows = parse_predictions(
                (raw or b"").decode("utf-8"), source="ledger/predictions.jsonl"
            )
            ledger_rows = len(rows)
        except LedgerFormatError as exc:
            ledger_readable = False
            reasons.append(f"ledger/predictions.jsonl: {exc}")
        except UnicodeDecodeError:
            ledger_readable = False
            reasons.append("ledger/predictions.jsonl: not valid UTF-8")
        except BackendUnavailable as exc:
            ledger_readable = False
            reasons.append(f"GitHub API: {exc}")

    return JournalHealth(
        writable=not reasons,
        backend="graphql",
        repo_root=None,
        head=probe.head,
        branch=backend.branch,
        lock_path=None,
        lock_free=None,
        positions_dir_present=positions_present,
        ledger_readable=ledger_readable,
        ledger_rows=ledger_rows,
        viewer_login=probe.viewer_login,
        viewer_permission=probe.viewer_permission,
        rate_limit_remaining=probe.rate_remaining,
        token_expires_at=probe.token_expires_at,
        warnings=warnings,
        reasons=reasons,
    )


def check_journal_backend(backend: JournalBackend) -> JournalHealth:
    if isinstance(backend, LocalCloneBackend):
        return check_journal(backend.repo_root)
    if isinstance(backend, GraphQLBackend):
        return check_journal_graphql(backend)
    raise TypeError(f"unsupported journal backend: {type(backend).__name__}")


def assert_journal_writable(target: Path | JournalBackend) -> None:
    """Raise JournalUnavailable naming every reason the journal cannot persist right now.
    Returns None (silently) when the journal is healthy. Every write tool calls this FIRST,
    before it computes anything -- a journal that cannot persist refuses at the door."""
    if isinstance(target, Path):
        health = check_journal(target)
    elif isinstance(target, LocalCloneBackend):
        health = check_journal(target.repo_root)
    elif isinstance(target, GraphQLBackend):
        health = check_journal_graphql(target, full=False)
    else:
        raise TypeError(f"unsupported journal backend: {type(target).__name__}")
    if not health.writable:
        raise JournalUnavailable("journal is not writable: " + "; ".join(health.reasons))
