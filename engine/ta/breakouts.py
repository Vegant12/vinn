"""engine/ta/breakouts.py -- TA-05 breakout / breakdown detection (BRK-01..BRK-10).

D-21-03: retest is a field and never changes status. D-21-04: `failed` only inside the
follow-through window and terminal; later invalidation is Phase 23 (TA-17). D-21-06: close-based.

Pitfall 2 split: `BreakoutTrigger` holds immutable facts known at trigger_date (walk-forward
compared). `BreakoutEvent.status / bars_observed / resolved_on / retest` evolve with as_of
(future-invariance compared). Strictly causal: never reads a pivot's hindsight formation timestamp.
BRK-09 re-arms a zone by price state (D-21-17); BRK-10 keeps one event per bar and direction
(D-21-18).
"""
from __future__ import annotations

import datetime as dt
from collections.abc import Sequence
from decimal import Decimal
from typing import Final

from engine.ta import params
from engine.ta.levels import LevelContext, zone_bands
from engine.ta.structure import StructureResult
from engine.ta.types import (
    BreakoutDirection,
    BreakoutEvent,
    BreakoutStatus,
    BreakoutTrigger,
    RetestStatus,
    Timeframe,
    TimeframeBar,
    ZoneBand,
)

_RATIO_Q: Final = Decimal(1).scaleb(-params.RATIO_QUANT_DP)
_REARM_LOOKBACK: Final[dict[Timeframe, int]] = {
    "daily": params.LEVEL_LOOKBACK_BARS_DAILY,
    "weekly": params.LEVEL_LOOKBACK_BARS_WEEKLY,
    "monthly": params.LEVEL_LOOKBACK_BARS_MONTHLY,
}


def _armed(
    bars: Sequence[TimeframeBar],
    i: int,
    band: ZoneBand,
    direction: BreakoutDirection,
    margin: Decimal,
) -> bool:
    """BRK-09: re-arm hysteresis over closes of bars i-1 back to i-lookback."""
    lookback = _REARM_LOOKBACK[bars[i].timeframe]
    for j in range(i - 1, max(i - 1 - lookback, -1), -1):  # BRK-09
        c = bars[j].close
        if direction == "breakout":
            if c > band.price_high:
                return False
            if c < band.price_low - margin:
                return True
        else:
            if c < band.price_low:
                return False
            if c > band.price_high + margin:
                return True
    return False


def detect_triggers(
    ctx: LevelContext, structure: StructureResult
) -> list[tuple[int, BreakoutTrigger]]:
    bars = ctx.tf_bars
    if len(structure.trend_by_bar) != len(bars):
        raise ValueError("detect_triggers: structure not aligned to bars")
    out: list[tuple[int, BreakoutTrigger]] = []
    for i in range(1, len(bars)):
        bands = zone_bands(ctx, end_index=i - 1)  # BRK-01: zones from data through t-1 only
        if not bands:
            continue
        atr_prev = ctx.ind.atr14[i - 1]
        rearm = params.REARM_MARGIN_ATR  # BRK-09, read at call time
        margin = rearm * atr_prev if atr_prev is not None else Decimal(0)
        prev_close, close = bars[i - 1].close, bars[i].close
        best: dict[BreakoutDirection, tuple[tuple[Decimal, Decimal], BreakoutTrigger]] = {}
        for band in bands:
            direction: BreakoutDirection
            if prev_close <= band.price_high < close:  # BRK-01 breakout, close-based
                direction, edge = "breakout", band.price_high
                beyond = close - edge
            elif prev_close >= band.price_low > close:  # BRK-01 breakdown, close-based
                direction, edge = "breakdown", band.price_low
                beyond = edge - close
            else:
                continue
            if not _armed(bars, i, band, direction, margin):
                continue  # BRK-01 / BRK-09
            dist: Decimal | None = None
            if atr_prev is not None and atr_prev != 0:  # BRK-02: unavailable when ATR is zero
                dist = (beyond / atr_prev).quantize(_RATIO_Q)
            trig = BreakoutTrigger(
                timeframe=band.timeframe,
                direction=direction,
                trigger_date=bars[i].closed_on,
                zone_low=band.price_low,  # BRK-08
                zone_high=band.price_high,
                zone_sources=band.sources,  # BRK-08
                edge=edge,
                close=close,
                vol_ratio=ctx.ind.vol_ratio[i],  # BRK-02
                distance_atr=dist,  # BRK-02
                trend_at_trigger=structure.trend_by_bar[i],  # BRK-08
            )
            # BRK-10: keep the zone whose broken edge is nearest the prior close
            key = (edge, band.price_low) if direction == "breakout" else (-edge, -band.price_high)
            if direction not in best or key < best[direction][0]:
                best[direction] = (key, trig)
        out.extend((i, t) for _k, t in best.values())
    out.sort(key=lambda p: (p[1].trigger_date, p[1].direction, p[1].zone_low))
    return out


def _classify(
    trigger: BreakoutTrigger, bars: Sequence[TimeframeBar], i: int
) -> tuple[BreakoutStatus, int, dt.date | None, RetestStatus | None]:
    n = len(bars)
    observed = n - 1 - i
    follow_n, retest_n = params.FOLLOW_THROUGH_BARS, params.RETEST_WINDOW_BARS
    up = trigger.direction == "breakout"
    edge = trigger.edge
    follow = bars[i + 1 : i + 1 + follow_n]
    for b in follow:
        back_inside = b.close <= edge if up else b.close >= edge  # BRK-03 "at or inside"
        if back_inside:
            return "failed", observed, b.closed_on, None  # BRK-03, terminal (D-21-04)
    if len(follow) < follow_n:  # BRK-04
        return "developing", observed, None, None
    passes = (
        trigger.vol_ratio is not None
        and trigger.vol_ratio >= params.BREAKOUT_VOL_RATIO_MIN
        and trigger.distance_atr is not None
        and trigger.distance_atr >= params.BREAKOUT_DIST_ATR_MIN
    )
    status: BreakoutStatus = "confirmed" if passes else "weak"  # BRK-05 / BRK-06
    # BRK-06
    window = bars[i + 1 + follow_n : i + 1 + follow_n + retest_n]  # BRK-07
    retest: RetestStatus = "none" if len(window) == retest_n else "pending"
    for b in window:
        touched = b.low <= edge if up else b.high >= edge  # BRK-07
        if touched:
            held = b.close > edge if up else b.close < edge  # BRK-07
            retest = "tested_held" if held else "tested_failed"
            break
    # BRK-07 / D-21-03: retest is recorded and never changes the status
    return status, observed, follow[-1].closed_on, retest


def detect_breakouts(ctx: LevelContext, structure: StructureResult) -> list[BreakoutEvent]:
    return [
        BreakoutEvent(t, *_classify(t, ctx.tf_bars, i))
        for i, t in detect_triggers(ctx, structure)
    ]


def broken_edges(events: Sequence[BreakoutEvent]) -> list[Decimal]:
    """ZONE-09 / D-21-13: edges of confirmed and weak events, in event order."""
    return [e.trigger.edge for e in events if e.status in ("confirmed", "weak")]
