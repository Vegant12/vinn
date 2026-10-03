"""engine/reflection/evidence.py -- R-02: the operator script assembles evidence from the local
journal clone at a pinned head. No JournalBackend Protocol or GraphQL history methods are added.

A shallow clone is refused (EvidenceUnverifiable): silently producing fewer citations would make
the detectors under-count without anyone noticing.
"""
from __future__ import annotations

import datetime as dt
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from zoneinfo import ZoneInfo

from engine.analysis.artifact_io import parse_artifact
from engine.reflection.loaders import parse_override_rows
from engine.schema.analysis_artifact import AnalysisArtifact
from engine.schema.override import OverrideEntry

POSITION_PATH_RE = re.compile(r"^positions/[A-Z]{4}\.md$")
R3_PATH_RE = re.compile(r"^analysis/([A-Z]{4})/(\d{4}-\d{2}-\d{2})/r3\.md$")
JAKARTA = ZoneInfo("Asia/Jakarta")
OVERRIDES_REL = "ledger/overrides.jsonl"


class EvidenceUnverifiable(RuntimeError):
    """Evidence cannot be verified from this clone (e.g. shallow history)."""


@dataclass(frozen=True)
class ThesisRevision:
    sha: str
    path: str
    ticker: str
    date: dt.date
    subject: str
    before: str | None  # file text at first parent; None on creation
    after: str | None  # file text at sha; None on deletion


@dataclass(frozen=True)
class R3Record:
    path: str
    ticker: str
    date: dt.date
    artifact: AnalysisArtifact


@dataclass(frozen=True)
class EvidenceBundle:
    head: str
    revisions: tuple[ThesisRevision, ...]
    overrides: tuple[OverrideEntry, ...]
    r3_artifacts: tuple[R3Record, ...]

    @property
    def evidence_through(self) -> dt.date | None:
        dates = [r.date for r in self.revisions]
        dates += [o.ts for o in self.overrides]
        dates += [r.date for r in self.r3_artifacts]
        return max(dates) if dates else None


def _git(repo_root: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=repo_root, check=True, capture_output=True, text=True
    ).stdout


def _show(repo_root: Path, rev: str, path: str) -> str | None:
    r = subprocess.run(
        ["git", "show", f"{rev}:{path}"], cwd=repo_root, capture_output=True, text=True
    )
    if r.returncode == 0:
        return r.stdout
    if "does not exist in" in r.stderr or "exists on disk, but not in" in r.stderr:
        return None
    raise RuntimeError(f"git show {rev}:{path} failed: {r.stderr.strip()}")


def gather_evidence(repo_root: Path, *, at: str = "HEAD") -> EvidenceBundle:
    if _git(repo_root, "rev-parse", "--is-shallow-repository").strip() == "true":
        raise EvidenceUnverifiable(
            "shallow clone: thesis-diff citations cannot be verified; "
            "run `git fetch --unshallow` first"
        )
    head = _git(
        repo_root, "rev-parse", "--verify", "--end-of-options", f"{at}^{{commit}}"
    ).strip().lower()

    revisions: list[ThesisRevision] = []
    shas = _git(repo_root, "log", "--format=%H", head, "--", "positions/").split()
    for sha in reversed(shas):
        ci, subject = _git(repo_root, "show", "-s", "--format=%cI%x1f%s", sha).strip().split(
            "\x1f", 1
        )
        date = dt.datetime.fromisoformat(ci).astimezone(JAKARTA).date()
        paths = _git(
            repo_root, "diff-tree", "--no-commit-id", "--name-only", "-r", "--root", sha,
            "--", "positions/",
        ).split()
        parents = _git(repo_root, "rev-list", "--parents", "-n", "1", sha).split()[1:]
        for path in paths:
            if not POSITION_PATH_RE.match(path):
                continue
            before = _show(repo_root, f"{sha}^", path) if parents else None
            after = _show(repo_root, sha, path)
            revisions.append(
                ThesisRevision(
                    sha=sha.lower(), path=path, ticker=path[len("positions/"):-3],
                    date=date, subject=subject, before=before, after=after,
                )
            )

    overrides = parse_override_rows(
        _show(repo_root, head, OVERRIDES_REL) or "", source=OVERRIDES_REL
    )

    r3: list[R3Record] = []
    listing = _git(repo_root, "ls-tree", "-r", "--name-only", head, "--", "analysis/").splitlines()
    for path in sorted(listing):
        m = R3_PATH_RE.match(path)
        if not m:
            continue
        text = _show(repo_root, head, path)
        if text is None:
            continue
        r3.append(
            R3Record(
                path=path, ticker=m.group(1), date=dt.date.fromisoformat(m.group(2)),
                artifact=parse_artifact(text),
            )
        )
    return EvidenceBundle(
        head=head, revisions=tuple(revisions), overrides=overrides, r3_artifacts=tuple(r3)
    )
