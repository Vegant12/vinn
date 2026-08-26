"""engine/brief/contracts.py -- the typed input the daily brief renders from.

Interface-first: engine/brief/render.py consumes these types and engine/brief/load.py (plan 06-07)
produces them from Postgres. Neither this module nor render.py touches a database, a file, or git
-- the whole rendering path is a pure function over already-fetched, already-validated rows, which
is what makes the golden-file tests hermetic.

TriggerRow and RiskVerdictRow are carried through UNCHANGED. In particular RiskVerdictRow's
limit_value/observed_value are pre-formatted display TEXT carrying policy/IPS.md's own units, so
the brief never re-derives a unit (engine/schema/risk_verdict.py's own comment says exactly this).

D-14: this project ingests ohlcv/flow for universe/tracked.yml's tracked set only, not IDX's
~963-ticker exchange. The foreign-net figure is therefore a TRACKED-UNIVERSE statistic and is
labelled as one. A brief section that said "Market" over a number covering seven names would be a
quietly wrong statistic, which is worse than an absent one.
"""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from decimal import Decimal

from engine.analysis.pending import PendingDecision
from engine.brief.gaps import GapReport
from engine.schema.risk_verdict import RiskVerdictRow
from engine.schema.trigger import TriggerRow, TriggerRunRow

FOREIGN_NET_LABEL = "Tracked-universe foreign net"


@dataclass(frozen=True)
class MarketContext:
    day: dt.date
    ihsg_close: Decimal | None
    ihsg_prev_close: Decimal | None
    usdidr: Decimal | None
    usdidr_as_of: dt.date | None
    foreign_net_idr: int | None          # sum(flow.foreign_net) across the tracked universe
    tracked_ticker_count: int            # how many tickers that sum actually covered

    @property
    def ihsg_change_pct(self) -> Decimal | None:
        """None when either close is missing -- never 0.0, which would read as a flat market."""
        if self.ihsg_close is None or self.ihsg_prev_close is None:
            return None
        if self.ihsg_prev_close == 0:
            return None
        return (self.ihsg_close - self.ihsg_prev_close) / self.ihsg_prev_close * 100

    @property
    def foreign_net_label(self) -> str:
        return FOREIGN_NET_LABEL


@dataclass(frozen=True)
class CorporateActionEntry:
    ticker: str
    action_type: str          # DIVIDEND | SPLIT | REVERSE_SPLIT | RIGHTS | BONUS | WARRANT | MERGER
    cum_date: dt.date | None
    ex_date: dt.date | None
    detail: str               # "1:5" for a share ratio, "Rp 120" for cash, "" when neither


@dataclass(frozen=True)
class MaturedPredictionView:
    ticker: str
    made_at: dt.date
    matures_at: dt.date
    rating: str
    conviction: int
    ref_price: float
    graded: bool
    outcome_px: float | None
    raw_return: float | None
    bench_return: float | None
    alpha: float | None
    hit: bool | None
    skip_reason: str | None    # set iff graded is False -- names the exact missing field


@dataclass(frozen=True)
class BriefInputs:
    day: dt.date
    generated_at: dt.datetime
    market: MarketContext
    triggers: tuple[TriggerRow, ...] = ()
    run: TriggerRunRow | None = None
    risk: tuple[RiskVerdictRow, ...] = ()
    corporate_actions: tuple[CorporateActionEntry, ...] = ()
    matured: tuple[MaturedPredictionView, ...] = ()
    gaps: GapReport = field(default_factory=lambda: GapReport(items=()))
    graded_total: int = 0
    uncalibrated_threshold: int = 0
    tickers_evaluated: int = 0
    lookahead_label: str = ""
    # D-08 / PIPE-12: unresolved PENDING_DECISION events, oldest first. A parked thesis-status
    # change must keep surfacing until a commit_decision resolves it -- losing it off the bottom
    # of yesterday's brief is precisely the failure the project's core value forbids.
    pending_decisions: tuple[PendingDecision, ...] = ()

    @property
    def decisions_needed(self) -> tuple[TriggerRow, ...]:
        """BRIEF-04 / D-06: section placement IS the classification. No new field, no reason code.
        A fired trigger needs a decision unless it was deliberately muted; an always-escalating
        rule can never be stored muted at all (TriggerRow._coherent), so the `or` is belt and
        braces rather than a real branch."""
        return tuple(sorted(
            (t for t in self.triggers if t.always_escalates or not t.muted),
            key=lambda t: (t.ticker, t.trigger_id),
        ))

    @property
    def no_action(self) -> tuple[TriggerRow, ...]:
        """Muted and not always-escalating -- the complement of decisions_needed within the
        trigger set."""
        return tuple(sorted(
            (t for t in self.triggers if t.muted and not t.always_escalates),
            key=lambda t: (t.ticker, t.trigger_id),
        ))

    @property
    def breaches(self) -> tuple[RiskVerdictRow, ...]:
        """WARN and BLOCK only, BLOCK first, then by (check_id, subject)."""
        order = {"BLOCK": 0, "WARN": 1}
        return tuple(sorted(
            (r for r in self.risk if r.verdict in ("WARN", "BLOCK")),
            key=lambda r: (order[r.verdict], r.check_id, r.subject),
        ))

    @property
    def is_quiet(self) -> bool:
        return not self.decisions_needed and not self.breaches and not self.gaps.blocking
