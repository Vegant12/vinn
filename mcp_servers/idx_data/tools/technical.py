"""mcp_servers/idx_data/tools/technical.py -- Phase 25 PIPE-19 / PIPE-21 technical-evidence tools.

Two bundled, bounded, read-only tools that hand A2 the TA engine's evidence as catalog rows.

- D-25-01: TA evidence is computed on demand through `compute_ta_evidence_for`; nothing is
  persisted (follows D-21-01).
- D-25-02: stale pivots, no bars, or an as_of outside the trading calendar yield an explicit
  gap `Envelope(as_of=None, source=SRC_TA, data=None)`; the tool never raises for a data
  condition. A ValueError while building catalog rows is an engine defect, not a data
  condition: logged at ERROR and raised as ToolError('PIPE-20 CATALOG-ERROR: ...') (WR-03).
- D-25-03: rows come only from engine.ta.catalog. Every value is a closed-vocabulary token,
  number or ISO date -- no free text, so no prompt-injection surface.

No SQL in this module: the engine's own bound-parameter queries are reused. Never print():
stdout is the JSON-RPC stream.
"""
from __future__ import annotations

import datetime as dt
import logging
from typing import Literal

from fastmcp import Context, FastMCP
from fastmcp.exceptions import ToolError
from pydantic import BaseModel, ConfigDict

from engine.ta.catalog import LEVELS_ZONES_PER_SIDE, CatalogRow, levels_rows, setup_rows
from engine.ta.evidence import StalePivotsError, compute_ta_evidence_for
from engine.ta.store import latest_ohlcv_date
from engine.ta.types import TAEvidence
from mcp_servers.envelope import SRC_TA, Envelope, Ticker
from mcp_servers.idx_data.db import pool_from

logger = logging.getLogger(__name__)

TimeframeArg = Literal["daily", "weekly", "monthly"]


def _catalog_defect(tool: str, ticker: str, exc: ValueError) -> ToolError:
    """WR-03: a ValueError while BUILDING rows from computed evidence is an engine/catalog
    defect, not a D-25-02 data condition. Fail loudly and by name; never data=None."""
    logger.error("PIPE-20 CATALOG-ERROR in %s for %s: %s", tool, ticker, exc)
    return ToolError(
        f"PIPE-20 CATALOG-ERROR: {tool} could not build catalog rows for {ticker}: {exc}"
    )


class TACatalogRow(BaseModel):
    model_config = ConfigDict(extra="forbid")
    label: str
    value: str


class TechnicalSetup(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ticker: str
    timeframe: TimeframeArg
    ta_engine_ver: str
    synthesis_included: bool
    rows: list[TACatalogRow]


class TechnicalLevels(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ticker: str
    timeframe: TimeframeArg
    ta_engine_ver: str
    rows: list[TACatalogRow]
    zones_total: int
    zones_returned: int
    truncated: bool
    zone_limit_per_side: int


def _rows(rows: tuple[CatalogRow, ...]) -> list[TACatalogRow]:
    return [TACatalogRow(label=r.label, value=r.value) for r in rows]


def _evidence(ctx: Context, ticker: str, date: dt.date | None) -> TAEvidence | None:
    with pool_from(ctx).connection() as conn:
        as_of = date if date is not None else latest_ohlcv_date(conn, ticker)
        if as_of is None:
            return None
        try:
            return compute_ta_evidence_for(conn, ticker=ticker, as_of=as_of)
        except (StalePivotsError, ValueError) as exc:
            logger.warning("TA evidence unavailable for %s as_of %s: %s", ticker, as_of, exc)
            return None


def register(mcp: FastMCP) -> None:
    @mcp.tool
    def get_technical_setup(
        ticker: Ticker,
        ctx: Context,
        date: dt.date | None = None,
        timeframe: TimeframeArg = "daily",
    ) -> Envelope[TechnicalSetup]:
        """Bundled TA evidence (structure, nearest zones, patterns, confirmation, alignment; daily
        adds the Tier 4 setups, scenarios and components). Each row is one citeable figure: copy
        `label` and `value` verbatim into one finding with this envelope's as_of and source. data
        is null when the stored pivots are stale or the ticker has no bars -- record that as a
        DEGRADED gap."""
        ev = _evidence(ctx, ticker, date)
        if ev is None:
            return Envelope[TechnicalSetup](as_of=None, source=SRC_TA, data=None)
        try:
            rows = _rows(setup_rows(ev, timeframe))
        except ValueError as exc:
            raise _catalog_defect("get_technical_setup", ticker, exc) from exc
        return Envelope[TechnicalSetup](
            as_of=ev.as_of,
            source=f"{SRC_TA}@{ev.ta_engine_ver}",
            data=TechnicalSetup(
                ticker=ev.ticker,
                timeframe=timeframe,
                ta_engine_ver=ev.ta_engine_ver,
                synthesis_included=timeframe == "daily" and ev.synthesis is not None,
                rows=rows,
            ),
        )

    @mcp.tool
    def get_technical_levels(
        ticker: Ticker,
        ctx: Context,
        timeframe: TimeframeArg = "daily",
        date: dt.date | None = None,
    ) -> Envelope[TechnicalLevels]:
        """Full proximity-ranked zone list (R* above close, S* below, C* containing it) capped per
        side; truncated is true when a side was cut. Call only when a finding must cite a zone
        get_technical_setup did not return."""
        ev = _evidence(ctx, ticker, date)
        if ev is None:
            return Envelope[TechnicalLevels](as_of=None, source=SRC_TA, data=None)
        try:
            raw_rows, zones_total, truncated = levels_rows(ev, timeframe)
            rows = _rows(raw_rows)
        except ValueError as exc:
            raise _catalog_defect("get_technical_levels", ticker, exc) from exc
        zones_returned = sum(
            1 for r in rows if " zone " in r.label and r.label.endswith(" price_low")
        )
        return Envelope[TechnicalLevels](
            as_of=ev.as_of,
            source=f"{SRC_TA}@{ev.ta_engine_ver}",
            data=TechnicalLevels(
                ticker=ev.ticker,
                timeframe=timeframe,
                ta_engine_ver=ev.ta_engine_ver,
                rows=rows,
                zones_total=zones_total,
                zones_returned=zones_returned,
                truncated=truncated,
                zone_limit_per_side=LEVELS_ZONES_PER_SIDE,
            ),
        )
