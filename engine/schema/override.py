"""engine/schema/override.py -- OVR-01/02/03. One runtime human override of an engine output.

D-09: an override is COMPLEMENTARY to policy/muted_triggers.yml, never a substitute. A mute is a
standing policy edit that applies going forward; an override is a one-time, dated, reasoned event
on one specific brief's output. Nothing in this module may ever write to muted_triggers.yml.

OVR-02: `reason` is free text with a minimum length and NO Literal/enum constraint, deliberately.
A menu selection is exactly what OVR-02 forbids -- do not "tidy" this into an enum.

OVR-03: `category`, `engine_verdict` and `operator_decision` are the LABELS that make this log
retuning data rather than a diary. Every row carries all three.
"""
from __future__ import annotations

import datetime as dt
import re
from typing import Annotated, Literal, get_args
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, model_validator

from engine.schema.risk_verdict import BOOK_SUBJECT, CheckId
from engine.schema.trigger import TriggerId

OverrideCategory = Literal["RISK_BLOCK", "MATERIALITY", "GAP_REFUSAL"]
OperatorDecision = Literal[
    "PROCEED", "ESCALATE", "DOWNGRADE_TO_NO_ACTION", "FORCE_RATING_CHANGE"
]
OVERRIDE_CATEGORIES: tuple[OverrideCategory, ...] = get_args(OverrideCategory)
OPERATOR_DECISIONS: tuple[OperatorDecision, ...] = get_args(OperatorDecision)

_SUBJECT_PATTERN = re.compile(r"^[A-Z]{4}$")

# Checks whose subject is always the BOOK_SUBJECT sentinel. Source of truth is
# engine/schema/risk_verdict.py::_BOOK_SUBJECT_CHECKS (private there); re-derived here because
# that name is private and this module must not import a private symbol.
BOOK_CHECKS = frozenset({"top5_concentration", "correlated_cluster"})


class OverrideEntry(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal[1]
    id: UUID
    ts: dt.date
    category: OverrideCategory
    subject: Annotated[str, Field(min_length=1)]
    check_id: CheckId | None = None
    trigger_id: TriggerId | None = None
    blocked_field: str | None = None
    engine_verdict: Annotated[str, Field(min_length=1)]
    operator_decision: OperatorDecision
    reason: Annotated[str, Field(min_length=1)]
    recorded_at: dt.date
    source: Literal["MANUAL"] = "MANUAL"

    @model_validator(mode="after")
    def _coherent(self) -> OverrideEntry:
        if not self.reason.strip():
            raise ValueError(
                "OVR-02: reason must be free text, not blank -- a whitespace-only reason is a "
                "menu selection with extra steps"
            )

        if self.category == "RISK_BLOCK":
            if self.check_id is None:
                raise ValueError("RISK_BLOCK requires check_id")
            if self.trigger_id is not None:
                raise ValueError("RISK_BLOCK must not set trigger_id")

        if self.category in ("MATERIALITY", "GAP_REFUSAL"):
            if self.trigger_id is None:
                raise ValueError(f"{self.category} requires trigger_id")
            if self.check_id is not None:
                raise ValueError(f"{self.category} must not set check_id")

        if self.category == "GAP_REFUSAL" and not self.blocked_field:
            raise ValueError(
                "GAP_REFUSAL requires blocked_field naming the field BRIEF-09 refused on"
            )

        if self.check_id in BOOK_CHECKS:
            if self.subject != BOOK_SUBJECT:
                raise ValueError(
                    f"check_id={self.check_id!r} is a whole-book check; subject must be "
                    f"{BOOK_SUBJECT!r}, got {self.subject!r}"
                )
        else:
            if self.subject == BOOK_SUBJECT or not _SUBJECT_PATTERN.match(self.subject):
                raise ValueError(
                    f"subject must be a 4-letter uppercase ticker other than the reserved "
                    f"{BOOK_SUBJECT!r} sentinel, got {self.subject!r}"
                )

        if self.ts > self.recorded_at:
            raise ValueError("ts (the overridden brief date) cannot be after recorded_at")

        return self


OVERRIDE_COLUMNS: tuple[str, ...] = tuple(OverrideEntry.model_fields)
OverrideEntryAdapter: TypeAdapter[OverrideEntry] = TypeAdapter(OverrideEntry)
