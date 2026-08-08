"""engine/schema/watchlist.py -- STATE-09. Sibling of Position, not a reuse of it (D-27).

watchlist/*.md carries every company under research consideration that has never been
bought (status: WATCHLIST | REJECTED). This is a deliberately smaller schema than
positions/*.md (D-27): valuation fields are legitimately nullable at add-time, there is no
event log, no prediction-ledger row, and no positions/-only field (rating, flags,
position_cap_pct, adtv20_idr, current_weight_pct, the five SOLD exit fields). Do not reuse
the sibling Position schema module here -- the field sets are deliberately diverging.
"""
from __future__ import annotations

import datetime as dt
from typing import Annotated, Literal, Union
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, model_validator

WatchPriority = Literal["HIGH", "MEDIUM", "LOW"]
Price = Annotated[float, Field(gt=0)]


class WatchlistBase(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    # --- identity (identical to Position; survives promotion unchanged, D-25) ---
    ticker: Annotated[str, Field(pattern=r"^[A-Z]{4}$")]
    security_id: UUID
    name: str
    sector: str

    # --- lifecycle ---
    date_added: dt.date                     # becomes first_covered on promotion
    last_reviewed: dt.date
    model_version: str                      # GOV-05 by analogy -- decision D-30

    # --- judgment ---
    conviction: Annotated[int, Field(ge=1, le=5)]
    horizon_days: Annotated[int, Field(ge=1)]
    watch_priority: WatchPriority
    reasons_not_buying: Annotated[str, Field(min_length=1)]
    invalidators: Annotated[list[str], Field(min_length=1)]   # STATE-03 applies here too (D-27)

    # --- valuation: legitimately null at add time, unlike a position (D-27) ---
    fair_value: Price | None = None
    fv_method: str | None = None
    fv_updated: dt.date | None = None
    buy_zone: Annotated[list[Price], Field(min_length=2, max_length=2)] | None = None

    @model_validator(mode="after")
    def _coherent_base(self) -> "WatchlistBase":
        # NOTE: never reuse this method name in a subclass -- it would silently replace it.
        if self.last_reviewed < self.date_added:
            raise ValueError("last_reviewed precedes date_added")
        if self.buy_zone and self.buy_zone[0] > self.buy_zone[1]:
            raise ValueError("buy_zone must be [low, high]")
        if self.fv_updated and self.fair_value is None:
            raise ValueError("fv_updated set without fair_value")
        if self.fv_method and self.fair_value is None:
            raise ValueError("fv_method set without fair_value")
        return self


class WatchlistActive(WatchlistBase):
    status: Literal["WATCHLIST"]


class WatchlistRejected(WatchlistBase):
    """Rejected names stay in watchlist/ -- the research is not lost (D-26)."""

    status: Literal["REJECTED"]
    rejected_date: dt.date
    rejection_reason: Annotated[str, Field(min_length=1)]

    @model_validator(mode="after")
    def _coherent_rejected(self) -> "WatchlistRejected":
        if self.rejected_date < self.date_added:
            raise ValueError("rejected_date precedes date_added")
        return self


WatchlistEntry = Annotated[
    Union[WatchlistActive, WatchlistRejected], Field(discriminator="status")
]
WatchlistAdapter: TypeAdapter[WatchlistEntry] = TypeAdapter(WatchlistEntry)
WatchlistListAdapter: TypeAdapter[list[WatchlistEntry]] = TypeAdapter(list[WatchlistEntry])
