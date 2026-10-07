"""Tests for engine/ta/levels.py (TA-04, ZONE-01..ZONE-09). Hermetic, no database."""
from __future__ import annotations

import datetime as dt
import functools
from collections.abc import Sequence
from decimal import Decimal

import pytest

from engine.compute.adjust import AdjustedBar
from engine.ta import params
from engine.ta.indicators import TimeframeIndicators, compute_tf_indicators
from engine.ta.levels import (
    LevelContext,
    cluster_candidates,
    level_context,
    zone_bands,
)
from engine.ta.pivots import detect_pivots, pivots_from_bars
from engine.ta.timeframes import to_timeframe
from engine.ta.types import Pivot, Timeframe, TimeframeBar
from engine.tests.ta_fixtures import (
    deep_fixture_paths,
    flat_bars,
    load_deep_fixture,
    staircase_bars,
)

D = Decimal
_START = dt.date(2024, 1, 1)
TIMEFRAMES_: tuple[Timeframe, ...] = ("daily", "weekly", "monthly")


def _bar(i: int, high: object, low: object, close: object | None = None) -> TimeframeBar:
    day = _START + dt.timedelta(days=i)
    h, lo = D(str(high)), D(str(low))
    c = D(str(close)) if close is not None else (h + lo) / 2
    return TimeframeBar("daily", day, day, day, c, h, lo, c, 1000, 100000, 1)


def _bars(n: int, price: object = 100, half: object = 1) -> list[TimeframeBar]:
    p, h = D(str(price)), D(str(half))
    return [_bar(i, p + h, p - h, p) for i in range(n)]


def _ind(n: int, atr: object | None) -> TimeframeIndicators:
    a = None if atr is None else D(str(atr))
    none: tuple[Decimal | None, ...] = (None,) * n
    return TimeframeIndicators((a,) * n, none, none, none, none)


def _pivot(i: int, price: object, kind: str = "high") -> Pivot:
    day = _START + dt.timedelta(days=i)
    return Pivot("daily", kind, day, day, D(str(price)))  # type: ignore[arg-type]


def _ctx(
    n: int, atr: object | None, pivots: Sequence[Pivot], bars: list[TimeframeBar] | None = None
) -> LevelContext:
    return level_context(bars if bars is not None else _bars(n), pivots, _ind(n, atr))


# ---------------------------------------------------------------------------------------------
# Task 1: ZONE-01, ZONE-02, ZONE-03
# ---------------------------------------------------------------------------------------------
def test_zone02_anchor_to_min_not_chain() -> None:
    """ZONE-02: anchor-to-min clustering; a chain rule would merge all four."""
    cands = [(D(p), "pivot_high") for p in ("100", "100.5", "101", "101.4")]
    out = cluster_candidates(cands, D(1))  # type: ignore[arg-type]
    assert [[c[0] for c in cl] for cl in out] == [[D(100), D("100.5"), D(101)], [D("101.4")]]


def test_zone02_staircase_does_not_chain() -> None:
    """ZONE-02: a 0.6-step staircase yields 6 clusters, none wider than the width."""
    cands = [(D("100") + D("0.6") * i, "pivot_high") for i in range(11)]
    out = cluster_candidates(cands, D(1))  # type: ignore[arg-type]
    assert len(out) == 6
    assert all(cl[-1][0] - cl[0][0] <= 1 for cl in out)


def test_zone02_no_atr_no_bands() -> None:
    """ZONE-02: no zones exist while ATR14 is unavailable."""
    ctx = _ctx(10, None, [_pivot(3, 100)])
    assert zone_bands(ctx, end_index=9) == []


def test_zone03_single_pivot_atr_band() -> None:
    """ZONE-03: a single source is widened to +/- 0.25 ATR."""
    (b,) = zone_bands(_ctx(10, 20, [_pivot(3, 1000)]), end_index=9)
    assert (b.price_low, b.price_high, b.band_basis, b.member_count) == (
        D(995), D(1005), "atr", 1,
    )


def test_zone03_flat_zero_atr_pct_floor() -> None:
    """ZONE-03: flat bars with zero ATR still get a band via the percent floor."""
    tfb = [
        _bar(i, 500, 500, 500) for i in range(30)
    ]
    (b,) = zone_bands(_ctx(30, 0, [_pivot(5, 500)], tfb), end_index=29)
    assert (b.price_low, b.price_high, b.band_basis) == (D("498.75"), D("501.25"), "pct_floor")


def test_zone03_members_basis() -> None:
    """ZONE-03: members wide enough keep their own edges."""
    ctx = _ctx(10, 4, [_pivot(3, 100), _pivot(4, "102.5", "low")])
    (b,) = zone_bands(ctx, end_index=9)
    assert (b.price_low, b.price_high, b.band_basis, b.member_count) == (
        D(100), D("102.5"), "members", 2,
    )
    assert b.sources == ("pivot_high", "pivot_low")


def test_zone03_quantised_outward() -> None:
    """ZONE-03: edges are quantised outward so low < high holds after rounding."""
    tfb = _bars(10, "0.00005", 0)
    (b,) = zone_bands(_ctx(10, "0.00001", [_pivot(3, "0.00005")], tfb), end_index=9)
    assert b.price_low < b.price_high


def test_zone01_lookback_and_confirmation_window() -> None:
    """ZONE-01: pivots confirmed before the lookback window or after the bar are excluded."""
    n = params.LEVEL_LOOKBACK_BARS_DAILY + 20
    tfb = _bars(n)
    old = _pivot(2, 50)  # confirmed before window start
    inside = _pivot(n - 30, 150)
    future = _pivot(n - 1, 200)
    ctx = _ctx(n, 4, [old, inside, future], tfb)
    prices = {b.price_low for b in zone_bands(ctx, end_index=n - 5)}
    assert not any(p < 60 for p in prices)  # old excluded
    assert any(140 < p < 160 for p in prices)
    assert not any(p > 190 for p in prices)  # future excluded at n-5
    assert any(p > 190 for p in {b.price_high for b in zone_bands(ctx, end_index=n - 1)})


@functools.cache
def _deep(name: str) -> tuple[list[AdjustedBar], list[dt.date]]:
    for p in deep_fixture_paths():
        t, bars, td = load_deep_fixture(p)
        if t == name:
            return bars, td
    raise AssertionError(f"no deep fixture for {name}")


def _tf_ctx(
    bars: Sequence[AdjustedBar], td: Sequence[dt.date], tf: Timeframe, as_of: dt.date
) -> LevelContext:
    tfb = to_timeframe(bars, timeframe=tf, as_of=as_of, trading_days=td)
    piv = pivots_from_bars(bars, timeframe=tf, as_of=as_of, trading_days=td)
    return level_context(tfb, piv, compute_tf_indicators(tfb, trading_days=td))


def test_zone01_daily_structural_sources_only_daily() -> None:
    """ZONE-01: daily bands may carry sma200/52w sources, weekly and monthly never do."""
    bars, td = _deep("BBCA")
    last = bars[-1].ts
    daily = zone_bands(_tf_ctx(bars, td, "daily", last), end_index=len(bars) - 1)
    structural = {"sma200", "52w_high", "52w_low"}
    assert any(structural & set(b.sources) for b in daily)
    for tf in ("weekly", "monthly"):
        ctx = _tf_ctx(bars, td, tf, last)
        for b in zone_bands(ctx, end_index=len(ctx.tf_bars) - 1):
            assert not structural & set(b.sources)


def test_zone_bands_property_bounded_non_degenerate() -> None:
    """ZONE-03: every band on every deep fixture is non-degenerate and width-bounded."""
    checked = 0
    for p in deep_fixture_paths():
        _t, bars, td = load_deep_fixture(p)
        for tf in TIMEFRAMES_:
            ctx = _tf_ctx(bars, td, tf, bars[-1].ts)
            for k in range(0, len(ctx.tf_bars), 25):
                atr = ctx.ind.atr14[k]
                if atr is None:
                    continue
                for b in zone_bands(ctx, end_index=k):
                    mid = (b.price_low + b.price_high) / 2
                    h = max(
                        params.SINGLE_SOURCE_HALF_BAND_ATR * atr,
                        params.MIN_ZONE_HALF_WIDTH_PCT / 100 * mid,
                    )
                    cap = max(params.CLUSTER_WIDTH_ATR * atr, 2 * h) + D("0.0002")
                    assert b.price_low < b.price_high
                    assert b.price_high - b.price_low <= cap
                    checked += 1
    assert checked > 0


def test_zone_bands_causal_on_truncation() -> None:
    """ZONE-01: bands at bar k equal bands computed on bars/pivots truncated at k."""
    bars, td = _deep("BBCA")
    full = _tf_ctx(bars, td, "daily", bars[-1].ts)
    n = len(full.tf_bars)
    for k in (60, 300, n - 1):
        piv = [p for p in full.pivots if p.confirmed_date <= full.tf_bars[k].closed_on]
        trunc = level_context(
            full.tf_bars[: k + 1],
            piv,
            compute_tf_indicators(full.tf_bars[: k + 1], trading_days=td),
        )
        assert zone_bands(full, end_index=k) == zone_bands(trunc, end_index=k)


def test_zone_level_context_rejects_unconfirmed_pivot() -> None:
    """ZONE-01: a pivot confirmed after the last bar is rejected (STRUCT-04)."""
    late = Pivot("daily", "high", _START, _START + dt.timedelta(days=99), D(100))
    with pytest.raises(ValueError, match="STRUCT-04"):
        _ctx(5, 2, [late])


def test_zone_flat_and_staircase_fixtures_nondegenerate() -> None:
    """ZONE-02/03: flat and staircase synthetic series never yield a degenerate band."""
    for bars, td in (flat_bars(60, price=300), staircase_bars(
        steps=10, step=D(5), bars_per_step=8
    )):
        tfb = to_timeframe(bars, timeframe="daily", as_of=bars[-1].ts, trading_days=td)
        ctx = level_context(tfb, detect_pivots(tfb), compute_tf_indicators(tfb, trading_days=td))
        for k in range(len(tfb)):
            for b in zone_bands(ctx, end_index=k):
                assert b.price_low < b.price_high
