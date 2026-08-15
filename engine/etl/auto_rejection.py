"""engine/etl/auto_rejection.py -- DATA-11. IDX auto-rejection (ARA/ARB) regime lookup and a
pure limit-hit classifier.

Regime *bands* are operator-authored, versioned data (`policy/auto_rejection_regimes.yml`),
matching `policy/IPS.md`'s convention: a small, human-maintained lookup, not something to
scrape (03-RESEARCH.md Open Question 2). *Limit-hit detection* -- whether a given day's bar
closed at its price limit -- is computed here in code from `prev_close`/`close`, never guessed
or scraped.

An unconfirmed regime (`confirmed: false`) is still retrievable via `regime_for_date` -- callers
that only want to inspect what regime nominally applies on a date can do so -- but
`require_confirmed` refuses to hand it back for anything that is about to be stamped as ground
truth. `engine/etl/ticker_flags.py` is the caller that enforces this: it stores NULL rather than
a value the operator has not verified (see that module's `to_flags_row`).
"""
from __future__ import annotations

import datetime as dt
from decimal import Decimal
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, model_validator
from ruamel.yaml import YAML

DEFAULT_PATH = Path("policy/auto_rejection_regimes.yml")

# DATA-11: a rounding tolerance of one tick, so a legitimate limit close computed from a
# percentage band is not missed by sub-rupiah arithmetic. Named constant, not a magic number.
LIMIT_TOLERANCE = Decimal("0.5")

LimitHit = Literal["NONE", "ARA", "ARB"]


class RegimeUnknownError(Exception):
    """No regime in the loaded set has an `effective_from` on or before the requested date."""


class RegimeUnconfirmedError(Exception):
    """The regime exists and covers the requested date, but the operator has not confirmed its
    bands -- refuse to let a caller treat it as ground truth."""


class Tier(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    price_min: Annotated[Decimal, Field(gt=0)]
    price_max: Decimal | None = None  # None == unbounded (the top tier)
    ara_pct: Annotated[Decimal, Field(gt=0)]
    arb_pct: Annotated[Decimal, Field(gt=0)]

    @model_validator(mode="after")
    def _valid_range(self) -> Tier:
        if self.price_max is not None and self.price_max <= self.price_min:
            raise ValueError(
                f"tier price_max ({self.price_max}) must be greater than price_min "
                f"({self.price_min})"
            )
        return self


class Regime(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: Annotated[str, Field(min_length=1)]
    effective_from: dt.date
    effective_to: dt.date | None = None
    symmetric: bool
    confirmed: bool
    reference: Annotated[str, Field(min_length=1)]
    tiers: Annotated[tuple[Tier, ...], Field(min_length=1)]

    @model_validator(mode="after")
    def _coherent(self) -> Regime:
        if self.effective_to is not None and self.effective_to < self.effective_from:
            raise ValueError(
                f"regime {self.id!r}: effective_to ({self.effective_to}) precedes "
                f"effective_from ({self.effective_from})"
            )
        ordered = sorted(self.tiers, key=lambda tier: tier.price_min)
        for index, tier in enumerate(ordered[:-1]):
            following = ordered[index + 1]
            if tier.price_max is None:
                raise ValueError(
                    f"regime {self.id!r}: tier starting at {tier.price_min} has no price_max "
                    "but is not the last (highest) tier"
                )
            if following.price_min != tier.price_max + 1:
                raise ValueError(
                    f"regime {self.id!r}: tiers are not contiguous between price_max "
                    f"{tier.price_max} and the next tier's price_min {following.price_min}"
                )
        return self

    def tier_for_price(self, price: Decimal) -> Tier | None:
        """The tier whose [price_min, price_max] band contains `price`. `None` when no tier
        covers it -- an unknowable, not-NONE result for the caller."""
        for tier in self.tiers:
            if tier.price_min <= price and (tier.price_max is None or price <= tier.price_max):
                return tier
        return None


class RegimeFile(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal[1]
    regimes: Annotated[tuple[Regime, ...], Field(min_length=1)]

    @model_validator(mode="after")
    def _no_overlap(self) -> RegimeFile:
        ordered = sorted(self.regimes, key=lambda regime: regime.effective_from)
        for index, regime in enumerate(ordered[:-1]):
            following = ordered[index + 1]
            if regime.effective_to is None:
                raise ValueError(
                    f"regime {regime.id!r} has no effective_to but is not the last (most "
                    "recent) regime by effective_from"
                )
            if regime.effective_to >= following.effective_from:
                raise ValueError(
                    f"regimes {regime.id!r} and {following.id!r} overlap: "
                    f"{regime.id!r} runs through {regime.effective_to}, "
                    f"{following.id!r} starts {following.effective_from}"
                )
        return self


RegimeFileAdapter: TypeAdapter[RegimeFile] = TypeAdapter(RegimeFile)


def load_regimes(path: Path | None = None) -> tuple[Regime, ...]:
    """Load and validate `policy/auto_rejection_regimes.yml` (or an equivalent file), returning
    regimes ordered by `effective_from` ascending."""
    target = path if path is not None else DEFAULT_PATH
    yaml = YAML(typ="safe")
    with target.open("r", encoding="utf-8") as fh:
        raw = yaml.load(fh)
    parsed = RegimeFileAdapter.validate_python(raw)
    return tuple(sorted(parsed.regimes, key=lambda regime: regime.effective_from))


def regime_for_date(regimes: tuple[Regime, ...], d: dt.date) -> Regime:
    """The regime whose `effective_from <= d` and which is the latest such regime. Retrievable
    regardless of `confirmed` -- callers that are about to STORE the result must additionally
    call `require_confirmed`. Raises `RegimeUnknownError` when `d` precedes every regime's
    `effective_from`."""
    candidates = [regime for regime in regimes if regime.effective_from <= d]
    if not candidates:
        earliest = min((regime.effective_from for regime in regimes), default=None)
        raise RegimeUnknownError(
            f"no auto-rejection regime covers {d.isoformat()}; earliest known regime starts "
            f"{earliest.isoformat() if earliest else 'never (empty regime set)'}"
        )
    return max(candidates, key=lambda regime: regime.effective_from)


def require_confirmed(regime: Regime) -> Regime:
    """Refuse to hand back a regime the operator has not confirmed. Call this at any site that
    is about to persist `regime.id` as a stored fact (e.g. `ticker_flags.auto_rejection_regime`)
    -- never at a site that merely wants to inspect what regime nominally applies."""
    if not regime.confirmed:
        raise RegimeUnconfirmedError(
            f"regime {regime.id!r} is not operator-confirmed; refusing to stamp it as ground "
            "truth"
        )
    return regime


def classify_limit_hit(
    prev_close: Decimal | None, close: Decimal | None, regime: Regime
) -> LimitHit | None:
    """Pure function over `(prev_close, close, regime)`, no I/O. The band tier is selected by
    `prev_close`, never by `close`. `prev_close` of `0`/`None` (or a missing `close`) returns
    `None` -- unknowable, not a confirmed non-event -- so an unknown never masquerades as
    `'NONE'`. A one-tick tolerance (`LIMIT_TOLERANCE`) absorbs sub-rupiah rounding at the band
    edge."""
    if prev_close is None or prev_close <= 0 or close is None:
        return None

    tier = regime.tier_for_price(prev_close)
    if tier is None:
        return None

    ara_price = prev_close * (1 + tier.ara_pct / 100)
    arb_price = prev_close * (1 - tier.arb_pct / 100)

    if close >= ara_price - LIMIT_TOLERANCE:
        return "ARA"
    if close <= arb_price + LIMIT_TOLERANCE:
        return "ARB"
    return "NONE"
