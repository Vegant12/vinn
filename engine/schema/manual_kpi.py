"""engine/schema/manual_kpi.py -- DATA-19 / SEED-002. One manually-entered disclosed KPI that is
not an XBRL fact.

Deliberately separate from ACCESS-06's `ManualDisclosureEntry` in `engine/schema/disclosure.py`,
which is announcement-shaped, frozen and extra="forbid" (D-01). Cumulative/YTD entries are
rejected by design (D-03) so no second de-cumulation path exists. Free-text fields are
length-capped and single-line because they reach an LLM analyst (A4) as data.
"""
from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, model_validator

KPI_BASES = ("discrete_quarter", "point_in_time")
KPI_UNITS = ("IDR", "ratio", "count", "sqm", "hectare")
KpiBasis = Literal["discrete_quarter", "point_in_time"]
KpiUnit = Literal["IDR", "ratio", "count", "sqm", "hectare"]


class ManualKpiEntry(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal[1]
    ticker: Annotated[str, Field(pattern=r"^[A-Z]{4}$")]
    kpi_key: Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]*$", max_length=64)]
    period: Annotated[str, Field(pattern=r"^\d{4}(FY|Q[1-4])$")]
    basis: KpiBasis
    value: Annotated[Decimal, Field(allow_inf_nan=False, max_digits=24, decimal_places=6)]
    unit: KpiUnit  # IDR is full rupiah, never billions/millions
    disclosed_on: dt.date  # date of the source document, not the entry date
    source_title: Annotated[str, Field(min_length=1, max_length=200)]
    source_url: Annotated[str, Field(min_length=1, max_length=500)]
    source: Literal["MANUAL"] = "MANUAL"
    entered_at: dt.datetime
    entered_reason: Annotated[str, Field(min_length=1, max_length=200)]

    @model_validator(mode="after")
    def _coherent(self) -> ManualKpiEntry:
        if self.entered_at.tzinfo is None:
            raise ValueError("entered_at must be timezone-aware")
        if self.disclosed_on > self.entered_at.date():
            raise ValueError("disclosed_on cannot be after entered_at")
        if not self.source_url.startswith(("http://", "https://")):
            raise ValueError("source_url must be an http(s) URL")
        if self.basis == "discrete_quarter" and not self.period[4:].startswith("Q"):
            raise ValueError(f"a discrete_quarter value needs a quarter period, got {self.period}")
        for text in (self.source_title, self.source_url, self.entered_reason):
            if any(ord(c) < 32 for c in text):
                raise ValueError("single-line text only")
        return self


ManualKpiAdapter: TypeAdapter[ManualKpiEntry] = TypeAdapter(ManualKpiEntry)
