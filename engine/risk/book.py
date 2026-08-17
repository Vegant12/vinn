"""engine/risk/book.py -- RISK-01..06 input contract. `BookSnapshot`/`TickerRisk` are the
shapes `engine/risk/checks.py`'s five pure functions operate over: the current, already
committed book read from `positions/*.md` (05-RESEARCH Pitfall 5 -- this is a static
snapshot, never a proposed-trade simulation).

INTERIM NOTE (wave 2, plan 05-07): `FlagsSnapshot` below is a field-for-field copy of the
definition plan 05-04 (`engine/triggers/context.py`) authors concurrently in a parallel
worktree, same wave. This plan's `files_modified` list does not include
`engine/triggers/context.py`, and that module does not exist inside this isolated worktree
at execution time, so importing it is not possible here. A local copy is defined instead,
with this note as the paper trail. Once both wave-2 branches land on shared history, a
follow-up change should delete this local class and import
`engine.triggers.context.FlagsSnapshot` instead -- "one definition of a ticker_flags row
serves both engines rather than two that can drift" (05-07-PLAN.md's own words) is the goal;
this duplication is a scaffolding compromise forced by worktree isolation, not the intended
end state. Recorded as a deviation in 05-07-SUMMARY.md.
"""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

from engine.risk.portfolio import PortfolioValue
from engine.schema.grandfathered import GrandfatheredFile
from engine.schema.position import PositionHolding


@dataclass(frozen=True)
class FlagsSnapshot:
    """Mirrors `engine.triggers.context.FlagsSnapshot` (plan 05-04) field-for-field. See the
    module docstring above for why this is a local copy rather than an import."""

    ts: dt.date
    uma: bool
    suspended: bool
    special_notation: tuple[str, ...]
    full_call_auction: bool
    listing_board: str | None
    limit_hit: str | None  # 'NONE' | 'ARA' | 'ARB' | None (unknowable, not NONE)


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
