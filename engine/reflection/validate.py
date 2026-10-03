"""engine/reflection/validate.py -- D-05, D-09, REFL-06, REFL-07.

The ONE citation resolver and the lessons validators shared by write_lessons, get_lessons and CI.
Git access happens only through an injected JournalBackend.
"""
from __future__ import annotations

import datetime as dt
import subprocess
import zoneinfo
from collections.abc import Callable, Sequence
from typing import Literal

from engine.journal.backend import JournalBackend
from engine.reflection.loaders import BannedTermsPolicy, banned_term_hits
from engine.reflection.select import floor_violations
from engine.schema.analysis_artifact import rating_vocabulary_hits
from engine.schema.lesson import (
    ArtifactCitation,
    Lesson,
    OverrideCitation,
    ThesisDiffCitation,
    citation_key,
)
from engine.schema.override import OverrideEntry

CitationStatus = Literal["resolved", "unresolved", "unverifiable"]
Resolver = Callable[[ThesisDiffCitation | OverrideCitation | ArtifactCitation], CitationStatus]

_JAKARTA = zoneinfo.ZoneInfo("Asia/Jakarta")
_TEXT_FIELDS = ("observation", "hypothesis", "superseded_reason")


def _commit_known(backend: JournalBackend, sha: str) -> bool:
    """True unless a local clone positively lacks the commit (e.g. shallow clone, Pitfall 4).
    Backends without a local repo (GraphQL) return None only for a missing path, so True."""
    root = getattr(backend, "repo_root", None)
    if root is None:
        return True
    proc = subprocess.run(
        ["git", "cat-file", "-e", f"{sha}^{{commit}}"], cwd=root, capture_output=True
    )
    return proc.returncode == 0


def _provenance_ok(root: object, citation: ThesisDiffCitation, head: str) -> bool:
    """WR-01: the cited commit must itself have touched the path, carry the cited Jakarta commit
    date, and be an ancestor of `head`. Only checkable against a local clone."""
    def run(*args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(["git", *args], cwd=str(root), capture_output=True, text=True)

    touched = run(
        "diff-tree", "--no-commit-id", "--name-only", "-r", "--root", citation.sha,
        "--", citation.path,
    )
    if touched.returncode != 0 or citation.path not in touched.stdout.split():
        return False
    shown = run("show", "-s", "--format=%cI", citation.sha)
    if shown.returncode != 0:
        return False
    date = dt.datetime.fromisoformat(shown.stdout.strip()).astimezone(_JAKARTA).date()
    if date != citation.date:
        return False
    return run("merge-base", "--is-ancestor", citation.sha, head).returncode == 0


def resolve_citation(
    citation: ThesisDiffCitation | OverrideCitation | ArtifactCitation,
    *,
    backend: JournalBackend,
    head: str,
    overrides: Sequence[OverrideEntry],
) -> CitationStatus:
    if isinstance(citation, ThesisDiffCitation):
        try:
            data = backend.read_file(citation.path, at=citation.sha)
        except subprocess.CalledProcessError:
            return "unverifiable"  # object missing (e.g. shallow clone): never a false pass
        if data is not None:
            root = getattr(backend, "repo_root", None)
            if root is None:
                return "resolved"
            if not _commit_known(backend, citation.sha):
                return "unverifiable"
            return "resolved" if _provenance_ok(root, citation, head) else "unresolved"
        # `git show` reports "path does not exist in <rev>" for a missing OBJECT too, so a None
        # from a local clone is ambiguous. Disambiguate: an absent commit is unverifiable.
        return "unresolved" if _commit_known(backend, citation.sha) else "unverifiable"
    if isinstance(citation, OverrideCitation):
        found = any(o.id == citation.id and o.ts == citation.date for o in overrides)
        return "resolved" if found else "unresolved"
    return "resolved" if backend.read_file(citation.path, at=head) is not None else "unresolved"


def text_violations(lesson: Lesson, *, banned: BannedTermsPolicy) -> list[str]:
    out: list[str] = []
    for field in _TEXT_FIELDS:
        value = getattr(lesson, field)
        if value is None:
            continue
        for cls in banned_term_hits(value, banned):
            out.append(f"{lesson.id}.{field}: banned term class {cls} (REFL-07)")
        for hit in rating_vocabulary_hits(value):
            out.append(f"{lesson.id}.{field}: rating vocabulary {hit} (R-tier never rates)")
    return out


def check_lessons_file(
    lessons: Sequence[Lesson], *, floor: int, banned: BannedTermsPolicy, resolve: Resolver
) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()
    for lesson in lessons:
        if lesson.id in seen:
            out.append(f"{lesson.id}: duplicate id")
        seen.add(lesson.id)
    per_kind: dict[str, int] = {}
    for lesson in lessons:
        if lesson.status != "superseded":
            per_kind[lesson.kind] = per_kind.get(lesson.kind, 0) + 1
    for kind, n in sorted(per_kind.items()):
        if n > 1:
            out.append(f"kind {kind}: {n} non-superseded lessons; at most one")
    out.extend(floor_violations(lessons, floor=floor))
    for lesson in lessons:
        out.extend(text_violations(lesson, banned=banned))
    for lesson in lessons:
        for c in lesson.citations:
            status = resolve(c)
            if status != "resolved":
                out.append(f"{lesson.id}: citation {citation_key(c)} is {status} (D-05)")
    return out


def check_lessons_update(
    existing: Sequence[Lesson],
    new: Sequence[Lesson],
    *,
    floor: int,
    banned: BannedTermsPolicy,
    resolve: Resolver,
) -> list[str]:
    out: list[str] = []
    new_by_id = {x.id: x for x in new}
    for old in existing:
        cur = new_by_id.get(old.id)
        if cur is None:
            out.append(
                f"{old.id}: missing from update; D-09: lessons are superseded, never deleted"
            )
        elif old.status == "superseded" and cur != old:
            out.append(f"{old.id}: D-09: superseded entries are immutable")
    out.extend(check_lessons_file(new, floor=floor, banned=banned, resolve=resolve))
    return out
