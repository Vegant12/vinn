"""engine/schema/trigger.py -- TRIG-01/02/03/07. One validated row of the `triggers` table,
plus `trigger_runs` (D-07's quiet-day row) and the closed vocabularies both depend on.

D-06: typed columns for everything ever queried by value, mirroring engine/schema/indicator.py.
`evidence` stays JSONB because the 17 rules have 17 heterogeneous payload shapes and nothing
queries an evidence sub-field.
"""
from __future__ import annotations

import datetime as dt
from collections.abc import Mapping
from typing import Annotated, Literal, get_args

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, model_validator

TriggerId = Literal[
    "T_MOVE", "T_GAP", "T_VOLUME", "T_VALUE_DRY", "T_ZONE_IN", "T_STOP", "T_TARGET",
    "T_MA_CROSS", "T_RSI", "T_ANNOUNCE", "T_FILING", "T_CA", "T_FLAG", "T_MACRO",
    "T_COMMODITY", "T_STALE", "T_AUTO_REJECT",
]
TriggerClass = Literal[
    "Price", "Volume", "Liquidity", "Level", "Technical", "Corporate", "Risk", "Macro", "Hygiene",
]

TRIGGER_IDS: tuple[TriggerId, ...] = get_args(TriggerId)

# Blueprint 7.2 HARD RULE: these bypass any suppression logic. TRIG-03 and D-09 both key off
# this one frozenset -- there must never be a second copy of this list in the codebase.
ALWAYS_ESCALATING: frozenset[str] = frozenset(
    {"T_VALUE_DRY", "T_STOP", "T_FLAG", "T_AUTO_REJECT"}
)

# Triggers whose evaluation is portfolio-wide rather than per-ticker: `facts.macro` is
# populated identically for every ticker on a given day (engine/triggers/rules.py::t_macro),
# and engine/brief/gaps.py records their gaps against the "BOOK" sentinel. A whole-book
# override of one of these is therefore legitimately subject="BOOK".
# engine/schema/override.py imports this rather than re-declaring it, so a third portfolio-wide
# trigger added here can never silently drift out of sync there.
PORTFOLIO_WIDE_TRIGGERS: frozenset[str] = frozenset({"T_MACRO", "T_COMMODITY"})

# Blueprint 7.2's Class column, verbatim. T_AUTO_REJECT is the 17th rule (TRIG-02) and is not in
# the blueprint table -- it is classed 'Risk' alongside T_FLAG.
TRIGGER_CLASS: Mapping[TriggerId, TriggerClass] = {
    "T_MOVE": "Price", "T_GAP": "Price", "T_VOLUME": "Volume", "T_VALUE_DRY": "Liquidity",
    "T_ZONE_IN": "Level", "T_STOP": "Level", "T_TARGET": "Level", "T_MA_CROSS": "Technical",
    "T_RSI": "Technical", "T_ANNOUNCE": "Corporate", "T_FILING": "Corporate", "T_CA": "Corporate",
    "T_FLAG": "Risk", "T_MACRO": "Macro", "T_COMMODITY": "Macro", "T_STALE": "Hygiene",
    "T_AUTO_REJECT": "Risk",
}

TRIGGER_SOURCE = "COMPUTED"


class TriggerRow(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ticker: Annotated[str, Field(pattern=r"^[A-Z]{4}$")]
    ts: dt.date
    trigger_id: TriggerId
    # NOTE: named `trigger_class`, NOT `class` -- `class` is a Python keyword and a SQL
    # reserved word. 05-RESEARCH.md's sketch used `class`; this is the deliberate correction.
    # Do not "fix" this back.
    trigger_class: TriggerClass
    always_escalates: bool
    muted: bool = False
    evidence: dict[str, object]
    ruleset_ver: Annotated[str, Field(min_length=1)]
    source: Literal["COMPUTED"] = "COMPUTED"
    as_of: dt.date

    @model_validator(mode="after")
    def _coherent(self) -> TriggerRow:
        # TRIG-03: a denormalized always_escalates column that disagrees with the source list
        # (ALWAYS_ESCALATING) is worse than no column at all -- it would silently lie.
        if self.always_escalates != (self.trigger_id in ALWAYS_ESCALATING):
            raise ValueError(
                f"always_escalates={self.always_escalates!r} does not match "
                f"ALWAYS_ESCALATING membership for trigger_id={self.trigger_id!r}"
            )
        if TRIGGER_CLASS[self.trigger_id] != self.trigger_class:
            expected = TRIGGER_CLASS[self.trigger_id]
            raise ValueError(
                f"trigger_class={self.trigger_class!r} does not match "
                f"TRIGGER_CLASS[{self.trigger_id!r}] = {expected!r}"
            )
        # Blueprint 7.2 HARD RULE + D-09: an always-escalating trigger cannot be muted. The
        # equivalent DDL CHECK (always_escalating_is_never_muted) lands in Task 3; this
        # validator catches the violation before it ever reaches the database.
        if self.always_escalates and self.muted:
            raise ValueError(
                f"trigger_id={self.trigger_id!r} always escalates and cannot be stored muted "
                "(blueprint 7.2 HARD RULE / D-09)"
            )
        return self


class TriggerRunRow(BaseModel):
    """D-07: one row per EVALUATED date, written even when nothing fired, so "ran and found
    nothing" is distinguishable from "never ran". `trigger_count` counts UNMUTED fired
    triggers only (TRIG-06's numerator input), `muted_count` counts fired-but-suppressed ones,
    and `unevaluable_count` counts rule evaluations that returned "cannot determine" (D-12's
    T_COMMODITY) so a data gap can never manufacture a quiet day (05-RESEARCH.md Pitfall 3)."""

    model_config = ConfigDict(extra="forbid")

    ts: dt.date
    tickers_evaluated: Annotated[int, Field(ge=0)]
    trigger_count: Annotated[int, Field(ge=0)]
    muted_count: Annotated[int, Field(ge=0)]
    unevaluable_count: Annotated[int, Field(ge=0)]
    ruleset_ver: Annotated[str, Field(min_length=1)]
    source: Literal["COMPUTED"] = "COMPUTED"
    as_of: dt.date


TRIGGER_COLUMNS: tuple[str, ...] = tuple(TriggerRow.model_fields)
TRIGGER_RUN_COLUMNS: tuple[str, ...] = tuple(TriggerRunRow.model_fields)
TriggerRowAdapter: TypeAdapter[TriggerRow] = TypeAdapter(TriggerRow)
TriggerRunRowAdapter: TypeAdapter[TriggerRunRow] = TypeAdapter(TriggerRunRow)
