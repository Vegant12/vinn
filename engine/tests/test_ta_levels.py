"""Tests for engine/ta/levels.py (TA-04, ZONE-01..ZONE-09). Hermetic, no database."""
from __future__ import annotations

import dataclasses
import datetime as dt
import functools
from collections.abc import Callable, Sequence
from decimal import Decimal
from pathlib import Path

import pytest

from engine.compute.adjust import AdjustedBar
from engine.ta import params
from engine.ta.indicators import TimeframeIndicators, compute_tf_indicators
from engine.ta.levels import (
    LevelContext,
    _strength,
    build_zones,
    cluster_candidates,
    level_context,
    tag_broken_levels,
    zone_bands,
)
from engine.ta.pivots import detect_pivots, pivots_from_bars
from engine.ta.timeframes import to_timeframe
from engine.ta.types import Pivot, Timeframe, TimeframeBar, Zone
from engine.tests.ta_fixtures import (
    deep_fixture_paths,
    flat_bars,
    load_deep_fixture,
    load_replay_bars,
    load_replay_trading_days,
    staircase_bars,
)
from engine.tests.walk_forward import (
    WalkForwardViolation,
    assert_future_invariant,
    crash_future,
    decimate,
    spike_future,
    walk_forward_dates,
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


# ---------------------------------------------------------------------------------------------
# Task 2: ZONE-04..ZONE-09
# ---------------------------------------------------------------------------------------------
def _zone_ctx(
    tfb: list[TimeframeBar], atr: object, pivots: Sequence[Pivot]
) -> LevelContext:
    return level_context(tfb, pivots, _ind(len(tfb), atr))


def _zone_for(zones: Sequence[Zone], price: object) -> Zone:
    return next(z for z in zones if z.price_low <= D(str(price)) <= z.price_high)


def test_zone04_types() -> None:
    """ZONE-04: resistance above, support below, contested when the close is inside."""
    tfb = [_bar(i, 100.2, 99.8, 100) for i in range(10)]
    piv = [_pivot(2, 102), _pivot(3, 97, "low"), _pivot(4, 100.0)]
    zones = build_zones(_zone_ctx(tfb, "0.8", piv))
    assert {z.type for z in zones} == {"support", "resistance", "contested"}
    assert _zone_for(zones, 102).type == "resistance"
    assert _zone_for(zones, 97).type == "support"


def test_zone05_touch_visits_and_last_tested() -> None:
    """ZONE-05: bars within the cooldown merge into one visit; last_tested is the last touch."""
    tfb = [_bar(i, 100.4, 99.6, 100) for i in range(30)]
    for i in (10, 11, 13, 20):
        tfb[i] = _bar(i, 111, 109, 110)
    z = _zone_for(build_zones(_zone_ctx(tfb, 4, [_pivot(5, 110)])), 110)
    assert z.touch_count == 2
    assert z.last_tested == tfb[20].closed_on


def test_zone05_untouched_and_outside_lookback() -> None:
    """ZONE-05: an untouched band has zero touches; bars before the lookback are ignored."""
    n = params.LEVEL_LOOKBACK_BARS_DAILY + 30
    tfb = [_bar(i, 100.4, 99.6, 100) for i in range(n)]
    tfb[3] = _bar(3, 111, 109, 110)  # before the window
    z = _zone_for(build_zones(_zone_ctx(tfb, 4, [_pivot(n - 10, 110)])), 110)
    assert z.touch_count == 0
    assert z.last_tested is None


def test_zone06_strength_points_and_boundaries() -> None:
    """ZONE-06: points decompose into touches, sources, recency; thresholds 3 and 5."""
    tfb = _bars(40)
    pts, s = _strength(6, ("pivot_high", "sma200", "52w_high"), tfb[-1].closed_on, tfb)
    assert pts == (("touches", 4), ("sources", 2), ("recency", 1)) and s == "strong"
    pts, s = _strength(2, ("pivot_high",), tfb[0].closed_on, tfb)
    assert pts == (("touches", 2), ("sources", 0), ("recency", 0)) and s == "weak"
    # total points 2/3/4/5: touches 2, 3, 4, then 4 touches plus recency
    got = [_strength(t, ("pivot_high",), None, tfb)[1] for t in (2, 3, 4)]
    got.append(_strength(4, ("pivot_high",), tfb[-1].closed_on, tfb)[1])
    assert got == ["weak", "moderate", "moderate", "strong"]


def test_zone07_distances() -> None:
    """ZONE-07: signed distance to the nearest edge, in percent and ATR."""
    tfb = [_bar(i, 100.1, 99.9, 100) for i in range(10)]
    # resistance pivot 110 atr 4: band [109, 111]; nearest edge 109
    res = _zone_for(build_zones(_zone_ctx(tfb, 4, [_pivot(2, 110)])), 110)
    assert res.type == "resistance"
    assert res.distance_pct == D("9.00") and res.distance_atr == D("2.25")
    sup = _zone_for(build_zones(_zone_ctx(tfb, 4, [_pivot(2, 90, "low")])), 90)
    assert sup.type == "support"
    assert sup.distance_pct == D("-9.00") and sup.distance_atr == D("-2.25")
    con = _zone_for(build_zones(_zone_ctx(tfb, 4, [_pivot(2, 100, "low")])), 100)
    assert con.type == "contested"
    assert con.distance_pct == D("0.00") and con.distance_atr == D("0.00")
    flat = [_bar(i, 100, 100, 100) for i in range(10)]
    assert build_zones(_zone_ctx(flat, 0, [_pivot(2, 110)]))[0].distance_atr is None


def test_zone08_cap_per_side() -> None:
    """ZONE-08: 3 nearest resistance, 3 nearest support, every contested zone."""
    tfb = [_bar(i, 100.1, 99.9, 100) for i in range(20)]
    piv = [_pivot(2 + j, 105 + 10 * j) for j in range(5)]
    piv += [_pivot(8 + j, 95 - 10 * j, "low") for j in range(4)]
    piv.append(_pivot(14, 100, "low"))
    zones = build_zones(_zone_ctx(tfb, 2, piv))
    res = [z for z in zones if z.type == "resistance"]
    sup = [z for z in zones if z.type == "support"]
    assert len(zones) == 7 and len(res) == 3 and len(sup) == 3
    assert [z.price_low for z in res] == [D("104.5"), D("114.5"), D("124.5")]
    assert sorted(z.price_high for z in sup) == [D("75.5"), D("85.5"), D("95.5")]
    assert [z.price_low for z in zones] == sorted(z.price_low for z in zones)


def test_zone09_tag_broken_levels() -> None:
    """ZONE-09: tag adds broken_level, recomputes strength, is idempotent, ignores misses."""
    tfb = [_bar(i, 100.1, 99.9, 100) for i in range(20)]
    zones = build_zones(_zone_ctx(tfb, 4, [_pivot(2, 110), _pivot(3, 90, "low")]))
    tagged = tag_broken_levels(zones, [D(111)], tf_bars=tfb)
    hit = _zone_for(tagged, 110)
    assert hit.sources == ("broken_level", "pivot_high")
    assert dict(hit.strength_points)["sources"] == 1
    assert _zone_for(tagged, 90) == _zone_for(zones, 90)
    assert tag_broken_levels(tagged, [D(111)], tf_bars=tfb) == tagged
    assert tag_broken_levels(zones, [D(500)], tf_bars=tfb) == zones


# ---------------------------------------------------------------------------------------------
# Task 3: walk-forward on real fixtures, and the unconfirmed-pivot mutant
# ---------------------------------------------------------------------------------------------
type ZonesFn = Callable[[Sequence[AdjustedBar], dt.date, Sequence[dt.date]], list[Zone]]
_DEEP_STEP = 25
_REPLAY_STEP = 5


def _zones_fn(tf: Timeframe) -> ZonesFn:
    def fn(bars: Sequence[AdjustedBar], d: dt.date, td: Sequence[dt.date]) -> list[Zone]:
        return build_zones(_tf_ctx(bars, td, tf, d))

    return fn


def _unconfirmed_pivot_zones_fn(tf: Timeframe) -> ZonesFn:
    """LEAK: pivots come from ALL passed bars (incl. post-as_of) and confirmed_date is
    faked as formation_date, so a pivot confirmed only by future bars still feeds the zones."""

    def fn(bars: Sequence[AdjustedBar], d: dt.date, td: Sequence[dt.date]) -> list[Zone]:
        tfb = to_timeframe(bars, timeframe=tf, as_of=d, trading_days=td)
        every = to_timeframe(bars, timeframe=tf, as_of=bars[-1].ts, trading_days=td)
        leaked = [
            dataclasses.replace(p, confirmed_date=p.formation_date)
            for p in detect_pivots(every)
            if p.formation_date <= d
        ]
        ind = compute_tf_indicators(tfb, trading_days=td)
        return build_zones(level_context(tfb, leaked, ind))

    return fn


@functools.cache
def _replay(ticker: str) -> tuple[list[AdjustedBar], list[dt.date]]:
    return load_replay_bars(ticker), load_replay_trading_days()


@pytest.mark.parametrize("tf", TIMEFRAMES_)
@pytest.mark.parametrize("ticker", ["BBCA", "BBRI", "CBDK"])
def test_zones_future_invariant_replay(ticker: str, tf: Timeframe) -> None:
    """ZONE-01: zones as of d ignore later bars (spike and crash tails), replay fixtures."""
    bars, td = _replay(ticker)
    dates = decimate(walk_forward_dates(bars), step=_REPLAY_STEP)
    for perturb in (spike_future, crash_future):
        assert_future_invariant(_zones_fn(tf), bars, td, dates, perturb=perturb)


@pytest.mark.parametrize("tf", TIMEFRAMES_)
@pytest.mark.parametrize("path", deep_fixture_paths(), ids=lambda p: p.stem)
def test_zones_future_invariant_deep(path: Path, tf: Timeframe) -> None:
    """ZONE-01: zones as of d ignore later bars on every deep fixture and timeframe."""
    _t, bars, td = load_deep_fixture(path)
    dates = decimate(walk_forward_dates(bars), step=_DEEP_STEP)
    assert len(dates) >= 10
    for perturb in (spike_future, crash_future):
        report = assert_future_invariant(_zones_fn(tf), bars, td, dates, perturb=perturb)
        assert report.dates_with_future > 0


@pytest.mark.parametrize("name", ["BBCA", "BBRI"])
def test_zones_non_vacuous_deep_daily(name: str) -> None:
    """ZONE-05: real daily history yields several zones, at least one well-tested."""
    bars, td = _deep(name)
    zones = build_zones(_tf_ctx(bars, td, "daily", bars[-1].ts))
    assert len(zones) >= 2
    assert any(z.touch_count >= 2 for z in zones)


def test_zones_unconfirmed_pivot_mutant_fails() -> None:
    """ZONE-01: a zone builder fed unconfirmed pivots FAILS the harness (positive control)."""
    bars, td = _deep("BBCA")
    dates = decimate(walk_forward_dates(bars), step=_DEEP_STEP)
    assert_future_invariant(_zones_fn("daily"), bars, td, dates, perturb=spike_future)
    with pytest.raises(WalkForwardViolation):
        assert_future_invariant(
            _unconfirmed_pivot_zones_fn("daily"), bars, td, dates, perturb=spike_future
        )


def test_zones_tests_are_hermetic() -> None:
    """Guard: no test in this file is marked integration."""
    src = Path(__file__).read_text(encoding="utf-8")
    assert "pytest.mark." + "integration" not in src


def test_zone02_build_zones_empty_cases() -> None:
    """ZONE-02: empty bars or unavailable ATR at the last bar give no zones."""
    assert build_zones(level_context([], [], _ind(0, 1))) == []
    assert build_zones(_zone_ctx(_bars(10), None, [_pivot(2, 110)])) == []
