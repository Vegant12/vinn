"""engine/risk/book.py -- RISK-01..06 input contract. `BookSnapshot`/`TickerRisk` are the
shapes `engine/risk/checks.py`'s five pure functions operate over: the current, already
committed book read from `positions/*.md` (05-RESEARCH Pitfall 5 -- this is a static
snapshot, never a proposed-trade simulation).
"""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

from engine.risk.portfolio import PortfolioValue
from engine.schema.grandfathered import GrandfatheredFile
from engine.schema.position import PositionHolding
from engine.triggers.context import FlagsSnapshot

__all__ = ["FlagsSnapshot", "TickerRisk", "BookSnapshot"]


@dataclass(frozen=True)
class TickerRisk:
    position: PositionHolding
    adtv20_idr: int | None  # from the `indicators` table for `day` -- NEVER from
    adtv20_source: str | None  #   position.adtv20_idr (05-RESEARCH Pitfall 2: that
    #   frontmatter field is permanently null in v1 with no write path)
    flags: FlagsSnapshot | None  # None means no ticker_flags row exists for this date --
    #   engine.risk.checks.check_ticker_flag fails closed on that, per RISK-03


@dataclass(frozen=True)
class BookSnapshot:
    day: dt.date
    as_of: dt.date
    portfolio: PortfolioValue
    tickers: tuple[TickerRisk, ...]  # HOLDING only -- see policy/IPS.md "## Scope"; a SOLD
    #   position contributes nothing to any concentration, sector or top-5 computation, and
    #   the caller building this snapshot is responsible for that filter.
    grandfathered: GrandfatheredFile
    clusters: tuple[tuple[str, ...], ...] | None = None
    # plan 05-08 (engine/risk/correlation.py) supplies this. None means the correlated-
    # cluster check was not run for this date -- run_checks() omits the correlated_cluster
    # rows entirely in that case rather than fabricating a PASS. Pass `clusters=()` to mean
    # "measured, no cluster found".
