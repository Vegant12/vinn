"""engine/schema/position.py -- STATE-04, STATE-11. The frontmatter is the interface contract."""
from __future__ import annotations

import datetime as dt
from typing import Annotated, Literal, Union
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, model_validator

Rating = Literal["STRONG_BUY", "BUY", "HOLD", "SELL", "STRONG_SELL"]   # blueprint 5.1 CHECK
ThesisStatus = Literal["INTACT", "STRENGTHENED", "WEAKENED", "BROKEN"] # running state
ThesisOutcome = Literal["SUCCEEDED", "FAILED", "MIXED"]                # terminal verdict, STATE-11
Coverage = Literal["NONE", "THIN", "BROAD"]                            # STATE-06

Price = Annotated[float, Field(gt=0)]


class PositionBase(BaseModel):
    """Every field that is true whether the position is open or closed."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    # --- identity ---
    ticker: Annotated[str, Field(pattern=r"^[A-Z]{4}$")]
    security_id: UUID                       # STATE-08 / D-18; carried forward on promotion (D-25)
    name: str
    sector: str

    # --- lifecycle ---
    first_covered: dt.date
    last_reviewed: dt.date
    model_version: str                      # GOV-05

    # --- judgment (the record of the call, preserved after exit) ---
    rating: Rating
    conviction: Annotated[int, Field(ge=1, le=5)]
    thesis_status: ThesisStatus
    analyst_coverage: Coverage              # STATE-06

    # --- horizon (E.4 deviation #1) ---
    horizon_days: Annotated[int, Field(ge=1)]
    horizon_label: str | None = None

    # --- valuation ---
    fair_value: Price | None = None
    fv_method: str | None = None
    fv_updated: dt.date | None = None

    # --- levels ---
    buy_zone: Annotated[list[Price], Field(min_length=2, max_length=2)] | None = None
    stop: Price | None = None
    targets: list[Price] = Field(default_factory=list)

    # --- sizing / liquidity ---
    position_cap_pct: Annotated[float, Field(gt=0, le=100)]
    current_weight_pct: Annotated[float, Field(ge=0, le=100)]
    adtv20_idr: Annotated[int, Field(ge=0)] | None = None   # null until Phase 3/4 (E.4 #2)

    # --- risk ---
    flags: list[str] = Field(default_factory=list)
    invalidators: Annotated[list[str], Field(min_length=1)]  # STATE-03

    @model_validator(mode="after")
    def _coherent_base(self) -> "PositionBase":
        # NOTE: never reuse _coherent_base as a subclass method name -- it would silently replace it (L.1.2)
        if self.buy_zone and self.buy_zone[0] > self.buy_zone[1]:
            raise ValueError("buy_zone must be [low, high]")
        if self.targets != sorted(self.targets):
            raise ValueError("targets must be ascending")
        if self.last_reviewed < self.first_covered:
            raise ValueError("last_reviewed precedes first_covered")
        if self.fv_updated and self.fair_value is None:
            raise ValueError("fv_updated set without fair_value")
        if self.stop and self.buy_zone and self.stop >= self.buy_zone[0]:
            raise ValueError("stop must sit below the buy zone")
        return self


class PositionHolding(PositionBase):
    """Currently held. RISK-01 / TRIG-05 read exactly this variant."""

    status: Literal["HOLDING"]
    # The five STATE-11 exit fields are absent by construction; extra="forbid" rejects them.


class PositionSold(PositionBase):
    """Ever-held, now closed. Stays in positions/ -- no third directory (D-26)."""

    status: Literal["SOLD"]
    exit_date: dt.date                                          # STATE-11
    exit_reason: Annotated[str, Field(min_length=1)]            # STATE-11
    final_return_pct: float                                     # STATE-11; may be negative
    thesis_outcome: ThesisOutcome                               # STATE-11
    lessons_learned: Annotated[str, Field(min_length=1)]        # STATE-11

    @model_validator(mode="after")
    def _coherent_sold(self) -> "PositionSold":
        if self.exit_date < self.first_covered:
            raise ValueError("exit_date precedes first_covered")
        if self.current_weight_pct != 0:
            raise ValueError("a SOLD position must carry current_weight_pct: 0.0")
        return self


Position = Annotated[Union[PositionHolding, PositionSold], Field(discriminator="status")]
PositionAdapter: TypeAdapter[Position] = TypeAdapter(Position)
PositionListAdapter: TypeAdapter[list[Position]] = TypeAdapter(list[Position])
