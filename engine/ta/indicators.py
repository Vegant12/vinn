"""engine/ta/indicators.py -- ATR14 / volume ratio / SMA200 / 52-week bounds over any TimeframeBar
series (Phase 21). Same talib calls and windows as engine.compute.indicators.compute_from_bars, so a
daily value here equals the stored indicators row. compute_from_bars itself is never edited
(ENGINE_VER). Floats live only inside the talib boundary; every emitted value is Decimal via
indicators._dec (NaN -> None). Insufficient history is None, never a shortened window."""
from __future__ import annotations

import datetime as dt
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

import numpy as np
import talib

from engine.compute.indicators import PRICE_QUANT, RATIO_QUANT, _dec, window_52w_bounds
from engine.ta.types import TimeframeBar

# Hard-coded (plan 21-01's params module is same-wave); test_ta_policy_parity (plan 21-09)
# asserts these equal params.ATR_PERIOD / VOLUME_MA_PERIOD / SMA_LONG_PERIOD.
_ATR_PERIOD = 14
_VOLUME_MA_PERIOD = 20
_SMA_LONG_PERIOD = 200


@dataclass(frozen=True)
class TimeframeIndicators:
    atr14: tuple[Decimal | None, ...]
    vol_ratio: tuple[Decimal | None, ...]
    sma200: tuple[Decimal | None, ...]
    high_52w: tuple[Decimal | None, ...]
    low_52w: tuple[Decimal | None, ...]


def compute_tf_indicators(
    bars: Sequence[TimeframeBar], *, trading_days: Sequence[dt.date]
) -> TimeframeIndicators:
    n = len(bars)
    if n == 0:
        return TimeframeIndicators((), (), (), (), ())
    timeframe = bars[0].timeframe
    if any(b.timeframe != timeframe for b in bars):
        raise ValueError("compute_tf_indicators requires bars of a single timeframe")
    if any(a.ts >= b.ts for a, b in zip(bars, bars[1:], strict=False)):
        raise ValueError("compute_tf_indicators requires strictly increasing ts")

    high = np.array([float(b.high) for b in bars], dtype=np.float64)
    low = np.array([float(b.low) for b in bars], dtype=np.float64)
    close = np.array([float(b.close) for b in bars], dtype=np.float64)
    volume = np.array([float(b.volume) for b in bars], dtype=np.float64)

    nan = np.full(n, np.nan, dtype=np.float64)
    atr = talib.ATR(high, low, close, timeperiod=_ATR_PERIOD) if n >= _ATR_PERIOD else nan
    vol_ratio = nan
    if n >= _VOLUME_MA_PERIOD:
        vol_ma = talib.SMA(volume, timeperiod=_VOLUME_MA_PERIOD)
        with np.errstate(divide="ignore", invalid="ignore"):
            vol_ratio = np.where(vol_ma > 0, volume / vol_ma, np.nan)

    atr_out = tuple(_dec(float(atr[i]), PRICE_QUANT) for i in range(n))
    ratio_out = tuple(_dec(float(vol_ratio[i]), RATIO_QUANT) for i in range(n))
    none_out: tuple[Decimal | None, ...] = (None,) * n

    if timeframe != "daily":
        return TimeframeIndicators(atr_out, ratio_out, none_out, none_out, none_out)

    sma200 = talib.SMA(close, timeperiod=_SMA_LONG_PERIOD) if n >= _SMA_LONG_PERIOD else nan
    sma_out = tuple(_dec(float(sma200[i]), PRICE_QUANT) for i in range(n))
    bar_dates = [b.ts for b in bars]
    highs: list[Decimal | None] = []
    lows: list[Decimal | None] = []
    for b in bars:
        bounds = window_52w_bounds(b.ts, trading_days, bar_dates)
        if bounds is None:
            highs.append(None)
            lows.append(None)
            continue
        lo, hi = bounds
        highs.append(_dec(float(high[lo:hi].max()), PRICE_QUANT))
        lows.append(_dec(float(low[lo:hi].min()), PRICE_QUANT))
    return TimeframeIndicators(atr_out, ratio_out, sma_out, tuple(highs), tuple(lows))
