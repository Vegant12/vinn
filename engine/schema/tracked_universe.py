"""engine/schema/tracked_universe.py -- D-01/D-02. Which tickers the ETL fetches data for.

Separate from watchlist/*.md on purpose: data collection and thesis-writing are different
concerns (03-CONTEXT.md D-02). This file governs only the former.
"""
from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, model_validator
from ruamel.yaml import YAML

DEFAULT_PATH = Path("universe/tracked.yml")


class TrackedTicker(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    ticker: Annotated[str, Field(pattern=r"^[A-Z]{4}$")]
    added: dt.date
    reason: Annotated[str, Field(min_length=1)]


class TrackedUniverse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal[1]
    tickers: Annotated[tuple[TrackedTicker, ...], Field(min_length=1)]

    @model_validator(mode="after")
    def _unique(self) -> TrackedUniverse:
        codes = [t.ticker for t in self.tickers]
        if len(set(codes)) != len(codes):
            raise ValueError(f"duplicate ticker in tracked universe: {codes}")
        return self

    def codes(self) -> tuple[str, ...]:
        return tuple(t.ticker for t in self.tickers)


TrackedUniverseAdapter: TypeAdapter[TrackedUniverse] = TypeAdapter(TrackedUniverse)


def load_tracked_universe(path: Path | None = None) -> TrackedUniverse:
    """Round-trip YAML load (ruamel, matching engine/journal/frontmatter_io.py) so a
    one-ticker add stays a one-line diff."""
    target = path if path is not None else DEFAULT_PATH
    yaml = YAML(typ="rt")
    with target.open("r", encoding="utf-8") as fh:
        raw = yaml.load(fh)
    return TrackedUniverseAdapter.validate_python(raw)
