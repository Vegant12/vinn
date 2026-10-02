"""engine/schema/risk_verdict.py -- RISK-02, RISK-03, RISK-05, RISK-06. One validated row of the
`risk_verdicts` table, structurally identical to engine/schema/trigger.py.

RISK-06: PASS is itself a written fact, not the absence of a row. Every (check_id, subject)
pair writes on every evaluated date regardless of outcome, so there is no "quiet day" concept
here the way there is for triggers (D-07) -- a missing row is always an error, never a fact.
"""
from __future__ import annotations

import datetime as dt
import re
from typing import Annotated, Literal, get_args

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, model_validator

Verdict = Literal["PASS", "WARN", "BLOCK"]
CheckId = Literal["liquidity", "ticker_flag", "correlated_cluster"]
CHECK_IDS: tuple[CheckId, ...] = get_args(CheckId)

# Retired 2026-10-02 (Phase 17, RISK-07/08). Rows with these ids remain in `risk_verdicts` as
# history (D-05): the DB CHECK list still admits them, and the loader / stale-row DELETE scope
# to CHECK_IDS. See docs/archive/phase-17-retired-caps/README.md.
RETIRED_CHECK_IDS: frozenset[str] = frozenset(
    {"single_position", "sector", "top5_concentration"}
)

# Sentinel subject for whole-book checks (correlated_cluster). Never NULL:
# a NULL subject is indistinguishable from a missing row, and RISK-06 requires the verdict to be
# a written fact rather than an absence.
BOOK_SUBJECT = "BOOK"

RISK_VERDICT_SOURCE = "COMPUTED"

# Checks whose subject is a single ticker, pattern-constrained.
_TICKER_SUBJECT_CHECKS = frozenset({"liquidity", "ticker_flag"})
# Checks whose subject is always the BOOK_SUBJECT sentinel.
_BOOK_SUBJECT_CHECKS = frozenset({"correlated_cluster"})
# Public export -- engine/schema/override.py imports this instead of re-declaring the set by
# hand, so a third whole-book check added here can never silently drift out of sync there.
BOOK_SUBJECT_CHECKS = _BOOK_SUBJECT_CHECKS
_TICKER_PATTERN = re.compile(r"^[A-Z]{4}$")


class RiskVerdictRow(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ts: dt.date
    check_id: CheckId
    subject: Annotated[str, Field(min_length=1)]
    verdict: Verdict
    # TEXT, not numeric, deliberately: these carry IPS.md's own units verbatim ("15%",
    # "28.7%", "Rp 150,114,894") so a rendered brief in Phase 6 never has to re-derive a unit.
    # The machine-readable form lives in `evidence`.
    limit_value: str | None = None
    observed_value: str | None = None
    grandfathered: bool = False
    evidence: dict[str, object] = Field(default_factory=dict)
    ruleset_ver: Annotated[str, Field(min_length=1)]
    source: Literal["COMPUTED"] = "COMPUTED"
    as_of: dt.date

    @model_validator(mode="after")
    def _coherent(self) -> RiskVerdictRow:
        # RISK-04: a grandfathered breach WARNS. A grandfathered BLOCK silently converts a
        # hard block into a suppressed warning; a grandfathered PASS is meaningless (nothing
        # to grandfather). Only WARN is coherent.
        if self.grandfathered and self.verdict != "WARN":
            raise ValueError(
                f"grandfathered=True requires verdict='WARN', got verdict={self.verdict!r} "
                f"(RISK-04: a grandfathered breach warns without blocking)"
            )
        if self.check_id in _BOOK_SUBJECT_CHECKS and self.subject != BOOK_SUBJECT:
            raise ValueError(
                f"check_id={self.check_id!r} is a whole-book check; subject must be "
                f"{BOOK_SUBJECT!r}, got {self.subject!r}"
            )
        # BOOK_SUBJECT ("BOOK") happens to be 4 uppercase letters and would otherwise
        # coincidentally match the ticker pattern -- explicitly excluded because it is a
        # reserved sentinel, never a real ticker.
        ticker_subject_invalid = self.subject == BOOK_SUBJECT or not _TICKER_PATTERN.match(
            self.subject
        )
        if self.check_id in _TICKER_SUBJECT_CHECKS and ticker_subject_invalid:
            raise ValueError(
                f"check_id={self.check_id!r} requires a 4-letter uppercase ticker subject "
                f"other than the reserved {BOOK_SUBJECT!r} sentinel, got {self.subject!r}"
            )
        return self


RISK_VERDICT_COLUMNS: tuple[str, ...] = tuple(RiskVerdictRow.model_fields)
RiskVerdictRowAdapter: TypeAdapter[RiskVerdictRow] = TypeAdapter(RiskVerdictRow)
