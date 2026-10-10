"""engine/ta/conflicts.py -- TA-18 momentum and structure conflicts (CFL-01..CFL-08).

A closed vocabulary of named conflicts, listed in CONFLICT_NAMES order and never ranked,
weighted, netted or resolved (D-23-12, PAT-06 precedent). No function here or anywhere else maps
a conflict to a direction or trend; A2 explains conflicts in Phase 25.
"""
from __future__ import annotations

import datetime as dt
from collections.abc import Sequence

from engine.ta import confirm_params as cp
from engine.ta.types import (
    CONFLICT_NAMES,
    Conflict,
    ConflictName,
    DivergenceEvent,
    FailedBreakout,
    MomentumState,
    Timeframe,
    TimeframeBar,
    Trend,
    VolumeSet,
)

_DIVERGENCE_CONFLICTS: dict[tuple[str, str, str], ConflictName] = {
    ("bullish", "bearish", "rsi"): "bullish_structure_vs_bearish_rsi_divergence",
    ("bullish", "bearish", "macd"): "bullish_structure_vs_bearish_macd_divergence",
    ("bearish", "bullish", "rsi"): "bearish_structure_vs_bullish_rsi_divergence",
    ("bearish", "bullish", "macd"): "bearish_structure_vs_bullish_macd_divergence",
}


def find_conflicts(
    tf_bars: Sequence[TimeframeBar],
    trend: Trend,
    momentum: MomentumState,
    volume: VolumeSet,
    divergences: Sequence[DivergenceEvent],
    failures: Sequence[FailedBreakout],
    *,
    timeframe: Timeframe,
) -> tuple[Conflict, ...]:
    """Named conflicts between momentum/volume evidence and Tier 1 structure, as of the last bar.

    Listed in CONFLICT_NAMES order, once per name, each with the dates of its evidence.
    """
    if not tf_bars:
        return ()
    found: dict[ConflictName, list[dt.date]] = {}
    index_of = {b.closed_on: i for i, b in enumerate(tf_bars)}
    live_from = len(tf_bars) - cp.per_timeframe("FAILED_MOVE_LIVE_BARS", timeframe)
    close = tf_bars[-1].close

    def add(name: ConflictName, on: dt.date) -> None:
        found.setdefault(name, []).append(on)

    last = tf_bars[-1].closed_on
    structural = trend in ("bullish", "bearish")  # CFL-02: sideways/insufficient -> none

    if structural:
        # CFL-03: divergence opposing the structure, live divergences only
        for d in divergences:
            if not d.live:  # CFL-03 / DIV-08
                continue
            name = _DIVERGENCE_CONFLICTS.get((trend, d.fact.kind, d.fact.indicator))
            if name is not None:
                add(name, d.fact.detected_on)
        # CFL-05: failed move on the same side as the structure, live and not undone
        wanted = "failed_breakout" if trend == "bullish" else "failed_breakdown"
        fname: ConflictName = (
            "bullish_structure_vs_failed_breakout"
            if trend == "bullish"
            else "bearish_structure_vs_failed_breakdown"
        )
        for f in failures:
            if f.move != wanted or index_of.get(f.failed_on, -1) < live_from:
                continue
            edge = f.trigger.edge
            still_failed = close <= edge if f.move == "failed_breakout" else close >= edge
            if still_failed:  # CFL-05
                add(fname, f.failed_on)
        # CFL-06: extension from SMA200, daily only (dist is None elsewhere)
        dist = momentum.dist_to_sma200_pct
        if timeframe == "daily" and dist is not None:
            if trend == "bullish" and dist >= cp.EXTENSION_SMA200_PCT:
                add("bullish_structure_vs_extended_above_sma200", last)
            if trend == "bearish" and dist <= -cp.EXTENSION_SMA200_PCT:
                add("bearish_structure_vs_extended_below_sma200", last)
        # CFL-07: momentum moving against the structure
        slope_n = cp.per_timeframe("MOMENTUM_SLOPE_BARS", timeframe)
        change = momentum.rsi14_change
        if change is not None:
            if trend == "bearish" and momentum.hist_rising_bars >= slope_n and change > 0:
                add("bearish_structure_vs_improving_momentum", last)
            if trend == "bullish" and momentum.hist_falling_bars >= slope_n and change < 0:
                add("bullish_structure_vs_deteriorating_momentum", last)

    # CFL-04: developing Tier 1 breakout/breakdown below the Tier 3 volume floor (any trend)
    for bv in volume.breakouts:
        trig = bv.trigger
        if bv.tier1_status != "developing":
            continue
        if bv.vol_ratio is None or not bv.vol_ratio < cp.WEAK_VOLUME_CONFLICT_RATIO_MAX:
            continue
        if trig.direction == "breakout":
            add("bullish_breakout_vs_weak_volume", trig.trigger_date)
        else:
            add("bearish_breakdown_vs_weak_volume", trig.trigger_date)

    # CFL-01: vocabulary order, once per name
    # CFL-08: ascending, non-empty evidence dates
    return tuple(
        Conflict(name, timeframe, tuple(sorted(set(found[name]))))
        for name in CONFLICT_NAMES
        if name in found
    )
