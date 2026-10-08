"""Known-answer tests for the synthetic series builders (Phase 21, plan 02)."""
from __future__ import annotations

import datetime as dt
from decimal import Decimal

import pytest

from engine.compute.adjust import AdjustedBar
from engine.ta.indicators import compute_tf_indicators
from engine.ta.pivots import detect_pivots
from engine.ta.timeframes import to_timeframe
from engine.ta.types import Pivot
from engine.tests.ta_fixtures import (
    WARMUP_BARS,
    flat_bars,
    mirror_points,
    path_bars,
    spike_volumes,
    staircase_bars,
    synthetic_bars,
    turn_indices,
    weekday_calendar,
    zigzag_bars,
)


def _pivots(bars: list[AdjustedBar], days: list[dt.date]) -> list[Pivot]:
    tb = to_timeframe(bars, timeframe="daily", as_of=bars[-1].ts, trading_days=days)
    return detect_pivots(tb)


def test_weekday_calendar_skips_weekend() -> None:
    assert weekday_calendar(dt.date(2024, 1, 1), 5) == [
        dt.date(2024, 1, d) for d in (1, 2, 3, 4, 5)
    ]
    cal = weekday_calendar(dt.date(2024, 1, 4), 4)
    assert cal == [dt.date(2024, 1, d) for d in (4, 5, 8, 9)]


def test_synthetic_bars_shape_and_validation() -> None:
    bars, days = synthetic_bars(highs=[10, 12], lows=[8, 9])
    assert len(bars) == 2 and days == [b.ts for b in bars]
    b = bars[1]
    assert b.close == Decimal("10.5") and b.open == b.close
    assert b.volume == 1000 and b.value == 1000 * 10 and b.adj_factor == Decimal(1)
    with pytest.raises(ValueError):
        synthetic_bars(highs=[7], lows=[8])
    with pytest.raises(ValueError):
        synthetic_bars(highs=[10], lows=[8], closes=[11])


def test_zigzag_known_pivots() -> None:
    bars, days = zigzag_bars([100, 120, 105, 125, 110], leg_bars=4)
    assert len(bars) == 17
    piv = _pivots(bars, days)
    got = sorted((p.formation_date, p.kind, p.price) for p in piv)
    assert got == [
        (days[4], "high", Decimal(121)),
        (days[8], "low", Decimal(104)),
        (days[12], "high", Decimal(126)),
    ]
    for p in piv:
        assert p.confirmed_date == days[days.index(p.formation_date) + 2]


def test_zigzag_equal_peaks() -> None:
    bars, days = zigzag_bars([100, 120, 105, 120, 110], leg_bars=4)
    highs = [p for p in _pivots(bars, days) if p.kind == "high"]
    assert len(highs) == 2 and highs[0].price == highs[1].price


def test_zigzag_requires_alternation() -> None:
    with pytest.raises(ValueError):
        zigzag_bars([100, 110, 120])


def test_flat_bars() -> None:
    bars, days = flat_bars(30, price=500, volume=0)
    assert len(bars) == 30 and days == [b.ts for b in bars]
    assert all(b.high == b.low == b.close == Decimal(500) and b.volume == 0 for b in bars)


def test_staircase_bars() -> None:
    bars, days = staircase_bars(
        steps=5, step=Decimal("10"), bars_per_step=6, base=Decimal("100")
    )
    assert len(bars) == 30 and days == [b.ts for b in bars]
    for i, b in enumerate(bars):
        assert b.close == Decimal(100) + 10 * (i // 6)


def test_builders_are_deterministic() -> None:
    assert zigzag_bars([100, 120, 105]) == zigzag_bars([100, 120, 105])
    assert flat_bars(5) == flat_bars(5)
    assert staircase_bars(steps=2, step=Decimal(1), bars_per_step=3) == staircase_bars(
        steps=2, step=Decimal(1), bars_per_step=3
    )


# ---------------------------------------------------------------------------------------------
# Phase 22 -- Tier 2 builders
# ---------------------------------------------------------------------------------------------


def _kinds(bars: list[AdjustedBar], days: list[dt.date]) -> list[tuple[int, str]]:
    return sorted((days.index(p.formation_date), p.kind) for p in _pivots(bars, days))


def test_turn_indices() -> None:
    assert turn_indices([20, 6, 6, 6]) == [0, 20, 26, 32, 38]


def test_path_bars_known_pivots() -> None:
    bars, days = path_bars([100, 160, 120, 170, 110], [20, 6, 6, 6])
    assert len(bars) == 39
    assert _kinds(bars, days) == [(20, "high"), (26, "low"), (32, "high")]


def test_path_bars_same_direction_joint_has_no_pivot() -> None:
    bars, days = path_bars([100, 140, 180, 120], [20, 5, 5])
    assert _kinds(bars, days) == [(25, "high")]  # peak at turn_indices[2]; no pivot at 20


def test_path_bars_validation() -> None:
    with pytest.raises(ValueError):
        path_bars([100, 120], [1])
    with pytest.raises(ValueError):
        path_bars([100, 120, 110], [5])
    with pytest.raises(ValueError):
        path_bars([100, 100], [5])
    with pytest.raises(ValueError):
        path_bars([100, 120], [5], spread=0)
    with pytest.raises(ValueError):
        path_bars([5, 20], [5], spread=10)


def test_mirror_points_flips_pivot_kinds() -> None:
    assert mirror_points([100, 160, 120], axis=200) == [Decimal(300), Decimal(240), Decimal(280)]
    pts, legs = [100, 160, 120, 170, 110], [20, 6, 6, 6]
    a = _kinds(*path_bars(pts, legs))
    b = _kinds(*path_bars(mirror_points(pts, axis=200), legs))
    flip = {"high": "low", "low": "high"}
    assert b == [(i, flip[k]) for i, k in a]


def test_spike_volumes() -> None:
    v = spike_volumes(10, at=[3, 7])
    assert v[3] == v[7] == 5000 and v.count(1000) == 8 and len(v) == 10
    assert spike_volumes(10, at=[3], spike=9000)[3] == 9000


def test_path_bars_warms_atr_before_first_turn() -> None:
    legs = [WARMUP_BARS, 6, 6]
    bars, days = path_bars([100, 160, 120, 170], legs)
    tf = to_timeframe(bars, timeframe="daily", as_of=bars[-1].ts, trading_days=days)
    atr = compute_tf_indicators(tf, trading_days=days).atr14
    assert atr[turn_indices(legs)[1] + 2] is not None


def test_path_bars_decimal_exact_closes() -> None:
    bars, _ = path_bars([100, 103], [3], spread=2)
    assert [b.close for b in bars] == [Decimal(100), Decimal(101), Decimal(102), Decimal(103)]
    assert bars[1].high == Decimal(103) and bars[1].low == Decimal(99)
