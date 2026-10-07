"""engine/ta/breakouts.py -- TA-05 breakout / breakdown detection (BRK-01..BRK-08).

D-21-03: retest is a field and never changes status. D-21-04: `failed` only inside the
follow-through window and terminal; later invalidation is Phase 23 (TA-17). D-21-06: close-based.

Pitfall 2 split: `BreakoutTrigger` holds immutable facts known at trigger_date (walk-forward
compared). `BreakoutEvent.status / bars_observed / resolved_on / retest` evolve with as_of
(future-invariance compared). Strictly causal: never reads a pivot formation_date.
"""
from __future__ import annotations

from decimal import Decimal
from typing import Final

from engine.ta import params
from engine.ta.levels import LevelContext, zone_bands
from engine.ta.structure import StructureResult
from engine.ta.types import BreakoutDirection, BreakoutTrigger

_RATIO_Q: Final = Decimal(1).scaleb(-params.RATIO_QUANT_DP)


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
        prev_close, close = bars[i - 1].close, bars[i].close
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
            dist: Decimal | None = None
            if atr_prev is not None and atr_prev != 0:  # BRK-02: unavailable when ATR is zero
                dist = (beyond / atr_prev).quantize(_RATIO_Q)
            out.append(
                (
                    i,
                    BreakoutTrigger(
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
                    ),
                )
            )
    out.sort(key=lambda p: (p[1].trigger_date, p[1].direction, p[1].zone_low))
    return out
