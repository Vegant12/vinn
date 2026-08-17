"""engine/schema/corporate_action.py -- DATA-05. Structured corporate-action record.

A corporate action's ratio is TWO INTEGERS. There is deliberately no free-text ratio field --
`extra="forbid"` makes passing `ratio="5:1"` a ValidationError, not a silently-stored string.
This is the schema boundary that makes DATA-05's "never free text" true by construction, not
by convention.
"""
from __future__ import annotations

import datetime as dt
import hashlib
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, model_validator

ActionType = Literal[
    "DIVIDEND", "SPLIT", "REVERSE_SPLIT", "RIGHTS", "BONUS", "WARRANT", "MERGER"
]
RatioConfidence = Literal["high", "medium", "manual"]
SHARE_RATIO_ACTIONS: frozenset[str] = frozenset({"SPLIT", "REVERSE_SPLIT", "RIGHTS", "BONUS"})
MAX_RATIO_SIDE = 10_000   # plausibility bound, mirrors ca_ratio.py's _plausible() gate (D-07)


class CorporateAction(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal[1]
    ticker: Annotated[str, Field(pattern=r"^[A-Z]{4}$")]
    action_type: ActionType
    ex_date: dt.date                     # REQUIRED -- the only date every action type has
    cum_date: dt.date | None = None
    record_date: dt.date | None = None
    payment_date: dt.date | None = None
    # DATA-05: a ratio is TWO INTEGERS. There is deliberately no free-text ratio field --
    # extra="forbid" makes passing `ratio="5:1"` a ValidationError, not a silently-stored
    # string.
    ratio_old_shares: Annotated[int, Field(gt=0, le=MAX_RATIO_SIDE)] | None = None
    ratio_new_shares: Annotated[int, Field(gt=0, le=MAX_RATIO_SIDE)] | None = None
    cash_amount: Annotated[Decimal, Field(gt=0)] | None = None
    # Phase 4 / DATA-07. The rights subscription price (harga pelaksanaan). TERP =
    # (P_cum*N + PR*M)/(N+M) is uncomputable without PR, and the ratio-only fallback
    # (treating RIGHTS like BONUS) is systematically wrong for every real rights issue,
    # where the subscription price sits below the market price by construction.
    # RIGHTS-only, exactly as cash_amount is DIVIDEND-only.
    subscription_price: Annotated[Decimal, Field(gt=0)] | None = None
    ratio_confidence: RatioConfidence | None = None
    evidence: str | None = None          # matched snippet (D-07) or operator note (D-08)
    source: Literal["YFINANCE", "IDX_ANNOUNCEMENT", "MANUAL"]
    as_of: dt.date

    @model_validator(mode="after")
    def _coherent(self) -> CorporateAction:
        has_old = self.ratio_old_shares is not None
        has_new = self.ratio_new_shares is not None

        if self.action_type in SHARE_RATIO_ACTIONS:
            if not (has_old and has_new):
                raise ValueError(
                    f"{self.action_type} requires a complete ratio pair; "
                    f"got old={self.ratio_old_shares} new={self.ratio_new_shares}"
                )
        elif has_old or has_new:
            raise ValueError(
                f"{self.action_type} must not carry a share ratio "
                f"(got old={self.ratio_old_shares} new={self.ratio_new_shares}); "
                "only SPLIT/REVERSE_SPLIT/RIGHTS/BONUS have a share ratio"
            )

        if self.action_type == "DIVIDEND" and self.cash_amount is None:
            raise ValueError("DIVIDEND requires cash_amount")
        if self.action_type != "DIVIDEND" and self.cash_amount is not None:
            raise ValueError(f"{self.action_type} must not carry cash_amount; only DIVIDEND does")

        if self.action_type == "RIGHTS" and self.subscription_price is None:
            raise ValueError("RIGHTS requires subscription_price")
        if self.action_type != "RIGHTS" and self.subscription_price is not None:
            raise ValueError(
                f"{self.action_type} must not carry subscription_price; only RIGHTS does"
            )

        if self.ratio_confidence == "manual" and not self.evidence:
            raise ValueError("ratio_confidence='manual' requires non-empty evidence")

        return self

    def action_id(self) -> str:
        """Deterministic primary key for `corporate_actions.id` (03-12 ETL)."""
        raw = f"{self.ticker}|{self.action_type}|{self.ex_date}|{self.source}"
        return hashlib.sha256(raw.encode()).hexdigest()


CorporateActionAdapter: TypeAdapter[CorporateAction] = TypeAdapter(CorporateAction)
