"""engine/compute/indicators.py -- IND-01/02/06. The blueprint 7.1 indicator set, computed
on the ADJUSTED series.

Deliberate float boundary: engine/compute/adjust.py is Decimal-only, because a compounded
adjustment factor must not drift. This module is not, because TA-Lib's C core is float64
and casting in and out of Decimal per element would buy nothing -- the indicators are
comparison inputs, not money. Results are converted back to Decimal exactly once, at the
storage boundary (`_dec`), quantized to each column's declared NUMERIC scale.

Rolling windows are ROW windows over `ohlcv`, which exists only for trading days -- so a
20-row window IS 20 trading days, by construction. NEVER reindex or forward-fill the series
onto a continuous daily calendar before computing a rolling window: doing so reintroduces
weekends and the Lebaran closure as phantom rows and silently widens every window (IND-06's
exact failure mode). The one window expressed as a CALENDAR duration -- the 52-week
high/low -- is sized from engine/etl/calendar.py's own oracle, never from a fixed annual
trading-day count.
"""
from __future__ import annotations

import datetime as dt
import math
import statistics
from bisect import bisect_left, bisect_right
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Decimal
from typing import Any, cast

import numpy as np
import psycopg
import talib  # type: ignore[import-untyped]

from engine.compute.adjust import AdjustedBar, adjusted_bars
from engine.compute.version import ENGINE_VER
from engine.etl import calendar
from engine.schema.indicator import ADTV20_SOURCE, INDICATOR_SOURCE, IndicatorRow

# talib.MA_Type is not part of the module's declared public re-export surface, so
# mypy --strict's no_implicit_reexport check rejects `talib.MA_Type` at every call site.
# One explicit, ignore-annotated import here means every STOCH/BBANDS call below can pass
# a named constant rather than a bare magic-number 0.
_MA_TYPE_SMA = talib.MA_Type.SMA  # type: ignore[attr-defined]

# ---------------------------------------------------------------------------
# Quantization -- the single Decimal boundary, matching infra/schema.sql's NUMERIC scales
# ---------------------------------------------------------------------------

PRICE_QUANT = Decimal("0.0001")  # NUMERIC(18,4): sma/ema/macd/atr/bbands/pivot/52w fields
RATIO_QUANT = Decimal("0.000001")  # NUMERIC(12,6): rsi/stoch/roc/realized_vol/vol_ratio/dist
VOLUME_QUANT = Decimal("0.01")  # NUMERIC(20,2): vol_ma20

# ---------------------------------------------------------------------------
# Window constants
# ---------------------------------------------------------------------------

REALIZED_VOL_WINDOW = 60
TRADING_DAYS_PER_YEAR = 252  # annualization constant only, NOT a window length -- window
# lengths below come from row counts (ADTV_WINDOW, FRACTAL_K) or the calendar oracle
# (window_52w).
ADTV_WINDOW = 20
FRACTAL_K = 2
WINDOW_52W_CALENDAR_DAYS = 52 * 7  # inclusive calendar span; see window_52w's docstring
WARMUP_ROWS = 260  # covers sma200 (needs 200 prior rows) plus headroom for the 52-week
# structure window; when fewer rows exist before `start`, the affected indicators simply
# stay None -- see _warmup_start.


def _dec(value: float | None, quant: Decimal) -> Decimal | None:
    """None for a warm-up NaN. TA-Lib fills the lookback prefix with NaN; storing 0 there
    would make an unwarmed indicator look like a real reading of zero."""
    if value is None or math.isnan(value):
        return None
    return Decimal(repr(float(value))).quantize(quant, rounding=ROUND_HALF_EVEN)


def _int(value: float) -> int | None:
    """Same NaN -> None rule as `_dec`, for the BIGINT-typed fields (`obv`)."""
    if math.isnan(value):
        return None
    return int(round(value))


@dataclass(frozen=True)
class _Arrays:
    open: np.ndarray
    high: np.ndarray
    low: np.ndarray
    close: np.ndarray
    volume: np.ndarray


def _arrays(bars: Sequence[AdjustedBar]) -> _Arrays:
    """Adjusted OHLCV as float64 numpy arrays, in the same order as `bars`. TA-Lib's C core
    is float64; this is the one-time, one-directional cast out of Decimal (see module
    docstring)."""
    open_ = np.array([float(bar.open) for bar in bars], dtype=np.float64)
    high = np.array([float(bar.high) for bar in bars], dtype=np.float64)
    low = np.array([float(bar.low) for bar in bars], dtype=np.float64)
    close = np.array([float(bar.close) for bar in bars], dtype=np.float64)
    volume = np.array([float(bar.volume) for bar in bars], dtype=np.float64)

    for name, array in (("high", high), ("low", low), ("close", close), ("volume", volume)):
        if np.isnan(array).any():
            raise ValueError(
                f"{name} contains NaN before reaching TA-Lib. TA-Lib does not do pandas-style "
                "NaN-aware rolling -- one NaN poisons the output. This means an upstream "
                "reindex or a genuine ohlcv gap; fix the input, do not fill it here."
            )
    return _Arrays(open=open_, high=high, low=low, close=close, volume=volume)


def realized_vol60(close: np.ndarray) -> np.ndarray:
    """Annualized rolling standard deviation of daily log returns over
    REALIZED_VOL_WINDOW trading days (sample stdev, ddof=1), aligned so index i holds the
    window ENDING at i. Indices with an incomplete window are NaN. TA-Lib's STDDEV operates
    on price levels, not returns, so this is computed directly rather than reusing a
    library formula that answers a different question. Module-level so plan 04-07's replay
    gate can import and reuse it rather than reimplementing it."""
    n = len(close)
    result = np.full(n, np.nan, dtype=np.float64)
    if n < 2:
        return result
    log_returns = np.full(n, np.nan, dtype=np.float64)
    with np.errstate(divide="ignore", invalid="ignore"):
        log_returns[1:] = np.log(close[1:] / close[:-1])
    annualization = math.sqrt(TRADING_DAYS_PER_YEAR)
    for i in range(REALIZED_VOL_WINDOW, n):
        window = log_returns[i - REALIZED_VOL_WINDOW + 1 : i + 1]
        result[i] = float(np.std(window, ddof=1)) * annualization
    return result


def adtv20_idr(values: Sequence[int]) -> int:
    """MEDIAN of IDX-REPORTED IDR turnover over the last ADTV_WINDOW trading days.

    Never close*volume: CLAUDE.md 0-finding 1 -- IDX's own `value` field is the authority
    and `volume * close` is a bad proxy on an exchange with wide intraday ranges and
    negotiated crosses. Never the adjusted series either: turnover is cash-denominated and
    invariant under a share-count adjustment, so multiplying it by adj_factor would create
    a fake discontinuity across every ex-date.

    Median, not mean, because one block trade should not set a liquidity gate that governs
    position sizing (blueprint 7.3)."""
    return int(statistics.median(values))


def fractal_pivots(
    high: np.ndarray, low: np.ndarray, k: int = FRACTAL_K
) -> tuple[np.ndarray, np.ndarray]:
    """Williams fractal. Bar i is a pivot high when high[i] is STRICTLY greater than each
    of the k bars either side; pivot low is the mirror on `low`. The output holds the pivot
    price at a pivot bar and NaN everywhere else -- a boolean would lose the level Phase 5's
    structure triggers need.

    Forward-looking by definition: the last k bars (and the first k) can never be confirmed
    and stay NaN. That is not a bug; a fractal is only a fractal once k more bars have
    printed. TA-Lib has no fractal function, which is why this is plain numpy rather than a
    library call."""
    n = len(high)
    pivot_high = np.full(n, np.nan, dtype=np.float64)
    pivot_low = np.full(n, np.nan, dtype=np.float64)
    for i in range(k, n - k):
        left_high, right_high = high[i - k : i], high[i + 1 : i + k + 1]
        if high[i] > left_high.max() and high[i] > right_high.max():
            pivot_high[i] = high[i]
        left_low, right_low = low[i - k : i], low[i + 1 : i + k + 1]
        if low[i] < left_low.min() and low[i] < right_low.min():
            pivot_low[i] = low[i]
    return pivot_high, pivot_low


def window_52w(
    ts: dt.date, trading_days: Sequence[dt.date]
) -> int | None:
    """The count of TRADING DAYS in the 52 calendar weeks ending `ts` (inclusive of both
    ends), read from the calendar oracle's own already-loaded list rather than any fixed
    annual trading-day count. Indonesia's Lebaran closure moves every year and clusters
    into multi-day non-trading stretches, so a fixed approximation is wrong by a different
    amount every year -- verified against this project's own oracle on 2026-08-17: three
    different 52-week windows produced three different counts (239, 235, 238), never the
    same number twice and never a round annual constant.

    Pure: bisects the already-loaded `trading_days` list rather than issuing a query, so
    `compute_from_bars` stays free of any database access -- `compute_indicators` loads
    that list ONCE per call and passes it down, rather than one query per row.

    Returns None -- not a shortened window -- whenever the 52-week span is not fully
    covered by the oracle's loaded range. A high/low computed over a partial year is not a
    52-week high/low, and quietly returning one would be exactly the kind of
    derived-value-substituted-for-a-measurement failure IND-02's provenance rule exists to
    prevent."""
    if not trading_days:
        return None
    if ts < trading_days[0] or ts > trading_days[-1]:
        return None
    # 52 weeks * 7 days = a 364-calendar-day span. Counting both the start and end date as
    # part of the window means the start is 363 days before `ts`, not 364 -- an off-by-one
    # in the other direction would silently shrink every window by one trading day.
    span_start = ts - dt.timedelta(days=WINDOW_52W_CALENDAR_DAYS - 1)
    if span_start < trading_days[0]:
        return None
    lo = bisect_left(trading_days, span_start)
    hi = bisect_right(trading_days, ts)
    return hi - lo


def compute_from_bars(
    bars: Sequence[AdjustedBar],
    *,
    ticker: str,
    trading_days: Sequence[dt.date],
    as_of: dt.date,
) -> list[dict[str, object]]:
    """PURE -- no I/O, no database access. `trading_days` is the calendar oracle's already
    -loaded list, passed in by the caller so plan 04-06's golden-file tests can exercise
    this exact arithmetic with no live Postgres (CI has none). `compute_indicators` is a
    thin shell around this function and the two must never diverge -- see
    test_compute_from_bars_matches_compute_indicators."""
    if not bars:
        raise ValueError(f"{ticker}: no adjusted bars in range to compute indicators from")

    prices = _arrays(bars)
    close = prices.close

    sma20 = talib.SMA(close, timeperiod=20)
    sma50 = talib.SMA(close, timeperiod=50)
    sma200 = talib.SMA(close, timeperiod=200)
    ema12 = talib.EMA(close, timeperiod=12)
    ema26 = talib.EMA(close, timeperiod=26)
    macd, macd_signal, macd_hist = talib.MACD(
        close, fastperiod=12, slowperiod=26, signalperiod=9
    )
    rsi14 = talib.RSI(close, timeperiod=14)
    stoch_k, stoch_d = talib.STOCH(
        prices.high,
        prices.low,
        close,
        fastk_period=14,
        slowk_period=3,
        slowk_matype=_MA_TYPE_SMA,
        slowd_period=3,
        slowd_matype=_MA_TYPE_SMA,
    )
    roc20 = talib.ROC(close, timeperiod=20)
    # ATR reads the full bar (high, low, close); adjusted_bars scales all three by the same
    # adj_factor (04-04 invariant 2), so the true-range math stays internally consistent.
    atr14 = talib.ATR(prices.high, prices.low, close, timeperiod=14)
    bb_upper, bb_mid, bb_lower = talib.BBANDS(
        close, timeperiod=20, nbdevup=2, nbdevdn=2, matype=_MA_TYPE_SMA
    )
    vol60 = realized_vol60(close)

    # volume
    volume = prices.volume
    vol_ma20 = talib.SMA(volume, timeperiod=20)
    with np.errstate(divide="ignore", invalid="ignore"):
        vol_ratio = np.where(vol_ma20 > 0, volume / vol_ma20, np.nan)
    obv = talib.OBV(close, volume)

    # structure
    pivot_high, pivot_low = fractal_pivots(prices.high, prices.low)
    with np.errstate(divide="ignore", invalid="ignore"):
        dist_to_sma200 = (close / sma200 - 1.0) * 100.0

    raw_values = [bar.value for bar in bars]

    rows: list[dict[str, object]] = []
    for i, bar in enumerate(bars):
        window_n = window_52w(bar.ts, trading_days)
        high_52w_val: Decimal | None = None
        low_52w_val: Decimal | None = None
        if window_n is not None and i - window_n + 1 >= 0:
            start_idx = i - window_n + 1
            high_52w_val = _dec(float(prices.high[start_idx : i + 1].max()), PRICE_QUANT)
            low_52w_val = _dec(float(prices.low[start_idx : i + 1].min()), PRICE_QUANT)

        adtv_val: int | None = None
        adtv_source: str | None = None
        if i >= ADTV_WINDOW - 1:
            adtv_val = adtv20_idr(raw_values[i - ADTV_WINDOW + 1 : i + 1])
            adtv_source = ADTV20_SOURCE

        row: dict[str, object] = {
            "ticker": ticker,
            "ts": bar.ts,
            "engine_ver": ENGINE_VER,
            # trend
            "sma20": _dec(sma20[i], PRICE_QUANT),
            "sma50": _dec(sma50[i], PRICE_QUANT),
            "sma200": _dec(sma200[i], PRICE_QUANT),
            "ema12": _dec(ema12[i], PRICE_QUANT),
            "ema26": _dec(ema26[i], PRICE_QUANT),
            "macd": _dec(macd[i], PRICE_QUANT),
            "macd_signal": _dec(macd_signal[i], PRICE_QUANT),
            "macd_hist": _dec(macd_hist[i], PRICE_QUANT),
            # momentum
            "rsi14": _dec(rsi14[i], RATIO_QUANT),
            "stoch_k": _dec(stoch_k[i], RATIO_QUANT),
            "stoch_d": _dec(stoch_d[i], RATIO_QUANT),
            "roc20": _dec(roc20[i], RATIO_QUANT),
            # volatility
            "atr14": _dec(atr14[i], PRICE_QUANT),
            "bb_upper": _dec(bb_upper[i], PRICE_QUANT),
            "bb_mid": _dec(bb_mid[i], PRICE_QUANT),
            "bb_lower": _dec(bb_lower[i], PRICE_QUANT),
            "realized_vol60": _dec(vol60[i], RATIO_QUANT),
            # volume
            "vol_ma20": _dec(vol_ma20[i], VOLUME_QUANT),
            "vol_ratio": _dec(float(vol_ratio[i]), RATIO_QUANT),
            "obv": _int(obv[i]),
            "adtv20_idr": adtv_val,
            "adtv20_source": adtv_source,
            # structure
            "pivot_high": _dec(pivot_high[i], PRICE_QUANT),
            "pivot_low": _dec(pivot_low[i], PRICE_QUANT),
            "dist_to_sma200_pct": _dec(dist_to_sma200[i], RATIO_QUANT),
            "high_52w": high_52w_val,
            "low_52w": low_52w_val,
            "source": INDICATOR_SOURCE,
            "as_of": as_of,
        }
        validated = IndicatorRow.model_validate(row)
        rows.append(validated.model_dump())
    return rows


def _warmup_start(conn: psycopg.Connection[Any], ticker: str, start: dt.date) -> dt.date:
    """Walk back WARMUP_ROWS ohlcv rows before `start` so sma200 and the 52-week structure
    window have enough history to warm up. When fewer than WARMUP_ROWS rows exist before
    `start`, take what there is -- the affected indicators simply stay None, which is
    correct and visible."""
    rows = conn.execute(
        "SELECT ts FROM ohlcv WHERE ticker = %(ticker)s AND ts < %(start)s "
        "ORDER BY ts DESC LIMIT %(n)s",
        {"ticker": ticker, "start": start, "n": WARMUP_ROWS},
    ).fetchall()
    if not rows:
        return start
    earliest: dt.date = min(row[0] for row in rows)
    return earliest


def compute_indicators(
    conn: psycopg.Connection[Any],
    *,
    ticker: str,
    start: dt.date,
    end: dt.date,
    as_of: dt.date | None = None,
) -> list[dict[str, object]]:
    """Thin DB shell: resolves the warm-up start, loads adjusted bars, loads the calendar
    oracle's trading-day list once, delegates to compute_from_bars, then slices the result
    back to [start, end]. Contains no arithmetic of its own -- see
    test_compute_from_bars_matches_compute_indicators, which asserts this function
    reproduces compute_from_bars exactly when handed the same bars and trading days."""
    resolved_as_of = as_of if as_of is not None else end
    warmup_start = _warmup_start(conn, ticker, start)
    loaded_start, loaded_end = calendar.loaded_range(conn)
    trading_days = calendar.trading_days_between(conn, loaded_start, loaded_end)
    bars = adjusted_bars(conn, ticker=ticker, start=warmup_start, end=end)
    rows = compute_from_bars(
        bars, ticker=ticker, trading_days=trading_days, as_of=resolved_as_of
    )
    return [row for row in rows if start <= cast(dt.date, row["ts"]) <= end]
