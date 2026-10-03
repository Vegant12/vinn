"""engine/reflection/detectors.py -- D-06 conformance detectors. Pure: takes an EvidenceBundle.

Scope (D-06): process-conformance patterns only. Nothing here reads price data or outcomes (price
outcomes are out of scope), and there is no override-theme clustering. Counting is code-owned.
Honest-empty is success: with no instances detect_all returns () -- never invent patterns.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

import frontmatter

from engine.checks.event_log import event_rows, is_order_preserving_superset
from engine.reflection.evidence import EvidenceBundle, ThesisRevision
from engine.schema.lesson import (
    LESSON_KINDS,
    ArtifactCitation,
    LessonKind,
    OverrideCitation,
    ThesisDiffCitation,
    citation_key,
)

THESIS_FIELDS: tuple[str, ...] = (
    "rating", "conviction", "thesis_status", "fair_value", "buy_zone", "stop", "targets",
    "horizon_days",
)
MIN_OVERRIDE_REASON_CHARS = 40
MIN_DISCONFIRMING_CHARS = 200
DETAIL_MAX = 400
_EVENT_ROW_RE = re.compile(r"^\| (\d{4}-\d{2}-\d{2}) \| ([A-Z_]+) \|")

AnyCitation = ThesisDiffCitation | OverrideCitation | ArtifactCitation


@dataclass(frozen=True)
class Instance:
    citation: AnyCitation
    summary: str  # code-written one-liner for the prompt
    detail: str | None  # optional excerpt (<= 400 chars) for the prompt


@dataclass(frozen=True)
class Candidate:
    kind: LessonKind
    instances: tuple[Instance, ...]


def _candidate(kind: LessonKind, instances: list[Instance]) -> Candidate | None:
    uniq: dict[str, Instance] = {}
    for i in instances:
        uniq.setdefault(citation_key(i.citation), i)
    if not uniq:
        return None
    ordered = sorted(uniq.items(), key=lambda kv: (kv[1].citation.date, kv[0]))
    return Candidate(kind=kind, instances=tuple(i for _, i in ordered))


def _diff_citation(rev: ThesisRevision) -> ThesisDiffCitation:
    return ThesisDiffCitation(type="thesis_diff", sha=rev.sha, path=rev.path, date=rev.date)


def detect_thesis_edit_without_invalidator_update(bundle: EvidenceBundle) -> Candidate | None:
    out: list[Instance] = []
    for rev in bundle.revisions:
        if rev.before is None or rev.after is None:
            continue
        old = frontmatter.loads(rev.before).metadata
        new = frontmatter.loads(rev.after).metadata
        changed = [f for f in THESIS_FIELDS if old.get(f) != new.get(f)]
        if changed and old.get("invalidators") == new.get("invalidators"):
            out.append(
                Instance(
                    _diff_citation(rev),
                    f"{rev.path} at {rev.sha[:7]} ({rev.date}): changed {', '.join(changed)}; "
                    "invalidators unchanged",
                    None,
                )
            )
    return _candidate("thesis_edit_without_invalidator_update", out)


def detect_override_reason_short(bundle: EvidenceBundle) -> Candidate | None:
    out: list[Instance] = []
    for o in bundle.overrides:
        n = len(o.reason.strip())
        if n < MIN_OVERRIDE_REASON_CHARS:
            out.append(
                Instance(
                    OverrideCitation(type="override", id=o.id, date=o.ts),
                    f"override {o.id} ({o.ts}): reason is {n} chars, minimum "
                    f"{MIN_OVERRIDE_REASON_CHARS}",
                    o.reason[:DETAIL_MAX],
                )
            )
    return _candidate("override_reason_short", out)


def detect_r3_thin_disconfirming_evidence(bundle: EvidenceBundle) -> Candidate | None:
    out: list[Instance] = []
    for r in bundle.r3_artifacts:
        art = r.artifact
        if art.thesis_status not in ("WEAKENED", "BROKEN"):
            continue
        text = art.disconfirming_evidence or ""
        n = len(text.strip())
        if n < MIN_DISCONFIRMING_CHARS:
            out.append(
                Instance(
                    ArtifactCitation(type="artifact", path=r.path, date=r.date),
                    f"{r.path}: thesis_status {art.thesis_status} with disconfirming_evidence "
                    f"of {n} chars, minimum {MIN_DISCONFIRMING_CHARS}",
                    text[:DETAIL_MAX] or None,
                )
            )
    return _candidate("r3_thin_disconfirming_evidence", out)


def _new_rows(before: str | None, after: str | None) -> list[str]:
    old = event_rows(before) if before else []
    new = event_rows(after) if after else []
    if is_order_preserving_superset(old, new):
        return new[len(old):]
    return [r for r in new if r not in old]


def detect_pending_decision_unresolved(bundle: EvidenceBundle) -> Candidate | None:
    pending: dict[str, list[ThesisRevision]] = {}
    for rev in bundle.revisions:
        for row in _new_rows(rev.before, rev.after):
            m = _EVENT_ROW_RE.match(row)
            if not m:
                continue
            if m.group(2) == "PENDING_DECISION":
                pending.setdefault(rev.ticker, []).append(rev)
            elif m.group(2) == "DECISION":
                pending.pop(rev.ticker, None)
    out = [
        Instance(
            _diff_citation(rev),
            f"{rev.path} at {rev.sha[:7]} ({rev.date}): PENDING_DECISION row added; "
            f"no later DECISION row for {ticker}",
            None,
        )
        for ticker, revs in pending.items()
        for rev in revs
    ]
    return _candidate("pending_decision_unresolved", out)


def detect_all(bundle: EvidenceBundle) -> tuple[Candidate, ...]:
    by_kind = {
        "thesis_edit_without_invalidator_update":
            detect_thesis_edit_without_invalidator_update,
        "override_reason_short": detect_override_reason_short,
        "r3_thin_disconfirming_evidence": detect_r3_thin_disconfirming_evidence,
        "pending_decision_unresolved": detect_pending_decision_unresolved,
    }
    found = (by_kind[k](bundle) for k in LESSON_KINDS)
    return tuple(c for c in found if c is not None)
