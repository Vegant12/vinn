"""Phase 23 TA-15 volume confirmation. Hermetic."""
from __future__ import annotations

import dataclasses
import datetime as dt
import functools
from collections.abc import Sequence
from decimal import Decimal
from pathlib import Path

import pytest

from engine.compute.adjust import AdjustedBar
from engine.ta import confirm_params as cp
from engine.ta import params
from engine.ta.breakouts import detect_breakouts
from engine.ta.indicators import TimeframeIndicators, compute_tf_indicators
from engine.ta.levels import level_context
from engine.ta.momentum import TimeframeMomentum, compute_tf_momentum
from engine.ta.patterns import PatternAnalysis, pattern_analysis
from engine.ta.pivots import confirmed_as_of, detect_pivots
from engine.ta.structure import StructureResult, analyze_structure
from engine.ta.timeframes import to_timeframe
from engine.ta.types import (
    BreakoutEvent,
    PatternCandidate,
    PatternEvent,
    PatternFamily,
    PatternPoint,
    PatternRecord,
    PatternSet,
    Timeframe,
    TimeframeBar,
    VolumeSet,
)
from engine.ta.volume import (
    breakout_volume,
    pattern_volume,
    trend_volume,
    volume_climaxes,
    volume_contractions,
    volume_evidence,
    volume_quality,
)
from engine.tests.ta_fixtures import (
    breakout_series,
    declining_volumes,
    deep_fixture_paths,
    flat_bars,
    load_deep_fixture,
    load_replay_bars,
    load_replay_trading_days,
    path_bars,
    spike_volumes,
)
from engine.tests.walk_forward import (
    assert_future_invariant,
    crash_future,
    decimate,
    spike_future,
    walk_forward_dates,
)

D = Decimal
Tier = tuple[
    list[TimeframeBar],
    TimeframeIndicators,
    TimeframeMomentum,
    StructureResult,
    list[BreakoutEvent],
    PatternAnalysis,
]
STRONG_VOL = [1000, 1000, 3000, 1000, 1000, 1000]


def _tier(
    bars: Sequence[AdjustedBar],
    days: Sequence[dt.date],
    tf: Timeframe = "daily",
    as_of: dt.date | None = None,
) -> Tier:
    last = as_of or bars[-1].ts
    tfb = to_timeframe(bars, timeframe=tf, as_of=last, trading_days=days)
    pv = confirmed_as_of(detect_pivots(tfb), last)
    ind = compute_tf_indicators(tfb, trading_days=days)
    mom = compute_tf_momentum(tfb)
    st = analyze_structure(tfb, pv, ind.atr14)
    events = detect_breakouts(level_context(tfb, pv, ind), st)
    analysis = pattern_analysis(tfb, pv, ind, st.trend_by_bar, timeframe=tf)
    return tfb, ind, mom, st, events, analysis


def _breakouts(tail: Sequence[int], vols: Sequence[int] | None = None, *, mirror: bool = False):  # type: ignore[no-untyped-def]
    bars, days = breakout_series(tail, vols, mirror=mirror)
    tfb, _ind, mom, _st, events, _a = _tier(bars, days)
    return tfb, mom, events


@functools.cache
def _replay() -> tuple[list[AdjustedBar], list[dt.date]]:
    return load_replay_bars("BBCA"), load_replay_trading_days()


# ----------------------------------------------------------------------------------------- VOL-01


def test_vol01_quality_ladder() -> None:
    """VOL-01: strong / adequate / weak / unavailable from the shared thresholds."""
    assert volume_quality(None) == "unavailable"
    assert volume_quality(D("2.0")) == "strong"
    assert volume_quality(D("1.5")) == "adequate"
    assert volume_quality(D("1.49")) == "weak"


def test_vol01_reads_thresholds_at_call_time(monkeypatch: pytest.MonkeyPatch) -> None:
    """VOL-01: the ladder reads params at call time, no copied constant."""
    assert volume_quality(D("1.3")) == "weak"
    monkeypatch.setattr(params, "BREAKOUT_VOL_RATIO_MIN", D("1.2"))
    assert volume_quality(D("1.3")) == "adequate"


# ----------------------------------------------------------------------------------------- VOL-02


def test_vol02_confirmed_breakout() -> None:
    """VOL-02: a Tier 1 confirmed breakout reports price and volume confirmed."""
    tfb, mom, events = _breakouts([100, 100, 120, 120, 120, 120], STRONG_VOL)
    (bv,) = breakout_volume(tfb, mom, events)
    assert bv.tier1_status == "confirmed"
    assert bv.volume_confirmed is True and bv.price_confirmed is True
    assert bv.quality in ("strong", "adequate")
    assert bv.vol_ratio == bv.trigger.vol_ratio


def test_vol02_weak_volume_breakout() -> None:
    """VOL-02: price confirmed, volume not (the operator's example shape)."""
    tfb, mom, events = _breakouts([100, 100, 120, 120, 120, 120])
    (bv,) = breakout_volume(tfb, mom, events)
    assert bv.tier1_status == "weak"
    assert bv.price_confirmed is True and bv.volume_confirmed is False
    assert bv.quality == "weak"


def test_vol02_developing_and_failed() -> None:
    """VOL-02: developing -> price_confirmed None; failed -> False."""
    tfb, mom, events = _breakouts([100, 100, 120])
    (dev,) = breakout_volume(tfb, mom, events)
    assert dev.tier1_status == "developing" and dev.price_confirmed is None
    tfb, mom, events = _breakouts([100, 100, 120, 108])
    (fail,) = [b for b in breakout_volume(tfb, mom, events) if b.trigger.direction == "breakout"]
    assert fail.tier1_status == "failed" and fail.price_confirmed is False


def test_vol02_obv_agreement(monkeypatch: pytest.MonkeyPatch) -> None:
    """VOL-02: OBV agrees with a breakout that lifted OBV; disagrees for a breakdown with rising
    OBV; None when the window starts before bar 0."""
    tfb, mom, events = _breakouts([100, 100, 120, 120, 120, 120], STRONG_VOL)
    (up,) = breakout_volume(tfb, mom, events)
    assert up.obv_agrees is True
    tfb, mom, events = _breakouts([100, 100, 80, 80, 80, 80], STRONG_VOL, mirror=True)
    (down,) = breakout_volume(tfb, mom, events)
    assert down.trigger.direction == "breakdown" and down.obv_agrees is True
    rising = dataclasses.replace(mom, obv=tuple(range(len(tfb))))
    (bad,) = breakout_volume(tfb, rising, events)
    assert bad.obv_agrees is False
    monkeypatch.setattr(cp, "VOL_OBV_BARS_DAILY", 1000)
    (none,) = breakout_volume(tfb, mom, events)
    assert none.obv_agrees is None


def test_vol02_misaligned_raises() -> None:
    """VOL-02: misaligned OBV is a ValueError."""
    tfb, mom, events = _breakouts([100, 100, 120])
    short = dataclasses.replace(mom, obv=mom.obv[:-1])
    with pytest.raises(ValueError):
        breakout_volume(tfb, short, events)


@pytest.mark.parametrize("path", deep_fixture_paths(), ids=lambda p: p.name)
@pytest.mark.parametrize("tf", ["daily", "weekly"])
def test_vol02_tier1_confirmed_never_weak(path: Path, tf: Timeframe) -> None:
    """VOL-02: Pitfall 5, a Tier 1 confirmed breakout is never reported with weak volume."""
    _t, bars, days = load_deep_fixture(path)
    tfb, _ind, mom, _st, events, _a = _tier(bars, days, tf)
    for bv in breakout_volume(tfb, mom, events):
        if bv.tier1_status == "confirmed":
            assert bv.quality in ("strong", "adequate"), bv


# ----------------------------------------------------------------------------------------- VOL-03


def _fake_event(
    tfb: Sequence[TimeframeBar], family: PatternFamily, status: str, anchor_idx: int,
    confirmed_on: dt.date | None = None,
) -> PatternEvent:
    cand = PatternCandidate(
        timeframe="daily", family=family, textbook_bias="neutral",
        anchors=(PatternPoint("peak_1", tfb[anchor_idx].closed_on, anchor_idx, D(100)),),
        lines=(), level_specs=(), created_on=tfb[anchor_idx].closed_on,
        created_index=anchor_idx, reference_atr=D(1), height=D(1), static_points=(),
    )
    return PatternEvent(
        candidate=cand, status=status,  # type: ignore[arg-type]
        confirmed_on=confirmed_on, confirmed_side="upper" if confirmed_on else None,
        invalidated_on=None, levels=(), confidence_points=(), confidence="low",
        confidence_ceiling="high", ceiling_applied=False,
    )


def _with_events(
    analysis: PatternAnalysis, records: Sequence[PatternRecord]
) -> PatternAnalysis:
    return dataclasses.replace(
        analysis,
        records=tuple(records),
        pattern_set=PatternSet(tuple(r.event for r in records), (), 0, 0),
    )


def test_vol03_pattern_confirmation_volume() -> None:
    """VOL-03: volume at the confirmation bar; developing patterns produce none."""
    bars, days = breakout_series([100] * 5, spike_volumes(5, at=[2], base=1000, spike=5000))
    tfb, ind, _mom, _st, _ev, analysis = _tier(bars, days)
    j = len(tfb) - 3
    conf = _fake_event(tfb, "double_top", "confirmed", 5, tfb[j].closed_on)
    dev = _fake_event(tfb, "bull_flag", "developing", 5)
    a = _with_events(
        analysis,
        [PatternRecord(conf, j, None, None, None), PatternRecord(dev, None, None, None, None)],
    )
    (pv,) = pattern_volume(tfb, ind, a)
    assert pv.family == "double_top" and pv.confirmed_on == tfb[j].closed_on
    assert pv.vol_ratio == ind.vol_ratio[j]
    assert pv.quality == volume_quality(ind.vol_ratio[j])
    unreported = dataclasses.replace(a, pattern_set=PatternSet((), (), 0, 0))
    assert pattern_volume(tfb, ind, unreported) == ()


@pytest.mark.parametrize("path", deep_fixture_paths(), ids=lambda p: p.name)
def test_vol03_matches_tier2_input_on_deep_fixtures(path: Path) -> None:
    """VOL-03: every PatternVolume equals the CONF-08 input at the confirmation bar."""
    _t, bars, days = load_deep_fixture(path)
    tfb, ind, _mom, _st, _ev, analysis = _tier(bars, days)
    reported = set(analysis.pattern_set.events)
    out = pattern_volume(tfb, ind, analysis)
    expected = [
        r for r in analysis.records if r.event in reported and r.confirmed_index is not None
    ]
    assert len(out) == len(expected)
    for pv, r in zip(out, expected, strict=True):
        assert r.confirmed_index is not None
        assert pv.vol_ratio == ind.vol_ratio[r.confirmed_index]
        assert pv.confirmed_on == tfb[r.confirmed_index].closed_on


# ----------------------------------------------------------------------------------------- VOL-04

_PTS = [100, 110, 104, 120, 113, 130, 122, 140, 133, 150]
_LEGS = [22, 7, 8, 7, 8, 7, 8, 7, 8]


def _stair(up: int, down: int) -> tuple[list[AdjustedBar], list[dt.date]]:
    vols = [1000]
    for k, leg in enumerate(_LEGS):
        vols += [up if _PTS[k + 1] > _PTS[k] else down] * leg
    return path_bars(_PTS, _LEGS, volumes=vols)


def test_vol04_trend_volume_labels() -> None:
    """VOL-04: volume supports a trend that rallies on volume; diverges when pullbacks carry it."""
    bars, days = _stair(3000, 500)
    tfb, ind, mom, st, *_ = _tier(bars, days)
    tv = trend_volume(tfb, ind, mom, st)
    assert tv is not None and tv.trend == "bullish"
    assert tv.obv_agrees is True and tv.label == "volume_supports_trend"
    assert tv.with_trend_vol_ratio is not None and tv.against_trend_vol_ratio is not None
    assert tv.with_trend_vol_ratio > tv.against_trend_vol_ratio
    assert tv.with_trend_vol_ratio == tv.with_trend_vol_ratio.quantize(D("0.01"))
    bars, days = _stair(500, 3000)
    tfb, ind, mom, st, *_ = _tier(bars, days)
    tv = trend_volume(tfb, ind, mom, st)
    assert tv is not None and tv.obv_agrees is False
    assert tv.label == "volume_diverges_from_trend"


def test_vol04_unavailable_and_sideways() -> None:
    """VOL-04: sideways -> None; too few bars or no against-trend bar -> unavailable."""
    bars, days = _stair(3000, 500)
    tfb, ind, mom, st, *_ = _tier(bars, days)
    assert trend_volume(tfb, ind, mom, dataclasses.replace(st, trend="sideways")) is None
    assert trend_volume(tfb, ind, mom, dataclasses.replace(st, trend="insufficient_data")) is None
    n = cp.TREND_VOLUME_BARS_DAILY
    short_tf = tfb[:n]
    short = trend_volume(
        short_tf,
        dataclasses.replace(ind, vol_ratio=ind.vol_ratio[:n]),
        dataclasses.replace(mom, obv=mom.obv[:n]),
        st,
    )
    assert short is not None and short.label == "unavailable"
    # monotonic rise: every window bar is with-trend, no against-trend bar
    rise_bars, rise_days = path_bars([100, 200], [60])
    rtf, rind, rmom, rst, *_ = _tier(rise_bars, rise_days)
    rv = trend_volume(rtf, rind, rmom, dataclasses.replace(rst, trend="bullish"))
    assert rv is not None and rv.label == "unavailable"


# ----------------------------------------------------------------------------------------- VOL-05


def _stair_with_last(
    *, volume: int = 20000, high: int = 160, low: int = 148, close: int = 152, back: int = 0
) -> tuple[list[AdjustedBar], list[dt.date]]:
    bars, days = _stair(3000, 500)
    k = len(bars) - 1 - back
    spike = dataclasses.replace(
        bars[k], high=D(high), low=D(low), close=D(close), volume=volume, value=volume * close
    )
    return [*bars[:k], spike, *bars[k + 1 :]], days


def test_vol05_climax_positive_and_negatives() -> None:
    """VOL-05: a wide, heavy up-close in a bullish trend is a climax; look-alikes are not."""
    bars, days = _stair_with_last()
    tfb, ind, _m, st, *_ = _tier(bars, days)
    assert st.trend == "bullish"
    out = volume_climaxes(tfb, ind, st)
    assert out and out[-1].on == tfb[-1].closed_on and out[-1].trend == "bullish"
    assert out[-1].vol_ratio >= cp.EXHAUST_VOL_RATIO_MIN
    assert out[-1].range_atr == out[-1].range_atr.quantize(D("0.01"))
    down = _stair_with_last(low=140, close=146)  # down-closing wide spike in a bullish trend
    t2, i2, _m2, s2, *_ = _tier(*down)
    assert all(c.on != t2[-1].closed_on for c in volume_climaxes(t2, i2, s2))
    low_vol = _stair_with_last(volume=2500)
    t3, i3, _m3, s3, *_ = _tier(*low_vol)
    assert all(c.on != t3[-1].closed_on for c in volume_climaxes(t3, i3, s3))
    narrow = _stair_with_last(high=153, low=151)
    t4, i4, _m4, s4, *_ = _tier(*narrow)
    assert all(c.on != t4[-1].closed_on for c in volume_climaxes(t4, i4, s4))


def test_vol05_old_spike_not_reported(monkeypatch: pytest.MonkeyPatch) -> None:
    """VOL-05: a spike older than VOL_REPORT_BARS bars is not reported."""
    bars, days = _stair_with_last(back=3)
    tfb, ind, _m, st, *_ = _tier(bars, days)
    spike_on = tfb[-4].closed_on
    assert any(c.on == spike_on for c in volume_climaxes(tfb, ind, st))
    monkeypatch.setattr(cp, "VOL_REPORT_BARS_DAILY", 2)
    assert all(c.on != spike_on for c in volume_climaxes(tfb, ind, st))


# ----------------------------------------------------------------------------------------- VOL-06


def _contraction_setup(vols: list[int]):  # type: ignore[no-untyped-def]
    n = len(vols)
    bars, days = path_bars([100, 130], [n - 1], volumes=vols)
    tfb, ind, mom, st, _ev, analysis = _tier(bars, days)
    start = n - 20
    ev = _fake_event(tfb, "symmetrical_triangle", "developing", start)
    return tfb, ind, st, _with_events(analysis, [PatternRecord(ev, None, None, None, None)]), start


def test_vol06_contraction_pattern_basis() -> None:
    """VOL-06: declining volume inside a developing triangle contracts; flat volume does not."""
    n = 60
    vols = declining_volumes(n, start=n - 20)
    tfb, ind, st, a, start = _contraction_setup(vols)
    (c,) = [x for x in volume_contractions(tfb, ind, st, a) if x.basis == "pattern"]
    assert c.family == "symmetrical_triangle" and c.start_on == tfb[start].closed_on
    assert c.window_bars == n - start
    assert c.contracting is True
    assert c.first_half_vol_ratio is not None and c.second_half_vol_ratio is not None
    assert c.second_half_vol_ratio <= c.first_half_vol_ratio
    tfb, ind, st, a, _s = _contraction_setup([1000] * n)
    (flat,) = [x for x in volume_contractions(tfb, ind, st, a) if x.basis == "pattern"]
    assert flat.contracting is False


def test_vol06_short_window_is_none() -> None:
    """VOL-06: a window shorter than 4 bars is None, not a verdict."""
    tfb, ind, st, a, _s = _contraction_setup(declining_volumes(60, start=40))
    short_ev = _fake_event(tfb, "pennant", "developing", len(tfb) - 3)
    a2 = _with_events(a, [PatternRecord(short_ev, None, None, None, None)])
    (c,) = volume_contractions(tfb, ind, st, a2)
    assert c.contracting is None and c.mean_vol_ratio is None


def test_vol06_contraction_sideways_basis() -> None:
    """VOL-06: a sideways trend yields one sideways_trend contraction over CONTRACTION_BARS."""
    n = 60
    bars, days = path_bars([100, 130], [n - 1], volumes=declining_volumes(n, start=n - 20))
    tfb, ind, _m, st, _e, analysis = _tier(bars, days)
    side = dataclasses.replace(st, trend="sideways")
    empty = _with_events(analysis, [])
    (c,) = volume_contractions(tfb, ind, side, empty)
    assert c.basis == "sideways_trend" and c.family is None
    assert c.window_bars == cp.CONTRACTION_BARS_DAILY
    assert c.contracting is True
    assert volume_contractions(tfb, ind, st, empty) == ()


def _vr(start: int, first: str, second: str) -> tuple[Decimal | None, ...]:
    return (None,) * start + (Decimal(first),) * 10 + (Decimal(second),) * 10


def test_vol06_contracting_uses_whole_window_mean(monkeypatch: pytest.MonkeyPatch) -> None:
    """VOL-06: contracting needs the whole-window mean at most CONTRACTION_VOL_RATIO_MAX and the second-half mean at most the first-half mean; a heavy first half is not contraction."""  # noqa: E501
    tfb, ind, st, a, start = _contraction_setup([1000] * 60)

    def pattern(first: str, second: str):  # type: ignore[no-untyped-def]
        ind2 = dataclasses.replace(ind, vol_ratio=_vr(start, first, second))
        return [x for x in volume_contractions(tfb, ind2, st, a) if x.basis == "pattern"]

    (heavy,) = pattern("1.6", "0.7")
    assert heavy.mean_vol_ratio == Decimal("1.15")
    assert heavy.first_half_vol_ratio == Decimal("1.6")
    assert heavy.second_half_vol_ratio == Decimal("0.7")
    assert heavy.contracting is False

    ind2 = dataclasses.replace(ind, vol_ratio=_vr(start, "1.6", "0.7"))
    side = dataclasses.replace(st, trend="sideways")
    (sw,) = volume_contractions(tfb, ind2, side, _with_events(a, []))
    assert sw.basis == "sideways_trend" and sw.contracting is False

    (edge,) = pattern("0.9", "0.7")
    assert edge.mean_vol_ratio == Decimal("0.8") == cp.CONTRACTION_VOL_RATIO_MAX
    assert edge.contracting is True

    (rising,) = pattern("0.6", "0.7")
    assert rising.contracting is False

    monkeypatch.setattr(cp, "CONTRACTION_VOL_RATIO_MAX", Decimal("1.2"))
    (relaxed,) = pattern("1.6", "0.7")
    assert relaxed.contracting is True


# ----------------------------------------------------------------------------------------- set


def test_volume_evidence_empty_and_weekly() -> None:
    """VOL-01: empty input -> empty set; weekly has no ADTV (D-23-05)."""
    bars, days = flat_bars(3)
    tfb, ind, mom, st, ev, a = _tier(bars, days)
    empty = volume_evidence([], TimeframeIndicators((), (), (), (), ()),
                            TimeframeMomentum((), (), (), (), ()),
                            StructureResult((), "insufficient_data", (), ()), [],
                            _with_events(a, []))
    assert empty == VolumeSet(None, None, (), (), None, (), ())
    rb, rd = _replay()
    tfb, ind, mom, st, ev, a = _tier(rb, rd, "weekly")
    weekly = volume_evidence(tfb, ind, mom, st, ev, a)
    assert weekly.adtv20_idr is None and weekly.vol_ratio == ind.vol_ratio[-1]
    tfb, ind, mom, st, ev, a = _tier(rb, rd, "daily")
    daily = volume_evidence(tfb, ind, mom, st, ev, a)
    assert daily.adtv20_idr is not None
    assert len(daily.breakouts) <= params.MAX_BREAKOUTS_REPORTED


def test_volume_nonvacuous_on_deep_fixtures() -> None:
    """VOL-02/04: breakouts and trend volume appear on the real deep fixtures."""
    n_break = n_trend = n_climax = n_contr = 0
    for path in deep_fixture_paths():
        _t, bars, days = load_deep_fixture(path)
        tfb, ind, mom, st, ev, a = _tier(bars, days)
        v = volume_evidence(tfb, ind, mom, st, ev, a)
        n_break += len(v.breakouts)
        n_trend += v.trend is not None
        n_climax += len(v.climaxes)
        n_contr += len(v.contractions)
    assert n_break >= 1 and n_trend >= 1, (n_break, n_trend, n_climax, n_contr)


def _evidence_fn(tf: Timeframe):  # type: ignore[no-untyped-def]
    def fn(bars: Sequence[AdjustedBar], as_of: dt.date, days: Sequence[dt.date]) -> VolumeSet:
        tfb, ind, mom, st, ev, a = _tier(bars, days, tf, as_of)
        return volume_evidence(tfb, ind, mom, st, ev, a)

    return fn


@pytest.mark.parametrize("tf", ["daily", "weekly"])
@pytest.mark.parametrize("perturb", [spike_future, crash_future], ids=["spike", "crash"])
def test_volume_future_invariant(tf: Timeframe, perturb) -> None:  # type: ignore[no-untyped-def]
    """VOL-01..06: evidence at d is identical whether later bars are absent or adversarial."""
    bars, days = _replay()
    dates = decimate(walk_forward_dates(bars), step=5)
    rep = assert_future_invariant(_evidence_fn(tf), bars, days, dates, perturb=perturb)
    assert rep.dates_with_future >= 1


@pytest.mark.parametrize("path", deep_fixture_paths(), ids=lambda p: p.name)
def test_volume_future_invariant_deep(path: Path) -> None:
    """VOL-01..06: future invariance on every deep fixture, daily, step 25."""
    _t, bars, days = load_deep_fixture(path)
    dates = decimate(walk_forward_dates(bars), step=25)
    for perturb in (spike_future, crash_future):
        assert_future_invariant(_evidence_fn("daily"), bars, days, dates, perturb=perturb)


def test_volume_tests_are_not_integration_marked() -> None:
    """Hermetic: this module carries no integration marker."""
    marker = "mark." + "integration"
    assert marker not in Path(__file__).read_text()
