"""mcp_servers/envelope.py -- D-11 / DSVC-02.

One response shape for every tool on both servers. `as_of` and `source` are not a per-tool
convention that a new tool can forget: they are the type, and a tool that tries to return a
figure without provenance fails Pydantic validation before the response ever leaves the
process. This is the MCP-surface generalisation of engine/brief/gaps.py's discipline that a
gap is a typed value, never an omitted key.
"""
from __future__ import annotations

import datetime as dt
from typing import Annotated, Generic, TypeVar

from pydantic import BaseModel, ConfigDict, Field, model_validator

from engine.ta.finding_grammar import TA_SOURCE_PREFIX

T = TypeVar("T")

# The single ticker constraint for this phase. Identical to the pattern already used on
# engine/schema/prediction.py::PredictionRow.ticker and engine/schema/position.py::
# PositionBase.ticker -- reused deliberately so an LLM-supplied ticker cannot become a
# path segment ("../../etc/passwd") or a SQL fragment. T-08-01 / T-08-02.
Ticker = Annotated[str, Field(pattern=r"^[A-Z]{4}$")]

# Hard ceiling on rows returned by any series tool. An MCP tool result is read into a chat
# context window; an unbounded 5-year OHLCV series would blow it. Every series tool clamps to
# this and reports `truncated: true` rather than silently shortening.
MAX_SERIES_ROWS = 500

# Canonical `source` strings so no two tools invent different spellings for the same origin.
SRC_OHLCV = "postgres:ohlcv"
SRC_OHLCV_FLAGS = "postgres:ohlcv+ticker_flags"
SRC_INDICATORS = "postgres:indicators"
SRC_FLOW = "postgres:flow"
SRC_OWNERSHIP = "postgres:ownership"
SRC_FLAGS = "postgres:ticker_flags"
SRC_MACRO = "postgres:macro"
SRC_INDEX = "postgres:index_daily"
SRC_FINANCIALS = "postgres:financials"
# 999.1. DERIVED, not filed -- distinct from SRC_FINANCIALS so a reader of an analysis
# artifact can tell a computed ratio from a reported fact.
SRC_FUNDAMENTAL_RATIOS = "postgres:fundamental_ratios"
# Phase 19 / DATA-19. OPERATOR-ENTERED disclosed KPIs (ledger/manual_kpis.jsonl, loaded into
# Postgres) -- neither filed XBRL (SRC_FINANCIALS) nor computed (SRC_FUNDAMENTAL_RATIOS).
SRC_MANUAL_KPIS = "postgres:manual_kpis"
# Phase 25 / PIPE-19. COMPUTED on demand from postgres:ohlcv + ta_pivots by engine.ta;
# tools append "@<TA_ENGINE_VER>".
SRC_TA = TA_SOURCE_PREFIX
SRC_ANNOUNCEMENTS = "postgres:announcements"
SRC_CORPORATE_ACTIONS = "postgres:corporate_actions"
SRC_TRIGGERS = "postgres:trigger_runs+triggers"
SRC_RISK = "postgres:risk_verdicts"
SRC_FRONTMATTER = "git:frontmatter"
SRC_POLICY = "git:policy"
SRC_LEDGER = "git:ledger/predictions.jsonl"
SRC_ANALYSIS = "git:analysis"
SRC_COMMIT = "git:commit"
SRC_HEALTH = "git:health"


class Envelope(BaseModel, Generic[T]):  # noqa: UP046 -- PEP 695 `class Envelope[T]` verified
    # to work identically with pydantic 2.13.4 and FastMCP's outputSchema generation during
    # planning, but the house style in engine/schema/prediction.py predates PEP 695 support and
    # this project has no other generic model yet to set a precedent either way; kept as
    # typing.Generic[T] to match the plan's literal, reviewed interface rather than introduce a
    # style this codebase has not adopted anywhere else.
    model_config = ConfigDict(extra="forbid")

    as_of: dt.date | None
    source: Annotated[str, Field(min_length=1)]
    data: T | None

    @model_validator(mode="after")
    def _provenance_pairs_with_data(self) -> Envelope[T]:
        if (self.data is None) != (self.as_of is None):
            raise ValueError(
                "DSVC-02: as_of and data must be null together -- data without an as_of is an "
                "untraceable figure, and an as_of without data is a phantom observation"
            )
        return self
