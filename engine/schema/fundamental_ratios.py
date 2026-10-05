"""engine/schema/fundamental_ratios.py -- 999.1 / D-01, D-02, D-04(c). Two contracts:
`policy/fundamental-ratios.yml`'s schema, and one validated row of the `fundamental_ratios`
table.

Why a registry and not Python functions (D-02): adding a ratio must be a git-diffable policy
edit with a reviewable diff, exactly as policy/routing.yml made trigger-class routing data a
test can read rather than prose. The engineering effort goes into the PARSER, not the contents.

Why one generic formula shape and not a per-ratio kind-discriminator enum: an enum with one member
per ratio is the if/elif ladder D-02 forbids, merely relocated into a dispatcher. The single
shape below covers all four of this phase's ratios and a future ROE/debt-to-equity as pure
config:

    value = (SUM(numerator) - SUM(numerator_less)) / DENOM
    DENOM  = SUM(denominator), or mean of its current and prior period sums when
             `denominator_average` is true.

Why `any_of` groups exist: measured taxonomy variance inside this project's own universe, not
speculative generality. BBCA files the credit-cost charge as
`idx-cor:ProvisionDuringTheYearofAllowanceforImpairmentLossesonLoans`; BBRI does not file that
tag at all and files `idx-cor:AllowancesForImpairmentLossesOnEarningsAssets` instead (verified
against var/raw/BBCA_2025_audit.zip and var/raw/BBRI_2025_audit.zip, 2026-08-27). Without
`any_of`, credit cost is computable for exactly one of the two banks.

Why the item_key completeness validator is a load-time error: RoutingFile._complete's reasoning
inverted. A referenced item_key that does not exist is indistinguishable from a typo, and a typo
that degrades to a NULL ratio is a silent wrong answer -- the failure mode this whole project is
built to refuse.
"""
from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, model_validator

from engine.etl.financial_items import BANK_ITEMS, COMMON_ITEMS, GENERAL_ITEMS, flow_item_keys

# "ANY" means the ratio applies to both sector tuples, resolved through COMMON_ITEMS plus
# whatever both BANK_ITEMS and GENERAL_ITEMS define -- a ratio declared ANY must be computable
# for every tracked ticker, so it may only reference keys BOTH sectors define.
Sector = Literal["BANK", "GENERAL", "ANY"]


def known_item_keys(sector: Sector) -> frozenset[str]:
    """item_keys defined for a sector. COMMON_ITEMS always; BANK_ITEMS or GENERAL_ITEMS by
    sector; the intersection of both sector tuples for 'ANY' -- a ratio declared ANY must be
    computable for every ticker, so it may only reference keys BOTH sectors define."""
    common = frozenset(item.item_key for item in COMMON_ITEMS)
    if sector == "BANK":
        return common | frozenset(item.item_key for item in BANK_ITEMS)
    if sector == "GENERAL":
        return common | frozenset(item.item_key for item in GENERAL_ITEMS)
    bank_keys = frozenset(item.item_key for item in BANK_ITEMS)
    general_keys = frozenset(item.item_key for item in GENERAL_ITEMS)
    return common | (bank_keys & general_keys)


class AnyOfGroup(BaseModel):
    """First alternate that resolves to a non-null value wins. The group is missing only when
    EVERY alternate is missing or nil."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    any_of: Annotated[tuple[str, ...], Field(min_length=1)]


FormulaSlot = str | AnyOfGroup


def slot_item_keys(slot: FormulaSlot) -> tuple[str, ...]:
    """item_keys referenced by a single formula slot -- a bare string or an any_of group --
    so no caller re-implements the isinstance branch."""
    if isinstance(slot, AnyOfGroup):
        return slot.any_of
    return (slot,)


class DiscreteQuarterSpec(BaseModel):
    """IND-08 / D-02. Declares that a FLOW ratio also gets an annualized discrete-quarter
    variant, computed from de-cumulated components (engine/compute/ratios.py::decumulate_payloads),
    never by subtracting ratio values."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    key: Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]*_q$")]
    annualize: Literal[4]
    description: Annotated[str, Field(min_length=1)]


class RatioDefinition(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    key: Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]*$")]
    sector: Sector
    description: Annotated[str, Field(min_length=1)]
    numerator: Annotated[tuple[FormulaSlot, ...], Field(min_length=1)]
    numerator_less: tuple[FormulaSlot, ...] = ()
    denominator: Annotated[tuple[FormulaSlot, ...], Field(min_length=1)]
    denominator_average: bool
    unit: Literal["ratio"] = "ratio"
    discrete_quarter: DiscreteQuarterSpec | None = None

    @model_validator(mode="after")
    def _item_keys_exist(self) -> RatioDefinition:
        referenced: set[str] = set()
        for slot in (*self.numerator, *self.numerator_less, *self.denominator):
            referenced.update(slot_item_keys(slot))
        unknown = referenced - known_item_keys(self.sector)
        if unknown:
            raise ValueError(
                f"policy/fundamental-ratios.yml ratio {self.key!r} (sector {self.sector}) "
                f"references item_key(s) {sorted(unknown)} that engine/etl/financial_items.py "
                "does not define -- a referenced item_key that does not exist is "
                "indistinguishable from a typo, and a typo would degrade to a silently NULL "
                "ratio"
            )
        return self

    @model_validator(mode="after")
    def _discrete_quarter_needs_flow_numerator(self) -> RatioDefinition:
        if self.discrete_quarter is None:
            return self
        flow = flow_item_keys()
        numerator_keys: set[str] = set()
        for slot in (*self.numerator, *self.numerator_less):
            numerator_keys.update(slot_item_keys(slot))
        if not numerator_keys & flow:
            raise ValueError(
                f"ratio {self.key!r} declares discrete_quarter but its numerator references "
                "no flow (IS/CF) item_key -- instant ratios are already point-in-time per "
                "quarter and get no _q variant"
            )
        return self


class RatiosFile(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal[1]
    ratios: Annotated[tuple[RatioDefinition, ...], Field(min_length=1)]

    @model_validator(mode="after")
    def _keys_unique(self) -> RatiosFile:
        keys = [r.key for r in self.ratios] + [
            r.discrete_quarter.key for r in self.ratios if r.discrete_quarter is not None
        ]
        if len(set(keys)) != len(keys):
            seen: set[str] = set()
            duplicates: set[str] = set()
            for key in keys:
                if key in seen:
                    duplicates.add(key)
                seen.add(key)
            raise ValueError(
                "policy/fundamental-ratios.yml defines duplicate ratio key(s) "
                f"{sorted(duplicates)} -- each ratio_key must be the sole authoritative "
                "definition, or writes to fundamental_ratios collide silently"
            )
        return self


RatiosFileAdapter: TypeAdapter[RatiosFile] = TypeAdapter(RatiosFile)

# Every fundamental_ratios row is stamped with this rather than an ingestion source -- the row
# is derived, and its "source" is the compute plane itself. Mirrors INDICATOR_SOURCE.
RATIO_SOURCE = "COMPUTED"


class FundamentalRatioRow(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ticker: Annotated[str, Field(pattern=r"^[A-Z]{4}$")]
    period: Annotated[str, Field(pattern=r"^\d{4}(FY|Q[1-4])$")]
    ratio_key: Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]*$")]
    value: Decimal | None = None
    missing_inputs: tuple[str, ...] = ()
    engine_ver: Annotated[str, Field(min_length=1)]
    source: Literal["COMPUTED"] = "COMPUTED"
    as_of: dt.date

    @model_validator(mode="after")
    def _value_or_gap(self) -> FundamentalRatioRow:
        # Mirrors the DDL's ratio_value_gap_exclusive CHECK: a value with a stated gap, or a
        # NULL with no named reason, is an untraceable figure.
        has_value = self.value is not None
        has_gap = len(self.missing_inputs) > 0
        if has_value == has_gap:
            raise ValueError(
                "value and missing_inputs must be mutually exclusive -- mirrors the DDL's "
                f"ratio_value_gap_exclusive CHECK; got value={self.value!r} "
                f"missing_inputs={self.missing_inputs!r}"
            )
        return self


FUNDAMENTAL_RATIO_COLUMNS: tuple[str, ...] = tuple(FundamentalRatioRow.model_fields)

FundamentalRatioRowAdapter: TypeAdapter[FundamentalRatioRow] = TypeAdapter(FundamentalRatioRow)
