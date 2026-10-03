"""engine/reflection/drafts.py -- REFL-06, D-08, D-09. Floor-gated draft plan, code-owned.

Status comes from the IPS floor in code (count >= floor -> active, else unpromoted). The LLM only
fills prose for drafts flagged needs_*. An existing lesson is never dropped: it is superseded with
a reason (D-09).
"""
from __future__ import annotations

import datetime as dt
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Literal

from engine.reflection.detectors import Candidate, Instance
from engine.schema.lesson import (
    LESSON_KINDS,
    ArtifactCitation,
    Lesson,
    LessonAdapter,
    LessonKind,
    OverrideCitation,
    ThesisDiffCitation,
)

REASON_BELOW_FLOOR = "instance count fell below the occurrence floor"


@dataclass(frozen=True)
class LessonDraft:
    id: str
    kind: LessonKind
    status: Literal["unpromoted", "active"]
    citations: tuple[ThesisDiffCitation | OverrideCitation | ArtifactCitation, ...]
    instance_count: int
    first_seen: dt.date
    last_seen: dt.date
    observation: str | None
    hypothesis: str | None
    needs_observation: bool
    needs_hypothesis: bool
    instances: tuple[Instance, ...]

    @property
    def needs_prose(self) -> bool:
        return self.needs_observation or self.needs_hypothesis

    def to_lesson(
        self, *, observation: str | None = None, hypothesis: str | None = None
    ) -> Lesson:
        obs = observation if observation is not None else self.observation
        hyp = hypothesis if hypothesis is not None else self.hypothesis
        if obs is None:
            raise ValueError(f"{self.id}: observation prose is missing")
        if self.status == "unpromoted":
            hyp = None
        payload: dict[str, Any] = {
            "schema_version": 1,
            "id": self.id,
            "kind": self.kind,
            "status": self.status,
            "observation": obs,
            "hypothesis": hyp,
            "citations": [c.model_dump(mode="python") for c in self.citations],
            "instance_count": self.instance_count,
            "first_seen": self.first_seen,
            "last_seen": self.last_seen,
            "superseded_reason": None,
        }
        return LessonAdapter.validate_python(payload)


@dataclass(frozen=True)
class DraftPlan:
    drafts: tuple[LessonDraft, ...]
    retained: tuple[Lesson, ...]  # superseded: pre-existing unchanged + superseded by this run
    evidence_through: dt.date | None

    def needs_prose(self) -> bool:
        return any(d.needs_prose for d in self.drafts)

    def complete_lessons(self) -> tuple[Lesson, ...]:
        missing = [d.id for d in self.drafts if d.needs_prose]
        if missing:
            raise ValueError(f"drafts still need prose: {', '.join(missing)}")
        return tuple(d.to_lesson() for d in self.drafts) + self.retained


def _n(lesson_id: str) -> int:
    return int(lesson_id.rsplit("-", 1)[1])


def _supersede(old: Lesson, reason: str) -> Lesson:
    return LessonAdapter.validate_python(
        {**old.model_dump(), "status": "superseded", "superseded_reason": reason}
    )


def _draft(
    lesson_id: str, cand: Candidate, status: Literal["unpromoted", "active"],
    observation: str | None, hypothesis: str | None,
) -> LessonDraft:
    cites = tuple(i.citation for i in cand.instances)
    dates = [c.date for c in cites]
    return LessonDraft(
        id=lesson_id, kind=cand.kind, status=status, citations=cites,
        instance_count=len(cites), first_seen=min(dates), last_seen=max(dates),
        observation=observation, hypothesis=hypothesis,
        needs_observation=observation is None,
        needs_hypothesis=status == "active" and hypothesis is None,
        instances=cand.instances,
    )


def build_drafts(
    candidates: Sequence[Candidate], existing: Sequence[Lesson], *, floor: int,
    evidence_through: dt.date | None,
) -> DraftPlan:
    by_kind = {c.kind: c for c in candidates}
    through = evidence_through.isoformat() if evidence_through else "this run"
    no_instances = f"no instances remain in the evidence as of {through}"
    superseded_ids: dict[str, Lesson] = {}
    drafts: list[LessonDraft] = []

    for kind in LESSON_KINDS:
        of_kind = [e for e in existing if e.kind == kind]
        live = sorted((e for e in of_kind if e.status != "superseded"), key=lambda e: _n(e.id))
        next_n = 1 + max((_n(e.id) for e in of_kind), default=0)
        cand = by_kind.get(kind)
        current = live[-1] if live else None
        for stale in live[:-1]:  # defensive: at most one live lesson per kind
            superseded_ids[stale.id] = _supersede(stale, no_instances)

        if cand is None:
            if current is not None:
                superseded_ids[current.id] = _supersede(current, no_instances)
            continue

        meets = len(cand.instances) >= floor
        if meets:
            if current is None:
                drafts.append(_draft(f"L-{kind}-{next_n}", cand, "active", None, None))
            else:
                hyp = current.hypothesis if current.status == "active" else None
                drafts.append(_draft(current.id, cand, "active", current.observation, hyp))
        elif current is None:
            drafts.append(_draft(f"L-{kind}-{next_n}", cand, "unpromoted", None, None))
        elif current.status == "active":
            superseded_ids[current.id] = _supersede(current, REASON_BELOW_FLOOR)
            drafts.append(
                _draft(f"L-{kind}-{next_n}", cand, "unpromoted", current.observation, None)
            )
        else:
            drafts.append(_draft(current.id, cand, "unpromoted", current.observation, None))

    retained = tuple(
        superseded_ids.get(e.id, e) for e in existing
        if e.status == "superseded" or e.id in superseded_ids
    )
    return DraftPlan(drafts=tuple(drafts), retained=retained, evidence_through=evidence_through)
