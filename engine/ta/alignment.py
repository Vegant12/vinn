"""engine/ta/alignment.py -- TA-07. Per-timeframe closed-bar state and cross-timeframe alignment.

Implements rules MTF-01..MTF-05 of policy/ta-structure.md. Pitfall 6 / Phase 20 D-05: weekly and
monthly evidence lags until the period closes, so every timeframe block discloses as_of_bar (the
close date of its last closed bar), sessions_since_bar_close and provisional. Labels are
descriptive enums, never directional verdicts.
"""
from __future__ import annotations

import bisect
import datetime as dt
from collections.abc import Mapping, Sequence
from decimal import Decimal

from engine.ta import params
from engine.ta.types import (
    TIMEFRAMES,
    Alignment,
    AlignmentLabel,
    Timeframe,
    TimeframeBar,
    TimeframeEvidence,
    TimeframeState,
    Trend,
    Zone,
)


def timeframe_state(
    tf_bars: Sequence[TimeframeBar],
    *,
    timeframe: Timeframe,
    as_of: dt.date,
    trading_days: Sequence[dt.date],
) -> TimeframeState:
    # MTF-01: a datetime as_of is rejected (a datetime is also a date, so check it first)
    if isinstance(as_of, dt.datetime) or not isinstance(as_of, dt.date):
        raise ValueError("MTF-01: as_of must be a datetime.date, not a datetime")
    if not tf_bars:
        return TimeframeState(timeframe, "no_closed_bars", None, None, False)  # MTF-01
    last = tf_bars[-1].closed_on
    if last > as_of:  # MTF-01: closed-only guard
        raise ValueError("MTF-01: bar not closed by as_of")
    days = sorted(trading_days)
    # MTF-01: trading sessions strictly after the last closed bar, up to and including as_of
    sessions = bisect.bisect_right(days, as_of) - bisect.bisect_right(days, last)
    provisional = timeframe != "daily" and sessions > 0  # MTF-01
    return TimeframeState(timeframe, "ok", last, sessions, provisional)


def higher_timeframe_proximity(
    timeframes: Sequence[TimeframeEvidence], *, price: Decimal | None
) -> tuple[bool, bool]:
    """MTF-03: (near_resistance, near_support) over weekly and monthly zones."""
    near_res = False
    near_sup = False
    if price is None:
        return (False, False)
    for ev in timeframes:
        if ev.timeframe not in ("weekly", "monthly") or ev.atr14 is None:
            continue
        reach = params.MTF_NEAR_ATR * ev.atr14  # MTF-03
        above: list[Zone] = [z for z in ev.zones if z.price_low > price]
        if above:
            nearest_above = min(above, key=lambda z: z.price_low)
            near_res = near_res or (nearest_above.price_low - price <= reach)  # MTF-03
        below: list[Zone] = [z for z in ev.zones if z.price_high < price]
        if below:
            nearest_below = max(below, key=lambda z: z.price_high)
            near_sup = near_sup or (price - nearest_below.price_high <= reach)  # MTF-03
    return (near_res, near_sup)


def alignment_label(
    daily: Trend,
    weekly: Trend,
    monthly: Trend,
    *,
    near_resistance: bool,
    near_support: bool,
) -> AlignmentLabel:
    """MTF-02 ordered first-match rules."""
    if daily == "insufficient_data":  # MTF-02
        return "insufficient_data"
    # MTF-05: insufficient higher timeframes are excluded, neither agreement nor disagreement
    higher = [t for t in (weekly, monthly) if t != "insufficient_data"]
    if not higher:  # MTF-02
        return "insufficient_higher_timeframe"
    if daily == "bullish" and all(h == "bullish" for h in higher):  # MTF-02
        if near_resistance:
            return "bullish_short_term_with_higher_timeframe_resistance"
        return "aligned_bullish"
    if daily == "bearish" and all(h == "bearish" for h in higher):  # MTF-02
        if near_support:
            return "bearish_short_term_with_higher_timeframe_support"
        return "aligned_bearish"
    opposite = {"bullish": "bearish", "bearish": "bullish"}.get(daily)
    if opposite is not None and any(h == opposite for h in higher):  # MTF-02
        return "daily_counter_trend_to_higher_timeframe"
    return "mixed"  # MTF-02


def trend_conflicts(trends: Mapping[Timeframe, Trend]) -> tuple[str, ...]:
    """MTF-04: bullish-vs-bearish pairs in daily-weekly, daily-monthly, weekly-monthly order."""
    out: list[str] = []
    for i, a in enumerate(TIMEFRAMES):
        for b in TIMEFRAMES[i + 1 :]:
            ta, tb = trends[a], trends[b]
            if {ta, tb} == {"bullish", "bearish"}:  # MTF-04
                out.append(f"{a}_{ta}_vs_{b}_{tb}")
    return tuple(out)


def align(timeframes: Sequence[TimeframeEvidence], *, price: Decimal | None) -> Alignment:
    if tuple(ev.timeframe for ev in timeframes) != TIMEFRAMES:
        raise ValueError("align requires exactly one TimeframeEvidence per timeframe, in order")
    trends: dict[Timeframe, Trend] = {ev.timeframe: ev.trend for ev in timeframes}
    near_res, near_sup = higher_timeframe_proximity(timeframes, price=price)
    label = alignment_label(
        trends["daily"], trends["weekly"], trends["monthly"],
        near_resistance=near_res, near_support=near_sup,
    )
    return Alignment(
        label=label,
        trends=tuple((tf, trends[tf]) for tf in TIMEFRAMES),
        conflicts=trend_conflicts(trends),
        near_higher_timeframe_resistance=near_res,
        near_higher_timeframe_support=near_sup,
    )
