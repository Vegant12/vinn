"""engine/schema/lesson.py -- REFL-05, D-04, D-05, D-08, D-09. One process-conformance lesson.

Counts are code-owned: the model forces instance_count/first_seen/last_seen from citations, so an
agent cannot assert a count its citations do not carry. OBSERVATION and HYPOTHESIS are separate
fields (REFL-05); an unpromoted lesson carries no hypothesis (D-08); a superseded lesson says why
(D-09). The occurrence floor is a policy value and is deliberately NOT enforced here.
"""
from __future__ import annotations

import datetime as dt
from typing import Annotated, Literal, get_args
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, model_validator

LessonKind = Literal[
    "thesis_edit_without_invalidator_update",
    "override_reason_short",
    "r3_thin_disconfirming_evidence",
    "pending_decision_unresolved",
]
LESSON_KINDS: tuple[LessonKind, ...] = get_args(LessonKind)
LessonStatus = Literal["unpromoted", "active", "superseded"]
LESSON_STATUSES: tuple[LessonStatus, ...] = get_args(LessonStatus)
Sha40 = Annotated[str, Field(pattern=r"^[0-9a-f]{40}$")]


class ThesisDiffCitation(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    type: Literal["thesis_diff"]
    sha: Sha40
    path: Annotated[str, Field(pattern=r"^positions/[A-Z]{4}\.md$")]
    date: dt.date  # commit date, Asia/Jakarta


class OverrideCitation(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    type: Literal["override"]
    id: UUID
    date: dt.date  # OverrideEntry.ts


class ArtifactCitation(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    type: Literal["artifact"]
    path: Annotated[
        str, Field(pattern=r"^analysis/[A-Z]{4}/\d{4}-\d{2}-\d{2}/(a2|a4|a5|r3)\.md$")
    ]
    date: dt.date

    @model_validator(mode="after")
    def _date_matches_path(self) -> ArtifactCitation:
        try:
            seg = dt.date.fromisoformat(self.path.split("/")[2])
        except ValueError as exc:
            raise ValueError(f"artifact path date segment is not a valid date: {exc}") from exc
        if seg != self.date:
            raise ValueError(
                f"artifact citation date {self.date} differs from path date segment {seg}"
            )
        return self


LessonCitation = Annotated[
    ThesisDiffCitation | OverrideCitation | ArtifactCitation, Field(discriminator="type")
]

KIND_CITATION_TYPE: dict[str, str] = {
    "thesis_edit_without_invalidator_update": "thesis_diff",
    "override_reason_short": "override",
    "r3_thin_disconfirming_evidence": "artifact",
    "pending_decision_unresolved": "thesis_diff",
}
OBSERVATION_MIN, PROSE_MAX = 20, 800


def citation_key(c: ThesisDiffCitation | OverrideCitation | ArtifactCitation) -> str:
    if isinstance(c, ThesisDiffCitation):
        return f"thesis_diff:{c.sha}:{c.path}"
    if isinstance(c, OverrideCitation):
        return f"override:{c.id}"
    return f"artifact:{c.path}"


class Lesson(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal[1]
    id: Annotated[str, Field(pattern=r"^L-[a-z0-9_]+-[1-9][0-9]*$")]
    kind: LessonKind
    status: LessonStatus
    observation: Annotated[str, Field(min_length=OBSERVATION_MIN, max_length=PROSE_MAX)]
    hypothesis: Annotated[str, Field(min_length=OBSERVATION_MIN, max_length=PROSE_MAX)] | None = (
        None
    )
    citations: Annotated[tuple[LessonCitation, ...], Field(min_length=1)]
    instance_count: Annotated[int, Field(ge=1)]
    first_seen: dt.date
    last_seen: dt.date
    superseded_reason: Annotated[str, Field(min_length=1, max_length=300)] | None = None

    @model_validator(mode="after")
    def _coherent(self) -> Lesson:
        if not self.id.startswith(f"L-{self.kind}-"):
            raise ValueError(f"id {self.id!r} must start with 'L-{self.kind}-'")
        if not self.observation.strip():
            raise ValueError("observation must not be whitespace-only")

        want = KIND_CITATION_TYPE[self.kind]
        for c in self.citations:
            if c.type != want:
                raise ValueError(
                    f"citation type {c.type!r} does not match kind {self.kind!r} (want {want!r})"
                )
        if len({citation_key(c) for c in self.citations}) != len(self.citations):
            raise ValueError("duplicate citation")
        if self.instance_count != len(self.citations):
            raise ValueError(
                "instance_count must equal the number of distinct citations (code-owned count)"
            )
        dates = [c.date for c in self.citations]
        if self.first_seen != min(dates) or self.last_seen != max(dates):
            raise ValueError("first_seen/last_seen must equal min/max of citation dates")

        if self.status == "unpromoted":
            if self.hypothesis is not None:
                raise ValueError("D-08: an unpromoted observation carries no HYPOTHESIS")
            if self.superseded_reason is not None:
                raise ValueError("unpromoted lesson must not carry superseded_reason")
        elif self.status == "active":
            if self.hypothesis is None or not self.hypothesis.strip():
                raise ValueError(
                    "REFL-05: an active lesson needs a HYPOTHESIS separate from its OBSERVATION"
                )
            if self.superseded_reason is not None:
                raise ValueError("active lesson must not carry superseded_reason")
        else:
            if self.superseded_reason is None or not self.superseded_reason.strip():
                raise ValueError("D-09: a superseded lesson must say why")
        return self


LESSON_COLUMNS: tuple[str, ...] = tuple(Lesson.model_fields)
LessonAdapter: TypeAdapter[Lesson] = TypeAdapter(Lesson)
