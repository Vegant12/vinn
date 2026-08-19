"""engine/triggers/context.py -- TRIG-01/03. The single input contract every rule function
receives (`TickerFacts`) and the single four-state result type every rule function returns
(`RuleResult`).

Four states, not the `TriggerHit | None` two-state sketch in 05-PATTERNS.md. Documenting the
divergence and why each state exists:

- `FIRED` -- the condition held. Writes a `triggers` row.
- `QUIET` -- evaluated, condition did not hold. The normal case.
- `UNEVALUABLE` -- required data is missing that should have been present (a NULL `rsi14`, an
  absent `indicators` row, no commodity series at all). Counted in
  `trigger_runs.unevaluable_count` so a data gap can never manufacture a quiet day
  (05-RESEARCH.md Pitfall 3).
- `NOT_APPLICABLE` -- the rule has no subject to test because the operator deliberately left one
  unset: `buy_zone: null`, `stop: null`, `targets: []`. This is a legitimate quiet outcome, not a
  data gap, and all three current positions are in it for every Level-class rule (01-CONTEXT.md
  D-06). Kept distinct from `UNEVALUABLE` so the calibration report in plan 05-09 can say plainly
  which rules never had a subject rather than implying they were checked and passed.

`TickerFacts` is populated by the orchestrator (plan 05-06). No rule function performs I/O; every
rule takes exactly one `TickerFacts` and returns exactly one `RuleResult`.
"""
from __future__ import annotations

import datetime as dt
from collections.abc import Mapping
from dataclasses import dataclass, field
from decimal import Decimal
from typing import TYPE_CHECKING, Literal

from engine.compute.adjust import AdjustedBar
from engine.risk.portfolio import PortfolioValue
from engine.schema.indicator import IndicatorRow
from engine.schema.position import PositionHolding
from engine.schema.trigger import TriggerId

if TYPE_CHECKING:
    # Deferred to avoid a hard import-order dependency on plan 05-04 Task 2's floors.py from
    # Task 1's context.py -- `from __future__ import annotations` means this name is never
    # evaluated at runtime, only by mypy/IDEs.
    from engine.triggers.floors import Floors

RuleStatus = Literal["FIRED", "QUIET", "UNEVALUABLE", "NOT_APPLICABLE"]


@dataclass(frozen=True)
class RuleResult:
    trigger_id: TriggerId
    status: RuleStatus
    evidence: Mapping[str, object] = field(default_factory=dict)  # {} for non-FIRED
    reason: str | None = None  # required for UNEVALUABLE / NOT_APPLICABLE

    @property
    def fired(self) -> bool:
        return self.status == "FIRED"

    def __post_init__(self) -> None:
        # A FIRED result with an empty evidence payload is TRIG-01's exact failure ("each
        # carrying its evidence payload"); an UNEVALUABLE/NOT_APPLICABLE with no reason is
        # 05-RESEARCH Pitfall 3's ("indistinguishable from we-checked-and-it's-fine").
        if self.status == "FIRED" and not self.evidence:
            raise ValueError(
                f"{self.trigger_id}: FIRED result must carry a non-empty evidence payload"
            )
        if self.status in ("UNEVALUABLE", "NOT_APPLICABLE") and not self.reason:
            raise ValueError(f"{self.trigger_id}: {self.status} result must carry a reason")


def fired(trigger_id: TriggerId, evidence: Mapping[str, object]) -> RuleResult:
    return RuleResult(trigger_id=trigger_id, status="FIRED", evidence=evidence)


def quiet(trigger_id: TriggerId) -> RuleResult:
    return RuleResult(trigger_id=trigger_id, status="QUIET", evidence={})


def unevaluable(trigger_id: TriggerId, reason: str | None = None) -> RuleResult:
    return RuleResult(trigger_id=trigger_id, status="UNEVALUABLE", evidence={}, reason=reason)


def not_applicable(trigger_id: TriggerId, reason: str | None = None) -> RuleResult:
    return RuleResult(trigger_id=trigger_id, status="NOT_APPLICABLE", evidence={}, reason=reason)


@dataclass(frozen=True)
class FlagsSnapshot:
    ts: dt.date
    uma: bool
    suspended: bool
    special_notation: tuple[str, ...]
    full_call_auction: bool
    listing_board: str | None
    limit_hit: str | None  # 'NONE' | 'ARA' | 'ARB' | None (unknowable, not NONE)
    # T_AUTO_REJECT's audit-trail evidence field, mirroring engine.etl.ticker_flags.to_flags_row's
    # own column: NULL whenever the auto-rejection regime was not operator-confirmed for `ts`
    # (never stamped as a fact the operator has not verified). A policy-lookup id, not a ticker
    # property -- deliberately excluded from t_flag's change comparison (see t_flag docstring).
    auto_rejection_regime: str | None = None


@dataclass(frozen=True)
class AnnouncementRef:
    id: str
    published_at: dt.datetime
    title: str
    category: str | None


@dataclass(frozen=True)
class FilingRef:
    period: str
    statement: str
    filed_at: dt.datetime | None


@dataclass(frozen=True)
class CorporateActionRef:
    id: str
    action_type: str
    ex_date: dt.date | None
    cum_date: dt.date | None


@dataclass(frozen=True)
class MacroSnapshot:
    bi_rate: Decimal | None
    prev_bi_rate: Decimal | None  # BI_RATE known as of the PREVIOUS TRADING DAY (plan 05-10
    # Rule 1 fix: NOT "the observation before the current one", which stayed constant for a
    # whole inter-meeting window and made T_MACRO's rate condition fire on every day of that
    # window instead of only the day a new rate first became known -- see engine.py::_load_macro)
    usdidr: Decimal | None  # today's USDIDR_SELL
    usdidr_5d_ago: Decimal | None  # USDIDR_SELL 5 trading days back


@dataclass(frozen=True)
class TickerFacts:
    ticker: str
    day: dt.date
    position: PositionHolding
    portfolio: PortfolioValue
    bar: AdjustedBar | None
    prev_bar: AdjustedBar | None
    indicators: IndicatorRow | None
    prev_indicators: IndicatorRow | None
    flags: FlagsSnapshot | None
    prev_flags: FlagsSnapshot | None
    floors: Floors | None  # engine.triggers.floors.Floors
    new_announcements: tuple[AnnouncementRef, ...]
    new_filings: tuple[FilingRef, ...]
    corporate_actions: tuple[CorporateActionRef, ...]
    macro: MacroSnapshot | None
    upcoming_trading_days: tuple[dt.date, ...]  # next CA_LOOKAHEAD_TRADING_DAYS from the
    # calendar oracle, for T_CA
    # T_FILING: financials rows for this ticker whose filed_at is NULL and therefore cannot be
    # dated to an evaluation day. A ticker with only undated filings makes T_FILING UNEVALUABLE
    # rather than permanently QUIET.
    undated_filings: int = 0
    # T_ANNOUNCE: True when `day` precedes engine.etl.announcements.RETENTION_FLOOR, i.e. the
    # feed provably has no rows for that date. Distinct from "no announcements that day".
    announcements_below_retention: bool = False
