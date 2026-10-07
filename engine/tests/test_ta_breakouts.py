"""Tests for engine/ta/breakouts.py (TA-05, BRK-01..BRK-08). Hermetic, no database."""
from __future__ import annotations

import dataclasses
import datetime as dt
from collections.abc import Sequence
from decimal import Decimal

import pytest

from engine.compute.adjust import AdjustedBar
from engine.ta.breakouts import detect_triggers
from engine.ta.indicators import compute_tf_indicators
from engine.ta.levels import LevelContext, level_context, zone_bands
from engine.ta.pivots import pivots_from_bars
from engine.ta.structure import StructureResult, analyze_structure
from engine.ta.timeframes import to_timeframe
from engine.ta.types import BreakoutTrigger
from engine.tests.ta_fixtures import flat_bars, synthetic_bars

D = Decimal
Bars = tuple[list[AdjustedBar], list[dt.date]]


def _ctx_for(
    bars: Sequence[AdjustedBar], td: Sequence[dt.date]
) -> tuple[LevelContext, StructureResult]:
    d = bars[-1].ts
    tfb = to_timeframe(bars, timeframe="daily", as_of=d, trading_days=td)
    pv = pivots_from_bars(bars, timeframe="daily", as_of=d, trading_days=td)
    ind = compute_tf_indicators(tfb, trading_days=td)
    return level_context(tfb, pv, ind), analyze_structure(tfb, pv, ind.atr14)


def _series(
    tail_closes: Sequence[int],
    tail_vols: Sequence[int] | None = None,
    *,
    pre: int = 25,
    mirror: bool = False,
) -> Bars:
    """Range 100 +-1 with one pivot at 110 (or 90 when mirror) on bar 5, then explicit closes."""
    closes = [D(100)] * pre
    highs = [c + 1 for c in closes]
    lows = [c - 1 for c in closes]
    if mirror:
        closes[5], lows[5] = D(91), D(90)
    else:
        closes[5], highs[5] = D(109), D(110)
    for c in tail_closes:
        closes.append(D(c))
        highs.append(D(c) + 1)
        lows.append(D(c) - 1)
    vols = [1000] * pre + list(tail_vols if tail_vols is not None else [1000] * len(tail_closes))
    return synthetic_bars(highs, lows, closes=closes, volumes=vols)


def _first(
    tail: Sequence[int], vols: Sequence[int] | None = None, *, mirror: bool = False
) -> tuple[LevelContext, StructureResult, list[tuple[int, BreakoutTrigger]]]:
    bars, td = _series(tail, vols, mirror=mirror)
    ctx, st = _ctx_for(bars, td)
    return ctx, st, detect_triggers(ctx, st)


def test_brk01_breakout_uses_zone_through_previous_bar() -> None:
    """BRK-01: first close above price_high after a prior close at or below it."""
    ctx, _st, trig = _first([100, 100, 120])
    brk = [(i, t) for i, t in trig if t.direction == "breakout"]
    assert len(brk) == 1
    i, t = brk[0]
    band = next(b for b in zone_bands(ctx, end_index=i - 1) if b.price_high == t.edge)
    assert (t.zone_low, t.zone_high, t.edge) == (band.price_low, band.price_high, band.price_high)
    assert t.trigger_date == ctx.tf_bars[i].closed_on


def test_brk01_no_trigger_when_close_stays_inside_or_refire() -> None:
    """BRK-01: a high above the band without a close above it triggers nothing; no re-trigger."""
    _c, _s, trig = _first([100, 100, 100])
    assert [t for _i, t in trig if t.direction == "breakout"] == []
    _c, _s, trig = _first([100, 100, 120, 121, 122])
    closes = [t.close for _i, t in trig if t.direction == "breakout"]
    assert closes == [D(120)]


def test_brk01_breakdown_mirror() -> None:
    """BRK-01: breakdown through a support band's price_low (edge == price_low)."""
    _c, _s, trig = _first([100, 100, 80], mirror=True)
    down = [t for _i, t in trig if t.direction == "breakdown"]
    assert len(down) == 1
    assert down[0].edge == down[0].zone_low


def test_brk01_trigger_bar_cannot_move_its_zone() -> None:
    """BRK-01: the wide trigger bar changes zone_bands at i, but the trigger uses i - 1."""
    ctx, _s, trig = _first([100, 100, 120])
    i, t = next((i, t) for i, t in trig if t.direction == "breakout")
    assert zone_bands(ctx, end_index=i) != zone_bands(ctx, end_index=i - 1)
    assert (t.zone_low, t.zone_high) in {
        (b.price_low, b.price_high) for b in zone_bands(ctx, end_index=i - 1)
    }


def test_brk02_measures() -> None:
    """BRK-02: vol_ratio from indicators; distance_atr from ATR14 at t-1."""
    ctx, _s, trig = _first([100, 100, 120], [1000, 1000, 3000])
    i, t = next((i, t) for i, t in trig if t.direction == "breakout")
    assert t.vol_ratio == ctx.ind.vol_ratio[i]
    atr = ctx.ind.atr14[i - 1]
    assert atr is not None
    assert t.distance_atr == ((t.close - t.edge) / atr).quantize(D("0.01"))
    ctx2, _s2, trig2 = _first([100, 100, 80], [1000, 1000, 3000], mirror=True)
    i2, t2 = next((i, t) for i, t in trig2 if t.direction == "breakdown")
    atr2 = ctx2.ind.atr14[i2 - 1]
    assert atr2 is not None
    assert t2.distance_atr == ((t2.edge - t2.close) / atr2).quantize(D("0.01"))


def test_brk02_zero_volume_gives_unavailable_ratio() -> None:
    """BRK-02: vol_ratio is None when the 20-bar volume average is zero."""
    bars, td = _series([100, 100, 120])
    bars = [dataclasses.replace(b, volume=0, value=0) for b in bars]
    ctx, st = _ctx_for(bars, td)
    t = next(t for _i, t in detect_triggers(ctx, st) if t.direction == "breakout")
    assert t.vol_ratio is None


def test_brk02_zero_atr_gives_unavailable_distance() -> None:
    """BRK-02: ATR14 of zero at t-1 makes distance_atr unavailable (flat base, then a jump)."""
    n = 260
    base = [D(100)] * n
    highs = list(base)
    lows = list(base)
    closes = list(base)
    # one-bar spike at 5 to create a pivot while the later flat bars drive ATR14 to zero
    highs[5], closes[5] = D(110), D(110)
    for c in (100, 120):
        highs.append(D(c))
        lows.append(D(c))
        closes.append(D(c))
    bars, td = synthetic_bars(highs, lows, closes=closes)
    ctx, st = _ctx_for(bars, td)
    trig = [(i, t) for i, t in detect_triggers(ctx, st) if t.direction == "breakout"]
    assert trig, "fixture must trigger"
    i, t = trig[0]
    assert ctx.ind.atr14[i - 1] == D(0)
    assert t.distance_atr is None


def test_brk08_trend_and_sources() -> None:
    """BRK-08: trend_at_trigger from trend_by_bar, zone_sources from the band."""
    ctx, st, trig = _first([100, 100, 120])
    i, t = trig[0]
    assert t.trend_at_trigger == st.trend_by_bar[i]
    band = next(b for b in zone_bands(ctx, end_index=i - 1) if b.price_low == t.zone_low)
    assert t.zone_sources == band.sources


def test_brk01_guards_and_ordering() -> None:
    """BRK-01: misaligned structure raises; a short series is empty; output is ordered."""
    ctx, st, trig = _first([100, 100, 120])
    bad = StructureResult(st.swings, st.trend, st.events, st.trend_by_bar[:-1])
    with pytest.raises(ValueError):
        detect_triggers(ctx, bad)
    one, td1 = flat_bars(1)
    c1, s1 = _ctx_for(one, td1)
    assert detect_triggers(c1, s1) == []
    keys = [(t.trigger_date, t.direction, t.zone_low) for _i, t in trig]
    assert keys == sorted(keys)
