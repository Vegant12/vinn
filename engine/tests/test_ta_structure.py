"""engine/tests/test_ta_structure.py -- TA-02 / TA-03 (STRUCT-*, BOS-*, CHOCH-*).

Known-answer tests per rule ID, then walk-forward proofs on real fixtures and mutants showing the
harness rejects the two modelled repainting bugs. No database, no integration mark.
"""
from __future__ import annotations

import dataclasses
import datetime as dt
from collections.abc import Sequence
from decimal import Decimal

import pytest

from engine.compute.adjust import AdjustedBar
from engine.ta import params
from engine.ta.indicators import compute_tf_indicators
from engine.ta.pivots import detect_pivots
from engine.ta.structure import (
    StructureResult,
    analyze_structure,
    label_swings,
    trend_from_swings,
)
from engine.ta.timeframes import to_timeframe
from engine.ta.types import (
    LabeledSwing,
    PivotKind,
    SwingLabel,
    TimeframeBar,
    Trend,
)
from engine.tests.ta_fixtures import (
    zigzag_bars,
)

TICKERS = ("BBCA", "BBRI", "CBDK")


def _analyze_daily(
    bars: Sequence[AdjustedBar], trading_days: Sequence[dt.date] | None = None
) -> tuple[list[TimeframeBar], StructureResult, tuple[Decimal | None, ...]]:
    td = list(trading_days) if trading_days is not None else [b.ts for b in bars]
    tf = to_timeframe(bars, timeframe="daily", as_of=bars[-1].ts, trading_days=td)
    pv = detect_pivots(tf)
    atr = compute_tf_indicators(tf, trading_days=td).atr14
    return tf, analyze_structure(tf, pv, atr), atr


def _labels(swings: Sequence[LabeledSwing], kind: PivotKind) -> list[SwingLabel | None]:
    return [s.label for s in swings if s.kind == kind]


def _swing(kind: PivotKind, label: SwingLabel | None, day: int = 1) -> LabeledSwing:
    d = dt.date(2024, 1, day)
    return LabeledSwing("daily", kind, label, d, d, Decimal(100), None)


# ---------------------------------------------------------------------------------------------
# Task 1: labelling and trend
# ---------------------------------------------------------------------------------------------
def test_struct_01_higher_highs_and_lows_labelled() -> None:
    """STRUCT-01: ascending zigzag labels HH/HL against the previous same-kind swing.

    The path start and end are not pivots, so the series has 3 highs and 2 lows.
    """
    bars, _ = zigzag_bars([100, 120, 105, 125, 110, 130, 115])
    _, res, _ = _analyze_daily(bars)
    assert _labels(res.swings, "high") == [None, "HH", "HH"]
    assert _labels(res.swings, "low") == [None, "HL"]
    for kind in ("high", "low"):
        same = [s for s in res.swings if s.kind == kind]
        assert same[0].prev_price is None
        for a, b in zip(same, same[1:], strict=False):
            assert b.prev_price == a.price


def test_struct_01_lower_highs_and_lows_labelled() -> None:
    """STRUCT-01: mirrored zigzag labels LH/LL."""
    bars, _ = zigzag_bars([200, 180, 195, 175, 190, 170, 185])
    _, res, _ = _analyze_daily(bars)
    assert _labels(res.swings, "high") == [None, "LH"]
    assert _labels(res.swings, "low") == [None, "LL", "LL"]


def test_struct_02_equal_peaks_are_eh() -> None:
    """STRUCT-02: identical peaks are EH (tolerance zero still admits equality)."""
    bars, _ = zigzag_bars([100, 120, 105, 120, 110])
    _, res, _ = _analyze_daily(bars)
    assert _labels(res.swings, "high") == [None, "EH"]


def _near_equal_series() -> list[AdjustedBar]:
    bars, _ = zigzag_bars([100, 120, 105, 120, 110])
    # lift the second peak bar by 0.1 (close, high) keeping it a strict fractal
    peak = max(range(12, 17), key=lambda i: bars[i].high)
    bars[peak] = dataclasses.replace(
        bars[peak], high=bars[peak].high + Decimal("0.1"), close=bars[peak].close + Decimal("0.1")
    )
    return bars


def test_struct_02_tolerance_scales_with_atr() -> None:
    """STRUCT-02: 120 vs 120.1 is EH when 0.1 <= EQUAL_TOL_ATR x ATR14, HH at zero tolerance."""
    bars = _near_equal_series()
    tf, res, atr = _analyze_daily(bars)
    second_high = [s for s in res.swings if s.kind == "high"][1]
    assert second_high.price - second_high.prev_price == Decimal("0.1")  # type: ignore[operator]
    idx = next(i for i, b in enumerate(tf) if b.closed_on == second_high.confirmed_date)
    a = atr[idx]
    assert a is not None and Decimal("0.1") <= params.EQUAL_TOL_ATR * a
    assert second_high.label == "EH"
    pv = detect_pivots(tf)
    flat = label_swings(pv, tf_bars=tf, atr14=[None] * len(tf))
    assert _labels(flat, "high") == [None, "HH"]


@pytest.mark.parametrize(
    ("high", "low", "expected"),
    [
        ("HH", "HL", "bullish"),
        ("LH", "LL", "bearish"),
        ("HH", "LL", "sideways"),
        ("LH", "HL", "sideways"),
        ("EH", "HL", "sideways"),
        ("HH", "EL", "sideways"),
    ],
)
def test_struct_03_trend_table(high: SwingLabel, low: SwingLabel, expected: Trend) -> None:
    """STRUCT-03: trend from the latest label of each kind."""
    swings = [_swing("high", None, 1), _swing("low", None, 2), _swing("high", high, 3),
              _swing("low", low, 4)]
    assert trend_from_swings(swings) == expected


def test_struct_03_insufficient_data() -> None:
    """STRUCT-03: one high and three lows is insufficient_data."""
    swings = [_swing("high", None, 1), _swing("low", None, 2), _swing("low", "HL", 3),
              _swing("low", "HL", 4)]
    assert trend_from_swings(swings) == "insufficient_data"
    assert trend_from_swings([]) == "insufficient_data"


def test_struct_input_validation() -> None:
    """STRUCT-04: unconfirmed pivots, wrong timeframe, unmatched confirmation all raise."""
    bars, _ = zigzag_bars([100, 120, 105, 125, 110, 130, 115])
    tf, _, atr = _analyze_daily(bars)
    pv = detect_pivots(tf)
    with pytest.raises(ValueError, match="STRUCT-04"):
        analyze_structure(tf[:5], pv, atr[:5])
    weekly = dataclasses.replace(pv[0], timeframe="weekly")
    with pytest.raises(ValueError):
        label_swings([weekly], tf_bars=tf, atr14=atr)
    bogus = dataclasses.replace(pv[0], confirmed_date=dt.date(2024, 1, 6))  # a Saturday
    with pytest.raises(ValueError):
        label_swings([bogus, *pv[1:]], tf_bars=tf, atr14=atr)
    with pytest.raises(ValueError):
        label_swings(pv, tf_bars=tf, atr14=atr[:-1])
