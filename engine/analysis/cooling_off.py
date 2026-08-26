"""engine/analysis/cooling_off.py -- PIPE-14's five-trading-day gate.

Blueprint 13.3 [HARD RULE]: a position reviewed within the last five trading days draws no
further action unless an always-escalating trigger fired. The window exists to stop the
pipeline re-litigating a decision the operator has just made.

Trading days come from the calendar oracle (`engine.etl.calendar`), never from weekday
arithmetic -- IND-06's Lebaran rule means a 5-weekday window over a shortened month is not a
5-trading-day window.

This module follows the same load-does-I/O / evaluate-does-none split as the rest of
`engine/analysis/`: `evaluate_cooling_off` is pure and takes plain values; `load_trading_days_since`
is the only function in this module that touches a connection.
"""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from typing import Any

import psycopg

from engine.etl import calendar
from engine.schema.trigger import ALWAYS_ESCALATING  # noqa: F401 -- referenced in docstring below

# Blueprint 13.3 [HARD RULE] / PIPE-14. Inclusive: a position reviewed exactly 5 trading days
# ago is still inside the window. The window exists to stop the pipeline re-litigating a
# decision the operator has just made.
COOLING_OFF_TRADING_DAYS = 5


@dataclass(frozen=True)
class CoolingOffVerdict:
    ticker: str
    last_reviewed: dt.date
    trading_days_since_review: int
    always_escalating: bool
    suppressed: bool     # True => PIPE-14 says recommend no action for this ticker today
    reason: str          # rendered into the brief; never empty


def evaluate_cooling_off(
    *,
    ticker: str,
    last_reviewed: dt.date,
    trading_days_since_review: int,
    always_escalating: bool,
) -> CoolingOffVerdict:
    """Pure decision function -- no I/O, no fixture, no connection, no filesystem.

    The caller (`engine/analysis/routing.py::TickerDispatch.always_escalating`, plan 09-02)
    derives `always_escalating` from `engine.schema.trigger.ALWAYS_ESCALATING`, the single
    canonical frozenset -- there is no second copy of that list in this module.
    """
    if trading_days_since_review < 0:
        raise ValueError(
            f"{ticker}: last_reviewed {last_reviewed.isoformat()} is after the evaluated date -- "
            f"refusing to guess; fix positions/{ticker}.md"
        )

    if always_escalating:
        if trading_days_since_review <= COOLING_OFF_TRADING_DAYS:
            reason = (
                f"reviewed {trading_days_since_review} trading day(s) ago, inside the "
                f"{COOLING_OFF_TRADING_DAYS}-day cooling-off window, but an always-escalating "
                "trigger fired (engine.schema.trigger.ALWAYS_ESCALATING) -- blueprint 13.3 "
                "exempts these"
            )
        else:
            reason = (
                f"reviewed {trading_days_since_review} trading day(s) ago "
                f"(> {COOLING_OFF_TRADING_DAYS}) -- outside the cooling-off window"
            )
        return CoolingOffVerdict(
            ticker=ticker,
            last_reviewed=last_reviewed,
            trading_days_since_review=trading_days_since_review,
            always_escalating=always_escalating,
            suppressed=False,
            reason=reason,
        )

    if trading_days_since_review <= COOLING_OFF_TRADING_DAYS:
        return CoolingOffVerdict(
            ticker=ticker,
            last_reviewed=last_reviewed,
            trading_days_since_review=trading_days_since_review,
            always_escalating=always_escalating,
            suppressed=True,
            reason=(
                f"reviewed {trading_days_since_review} trading day(s) ago "
                f"(<= {COOLING_OFF_TRADING_DAYS}) and no always-escalating trigger fired -- "
                "PIPE-14: no action recommended"
            ),
        )

    return CoolingOffVerdict(
        ticker=ticker,
        last_reviewed=last_reviewed,
        trading_days_since_review=trading_days_since_review,
        always_escalating=always_escalating,
        suppressed=False,
        reason=(
            f"reviewed {trading_days_since_review} trading day(s) ago "
            f"(> {COOLING_OFF_TRADING_DAYS}) -- outside the cooling-off window"
        ),
    )


def load_trading_days_since(
    conn: psycopg.Connection[Any], *, last_reviewed: dt.date, day: dt.date
) -> int:
    """The ONLY I/O in this module. Counts trading days strictly after `last_reviewed`, up to
    and including `day`.

    `engine.etl.calendar.trading_days_between` is inclusive on BOTH bounds, so the count is
    taken over the returned list with `last_reviewed` filtered out -- never
    `count_trading_days(...) - 1`, which would be wrong whenever `last_reviewed` was itself a
    non-trading day."""
    if day < last_reviewed:
        return -1                      # let evaluate_cooling_off raise with the ticker name
    days = calendar.trading_days_between(conn, last_reviewed, day)
    return len([d for d in days if d > last_reviewed])
