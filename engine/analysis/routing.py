"""engine/analysis/routing.py -- PIPE-02/PIPE-03. Pure compute: no LLM, no database, no
network. Loads `policy/routing.yml`, looks up an analyst for a trigger class, and turns a
day's fired `TriggerRow`s into a `DispatchPlan` capped at `MAX_ANALYSTS_PER_TICKER` analysts
per ticker.

PLANNER DECISION (resolves 09-RESEARCH.md Pitfall 5 and Assumption A2): a >2-distinct-analyst
collision dispatches NO analyst and spends ZERO tokens. Blueprint 9.2's escalation target is
pipeline P3 (Full Coverage), which is M4 scope and does not exist. Dispatching two of the three
by an invented priority order would silently drop evidence the operator was never told was
dropped. So the collision surfaces as a deterministic `escalated=True` row that plan 09-12
renders into the brief's decisions-needed section -- the operator decides, the machine does not
guess.
"""
from __future__ import annotations

import datetime as dt
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from ruamel.yaml import YAML

from engine.schema.routing import (
    DISPATCHING_ANALYSTS,
    AnalystId,
    RoutingFile,
    RoutingFileAdapter,
)
from engine.schema.trigger import ALWAYS_ESCALATING, TriggerClass, TriggerRow

DEFAULT_PATH = Path("policy/routing.yml")

# Blueprint 9.2 [HARD RULE] / PIPE-03. Two analysts per ticker per day is the ceiling; a third
# distinct class means the day's evidence need exceeds what a two-analyst dispatch can cover.
MAX_ANALYSTS_PER_TICKER = 2


def load_routing(path: Path | None = None) -> RoutingFile:
    """I/O + validation. YAML(typ="safe") -- the engine only READS this file, mirroring
    engine/triggers/mutes.py::load_mutes."""
    target = path if path is not None else DEFAULT_PATH
    yaml = YAML(typ="safe")
    with target.open("r", encoding="utf-8") as fh:
        raw = yaml.load(fh)
    return RoutingFileAdapter.validate_python(raw)


def analyst_for(routing: RoutingFile, trigger_class: TriggerClass) -> AnalystId:
    """Pure lookup, no I/O -- mirrors engine/triggers/mutes.py::is_muted."""
    return routing.routes[trigger_class]


@dataclass(frozen=True)
class TickerDispatch:
    ticker: str
    analysts: tuple[str, ...]  # sorted, deduped, <= MAX_ANALYSTS_PER_TICKER; () when none
    escalated: bool  # True iff the >2-distinct-analyst cap fired
    routed_classes: tuple[str, ...]  # the distinct TriggerClass values that fired, sorted
    always_escalating: bool  # True iff any fired trigger is in ALWAYS_ESCALATING
    reason: str  # human-readable, rendered into the brief; never empty


@dataclass(frozen=True)
class DispatchPlan:
    day: dt.date
    tickers: tuple[TickerDispatch, ...]  # only tickers with at least one fired trigger

    @property
    def dispatching(self) -> tuple[TickerDispatch, ...]:
        return tuple(t for t in self.tickers if t.analysts)

    @property
    def escalated(self) -> tuple[TickerDispatch, ...]:
        return tuple(t for t in self.tickers if t.escalated)

    @property
    def total_analyst_calls(self) -> int:
        return sum(len(t.analysts) for t in self.tickers)


def plan_dispatch(
    triggers: Sequence[TriggerRow], *, routing: RoutingFile, day: dt.date
) -> DispatchPlan:
    """Pure compute -- no database, no process-spawning, no model call. Three explicit passes
    mirroring `engine/brief/gaps.py::classify_gaps`:

    1. Filter pass. Drop any row that is muted (a mute suppresses the action, and dispatching an
       analyst is an action) or whose `ts` is not this `day`.
    2. Route pass. Group the surviving rows by ticker; map each row's `trigger_class` through
       `analyst_for`; split the distinct results into dispatching analysts and the `no_analyst`
       remainder.
    3. Cap pass. More than `MAX_ANALYSTS_PER_TICKER` distinct dispatching analysts escalates
       deterministically with zero analysts dispatched; otherwise the (<=2) distinct analysts are
       dispatched.
    """
    # 1. Filter pass.
    surviving = [row for row in triggers if not row.muted and row.ts == day]

    # 2. Route pass -- group by ticker, sorted for determinism.
    by_ticker: dict[str, list[TriggerRow]] = {}
    for row in surviving:
        by_ticker.setdefault(row.ticker, []).append(row)

    dispatches: list[TickerDispatch] = []
    for ticker in sorted(by_ticker):
        rows = by_ticker[ticker]
        routed_classes = sorted({row.trigger_class for row in rows})
        analyst_ids = {analyst_for(routing, cls) for cls in routed_classes}
        dispatch_ids = sorted(analyst_ids & DISPATCHING_ANALYSTS)
        always_escalating = any(row.trigger_id in ALWAYS_ESCALATING for row in rows)

        # 3. Cap pass.
        if len(dispatch_ids) > MAX_ANALYSTS_PER_TICKER:
            dispatches.append(
                TickerDispatch(
                    ticker=ticker,
                    analysts=(),
                    escalated=True,
                    routed_classes=tuple(routed_classes),
                    always_escalating=always_escalating,
                    reason=(
                        f"{len(dispatch_ids)} distinct analysts ({', '.join(dispatch_ids)}) "
                        f"exceed the PIPE-03 cap of {MAX_ANALYSTS_PER_TICKER}; escalated "
                        "deterministically with no LLM dispatch"
                    ),
                )
            )
            continue

        if dispatch_ids:
            reason = f"routed classes: {', '.join(routed_classes)}"
        else:
            reason = f"all fired classes ({', '.join(routed_classes)}) route to no_analyst"

        dispatches.append(
            TickerDispatch(
                ticker=ticker,
                analysts=tuple(dispatch_ids),
                escalated=False,
                routed_classes=tuple(routed_classes),
                always_escalating=always_escalating,
                reason=reason,
            )
        )

    return DispatchPlan(day=day, tickers=tuple(dispatches))
