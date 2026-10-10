"""Phase 23 TA-18 conflicts: named, never resolved. Hermetic."""
from __future__ import annotations

import dataclasses
import datetime as dt
from decimal import Decimal

import pytest

from engine.ta import confirm_params as cp
from engine.ta.conflicts import find_conflicts
from engine.ta.timeframes import to_timeframe
from engine.ta.types import (
    CONFLICT_NAMES,
    BreakoutDirection,
    BreakoutTrigger,
    BreakoutVolume,
    Conflict,
    ConflictName,
    DivergenceEvent,
    DivergenceFact,
    FailedBreakout,
    MomentumState,
    TimeframeBar,
    Trend,
    VolumeQuality,
    VolumeSet,
)
from engine.tests.ta_fixtures import flat_bars

D = Decimal
N = 40


def _tf_bars() -> list[TimeframeBar]:
    bars, days = flat_bars(N)
    return to_timeframe(bars, timeframe="daily", as_of=bars[-1].ts, trading_days=days)


TFB = _tf_bars()
LAST = TFB[-1].closed_on
RECENT = TFB[-3].closed_on
OLD = TFB[2].closed_on


def _momentum(**kw: object) -> MomentumState:
    base = MomentumState(D("50"), None, None, None, 0, 0, None, D("0"))
    return dataclasses.replace(base, **kw)  # type: ignore[arg-type]


def _volume(*breakouts: BreakoutVolume) -> VolumeSet:
    return VolumeSet(None, None, tuple(breakouts), (), None, (), ())


def _trigger(direction: BreakoutDirection, on: dt.date) -> BreakoutTrigger:
    return BreakoutTrigger(
        "daily", direction, on, D(99), D(101), (), D(101) if direction == "breakout" else D(99),
        D(100), None, None, "sideways",
    )


def _bv(
    direction: BreakoutDirection, on: dt.date, quality: VolumeQuality = "weak",
    status: str = "confirmed",
) -> BreakoutVolume:
    return BreakoutVolume(
        _trigger(direction, on), status, None, None, None, quality, None,  # type: ignore[arg-type]
    )


def _div(
    kind: str,
    indicator: str,
    detected: dt.date,
    status: str = "detected",
    gap: int = 10,
    live: bool | None = None,
) -> DivergenceEvent:
    fact = DivergenceFact(
        "daily", indicator, kind, TFB[5].closed_on, TFB[10].closed_on, 5, 10,  # type: ignore[arg-type]
        D(100), D(101), D(50), D(50) - gap, 5, detected,
    )
    resolved = None if status == "detected" else LAST
    trig = _trigger("breakout", LAST) if status == "confirmed" else None
    if live is None:
        live = status in ("detected", "confirmed")
    return DivergenceEvent(fact, status, resolved, None, trig, live)  # type: ignore[arg-type]


def _fail(move: str, on: dt.date) -> FailedBreakout:
    direction: BreakoutDirection = "breakout" if move == "failed_breakout" else "breakdown"
    return FailedBreakout(
        move, "within_follow_through", _trigger(direction, TFB[-8].closed_on), on, 5,  # type: ignore[arg-type]
        D(100), "bullish", None, None,
    )


def _run(
    trend: Trend = "sideways", momentum: MomentumState | None = None,
    volume: VolumeSet | None = None, divergences: tuple[DivergenceEvent, ...] = (),
    failures: tuple[FailedBreakout, ...] = (), timeframe: str = "daily",
) -> tuple[Conflict, ...]:
    return find_conflicts(
        TFB, trend, momentum or _momentum(), volume or _volume(), divergences, failures,
        timeframe=timeframe,  # type: ignore[arg-type]
    )


def _names(c: tuple[Conflict, ...]) -> list[str]:
    return [x.name for x in c]


def test_baseline_has_no_conflicts() -> None:
    """CFL-01: neutral inputs produce an empty tuple."""
    assert _run(trend="bullish") == ()
    assert _run(trend="bearish") == ()
    assert find_conflicts(
        [], "bullish", _momentum(), _volume(), (), (), timeframe="daily"
    ) == ()


@pytest.mark.parametrize("trend", ["sideways", "insufficient_data"])
def test_cfl02_non_directional_structure_has_no_structure_conflict(trend: Trend) -> None:
    """CFL-02: sideways / insufficient_data never yields a *_structure_* conflict."""
    out = _run(
        trend=trend,
        momentum=_momentum(
            hist_rising_bars=9, hist_falling_bars=9, rsi14_change=D(5), dist_to_sma200_pct=D(90)
        ),
        divergences=(_div("bearish", "rsi", RECENT), _div("bullish", "macd", RECENT)),
        failures=(_fail("failed_breakout", LAST), _fail("failed_breakdown", LAST)),
        volume=_volume(_bv("breakout", RECENT)),
    )
    assert not [n for n in _names(out) if "_structure_" in n]
    assert _names(out) == ["bullish_breakout_vs_weak_volume"]


@pytest.mark.parametrize(
    ("trend", "kind", "ind", "name"),
    [
        ("bullish", "bearish", "rsi", "bullish_structure_vs_bearish_rsi_divergence"),
        ("bullish", "bearish", "macd", "bullish_structure_vs_bearish_macd_divergence"),
        ("bearish", "bullish", "rsi", "bearish_structure_vs_bullish_rsi_divergence"),
        ("bearish", "bullish", "macd", "bearish_structure_vs_bullish_macd_divergence"),
    ],
)
def test_cfl03_divergence_against_structure(trend: Trend, kind: str, ind: str, name: str) -> None:
    """CFL-03: structure vs opposing live divergence; invalidated/expired/not-live do not count."""
    for status in ("detected", "confirmed"):
        out = _run(trend=trend, divergences=(_div(kind, ind, OLD, status),))
        assert _names(out) == [name] and out[0].evidence_on == (OLD,)
    for status in ("invalidated", "expired"):
        assert _run(trend=trend, divergences=(_div(kind, ind, OLD, status),)) == ()
    other = "bullish" if kind == "bearish" else "bearish"
    assert _run(trend=trend, divergences=(_div(other, ind, OLD),)) == ()
    stale = _run(trend=trend, divergences=(_div(kind, ind, OLD, "confirmed", live=False),))
    assert stale == ()
    fresh = _run(trend=trend, divergences=(_div(kind, ind, OLD, "confirmed", live=True),))
    assert _names(fresh) == [name]


def test_cfl04_weak_volume_breakout_and_breakdown() -> None:
    """CFL-04: recent non-failed weak breakout/breakdown, independent of trend."""
    out = _run(trend="bearish", volume=_volume(_bv("breakout", RECENT)))
    assert _names(out) == ["bullish_breakout_vs_weak_volume"]
    assert out[0].evidence_on == (RECENT,)
    out = _run(volume=_volume(_bv("breakdown", RECENT, status="weak")))
    assert _names(out) == ["bearish_breakdown_vs_weak_volume"]
    assert _run(volume=_volume(_bv("breakout", RECENT, quality="adequate"))) == ()
    assert _run(volume=_volume(_bv("breakout", RECENT, status="failed"))) == ()
    assert _run(volume=_volume(_bv("breakout", OLD))) == ()


def test_cfl05_failed_move_same_side_as_structure() -> None:
    """CFL-05: failed breakout vs bullish, failed breakdown vs bearish, recent only."""
    out = _run(trend="bullish", failures=(_fail("failed_breakout", RECENT),))
    assert _names(out) == ["bullish_structure_vs_failed_breakout"]
    assert _run(trend="bullish", failures=(_fail("failed_breakdown", RECENT),)) == ()
    out = _run(trend="bearish", failures=(_fail("failed_breakdown", RECENT),))
    assert _names(out) == ["bearish_structure_vs_failed_breakdown"]
    assert _run(trend="bearish", failures=(_fail("failed_breakout", RECENT),)) == ()
    assert _run(trend="bullish", failures=(_fail("failed_breakout", OLD),)) == ()


def test_cfl06_extension_threshold_and_timeframe(monkeypatch: pytest.MonkeyPatch) -> None:
    """CFL-06: daily extension from SMA200, inclusive at the threshold."""
    pct = cp.EXTENSION_SMA200_PCT
    out = _run(trend="bullish", momentum=_momentum(dist_to_sma200_pct=pct))
    assert _names(out) == ["bullish_structure_vs_extended_above_sma200"]
    assert out[0].evidence_on == (LAST,)
    assert _run(trend="bullish", momentum=_momentum(dist_to_sma200_pct=pct - D("0.01"))) == ()
    out = _run(trend="bearish", momentum=_momentum(dist_to_sma200_pct=-pct))
    assert _names(out) == ["bearish_structure_vs_extended_below_sma200"]
    assert _run(trend="bearish", momentum=_momentum(dist_to_sma200_pct=-pct + D("0.01"))) == ()
    for tf in ("weekly", "monthly"):
        assert _run(trend="bullish", momentum=_momentum(dist_to_sma200_pct=pct), timeframe=tf) == ()
    monkeypatch.setattr(cp, "EXTENSION_SMA200_PCT", D("10"))
    assert _run(trend="bullish", momentum=_momentum(dist_to_sma200_pct=D("12"))) != ()


def test_cfl07_momentum_against_structure() -> None:
    """CFL-07: improving momentum vs bearish; deteriorating vs bullish."""
    n = cp.MOMENTUM_SLOPE_BARS_DAILY
    out = _run(trend="bearish", momentum=_momentum(hist_rising_bars=n, rsi14_change=D(1)))
    assert _names(out) == ["bearish_structure_vs_improving_momentum"]
    assert _run(trend="bearish", momentum=_momentum(hist_rising_bars=n, rsi14_change=None)) == ()
    assert _run(trend="bearish", momentum=_momentum(hist_rising_bars=n, rsi14_change=D(0))) == ()
    short = _momentum(hist_rising_bars=n - 1, rsi14_change=D(1))
    assert _run(trend="bearish", momentum=short) == ()
    out = _run(trend="bullish", momentum=_momentum(hist_falling_bars=n, rsi14_change=D(-1)))
    assert _names(out) == ["bullish_structure_vs_deteriorating_momentum"]
    assert _run(trend="bullish", momentum=_momentum(hist_falling_bars=n, rsi14_change=D(0))) == ()


def test_cfl01_vocabulary_order_once_per_name_magnitude_independent() -> None:
    """CFL-01: vocabulary order; one entry per name; magnitudes never reorder."""
    mom = _momentum(hist_falling_bars=9, rsi14_change=D(-4), dist_to_sma200_pct=D(80))
    divs_a = (_div("bearish", "macd", OLD, gap=40), _div("bearish", "rsi", RECENT, gap=3))
    divs_b = tuple(reversed(divs_a))
    fails = (_fail("failed_breakout", RECENT),)
    a = _run(trend="bullish", momentum=mom, divergences=divs_a, failures=fails,
             volume=_volume(_bv("breakout", RECENT)))
    b = _run(trend="bullish", momentum=mom, divergences=divs_b, failures=fails,
             volume=_volume(_bv("breakout", RECENT)))
    assert a == b and isinstance(a, tuple)
    names = _names(a)
    assert names == sorted(names, key=CONFLICT_NAMES.index)
    assert len(names) == len(set(names)) == 6
    pair = (_div("bearish", "rsi", RECENT), _div("bearish", "rsi", OLD))
    two = _run(trend="bullish", divergences=pair)
    assert len(two) == 1 and two[0].evidence_on == (OLD, RECENT)


def test_cfl08_evidence_is_non_empty_and_ascending() -> None:
    """CFL-08: evidence_on non-empty and ascending; the type itself enforces it."""
    pair = (_div("bearish", "rsi", RECENT), _div("bearish", "rsi", OLD))
    out = _run(trend="bullish", divergences=pair)
    for c in out:
        assert c.evidence_on and list(c.evidence_on) == sorted(c.evidence_on)
    with pytest.raises(ValueError, match="CFL-08"):
        Conflict("bullish_breakout_vs_weak_volume", "daily", ())
    with pytest.raises(ValueError, match="CFL-08"):
        Conflict("bullish_breakout_vs_weak_volume", "daily", (LAST, OLD))


def test_recent_window_reads_param_at_call_time(monkeypatch: pytest.MonkeyPatch) -> None:
    """CFL-04: CONFLICT_RECENT_BARS is read at call time."""
    vol = _volume(_bv("breakout", RECENT))
    assert _run(volume=vol) != ()
    monkeypatch.setattr(cp, "CONFLICT_RECENT_BARS_DAILY", 1)
    assert _run(volume=vol) == ()


_CASES: dict[str, dict[str, object]] = {
    "bullish_structure_vs_bearish_rsi_divergence": dict(
        trend="bullish", divergences=(_div("bearish", "rsi", OLD),)),
    "bullish_structure_vs_bearish_macd_divergence": dict(
        trend="bullish", divergences=(_div("bearish", "macd", OLD),)),
    "bearish_structure_vs_bullish_rsi_divergence": dict(
        trend="bearish", divergences=(_div("bullish", "rsi", OLD),)),
    "bearish_structure_vs_bullish_macd_divergence": dict(
        trend="bearish", divergences=(_div("bullish", "macd", OLD),)),
    "bullish_breakout_vs_weak_volume": dict(volume=_volume(_bv("breakout", RECENT))),
    "bearish_breakdown_vs_weak_volume": dict(volume=_volume(_bv("breakdown", RECENT))),
    "bullish_structure_vs_failed_breakout": dict(
        trend="bullish", failures=(_fail("failed_breakout", RECENT),)),
    "bearish_structure_vs_failed_breakdown": dict(
        trend="bearish", failures=(_fail("failed_breakdown", RECENT),)),
    "bullish_structure_vs_extended_above_sma200": dict(
        trend="bullish", momentum=_momentum(dist_to_sma200_pct=D(30))),
    "bearish_structure_vs_extended_below_sma200": dict(
        trend="bearish", momentum=_momentum(dist_to_sma200_pct=D(-30))),
    "bearish_structure_vs_improving_momentum": dict(
        trend="bearish", momentum=_momentum(hist_rising_bars=5, rsi14_change=D(2))),
    "bullish_structure_vs_deteriorating_momentum": dict(
        trend="bullish", momentum=_momentum(hist_falling_bars=5, rsi14_change=D(-2))),
}


@pytest.mark.parametrize("name", CONFLICT_NAMES)
def test_every_conflict_name_is_reachable(name: ConflictName) -> None:
    """CFL-01: each of the 12 names fires on its input and on no other."""
    assert set(_CASES) == set(CONFLICT_NAMES)
    out = _run(**_CASES[name])  # type: ignore[arg-type]
    assert _names(out) == [name]
