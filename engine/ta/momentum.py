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

from engine.compute.indicators import ADTV_WINDOW, PRICE_QUANT, RATIO_QUANT, _dec, _int, adtv20_idr
from engine.ta import confirm_params as cp
from engine.ta import params
from engine.ta.indicators import TimeframeIndicators
from engine.ta.types import MomentumState, TimeframeBar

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


def liquidity_adtv(bars: Sequence[TimeframeBar]) -> int | None:
    """MOM-02: median of the last ADTV_WINDOW RAW IDR turnover values, daily only; else None."""
    if not bars or bars[0].timeframe != "daily" or len(bars) < ADTV_WINDOW:
        return None
    return adtv20_idr([b.value for b in bars[-ADTV_WINDOW:]])


def _run_length(hist: Sequence[Decimal | None], *, rising: bool) -> int:
    count = 0
    for j in range(len(hist) - 1, 0, -1):
        cur, prev = hist[j], hist[j - 1]
        if cur is None or prev is None:
            break
        if (cur > prev) if rising else (cur < prev):
            count += 1
        else:
            break
    return count


def momentum_state(
    bars: Sequence[TimeframeBar], mom: TimeframeMomentum, ind: TimeframeIndicators
) -> MomentumState:
    """MOM-04: momentum facts at the as-of (last closed) bar, computed by code."""
    # MOM-04
    # MOM-03: the volume average and ratio are never recomputed here (Tier 1 owns them)
    n = len(bars)
    if not (len(mom.rsi14) == len(ind.atr14) == n):
        raise ValueError("momentum_state: series not aligned to bars")
    if n == 0:
        return MomentumState(None, None, None, None, 0, 0, None, None)
    timeframe = bars[0].timeframe
    slope_n = cp.per_timeframe("MOMENTUM_SLOPE_BARS", timeframe)
    rsi = mom.rsi14
    rsi_change: Decimal | None = None
    if n - 1 - slope_n >= 0:
        now, then = rsi[-1], rsi[-1 - slope_n]
        if now is not None and then is not None:
            rsi_change = (now - then).quantize(_RATIO_Q)
    dist: Decimal | None = None
    sma = ind.sma200[-1]
    if timeframe == "daily" and sma is not None and sma != 0:
        dist = ((bars[-1].close / sma - 1) * 100).quantize(_RATIO_Q)
    return MomentumState(
        rsi14=rsi[-1],
        macd=mom.macd[-1],
        macd_signal=mom.macd_signal[-1],
        macd_hist=mom.macd_hist[-1],
        hist_rising_bars=_run_length(mom.macd_hist, rising=True),
        hist_falling_bars=_run_length(mom.macd_hist, rising=False),
        rsi14_change=rsi_change,
        dist_to_sma200_pct=dist,
    )
