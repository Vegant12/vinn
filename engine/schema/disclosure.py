"""engine/schema/disclosure.py -- ACCESS-06. One manually-entered disclosure record.

This record is deliberately self-contained. Phase 3 (DATA-14) owns the `announcements`
storage design and its content-hash deduplication; this schema must not anticipate it.
`announcement_type` is free text for exactly that reason -- IDX's `JenisPengumuman`
taxonomy is Phase 3's to enumerate, not this phase's to guess.
"""
from __future__ import annotations

import datetime as dt
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, model_validator


class ManualDisclosureEntry(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal[1]
    ticker: Annotated[str, Field(pattern=r"^[A-Z]{4}$")]
    date: dt.date                       # the disclosure's own date, not the entry date
    title: Annotated[str, Field(min_length=1)]
    announcement_type: Annotated[str, Field(min_length=1)]   # free text on purpose, see below
    url: str | None = None
    source: Literal["MANUAL"] = "MANUAL"
    entered_at: dt.datetime
    entered_reason: Annotated[str, Field(min_length=1)]

    @model_validator(mode="after")
    def _coherent(self) -> ManualDisclosureEntry:
        if self.date > self.entered_at.date():
            raise ValueError("date cannot be in the future relative to entered_at")
        if self.url is not None and not self.url.startswith(("http://", "https://")):
            raise ValueError("url must be an http(s) URL")
        return self


ManualDisclosureAdapter: TypeAdapter[ManualDisclosureEntry] = TypeAdapter(ManualDisclosureEntry)
