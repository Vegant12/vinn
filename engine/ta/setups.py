"""engine/ta/setups.py -- TA-19 Tier 4 setup taxonomy (SET-01..SET-08).

Rule-based activations over the daily Tier 1-3 evidence (D-24-01, D-24-09); evidence only, never a
rating. Risk factors copy Tier 3 conflicts verbatim and never select, rank or remove a setup
(CFL-01).
"""
from __future__ import annotations

import datetime as dt
from collections.abc import Sequence
from typing import Final

from engine.ta import params
from engine.ta.synth_evidence import (
    Activation,
    breakout_volume_for,
    contested_zones,
    latest_swing,
    live_break,
    live_breakout,
    live_failure,
    live_patterns,
    nearest_above,
    nearest_below,
    ref_alignment,
    ref_break,
    ref_breakout,
    ref_breakout_volume,
    ref_conflict,
    ref_divergence,
    ref_failure,
    ref_pattern,
    ref_swing,
    ref_trend,
    ref_zone,
)
from engine.ta.types import (
    SETUP_TYPES,
    Alignment,
    EvidenceRef,
    FailedMove,
    PatternFamily,
    SynthSide,
    TimeframeEvidence,
)

REVERSAL_UP: Final[tuple[PatternFamily, ...]] = ("double_bottom", "inverse_head_and_shoulders")
REVERSAL_DOWN: Final[tuple[PatternFamily, ...]] = ("double_top", "head_and_shoulders")
CONTINUATION_FAMILIES: Final[tuple[PatternFamily, ...]] = (
    "ascending_triangle",
    "descending_triangle",
    "symmetrical_triangle",
    "bull_flag",
    "bear_flag",
    "pennant",
)


def activations(
    daily: TimeframeEvidence, bar_dates: Sequence[dt.date]
) -> tuple[Activation, ...]:
    """All active setups, at most one per type, in SETUP_TYPES order."""
    if daily.close is None:  # SYN-01: no close, no setup (explicit; survives python -O)
        return ()
    found: list[Activation | None] = [
        _breakout(daily, bar_dates, "breakout"),
        _breakout(daily, bar_dates, "breakdown"),
        _reversal(daily, bar_dates, "bullish"),
        _reversal(daily, bar_dates, "bearish"),
        _continuation(daily, bar_dates),
        _range(daily),
        _pullback(daily, "bullish"),
        _pullback(daily, "bearish"),
        _failed(daily, bar_dates, "failed_breakout"),
        _failed(daily, bar_dates, "failed_breakdown"),
    ]
    out = [a for a in found if a is not None]
    return tuple(sorted(out, key=lambda a: SETUP_TYPES.index(a.type)))  # SET-08


def _breakout(
    daily: TimeframeEvidence, bar_dates: Sequence[dt.date], direction: str
) -> Activation | None:
    """SET-01: a live breakout (breakdown) activates its setup on the trigger date."""
    up = direction == "breakout"
    e = live_breakout(daily, "breakout" if up else "breakdown")  # SET-01
    if e is None:
        return None
    pats = live_patterns(daily, bar_dates, "up" if up else "down")
    bv = breakout_volume_for(daily, e.trigger)
    evidence = (
        ref_breakout(e),
        *([ref_breakout_volume(bv)] if bv is not None else []),
        ref_trend(daily),
        *(ref_pattern(p) for p in pats),
    )
    return Activation(
        "bullish_breakout" if up else "bearish_breakdown",
        "bullish" if up else "bearish",
        e.trigger.trigger_date,
        evidence,
        trigger=e.trigger,
        pattern=pats[0] if pats else None,
    )


def _reversal(
    daily: TimeframeEvidence, bar_dates: Sequence[dt.date], side: str
) -> Activation | None:
    """SET-02: a live CHoCH or a live reversal pattern on the side."""
    up = side == "bullish"
    brk = live_break(daily, bar_dates, "CHoCH", "bullish" if up else "bearish")  # SET-02
    pats = live_patterns(
        daily, bar_dates, "up" if up else "down", REVERSAL_UP if up else REVERSAL_DOWN
    )
    if brk is None and not pats:
        return None
    dates: list[dt.date] = []
    if brk is not None:
        dates.append(brk.broken_on)
    if pats and pats[0].confirmed_on is not None:
        dates.append(pats[0].confirmed_on)
    evidence = (
        *([ref_break(brk)] if brk is not None else []),
        *(ref_pattern(p) for p in pats),
        ref_trend(daily),
    )
    return Activation(
        "bullish_reversal" if up else "bearish_reversal",
        "bullish" if up else "bearish",
        max(dates),
        evidence,
        pattern=pats[0] if pats else None,
        pattern_activated=bool(pats),
    )


def _continuation(
    daily: TimeframeEvidence, bar_dates: Sequence[dt.date]
) -> Activation | None:
    """SET-03: BOS in the trend direction or a live continuation pattern on its side."""
    trend = daily.trend
    if trend not in ("bullish", "bearish"):
        return None
    up = trend == "bullish"
    brk = live_break(daily, bar_dates, "BOS", trend)  # SET-03
    pats = live_patterns(daily, bar_dates, "up" if up else "down", CONTINUATION_FAMILIES)
    if brk is None and not pats:
        return None
    dates: list[dt.date] = []
    if brk is not None:
        dates.append(brk.broken_on)
    if pats and pats[0].confirmed_on is not None:
        dates.append(pats[0].confirmed_on)
    evidence = (
        *([ref_break(brk)] if brk is not None else []),
        *(ref_pattern(p) for p in pats),
        ref_trend(daily),
    )
    return Activation(
        "trend_continuation",
        "bullish" if up else "bearish",
        max(dates),
        evidence,
        pattern=pats[0] if pats else None,
    )


def _range(daily: TimeframeEvidence) -> Activation | None:
    """SET-04: sideways trend with both a support and a resistance zone."""
    if daily.trend != "sideways":
        return None
    s = nearest_below(daily)
    r = nearest_above(daily)
    if s is None or r is None:
        return None
    return Activation(
        "range_bound",
        "neutral",
        daily.state.as_of_bar or dt.date.min,  # SET-04
        (ref_trend(daily), ref_zone(s), ref_zone(r)),
        range_zones=(s, r),
    )


def _pullback(daily: TimeframeEvidence, side: str) -> Activation | None:
    """SET-05: trend pullback toward a contested zone, retested trigger or nearby zone."""
    close = daily.close
    if close is None or daily.state.as_of_bar is None:
        return None
    up = side == "bullish"
    if daily.trend != side:
        return None
    swing = latest_swing(daily, kind="high" if up else "low")
    if swing is None:
        return None
    if (close >= swing.price) if up else (close <= swing.price):  # SET-05
        return None
    contested = contested_zones(daily)
    zone = None
    trigger = None
    entry_ref: EvidenceRef | None = None
    if contested:
        zone = (
            min(contested, key=lambda z: (z.price_low, z.price_high))
            if up
            else max(contested, key=lambda z: (z.price_high, z.price_low))
        )
        entry_ref = ref_zone(zone)
    else:
        e = live_breakout(daily, "breakout" if up else "breakdown")
        if e is not None and e.retest == "tested_held":
            trigger = e.trigger
            entry_ref = ref_breakout(e)
        else:
            z = nearest_below(daily) if up else nearest_above(daily)
            if z is not None and z.distance_atr is not None:
                near = (
                    z.distance_atr >= -params.MTF_NEAR_ATR
                    if up
                    else z.distance_atr <= params.MTF_NEAR_ATR
                )
                if near:
                    zone = z
                    entry_ref = ref_zone(z)
    if entry_ref is None:
        return None
    return Activation(
        "pullback_bullish_trend" if up else "pullback_bearish_trend",
        "bullish" if up else "bearish",
        daily.state.as_of_bar,
        (entry_ref, ref_swing(swing), ref_trend(daily)),
        trigger=trigger,
        zone=zone,
    )


def _failed(
    daily: TimeframeEvidence, bar_dates: Sequence[dt.date], move: FailedMove
) -> Activation | None:
    """SET-06: a live failed breakout (bearish) or failed breakdown (bullish)."""
    f = live_failure(daily, bar_dates, move)  # SET-06
    if f is None:
        return None
    return Activation(
        move,
        "bearish" if move == "failed_breakout" else "bullish",
        f.failed_on,
        (ref_failure(f), ref_trend(daily)),
        trigger=f.trigger,
    )


def risk_factors(
    daily: TimeframeEvidence, alignment: Alignment, side: SynthSide
) -> tuple[EvidenceRef, ...]:
    """SET-07: conflicts verbatim, opposite live divergences, opposing alignment labels.

    Listing only: the result never feeds `activations` (CFL-01).
    """
    cs = daily.confirmation
    out: list[EvidenceRef] = []
    if cs is not None:
        out.extend(ref_conflict(c) for c in cs.conflicts)  # SET-07
        if side != "neutral":
            opposite = "bearish" if side == "bullish" else "bullish"
            out.extend(
                ref_divergence(d) for d in cs.divergences if d.live and d.fact.kind == opposite
            )
    label = alignment.label
    if (
        label == "daily_counter_trend_to_higher_timeframe"
        or (side == "bullish" and label == "bullish_short_term_with_higher_timeframe_resistance")
        or (side == "bearish" and label == "bearish_short_term_with_higher_timeframe_support")
    ):
        out.append(ref_alignment(alignment))
    return tuple(out)


__all__ = ["CONTINUATION_FAMILIES", "REVERSAL_DOWN", "REVERSAL_UP", "activations", "risk_factors"]
