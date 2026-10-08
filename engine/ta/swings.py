"""engine/ta/swings.py -- significant swings for chart patterns (SWING-01..05, D-22-02, D-22-03).

An ATR zigzag over the SAME confirmed k=2 pivots (no second detector). The settled prefix is
append-only; the provisional tail is never a pattern anchor. Strictly causal: availability keys
off confirmed_date; formed_on is identity only.
"""
from __future__ import annotations

import dataclasses
import datetime as dt
from collections.abc import Sequence
from decimal import Decimal

from engine.compute.indicators import FRACTAL_K
from engine.ta import pattern_params as pp
from engine.ta.indicators import TimeframeIndicators
from engine.ta.types import (
    PatternContext,
    Pivot,
    Swing,
    SwingScale,
    Timeframe,
    TimeframeBar,
    Trend,
)


def raw_swings(tf_bars: Sequence[TimeframeBar], pivots: Sequence[Pivot]) -> tuple[Swing, ...]:
    """SWING-01: every confirmed pivot as a Swing, in confirmation order."""
    # SWING-01
    index_of_close = {b.closed_on: i for i, b in enumerate(tf_bars)}
    timeframe = tf_bars[0].timeframe if tf_bars else None
    out: list[Swing] = []
    for p in sorted(pivots, key=lambda q: (q.confirmed_date, q.kind)):
        if timeframe is not None and p.timeframe != timeframe:
            raise ValueError("pivot timeframe differs from the bars' timeframe")
        idx = index_of_close.get(p.confirmed_date)
        if idx is None:
            raise ValueError(f"pivot confirmed_date {p.confirmed_date} matches no bar closed_on")
        out.append(Swing.from_pivot(p, index=idx - FRACTAL_K, settled_on=None))
    return tuple(out)


def significant_swings(
    raw: Sequence[Swing], atr14: Sequence[Decimal | None], *, scale: SwingScale
) -> tuple[Swing, ...]:
    """SWING-02..05: ATR zigzag over the raw swings."""
    # SWING-05: scale multiple read at call time
    min_atr = pp.SWING_MIN_ATR_REVERSAL if scale == "reversal" else pp.SWING_MIN_ATR_CONVERGING
    out: list[Swing] = []
    for s in raw:
        atr = atr14[s.index + FRACTAL_K]  # ATR14 at the confirmation bar
        if atr is None or atr == 0:
            continue  # SWING-03
        if not out:
            out.append(s)
            continue
        last = out[-1]
        if s.kind == last.kind:
            if (s.kind == "high" and s.price > last.price) or (
                s.kind == "low" and s.price < last.price
            ):
                out[-1] = s  # SWING-02: replaces the provisional tail only
            continue
        if abs(s.price - last.price) >= min_atr * atr:  # SWING-02
            out[-1] = dataclasses.replace(last, settled_on=s.confirmed_date)  # SWING-04
            out.append(s)
    return tuple(out)


def settled_by(swings: Sequence[Swing], on: dt.date) -> tuple[Swing, ...]:
    """SWING-04: swings whose settled_on is on or before `on`."""
    return tuple(s for s in swings if s.settled_on is not None and s.settled_on <= on)


def known_raw(raw: Sequence[Swing], on: dt.date) -> tuple[Swing, ...]:
    """Raw swings confirmed on or before `on`."""
    return tuple(s for s in raw if s.confirmed_date <= on)


def pattern_context(
    tf_bars: Sequence[TimeframeBar],
    pivots: Sequence[Pivot],
    ind: TimeframeIndicators,
    trend_by_bar: Sequence[Trend],
    *,
    timeframe: Timeframe,
) -> PatternContext:
    n = len(tf_bars)
    if len(ind.atr14) != n or len(ind.vol_ratio) != n or len(trend_by_bar) != n:
        raise ValueError("atr14, vol_ratio and trend_by_bar must be aligned to tf_bars")
    if tf_bars and any(p.confirmed_date > tf_bars[-1].closed_on for p in pivots):
        raise ValueError("pivot confirmed after the last closed bar; pass confirmed_as_of pivots")
    if not tf_bars and pivots:
        raise ValueError("pivots given without any closed bar")
    raw = raw_swings(tf_bars, pivots)
    return PatternContext(
        timeframe=timeframe,
        tf_bars=tuple(tf_bars),
        atr14=tuple(ind.atr14),
        vol_ratio=tuple(ind.vol_ratio),
        trend_by_bar=tuple(trend_by_bar),
        raw=raw,
        reversal=significant_swings(raw, ind.atr14, scale="reversal"),
        converging=significant_swings(raw, ind.atr14, scale="converging"),
    )
