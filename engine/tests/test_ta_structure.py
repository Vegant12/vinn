"""engine/tests/test_ta_structure.py -- TA-02 / TA-03 (STRUCT-*, BOS-*, CHOCH-*).

Known-answer tests per rule ID, then walk-forward proofs on real fixtures and mutants showing the
harness rejects the two modelled repainting bugs. No database, no integration mark.
"""
from __future__ import annotations

import dataclasses
import datetime as dt
import re
from collections.abc import Callable, Sequence
from decimal import Decimal
from functools import cache
from pathlib import Path

import pytest

from engine.compute.adjust import AdjustedBar
from engine.ta import params
from engine.ta.indicators import compute_tf_indicators
from engine.ta.pivots import detect_pivots, pivots_from_bars
from engine.ta.structure import (
    StructureResult,
    analyze_structure,
    label_swings,
    trend_from_swings,
)
from engine.ta.timeframes import to_timeframe
from engine.ta.types import (
    TIMEFRAMES,
    LabeledSwing,
    PivotKind,
    StructureEvent,
    SwingLabel,
    Timeframe,
    TimeframeBar,
    Trend,
)
from engine.tests.ta_fixtures import (
    deep_fixture_paths,
    load_deep_fixture,
    load_replay_bars,
    load_replay_trading_days,
    zigzag_bars,
)
from engine.tests.walk_forward import (
    WalkForwardViolation,
    assert_events_walk_forward,
    assert_future_invariant,
    crash_future,
    decimate,
    spike_future,
    walk_forward_dates,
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


# ---------------------------------------------------------------------------------------------
# Task 2: replay, BOS and CHoCH
# ---------------------------------------------------------------------------------------------
_BULL = [100, 120, 105, 125, 110, 135]


def _idx(bars: Sequence[AdjustedBar], day: dt.date) -> int:
    return next(i for i, b in enumerate(bars) if b.ts == day)


def test_bos_01_bullish_break_of_latest_high() -> None:
    """BOS-01: one bullish BOS on the close above the latest confirmed high, in a bullish trend."""
    bars, _ = zigzag_bars(_BULL)
    _, res, _ = _analyze_daily(bars)
    assert res.trend_by_bar[17] == "insufficient_data"
    assert res.trend_by_bar[18] == "bullish"
    assert len(res.events) == 1
    e = res.events[0]
    assert (e.type, e.direction, e.level_kind, e.trend_at_break) == (
        "BOS", "bullish", "high", "bullish",
    )
    assert e.level_price == Decimal(126)
    assert e.broken_on == bars[19].ts
    assert e.close == bars[19].close == Decimal("128.75")


def test_bos_01_bearish_break_of_latest_low() -> None:
    """BOS-01: mirror, a bearish BOS on the close below the latest confirmed low."""
    bars, _ = zigzag_bars([200, 180, 195, 175, 190, 165])
    _, res, _ = _analyze_daily(bars)
    bos = [e for e in res.events if e.type == "BOS"]
    assert len(bos) == 1
    assert (bos[0].direction, bos[0].level_kind, bos[0].trend_at_break) == (
        "bearish", "low", "bearish",
    )
    assert bos[0].close < bos[0].level_price


def test_bos_02_wick_beyond_level_is_not_a_break() -> None:
    """BOS-02: a high above the level with a close below it emits nothing on that bar."""
    bars, _ = zigzag_bars(_BULL)
    bars = bars[:20]
    bars[19] = dataclasses.replace(
        bars[19], high=Decimal(130), low=Decimal(124), close=Decimal("125.5")
    )
    _, res, _ = _analyze_daily(bars)
    assert res.trend_by_bar[19] == "bullish"
    assert res.events == ()


def test_bos_03_each_level_breaks_once() -> None:
    """BOS-03: later closes above a broken level are silent; a new higher high breaks anew."""
    bars, _ = zigzag_bars([100, 120, 105, 125, 110, 135, 115, 145, 125])
    _, res, _ = _analyze_daily(bars)
    bos = [e for e in res.events if e.type == "BOS"]
    assert len(bos) == 2
    assert len({(e.level_kind, e.level_formed_on) for e in res.events}) == len(res.events)
    assert bos[0].level_price == Decimal(126)
    assert bos[1].level_price == Decimal(136)
    assert bos[1].level_confirmed_date > bos[0].broken_on


def test_bos_04_no_events_in_sideways_or_insufficient() -> None:
    """BOS-04: expansion (HH then LL) closes beyond both swings without an event."""
    bars, _ = zigzag_bars([110, 120, 105, 125, 100, 130, 90])
    _, res, _ = _analyze_daily(bars)
    assert "sideways" in res.trend_by_bar
    first_sideways = res.trend_by_bar.index("sideways")
    assert max(b.close for b in bars[first_sideways:]) > Decimal(126)
    assert res.events == ()
    short, _ = zigzag_bars([100, 120, 105])
    _, res2, _ = _analyze_daily(short)
    assert set(res2.trend_by_bar) == {"insufficient_data"}
    assert res2.events == ()


def test_choch_01_bearish_choch_in_bullish_trend() -> None:
    """CHOCH-01: a close below the latest confirmed low in a bullish trend is a bearish CHoCH."""
    bars, _ = zigzag_bars([100, 120, 105, 125, 110, 135, 100])
    _, res, _ = _analyze_daily(bars)
    assert [(e.type, e.direction) for e in res.events] == [
        ("BOS", "bullish"), ("CHoCH", "bearish"),
    ]
    choch = res.events[1]
    assert choch.level_kind == "low" and choch.close < choch.level_price
    assert choch.trend_at_break == "bullish"


def test_choch_01_bullish_choch_in_bearish_trend() -> None:
    """CHOCH-01: mirror, a close above the latest confirmed high in a bearish trend."""
    bars, _ = zigzag_bars([200, 180, 195, 175, 190, 165, 200])
    _, res, _ = _analyze_daily(bars)
    assert [(e.type, e.direction) for e in res.events] == [
        ("BOS", "bearish"), ("CHoCH", "bullish"),
    ]
    assert res.events[1].trend_at_break == "bearish"


def test_choch_02_trend_stays_label_derived() -> None:
    """CHOCH-02: events never flip the reported trend; it equals the label-derived trend."""
    bars, _ = zigzag_bars([100, 120, 105, 125, 110, 135, 100])
    _, res, _ = _analyze_daily(bars)
    broken = res.events[1].broken_on
    i = _idx(bars, broken)
    assert res.trend_by_bar[i] == "bullish"
    assert res.trend_by_bar[-1] == trend_from_swings(res.swings)


@cache
def _replay(ticker: str) -> tuple[list[AdjustedBar], list[dt.date]]:
    return load_replay_bars(ticker), load_replay_trading_days()


def test_struct_04_trend_by_bar_matches_known_swings() -> None:
    """STRUCT-04: trend_by_bar[i] equals the trend of swings confirmed by bar i's close."""
    bars, td = _replay("BBCA")
    tf, res, _ = _analyze_daily(bars, td)
    assert len(res.trend_by_bar) == len(tf)
    for i in range(0, len(tf), 7):
        known = [s for s in res.swings if s.confirmed_date <= tf[i].closed_on]
        assert res.trend_by_bar[i] == trend_from_swings(known)
    assert res.trend == res.trend_by_bar[-1] == trend_from_swings(res.swings)
    assert list(res.events) == sorted(res.events, key=lambda e: e.broken_on)
    assert {s.confirmed_date <= tf[-1].closed_on for s in res.swings} == {True}


def test_structure_empty_inputs() -> None:
    """STRUCT-04: no bars and no pivots return the empty insufficient_data result."""
    assert analyze_structure([], [], []) == StructureResult((), "insufficient_data", (), ())


# ---------------------------------------------------------------------------------------------
# Task 3: walk-forward on real fixtures, mutants, formed_on guard
# ---------------------------------------------------------------------------------------------
DEEP_STEP = 25  # decimation of the 250 walk-forward dates for the ~5y deep fixtures


def _real_structure(
    tf: Timeframe, bars: Sequence[AdjustedBar], d: dt.date, td: Sequence[dt.date]
) -> StructureResult:
    tf_bars = to_timeframe(bars, timeframe=tf, as_of=d, trading_days=td)
    pv = pivots_from_bars(bars, timeframe=tf, as_of=d, trading_days=td)
    ind = compute_tf_indicators(tf_bars, trading_days=[x for x in td if x <= d])
    return analyze_structure(tf_bars, pv, ind.atr14)


def swings_fn(
    tf: Timeframe,
) -> Callable[[Sequence[AdjustedBar], dt.date, Sequence[dt.date]], list[LabeledSwing]]:
    def fn(bars: Sequence[AdjustedBar], d: dt.date, td: Sequence[dt.date]) -> list[LabeledSwing]:
        return list(_real_structure(tf, bars, d, td).swings)

    return fn


def events_fn(
    tf: Timeframe,
) -> Callable[[Sequence[AdjustedBar], dt.date, Sequence[dt.date]], list[StructureEvent]]:
    def fn(bars: Sequence[AdjustedBar], d: dt.date, td: Sequence[dt.date]) -> list[StructureEvent]:
        return list(_real_structure(tf, bars, d, td).events)

    return fn


def trend_fn(
    tf: Timeframe,
) -> Callable[
    [Sequence[AdjustedBar], dt.date, Sequence[dt.date]],
    tuple[Trend, tuple[LabeledSwing, ...], tuple[StructureEvent, ...]],
]:
    def fn(
        bars: Sequence[AdjustedBar], d: dt.date, td: Sequence[dt.date]
    ) -> tuple[Trend, tuple[LabeledSwing, ...], tuple[StructureEvent, ...]]:
        r = _real_structure(tf, bars, d, td)
        return r.trend, r.swings[-6:], r.events[-3:]

    return fn


def _check_all(
    bars: Sequence[AdjustedBar], td: Sequence[dt.date], dates: Sequence[dt.date], tf: Timeframe
) -> tuple[int, int, int]:
    """Run the three harness checks; return (swings, BOS count, CHoCH count) over full history."""
    assert_events_walk_forward(
        swings_fn(tf), bars, td, dates, known_on=lambda s: s.confirmed_date
    )
    assert_events_walk_forward(events_fn(tf), bars, td, dates, known_on=lambda e: e.broken_on)
    assert_future_invariant(trend_fn(tf), bars, td, dates, perturb=spike_future)
    assert_future_invariant(trend_fn(tf), bars, td, dates, perturb=crash_future)
    full = _real_structure(tf, bars, bars[-1].ts, td)
    return (
        len(full.swings),
        sum(e.type == "BOS" for e in full.events),
        sum(e.type == "CHoCH" for e in full.events),
    )


@pytest.mark.parametrize("tf", TIMEFRAMES)
@pytest.mark.parametrize("ticker", TICKERS)
def test_structure_walk_forward_replay(ticker: str, tf: Timeframe) -> None:
    """STRUCT-04 / BOS-01 / CHOCH-01: swings and events are walk-forward safe, trend invariant."""
    bars, td = _replay(ticker)
    _check_all(bars, td, walk_forward_dates(bars), tf)


@pytest.mark.parametrize("path", deep_fixture_paths(), ids=lambda p: p.stem)
def test_structure_walk_forward_deep(path: Path) -> None:
    """STRUCT-04: the same three checks on the ~5y deep fixtures; non-vacuity on BBCA/BBRI."""
    ticker, bars, td = load_deep_fixture(path)
    dates = decimate(walk_forward_dates(bars), step=DEEP_STEP)
    assert len(dates) >= 10
    for tf in TIMEFRAMES:
        n_swings, n_bos, n_choch = _check_all(bars, td, dates, tf)
        print(f"STRUCTURE-COUNTS {ticker} {tf}: swings={n_swings} BOS={n_bos} CHoCH={n_choch}")
        if tf == "daily" and ticker in ("BBCA", "BBRI"):
            assert n_swings >= 10
            assert n_bos >= 1


def _instant_confirmation_structure_fn(
    tf: Timeframe,
) -> Callable[[Sequence[AdjustedBar], dt.date, Sequence[dt.date]], StructureResult]:
    """Mutant (Pattern 6): pivots from ALL passed bars, confirmed the moment they form."""

    def fn(bars: Sequence[AdjustedBar], d: dt.date, td: Sequence[dt.date]) -> StructureResult:
        tf_bars = to_timeframe(bars, timeframe=tf, as_of=d, trading_days=td)
        closed_on = {b.ts: b.closed_on for b in tf_bars}
        everything = pivots_from_bars(bars, timeframe=tf, as_of=bars[-1].ts, trading_days=td)
        leaked = [
            dataclasses.replace(p, confirmed_date=closed_on[p.formation_date])
            for p in everything
            if p.formation_date in closed_on
        ]
        ind = compute_tf_indicators(tf_bars, trading_days=[x for x in td if x <= d])
        return analyze_structure(tf_bars, leaked, ind.atr14)

    return fn


def _final_pivot_list_bos_fn(
    tf: Timeframe,
) -> Callable[[Sequence[AdjustedBar], dt.date, Sequence[dt.date]], list[StructureEvent]]:
    """Mutant (Pitfall 1): every final swing treated as known from the first bar."""

    def fn(bars: Sequence[AdjustedBar], d: dt.date, td: Sequence[dt.date]) -> list[StructureEvent]:
        tf_bars = to_timeframe(bars, timeframe=tf, as_of=d, trading_days=td)
        pv = pivots_from_bars(bars, timeframe=tf, as_of=d, trading_days=td)
        if not tf_bars:
            return []
        known = [dataclasses.replace(p, confirmed_date=tf_bars[0].closed_on) for p in pv]
        ind = compute_tf_indicators(tf_bars, trading_days=[x for x in td if x <= d])
        return list(analyze_structure(tf_bars, known, ind.atr14).events)

    return fn


@pytest.mark.parametrize("tf", ["daily", "weekly"])
def test_mutant_instant_confirmation_fails_future_invariance(tf: Timeframe) -> None:
    """T-21-13: structure fed unconfirmed pivots depends on the future and is rejected."""
    bars, td = _replay("BBCA")
    dates = walk_forward_dates(bars)

    def trend(
        b: Sequence[AdjustedBar], d: dt.date, t: Sequence[dt.date]
    ) -> tuple[Trend, tuple[LabeledSwing, ...], tuple[StructureEvent, ...]]:
        r = _instant_confirmation_structure_fn(tf)(b, d, t)
        return r.trend, r.swings[-6:], r.events[-3:]

    assert_future_invariant(trend_fn(tf), bars, td, dates, perturb=spike_future)  # control
    with pytest.raises(WalkForwardViolation):
        assert_future_invariant(trend, bars, td, dates, perturb=spike_future)


def test_mutant_final_pivot_list_bos_fails_events_walk_forward() -> None:
    """T-21-12: BOS computed against the final pivot list repaints and is rejected."""
    bars, td = _replay("BBCA")
    dates = walk_forward_dates(bars)
    assert_events_walk_forward(
        events_fn("daily"), bars, td, dates, known_on=lambda e: e.broken_on
    )  # control
    with pytest.raises(WalkForwardViolation):
        assert_events_walk_forward(
            _final_pivot_list_bos_fn("daily"), bars, td, dates, known_on=lambda e: e.broken_on
        )


def test_formed_on_never_compared() -> None:
    """T-21-14: no engine/ta module (except types.py) compares formed_on, so no as-of alias."""
    ta_dir = Path(__file__).resolve().parents[1] / "ta"
    pattern = re.compile(
        r"formed_on\s*(<=|>=|<|>|==)|(<=|>=|<|>|==)\s*[\w.\[\]]*formed_on"
    )
    offenders = [
        p.name
        for p in sorted(ta_dir.glob("*.py"))
        if p.name != "types.py" and pattern.search(p.read_text(encoding="utf-8"))
    ]
    assert offenders == []


def test_structure_tests_are_not_integration_marked() -> None:
    """A mark.integration decorator would drop these tests from the CI tests job."""
    source = Path(__file__).read_text(encoding="utf-8")
    names = re.findall(r"^def (test_\w+)\(", source, flags=re.MULTILINE)
    assert names
    for name in names:
        index = source.index(f"def {name}(")
        preceding = source[:index].rsplit("\n\n", 1)[-1]
        assert "mark.integration" not in preceding, f"{name} must run in CI"
