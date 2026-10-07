"""engine/ta/structure.py -- TA-02 / TA-03. Swing labels, trend, BOS and CHoCH.

Implements rules STRUCT-01..04, BOS-01..04 and CHOCH-01..02 of policy/ta-structure.md. Pure
functions over one timeframe's closed bars and that timeframe's confirmed pivots.

As-of discipline (D-21-10, D-21-11): a swing is known at bar t only when its confirmed_date is on
or before the closed_on of bar t. Events are produced by a bar-by-bar replay, never by scanning
the final swing list, so history cannot repaint. The pivot formation timestamp is used for
ordering and level identity only (the `formed_on` field), never compared with any date.
"""
from __future__ import annotations

import datetime as dt
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

from engine.ta import params
from engine.ta.pivots import swing_order
from engine.ta.types import (
    Direction,
    LabeledSwing,
    Pivot,
    PivotKind,
    StructureEvent,
    StructureEventType,
    SwingLabel,
    TimeframeBar,
    Trend,
)


@dataclass(frozen=True)
class StructureResult:
    swings: tuple[LabeledSwing, ...]  # all known as of the last bar, formation order
    trend: Trend  # == trend_by_bar[-1], insufficient_data when there are no bars
    events: tuple[StructureEvent, ...]  # all BOS/CHoCH through the last bar, replay order
    trend_by_bar: tuple[Trend, ...]  # aligned to tf_bars


def _check_inputs(
    tf_bars: Sequence[TimeframeBar],
    pivots: Sequence[Pivot],
    atr14: Sequence[Decimal | None],
) -> None:
    if tf_bars:
        timeframe = tf_bars[0].timeframe
        if any(b.timeframe != timeframe for b in tf_bars):
            raise ValueError("structure requires bars of a single timeframe")
        if any(a.ts >= b.ts for a, b in zip(tf_bars, tf_bars[1:], strict=False)):
            raise ValueError("structure requires strictly increasing ts")
        if any(p.timeframe != timeframe for p in pivots):
            raise ValueError("pivot timeframe differs from the bars' timeframe")
        last_closed = tf_bars[-1].closed_on
        if any(p.confirmed_date > last_closed for p in pivots):  # STRUCT-04
            raise ValueError(
                "STRUCT-04: pivot confirmed after the last closed bar; "
                "pass confirmed_as_of(as_of) pivots"
            )
    elif pivots:
        raise ValueError("STRUCT-04: pivots given without any closed bar")
    if len(atr14) != len(tf_bars):
        raise ValueError("atr14 must be aligned to tf_bars")


def label_swings(
    pivots: Sequence[Pivot],
    *,
    tf_bars: Sequence[TimeframeBar],
    atr14: Sequence[Decimal | None],
) -> list[LabeledSwing]:
    _check_inputs(tf_bars, pivots, atr14)
    index_of_close = {b.closed_on: i for i, b in enumerate(tf_bars)}
    prev: dict[PivotKind, Decimal] = {}
    out: list[LabeledSwing] = []
    for p in swing_order(pivots):  # STRUCT-01: formation order
        previous = prev.get(p.kind)
        label: SwingLabel | None = None
        if previous is not None:
            idx = index_of_close.get(p.confirmed_date)
            if idx is None:
                raise ValueError(
                    f"pivot confirmed_date {p.confirmed_date} matches no bar closed_on"
                )
            atr = atr14[idx]
            tol = params.EQUAL_TOL_ATR * atr if atr is not None else Decimal(0)  # STRUCT-02
            delta = p.price - previous
            if abs(delta) <= tol:
                label = "EH" if p.kind == "high" else "EL"
            elif delta > 0:
                label = "HH" if p.kind == "high" else "HL"
            else:
                label = "LH" if p.kind == "high" else "LL"
        elif p.confirmed_date not in index_of_close:
            raise ValueError(f"pivot confirmed_date {p.confirmed_date} matches no bar closed_on")
        out.append(LabeledSwing.from_pivot(p, label=label, prev_price=previous))
        prev[p.kind] = p.price
    return out


def _trend(
    highs: int, lows: int, high_label: SwingLabel | None, low_label: SwingLabel | None
) -> Trend:
    if highs < params.MIN_SWINGS_PER_KIND or lows < params.MIN_SWINGS_PER_KIND:  # STRUCT-03
        return "insufficient_data"
    if high_label == "HH" and low_label == "HL":  # STRUCT-03
        return "bullish"
    if high_label == "LH" and low_label == "LL":  # STRUCT-03
        return "bearish"
    return "sideways"


def trend_from_swings(swings: Sequence[LabeledSwing]) -> Trend:
    counts = {"high": 0, "low": 0}
    labels: dict[PivotKind, SwingLabel | None] = {"high": None, "low": None}
    for s in swings:
        counts[s.kind] += 1
        labels[s.kind] = s.label
    return _trend(counts["high"], counts["low"], labels["high"], labels["low"])


def analyze_structure(
    tf_bars: Sequence[TimeframeBar],
    pivots: Sequence[Pivot],
    atr14: Sequence[Decimal | None],
) -> StructureResult:
    swings = label_swings(pivots, tf_bars=tf_bars, atr14=atr14)
    if not tf_bars:
        return StructureResult((), "insufficient_data", (), ())

    ptr = 0
    latest: dict[PivotKind, LabeledSwing | None] = {"high": None, "low": None}
    counts = {"high": 0, "low": 0}
    consumed: set[tuple[PivotKind, dt.date]] = set()
    events: list[StructureEvent] = []
    trend_by_bar: list[Trend] = []

    def fire(
        bar: TimeframeBar,
        kind: StructureEventType,
        direction: Direction,
        trend: Trend,
        level: LabeledSwing,
    ) -> None:
        consumed.add((level.kind, level.formed_on))  # BOS-03: a level breaks at most once
        events.append(
            StructureEvent(
                timeframe=bar.timeframe,
                type=kind,
                direction=direction,
                trend_at_break=trend,
                level_kind=level.kind,
                level_price=level.price,
                level_formed_on=level.formed_on,
                level_confirmed_date=level.confirmed_date,
                broken_on=bar.closed_on,
                close=bar.close,
            )
        )

    for bar in tf_bars:
        while ptr < len(swings) and swings[ptr].confirmed_date <= bar.closed_on:  # STRUCT-04
            s = swings[ptr]
            latest[s.kind] = s
            counts[s.kind] += 1
            ptr += 1
        high, low = latest["high"], latest["low"]
        trend = _trend(
            counts["high"], counts["low"],
            high.label if high else None, low.label if low else None,
        )
        # BOS-04: sideways / insufficient_data never emit. CHOCH-02: trend is label-derived and
        # is not modified by any event below.
        # CHOCH-02
        if trend == "bullish" and high is not None and low is not None:
            # BOS-01 / BOS-02: close beyond the level, never a wick
            # BOS-02
            if (high.kind, high.formed_on) not in consumed and bar.close > high.price:
                fire(bar, "BOS", "bullish", trend, high)
            # CHOCH-01
            if (low.kind, low.formed_on) not in consumed and bar.close < low.price:
                fire(bar, "CHoCH", "bearish", trend, low)
        elif trend == "bearish" and high is not None and low is not None:
            if (low.kind, low.formed_on) not in consumed and bar.close < low.price:  # BOS-01
                fire(bar, "BOS", "bearish", trend, low)
            if (high.kind, high.formed_on) not in consumed and bar.close > high.price:  # CHOCH-01
                fire(bar, "CHoCH", "bullish", trend, high)
        trend_by_bar.append(trend)

    return StructureResult(
        swings=tuple(swings[:ptr]),
        trend=trend_by_bar[-1],
        events=tuple(events),
        trend_by_bar=tuple(trend_by_bar),
    )
