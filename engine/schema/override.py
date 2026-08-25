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

from engine.schema.risk_verdict import BOOK_SUBJECT, BOOK_SUBJECT_CHECKS, CheckId

# Re-exported (not just imported for local use): engine/tests/test_record_override.py asserts
# this module's PORTFOLIO_WIDE_TRIGGERS IS engine.schema.trigger's, never a redeclared literal
# copy. The `as` form is mypy's explicit-re-export idiom -- a bare `import X` would make mypy
# strict flag the cross-module attribute access as "not explicitly exported" (attr-defined).
from engine.schema.trigger import PORTFOLIO_WIDE_TRIGGERS as PORTFOLIO_WIDE_TRIGGERS
from engine.schema.trigger import TriggerId

OverrideCategory = Literal["RISK_BLOCK", "MATERIALITY", "GAP_REFUSAL"]
OperatorDecision = Literal[
    "PROCEED", "ESCALATE", "DOWNGRADE_TO_NO_ACTION", "FORCE_RATING_CHANGE"
]
OVERRIDE_CATEGORIES: tuple[OverrideCategory, ...] = get_args(OverrideCategory)
OPERATOR_DECISIONS: tuple[OperatorDecision, ...] = get_args(OperatorDecision)

_SUBJECT_PATTERN = re.compile(r"^[A-Z]{4}$")

# Checks whose subject is always the BOOK_SUBJECT sentinel. Sourced from
# engine/schema/risk_verdict.py's own public export so a third whole-book check added there can
# never silently drift out of sync here.
BOOK_CHECKS = BOOK_SUBJECT_CHECKS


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

        # Subject shape depends on what is being overridden. Four cases, deliberately explicit --
        # WA-01 (06-REVIEW.md) was caused by the previous two-branch form silently forcing a
        # ticker subject on the two whole-book cases below.
        if self.check_id in BOOK_CHECKS:
            # top5_concentration / correlated_cluster: always the BOOK sentinel, exactly as
            # engine/schema/risk_verdict.py enforces for the verdict row being overridden.
            if self.subject != BOOK_SUBJECT:
                raise ValueError(
                    f"check_id={self.check_id!r} is a whole-book check; subject must be "
                    f"{BOOK_SUBJECT!r}, got {self.subject!r}"
                )
        elif self.check_id == "sector":
            # risk_verdict.py deliberately leaves the `sector` subject unconstrained free text
            # (e.g. "Financials"), read from positions/*.md's `sector` field. Mirror that here --
            # but BOOK stays reserved: a sector override names the sector, never the whole book.
            if self.subject == BOOK_SUBJECT:
                raise ValueError(
                    f"check_id='sector' overrides one sector's verdict; subject must be the "
                    f"sector name as it appears in the risk_verdicts row (e.g. 'Financials'), "
                    f"not the reserved {BOOK_SUBJECT!r} sentinel"
                )
            if not self.subject.strip():
                raise ValueError("check_id='sector' requires a non-blank sector name as subject")
        elif self.check_id is None and self.trigger_id in PORTFOLIO_WIDE_TRIGGERS:
            # MATERIALITY / GAP_REFUSAL on a portfolio-wide trigger (T_MACRO, T_COMMODITY):
            # BOOK is the documented sentinel (engine/brief/gaps.py::GapItem.ticker), but an
            # operator may still scope the override to a single name, so a ticker is also valid.
            if self.subject != BOOK_SUBJECT and not _SUBJECT_PATTERN.match(self.subject):
                raise ValueError(
                    f"trigger_id={self.trigger_id!r} is portfolio-wide; subject must be "
                    f"{BOOK_SUBJECT!r} or a 4-letter uppercase ticker, got {self.subject!r}"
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
