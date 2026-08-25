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

This module never writes. It probes.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from engine.journal.cas import JournalLockUnavailable, journal_lock, lock_path_for
from engine.ledger.store import LedgerFormatError, read_predictions


class JournalUnavailable(RuntimeError):
    """The journal cannot persist a write right now. Abort; do not produce analysis."""


class JournalHealth(BaseModel):
    model_config = ConfigDict(extra="forbid")

    writable: bool
    repo_root: str
    head: str | None  # 40-hex HEAD sha, None when unresolvable
    branch: str | None
    lock_path: str
    lock_free: bool
    positions_dir_present: bool
    ledger_readable: bool
    ledger_rows: int | None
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


def assert_journal_writable(repo: Path) -> None:
    """Raise JournalUnavailable naming every reason the journal cannot persist right now.
    Returns None (silently) when the journal is healthy. Every write tool calls this FIRST,
    before it computes anything -- a journal that cannot persist refuses at the door."""
    health = check_journal(repo)
    if not health.writable:
        raise JournalUnavailable("journal is not writable: " + "; ".join(health.reasons))
