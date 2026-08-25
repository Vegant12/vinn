"""mcp_servers/idx_data/tools/corporate.py -- DSVC-01 financials/announcements/CA tools.

Three read-only tools over `financials`, `announcements`, `corporate_actions`. Same
register(mcp)-per-module pattern as tools/market.py: fixed literal SQL, bound `%(name)s`
parameters only (T-08-01), Envelope[...]-wrapped, explicit gap on a miss, MAX_SERIES_ROWS
clamp with a `truncated` flag on every series tool (T-08-08).
"""
from __future__ import annotations

import datetime as dt
from typing import Annotated, Literal

from fastmcp import Context, FastMCP
from pydantic import BaseModel, ConfigDict, Field

from mcp_servers.envelope import (
    MAX_SERIES_ROWS,
    SRC_ANNOUNCEMENTS,
    SRC_CORPORATE_ACTIONS,
    SRC_FINANCIALS,
    Envelope,
    Ticker,
)
from mcp_servers.idx_data.db import fetch_all

StatementFilter = Literal["IS", "BS", "CF", "RATIO", "ALL"]
ActionType = Literal[
    "DIVIDEND", "SPLIT", "REVERSE_SPLIT", "RIGHTS", "BONUS", "WARRANT", "MERGER"
]


def _to_float(value: object) -> float | None:
    """Never `float(x or 0)` -- a genuine NULL must stay None, not become a fabricated zero."""
    return float(value) if value is not None else None  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# Payload models
# ---------------------------------------------------------------------------


class FinancialStatement(BaseModel):
    model_config = ConfigDict(extra="forbid")
    period: str  # '2025FY' | '2025Q1' | ...
    statement: str
    payload: dict[str, object]  # DATA-13: already magnitude-normalized at ingest
    xbrl_format: str | None
    unmapped_tags: list[object]  # visible gap, never a silent drop
    filed_at: dt.datetime | None


class FinancialsSet(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ticker: str
    statements: list[FinancialStatement]
    truncated: bool
    row_limit: int


class Announcement(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str  # sha256(url + title) -- DATA-14 dedup key
    published_at: dt.datetime
    title: str
    url: str
    category: str | None
    attachments: list[object]


class AnnouncementList(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ticker: str
    announcements: list[Announcement]
    truncated: bool
    row_limit: int


class CorporateActionRow(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    action_type: str
    cum_date: dt.date | None
    ex_date: dt.date | None
    record_date: dt.date | None
    payment_date: dt.date | None
    ratio_old_shares: int | None  # DATA-05: a STRUCTURED INTEGER PAIR, never free text
    ratio_new_shares: int | None
    cash_amount: float | None
    subscription_price: float | None  # non-null for RIGHTS (schema CHECK)
    ratio_confidence: str | None  # 'high' | 'medium' | 'manual'
    evidence: str | None


class CorporateActionList(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ticker: str
    actions: list[CorporateActionRow]
    truncated: bool
    row_limit: int


def register(mcp: FastMCP) -> None:
    @mcp.tool
    def get_financials(
        ctx: Context,
        ticker: Ticker,
        periods: Annotated[int, Field(ge=1, le=40)] = 8,
        statement: StatementFilter = "ALL",
    ) -> Envelope[FinancialsSet]:
        """Most recent `periods` (period, statement) groups for `ticker`; `statement`
        filters to one statement kind or 'ALL' (DSVC-01). `unmapped_tags` is surfaced on
        every row rather than dropped -- DATA-12: a silent drop of an unmapped XBRL tag is
        exactly the failure mode this field exists to make visible.

        Blueprint §6.1 lists a materiality filter. No materiality column exists in
        infra/schema.sql and nothing computes one, so the parameter is deliberately absent
        rather than present and inert; category and title are what a caller can filter on.
        """
        limit = min(periods * 4, MAX_SERIES_ROWS)
        rows = fetch_all(
            ctx,
            "SELECT period, statement, payload, xbrl_format, unmapped_tags, filed_at, "
            "as_of FROM financials WHERE ticker = %(ticker)s "
            "AND (%(statement)s = 'ALL' OR statement = %(statement)s) "
            "ORDER BY period DESC, statement LIMIT %(limit)s",
            {"ticker": ticker, "statement": statement, "limit": limit + 1},
        )
        if not rows:
            return Envelope(as_of=None, source=SRC_FINANCIALS, data=None)

        truncated = len(rows) > limit
        kept = rows[:limit]
        statements = [
            FinancialStatement(
                period=period,
                statement=stmt,
                payload=dict(payload or {}),
                xbrl_format=xbrl_format,
                unmapped_tags=list(unmapped_tags or []),
                filed_at=filed_at,
            )
            for period, stmt, payload, xbrl_format, unmapped_tags, filed_at, _as_of in kept
        ]
        max_as_of = max(row[-1] for row in kept)
        return Envelope(
            as_of=max_as_of,
            source=SRC_FINANCIALS,
            data=FinancialsSet(
                ticker=ticker, statements=statements, truncated=truncated, row_limit=limit
            ),
        )

    @mcp.tool
    def get_announcements(
        ctx: Context,
        ticker: Ticker,
        since: dt.date,
        limit: Annotated[int, Field(ge=1, le=MAX_SERIES_ROWS)] = 100,
    ) -> Envelope[AnnouncementList]:
        """Announcements for `ticker` published on or after `since`, newest-first, with
        attachment URLs (DSVC-01).

        Blueprint §6.1 lists a materiality filter. No materiality column exists in
        infra/schema.sql and nothing computes one, so the parameter is deliberately absent
        rather than present and inert; category and title are what a caller can filter on.
        """
        rows = fetch_all(
            ctx,
            "SELECT id, published_at, title, url, category, attachments, as_of "
            "FROM announcements WHERE ticker = %(ticker)s AND published_at >= %(since)s "
            "ORDER BY published_at DESC LIMIT %(limit)s",
            {"ticker": ticker, "since": since, "limit": limit + 1},
        )
        if not rows:
            return Envelope(as_of=None, source=SRC_ANNOUNCEMENTS, data=None)

        truncated = len(rows) > limit
        kept = rows[:limit]
        announcements = [
            Announcement(
                id=id_,
                published_at=published_at,
                title=title,
                url=url,
                category=category,
                attachments=list(attachments or []),
            )
            for id_, published_at, title, url, category, attachments, _as_of in kept
        ]
        max_as_of = max(row[-1] for row in kept)
        return Envelope(
            as_of=max_as_of,
            source=SRC_ANNOUNCEMENTS,
            data=AnnouncementList(
                ticker=ticker, announcements=announcements, truncated=truncated, row_limit=limit
            ),
        )

    @mcp.tool
    def get_corporate_actions(
        ctx: Context,
        ticker: Ticker,
        since: dt.date,
        limit: Annotated[int, Field(ge=1, le=MAX_SERIES_ROWS)] = 100,
    ) -> Envelope[CorporateActionList]:
        """Corporate actions for `ticker` with `ex_date` on or after `since` (or NULL),
        newest-first (DSVC-01). Ratios stay a structured integer pair
        (`ratio_old_shares`/`ratio_new_shares`), never a reconstructed free-text ratio
        (DATA-05) -- this must not flatten `engine.schema.corporate_action.CorporateAction`
        back into free text. `subscription_price` is non-null only for RIGHTS (schema
        CHECK).
        """
        rows = fetch_all(
            ctx,
            "SELECT id, action_type, cum_date, ex_date, record_date, payment_date, "
            "ratio_old_shares, ratio_new_shares, cash_amount, subscription_price, "
            "ratio_confidence, evidence, as_of FROM corporate_actions "
            "WHERE ticker = %(ticker)s AND (ex_date IS NULL OR ex_date >= %(since)s) "
            "ORDER BY ex_date DESC NULLS LAST LIMIT %(limit)s",
            {"ticker": ticker, "since": since, "limit": limit + 1},
        )
        if not rows:
            return Envelope(as_of=None, source=SRC_CORPORATE_ACTIONS, data=None)

        truncated = len(rows) > limit
        kept = rows[:limit]
        actions = [
            CorporateActionRow(
                id=id_,
                action_type=action_type,
                cum_date=cum_date,
                ex_date=ex_date,
                record_date=record_date,
                payment_date=payment_date,
                ratio_old_shares=ratio_old_shares,
                ratio_new_shares=ratio_new_shares,
                cash_amount=_to_float(cash_amount),
                subscription_price=_to_float(subscription_price),
                ratio_confidence=ratio_confidence,
                evidence=evidence,
            )
            for (
                id_,
                action_type,
                cum_date,
                ex_date,
                record_date,
                payment_date,
                ratio_old_shares,
                ratio_new_shares,
                cash_amount,
                subscription_price,
                ratio_confidence,
                evidence,
                _as_of,
            ) in kept
        ]
        max_as_of = max(row[-1] for row in kept)
        return Envelope(
            as_of=max_as_of,
            source=SRC_CORPORATE_ACTIONS,
            data=CorporateActionList(
                ticker=ticker, actions=actions, truncated=truncated, row_limit=limit
            ),
        )
