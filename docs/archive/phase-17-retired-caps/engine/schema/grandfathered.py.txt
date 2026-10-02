"""engine/schema/grandfathered.py -- RISK-04, D-13. Schema for
`policy/grandfathered_breaches.yml`, the structured companion to `policy/IPS.md`'s
`## Grandfathered Breaches` prose table. Mirrors `engine/etl/auto_rejection.py`'s
Tier/Regime/RegimeFile shape.
"""
from __future__ import annotations

import datetime as dt
import re
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, model_validator

SubjectType = Literal["position", "sector"]

_TICKER_RE = re.compile(r"[A-Z]{4}")


class GrandfatheredBreach(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    subject: Annotated[str, Field(min_length=1)]
    subject_type: SubjectType
    weight_pct: Annotated[float, Field(gt=0, le=100)]
    applicable_cap_pct: Annotated[float, Field(gt=0, le=100)]
    basis: Annotated[str, Field(min_length=1)]

    @model_validator(mode="after")
    def _is_actually_a_breach(self) -> GrandfatheredBreach:
        # A "grandfathered breach" that is not over its cap is a contradiction: it would
        # silently downgrade a real future breach on that subject to a WARN.
        if self.weight_pct <= self.applicable_cap_pct:
            raise ValueError(
                f"grandfathered breach {self.subject!r}: weight_pct ({self.weight_pct}) is not "
                f"over applicable_cap_pct ({self.applicable_cap_pct}) -- not actually a breach"
            )
        # A position subject is a ticker; a sector subject is a free-text sector name.
        if self.subject_type == "position" and not _TICKER_RE.fullmatch(self.subject):
            raise ValueError(
                f"grandfathered breach with subject_type 'position' must have a 4-letter "
                f"uppercase ticker subject, got {self.subject!r}"
            )
        return self


class GrandfatheredFile(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal[1]
    dated: dt.date
    deepening_tolerance_pp: Annotated[float, Field(ge=0)]
    breaches: tuple[GrandfatheredBreach, ...]

    @model_validator(mode="after")
    def _unique_subjects(self) -> GrandfatheredFile:
        # (subject_type, subject) must be unique -- two rows for BBCA would make the lookup
        # order-dependent.
        seen: set[tuple[SubjectType, str]] = set()
        for breach in self.breaches:
            key = (breach.subject_type, breach.subject)
            if key in seen:
                raise ValueError(
                    f"duplicate grandfathered breach entry for (subject_type={key[0]!r}, "
                    f"subject={key[1]!r})"
                )
            seen.add(key)
        return self


GrandfatheredFileAdapter: TypeAdapter[GrandfatheredFile] = TypeAdapter(GrandfatheredFile)
