"""engine/ta/momentum.py -- Tier 3 momentum series (MOM-01..MOM-04). Same talib calls, periods and
quantization as engine.compute.indicators.compute_from_bars, so a daily value equals the stored
indicators row; compute_from_bars itself is never edited (ENGINE_VER). Floats live only inside the
talib boundary. Insufficient history is None, never a shortened window. The volume moving average
and volume ratio are never recomputed here (MOM-03): they are read from engine.ta.indicators."""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Final

import numpy as np
import talib

from engine.compute.indicators import PRICE_QUANT, RATIO_QUANT, _dec, _int
from engine.ta import confirm_params as cp
from engine.ta import params
from engine.ta.types import TimeframeBar

_RATIO_Q: Final = Decimal(1).scaleb(-params.RATIO_QUANT_DP)


@dataclass(frozen=True)
class TimeframeMomentum:
    rsi14: tuple[Decimal | None, ...]
    macd: tuple[Decimal | None, ...]
    macd_signal: tuple[Decimal | None, ...]
    macd_hist: tuple[Decimal | None, ...]
    obv: tuple[int | None, ...]


def compute_tf_momentum(bars: Sequence[TimeframeBar]) -> TimeframeMomentum:
    n = len(bars)
    if n == 0:
        return TimeframeMomentum((), (), (), (), ())
    timeframe = bars[0].timeframe
    if any(b.timeframe != timeframe for b in bars):
        raise ValueError("compute_tf_momentum requires bars of a single timeframe")
    if any(a.ts >= b.ts for a, b in zip(bars, bars[1:], strict=False)):
        raise ValueError("compute_tf_momentum requires strictly increasing ts")

    close = np.array([float(b.close) for b in bars], dtype=np.float64)
    # MOM-02: OBV runs over the ADJUSTED share volume
    volume = np.array([float(b.volume) for b in bars], dtype=np.float64)

    rsi_p = cp.RSI_PERIOD
    fast, slow, sig = cp.MACD_FAST_PERIOD, cp.MACD_SLOW_PERIOD, cp.MACD_SIGNAL_PERIOD
    nan = np.full(n, np.nan, dtype=np.float64)

    # MOM-01
    rsi = talib.RSI(close, timeperiod=rsi_p) if n > rsi_p else nan
    if n >= slow + sig - 1:
        macd, macd_signal, macd_hist = talib.MACD(
            close, fastperiod=fast, slowperiod=slow, signalperiod=sig
        )
    else:
        macd, macd_signal, macd_hist = nan, nan, nan
    obv = talib.OBV(close, volume)

    return TimeframeMomentum(
        rsi14=tuple(_dec(float(rsi[i]), RATIO_QUANT) for i in range(n)),
        macd=tuple(_dec(float(macd[i]), PRICE_QUANT) for i in range(n)),
        macd_signal=tuple(_dec(float(macd_signal[i]), PRICE_QUANT) for i in range(n)),
        macd_hist=tuple(_dec(float(macd_hist[i]), PRICE_QUANT) for i in range(n)),
        obv=tuple(_int(float(obv[i])) for i in range(n)),
    )
