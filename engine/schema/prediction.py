"""engine/schema/prediction.py -- LEDGER-02."""
from __future__ import annotations

import datetime as dt
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

Rating = Literal["STRONG_BUY", "BUY", "HOLD", "SELL", "STRONG_SELL"]


class PredictionRow(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[1]
    id: UUID
    ticker: Annotated[str, Field(pattern=r"^[A-Z]{4}$")]
    security_id: UUID                        # ties to the security, survives a ticker change
                                             # AND a watchlist/ -> positions/ promotion (D-25)

    # --- decision (blueprint 5.1) ---
    made_at: dt.date
    rating: Rating
    conviction: Annotated[int, Field(ge=1, le=5)]
    horizon_days: Annotated[int, Field(ge=1)]
    ref_price: Annotated[float, Field(gt=0)]
    fair_value: float | None = None
    stop: float | None = None
    targets: list[float] = Field(default_factory=list)
    thesis_hash: Annotated[str, Field(pattern=r"^[0-9a-f]{40}$")]   # git blob sha-1
    matures_at: dt.date

    # --- honesty / provenance (LEDGER-01 "honestly backdated") ---
    recorded_at: dt.date                     # when this ROW was written
    backdated: bool                          # true => made_at precedes recorded_at
    thesis_hash_commit: Annotated[str, Field(pattern=r"^[0-9a-f]{40}$")]
    ref_price_source: str
    note: str | None = None

    # --- graded later (Phase 4/6); null now, explicitly present ---
    graded_at: dt.date | None = None
    outcome_px: float | None = None
    raw_return: float | None = None
    bench_return: float | None = None
    alpha: float | None = None
    hit: bool | None = None

    @model_validator(mode="after")
    def _coherent(self) -> "PredictionRow":
        if self.matures_at != self.made_at + dt.timedelta(days=self.horizon_days):
            raise ValueError("matures_at must equal made_at + horizon_days")
        if self.backdated != (self.made_at < self.recorded_at):
            raise ValueError("backdated flag disagrees with made_at vs recorded_at")
        if self.targets != sorted(self.targets):
            raise ValueError("targets must be ascending")
        return self
