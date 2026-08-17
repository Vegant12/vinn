"""engine/schema/indicator.py -- IND-01/02/03. One validated row of the `indicators` table.

D-06: typed columns, not a JSONB payload. This module is the single place the indicator
field list is written down -- engine/compute/indicators.py builds its upsert from
INDICATOR_COLUMNS rather than a second, drift-prone literal.
"""
from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, model_validator

# D-07: the one and only adtv20 computation path. A second path gets a per-row provenance
# column; until one exists, this constant IS the provenance.
ADTV20_SOURCE = "MEDIAN_OF_IDX_REPORTED_VALUE"

# Every indicators row is stamped with this rather than an ingestion source -- the row is
# derived, and its "source" is the compute plane itself.
INDICATOR_SOURCE = "COMPUTED"


class IndicatorRow(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ticker: Annotated[str, Field(pattern=r"^[A-Z]{4}$")]
    ts: dt.date
    engine_ver: Annotated[str, Field(min_length=1)]
    # trend
    sma20: Decimal | None = None
    sma50: Decimal | None = None
    sma200: Decimal | None = None
    ema12: Decimal | None = None
    ema26: Decimal | None = None
    macd: Decimal | None = None
    macd_signal: Decimal | None = None
    macd_hist: Decimal | None = None
    # momentum
    rsi14: Decimal | None = None
    stoch_k: Decimal | None = None
    stoch_d: Decimal | None = None
    roc20: Decimal | None = None
    # volatility
    atr14: Decimal | None = None
    bb_upper: Decimal | None = None
    bb_mid: Decimal | None = None
    bb_lower: Decimal | None = None
    realized_vol60: Decimal | None = None
    # volume
    vol_ma20: Decimal | None = None
    vol_ratio: Decimal | None = None
    obv: int | None = None
    adtv20_idr: int | None = None
    adtv20_source: Literal["MEDIAN_OF_IDX_REPORTED_VALUE"] | None = None
    # structure
    pivot_high: Decimal | None = None
    pivot_low: Decimal | None = None
    dist_to_sma200_pct: Decimal | None = None
    high_52w: Decimal | None = None
    low_52w: Decimal | None = None
    source: Literal["COMPUTED"] = "COMPUTED"
    as_of: dt.date

    @model_validator(mode="after")
    def _coherent(self) -> IndicatorRow:
        # Mirrors the DDL's adtv20_provenance_complete CHECK: a value without its
        # provenance is exactly the "derived value silently substituted for a measurement"
        # failure IND-02 exists to prevent.
        if (self.adtv20_idr is None) != (self.adtv20_source is None):
            raise ValueError(
                "adtv20_idr and adtv20_source must be set together; got "
                f"adtv20_idr={self.adtv20_idr!r} adtv20_source={self.adtv20_source!r}"
            )
        return self


INDICATOR_COLUMNS: tuple[str, ...] = tuple(IndicatorRow.model_fields)

IndicatorRowAdapter: TypeAdapter[IndicatorRow] = TypeAdapter(IndicatorRow)
