"""engine/ta/pivots.py -- TA-01 / D-02. Confirmed-date pivots for daily, weekly and monthly bars.

Reuses `indicators.fractal_pivots` UNCHANGED (modifying it would move ENGINE_VER snapshots, D-01).
Float boundary as in indicators.py: detection runs in float64, but the stored price is taken from
the Decimal bar field, never from the float array.

confirmed_date is the closed_on of bar i+k in the SAME timeframe: for daily that is the bar's own
date; for weekly/monthly it is the period close date from engine.ta.timeframes, i.e. when the
confirming bar became final. k is not a parameter anywhere (D-02: no per-timeframe k, no tunable).
"""
from __future__ import annotations

import datetime as dt
from collections.abc import Iterable, Sequence

import numpy as np

from engine.compute.adjust import AdjustedBar
from engine.compute.indicators import FRACTAL_K, fractal_pivots
from engine.compute.version import TA_ENGINE_VER
from engine.ta.timeframes import to_timeframe
from engine.ta.types import (
    TA_PIVOT_COLUMNS,
    TA_PIVOT_SOURCE,
    Pivot,
    Timeframe,
    TimeframeBar,
)


def detect_pivots(bars: Sequence[TimeframeBar]) -> list[Pivot]:
    if bars:
        timeframe = bars[0].timeframe
        if any(b.timeframe != timeframe for b in bars):
            raise ValueError("detect_pivots requires bars of a single timeframe")
        if any(a.ts >= b.ts for a, b in zip(bars, bars[1:], strict=False)):
            raise ValueError("detect_pivots requires strictly increasing ts")
    if len(bars) < 2 * FRACTAL_K + 1:
        return []
    high = np.array([float(b.high) for b in bars], dtype=np.float64)
    low = np.array([float(b.low) for b in bars], dtype=np.float64)
    pivot_high, pivot_low = fractal_pivots(high, low)
    out: list[Pivot] = [
        Pivot(
            bars[i].timeframe, "high", bars[i].ts,
            bars[i + FRACTAL_K].closed_on, bars[i].high,
        )
        for i in np.flatnonzero(~np.isnan(pivot_high)).tolist()
    ]
    out += [
        Pivot(
            bars[i].timeframe, "low", bars[i].ts,
            bars[i + FRACTAL_K].closed_on, bars[i].low,
        )
        for i in np.flatnonzero(~np.isnan(pivot_low)).tolist()
    ]
    return sorted(out, key=lambda p: (p.formation_date, p.kind))


def swing_order(pivots: Iterable[Pivot]) -> list[Pivot]:
    """Formation order, the order structure labelling needs (D-21-11). Ordering only; as-of
    filtering stays on confirmed_date (confirmed_as_of / store.pivots_as_of)."""
    return sorted(pivots, key=lambda p: (p.formation_date, p.kind))


def confirmed_as_of(pivots: Iterable[Pivot], as_of: dt.date) -> list[Pivot]:
    """The in-memory twin of engine.ta.store.pivots_as_of: confirmed_date <= as_of, nothing else."""
    return [p for p in pivots if p.confirmed_date <= as_of]


def pivots_from_bars(
    bars: Sequence[AdjustedBar],
    *,
    timeframe: Timeframe,
    as_of: dt.date,
    trading_days: Sequence[dt.date],
) -> list[Pivot]:
    tf_bars = to_timeframe(bars, timeframe=timeframe, as_of=as_of, trading_days=trading_days)
    return confirmed_as_of(detect_pivots(tf_bars), as_of)


def pivot_rows(
    ticker: str, pivots: Iterable[Pivot], *, computed_as_of: dt.date
) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = [
        {
            "ticker": ticker,
            "timeframe": p.timeframe,
            "formation_date": p.formation_date,
            "kind": p.kind,
            "confirmed_date": p.confirmed_date,
            "price": p.price,
            "ta_engine_ver": TA_ENGINE_VER,
            "source": TA_PIVOT_SOURCE,
            "computed_as_of": computed_as_of,
        }
        for p in pivots
    ]
    if any(set(r) != set(TA_PIVOT_COLUMNS) for r in rows):
        raise ValueError("pivot row columns do not match TA_PIVOT_COLUMNS")
    return rows
