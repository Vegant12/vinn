"""Tests for engine/ta/breakouts.py (TA-05, BRK-01..BRK-08). Hermetic, no database."""
from __future__ import annotations

import dataclasses
import datetime as dt
import functools
from collections import Counter
from collections.abc import Callable, Sequence
from decimal import Decimal
from pathlib import Path

import pytest

from engine.compute.adjust import AdjustedBar
from engine.ta.breakouts import _classify, broken_edges, detect_breakouts, detect_triggers
from engine.ta.indicators import compute_tf_indicators
from engine.ta.levels import LevelContext, level_context, zone_bands
from engine.ta.pivots import pivots_from_bars
from engine.ta.structure import StructureResult, analyze_structure
from engine.ta.timeframes import to_timeframe
from engine.ta.types import BreakoutEvent, BreakoutTrigger, Timeframe
from engine.tests.ta_fixtures import (
    deep_fixture_paths,
    flat_bars,
    load_deep_fixture,
    load_replay_bars,
    load_replay_trading_days,
    synthetic_bars,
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

D = Decimal
Bars = tuple[list[AdjustedBar], list[dt.date]]


def _ctx_for(
    bars: Sequence[AdjustedBar], td: Sequence[dt.date]
) -> tuple[LevelContext, StructureResult]:
    d = bars[-1].ts
    tfb = to_timeframe(bars, timeframe="daily", as_of=d, trading_days=td)
    pv = pivots_from_bars(bars, timeframe="daily", as_of=d, trading_days=td)
    ind = compute_tf_indicators(tfb, trading_days=td)
    return level_context(tfb, pv, ind), analyze_structure(tfb, pv, ind.atr14)


def _series(
    tail_closes: Sequence[int],
    tail_vols: Sequence[int] | None = None,
    *,
    pre: int = 25,
    mirror: bool = False,
) -> Bars:
    """Range 100 +-1 with one pivot at 110 (or 90 when mirror) on bar 5, then explicit closes."""
    closes = [D(100)] * pre
    highs = [c + 1 for c in closes]
    lows = [c - 1 for c in closes]
    if mirror:
        closes[5], lows[5] = D(91), D(90)
    else:
        closes[5], highs[5] = D(109), D(110)
    for c in tail_closes:
        closes.append(D(c))
        highs.append(D(c) + 1)
        lows.append(D(c) - 1)
    vols = [1000] * pre + list(tail_vols if tail_vols is not None else [1000] * len(tail_closes))
    return synthetic_bars(highs, lows, closes=closes, volumes=vols)


def _first(
    tail: Sequence[int], vols: Sequence[int] | None = None, *, mirror: bool = False
) -> tuple[LevelContext, StructureResult, list[tuple[int, BreakoutTrigger]]]:
    bars, td = _series(tail, vols, mirror=mirror)
    ctx, st = _ctx_for(bars, td)
    return ctx, st, detect_triggers(ctx, st)


def test_brk01_breakout_uses_zone_through_previous_bar() -> None:
    """BRK-01: first close above price_high after a prior close at or below it."""
    ctx, _st, trig = _first([100, 100, 120])
    brk = [(i, t) for i, t in trig if t.direction == "breakout"]
    assert len(brk) == 1
    i, t = brk[0]
    band = next(b for b in zone_bands(ctx, end_index=i - 1) if b.price_high == t.edge)
    assert (t.zone_low, t.zone_high, t.edge) == (band.price_low, band.price_high, band.price_high)
    assert t.trigger_date == ctx.tf_bars[i].closed_on


def test_brk01_no_trigger_when_close_stays_inside_or_refire() -> None:
    """BRK-01: a high above the band without a close above it triggers nothing; no re-trigger."""
    _c, _s, trig = _first([100, 100, 100])
    assert [t for _i, t in trig if t.direction == "breakout"] == []
    _c, _s, trig = _first([100, 100, 120, 121, 122])
    closes = [t.close for _i, t in trig if t.direction == "breakout"]
    assert closes == [D(120)]


def test_brk01_breakdown_mirror() -> None:
    """BRK-01: breakdown through a support band's price_low (edge == price_low)."""
    _c, _s, trig = _first([100, 100, 80], mirror=True)
    down = [t for _i, t in trig if t.direction == "breakdown"]
    assert len(down) == 1
    assert down[0].edge == down[0].zone_low


def test_brk01_trigger_bar_cannot_move_its_zone() -> None:
    """BRK-01: the wide trigger bar changes zone_bands at i, but the trigger uses i - 1."""
    ctx, _s, trig = _first([100, 100, 120])
    i, t = next((i, t) for i, t in trig if t.direction == "breakout")
    assert zone_bands(ctx, end_index=i) != zone_bands(ctx, end_index=i - 1)
    assert (t.zone_low, t.zone_high) in {
        (b.price_low, b.price_high) for b in zone_bands(ctx, end_index=i - 1)
    }


def test_brk02_measures() -> None:
    """BRK-02: vol_ratio from indicators; distance_atr from ATR14 at t-1."""
    ctx, _s, trig = _first([100, 100, 120], [1000, 1000, 3000])
    i, t = next((i, t) for i, t in trig if t.direction == "breakout")
    assert t.vol_ratio == ctx.ind.vol_ratio[i]
    atr = ctx.ind.atr14[i - 1]
    assert atr is not None
    assert t.distance_atr == ((t.close - t.edge) / atr).quantize(D("0.01"))
    ctx2, _s2, trig2 = _first([100, 100, 80], [1000, 1000, 3000], mirror=True)
    i2, t2 = next((i, t) for i, t in trig2 if t.direction == "breakdown")
    atr2 = ctx2.ind.atr14[i2 - 1]
    assert atr2 is not None
    assert t2.distance_atr == ((t2.edge - t2.close) / atr2).quantize(D("0.01"))


def test_brk02_zero_volume_gives_unavailable_ratio() -> None:
    """BRK-02: vol_ratio is None when the 20-bar volume average is zero."""
    bars, td = _series([100, 100, 120])
    bars = [dataclasses.replace(b, volume=0, value=0) for b in bars]
    ctx, st = _ctx_for(bars, td)
    t = next(t for _i, t in detect_triggers(ctx, st) if t.direction == "breakout")
    assert t.vol_ratio is None


def test_brk02_zero_atr_gives_unavailable_distance() -> None:
    """BRK-02: ATR14 of zero at t-1 makes distance_atr unavailable (flat base, then a jump)."""
    n = 260
    base = [D(100)] * n
    highs = list(base)
    lows = list(base)
    closes = list(base)
    # one-bar spike at 5 to create a pivot while the later flat bars drive ATR14 to zero
    highs[5], closes[5] = D(110), D(110)
    for c in (100, 120):
        highs.append(D(c))
        lows.append(D(c))
        closes.append(D(c))
    bars, td = synthetic_bars(highs, lows, closes=closes)
    ctx, st = _ctx_for(bars, td)
    trig = [(i, t) for i, t in detect_triggers(ctx, st) if t.direction == "breakout"]
    assert trig, "fixture must trigger"
    i, t = trig[0]
    assert ctx.ind.atr14[i - 1] == D(0)
    assert t.distance_atr is None


def test_brk08_trend_and_sources() -> None:
    """BRK-08: trend_at_trigger from trend_by_bar, zone_sources from the band."""
    ctx, st, trig = _first([100, 100, 120])
    i, t = trig[0]
    assert t.trend_at_trigger == st.trend_by_bar[i]
    band = next(b for b in zone_bands(ctx, end_index=i - 1) if b.price_low == t.zone_low)
    assert t.zone_sources == band.sources


def test_brk01_guards_and_ordering() -> None:
    """BRK-01: misaligned structure raises; a short series is empty; output is ordered."""
    ctx, st, trig = _first([100, 100, 120])
    bad = StructureResult(st.swings, st.trend, st.events, st.trend_by_bar[:-1])
    with pytest.raises(ValueError):
        detect_triggers(ctx, bad)
    one, td1 = flat_bars(1)
    c1, s1 = _ctx_for(one, td1)
    assert detect_triggers(c1, s1) == []
    keys = [(t.trigger_date, t.direction, t.zone_low) for _i, t in trig]
    assert keys == sorted(keys)


# ---------------------------------------------------------------------------------------------
# Task 2: lifecycle (BRK-03..BRK-07)
# ---------------------------------------------------------------------------------------------
Num = int | Decimal


def _events(
    tail: Sequence[Num],
    vols: Sequence[int] | None = None,
    *,
    lows: dict[int, Num] | None = None,
    mirror: bool = False,
) -> list[BreakoutEvent]:
    """Like _series, with optional per-tail-index explicit lows (mirror: explicit highs)."""
    pre = 25
    closes = [D(100)] * pre
    highs = [c + 1 for c in closes]
    lo = [c - 1 for c in closes]
    if mirror:
        closes[5], lo[5] = D(91), D(90)
    else:
        closes[5], highs[5] = D(109), D(110)
    for k, c in enumerate(tail):
        closes.append(D(c))
        highs.append(D(c) + 1)
        lo.append(D(c) - 1)
        if lows and k in lows:
            if mirror:
                highs[-1] = D(lows[k])
            else:
                lo[-1] = D(lows[k])
    v = [1000] * pre + list(vols if vols is not None else [1000] * len(tail))
    bars, td = synthetic_bars(highs, lo, closes=closes, volumes=v)
    ctx, st = _ctx_for(bars, td)
    return detect_breakouts(ctx, st)


def _the(events: list[BreakoutEvent], direction: str = "breakout") -> BreakoutEvent:
    found = [e for e in events if e.trigger.direction == direction]
    assert len(found) == 1, found
    return found[0]


STRONG_VOL = [1000, 1000, 3000, 1000, 1000, 1000]


def test_brk05_confirmed() -> None:
    """BRK-05: strong volume and distance, 3 held closes -> confirmed."""
    e = _the(_events([100, 100, 120, 120, 120, 120], STRONG_VOL))
    assert e.status == "confirmed"
    assert e.resolved_on is not None
    assert e.bars_observed == 3
    assert e.trigger.vol_ratio is not None and e.trigger.vol_ratio >= D("1.5")


def test_brk05_confirmed_breakdown() -> None:
    """BRK-05: the breakdown mirror reaches confirmed."""
    e = _the(_events([100, 100, 80, 80, 80, 80], STRONG_VOL, mirror=True), "breakdown")
    assert e.status == "confirmed"


def test_brk06_weak_volume() -> None:
    """BRK-06: held closes but volume at the average -> weak."""
    e = _the(_events([100, 100, 120, 120, 120, 120]))
    assert e.status == "weak"
    assert e.trigger.vol_ratio is not None and e.trigger.vol_ratio < D("1.5")
    assert _the(_events([100, 100, 80, 80, 80, 80], mirror=True), "breakdown").status == "weak"


def test_brk06_weak_distance() -> None:
    """BRK-06: strong volume but a close barely beyond the edge (< 0.5 ATR) -> weak."""
    edge = _the(_events([100, 100, 120, 120, 120, 120])).trigger.edge
    close = edge + D("0.1")
    e = _the(_events([100, 100, close, close, close, close], STRONG_VOL))
    assert e.trigger.distance_atr is not None and e.trigger.distance_atr < D("0.5")
    assert e.trigger.vol_ratio is not None and e.trigger.vol_ratio >= D("1.5")
    assert e.status == "weak"


def test_brk06_weak_when_measures_unavailable() -> None:
    """BRK-06: unavailable vol_ratio or distance_atr -> weak (not confirmed)."""
    bars, td = _series([100, 100, 120, 120, 120, 120])
    zero = [dataclasses.replace(b, volume=0, value=0) for b in bars]
    ctx, st = _ctx_for(zero, td)
    ev = next(e for e in detect_breakouts(ctx, st) if e.trigger.direction == "breakout")
    assert ev.trigger.vol_ratio is None and ev.status == "weak"
    base = _the(_events([100, 100, 120, 120, 120, 120], STRONG_VOL))
    no_dist = dataclasses.replace(base.trigger, distance_atr=None)
    ctx2, _s, trig = _first([100, 100, 120, 120, 120, 120], STRONG_VOL)
    i = next(i for i, t in trig if t.direction == "breakout")
    assert _classify(no_dist, ctx2.tf_bars, i)[0] == "weak"


def test_brk03_failed_terminal_and_boundary() -> None:
    """BRK-03: a follow-through close back inside (or exactly at the edge) fails, terminally."""
    e = _the(_events([100, 100, 120, 120, 105], STRONG_VOL[:5]))
    assert e.status == "failed" and e.retest is None and e.resolved_on is not None
    longer = _events([100, 100, 120, 120, 105, 130, 130, 130], [1000] * 8)[0]
    assert longer.status == "failed" and longer.resolved_on == e.resolved_on
    edge = e.trigger.edge
    at_edge = _the(_events([100, 100, 120, 120, edge], STRONG_VOL[:5]))
    assert at_edge.status == "failed"
    dn = _the(_events([100, 100, 80, 80, 95], STRONG_VOL[:5], mirror=True), "breakdown")
    assert dn.status == "failed"


def test_brk04_developing() -> None:
    """BRK-04: fewer than 3 closes after the trigger, none failed -> developing."""
    e = _the(_events([100, 100, 120, 120, 120], STRONG_VOL[:5]))
    assert (e.status, e.resolved_on, e.retest, e.bars_observed) == ("developing", None, None, 2)
    d = _the(_events([100, 100, 80, 80, 80], STRONG_VOL[:5], mirror=True), "breakdown")
    assert d.status == "developing"


def test_brk07_retest_states() -> None:
    """BRK-07: retest recorded without changing status; pending / none / held / failed."""
    base = [100, 100, 120, 120, 120, 120]
    vols = STRONG_VOL
    edge = _the(_events(base, vols)).trigger.edge
    pending = _the(_events([*base, 125, 125], [*vols, 1000, 1000]))
    assert (pending.status, pending.retest) == ("confirmed", "pending")
    none = _the(_events([*base, *[125] * 10], [*vols, *[1000] * 10], lows={}))
    assert (none.status, none.retest) == ("confirmed", "none")
    held = _the(_events([*base, 125, 125], [*vols, 1000, 1000], lows={6: edge}))
    assert (held.status, held.retest) == ("confirmed", "tested_held")
    lost = _the(_events([*base, 125, 105], [*vols, 1000, 1000]))
    assert (lost.status, lost.retest) == ("confirmed", "tested_failed")
    mirror_edge = _the(_events([100, 100, 80, 80, 80, 80], vols, mirror=True), "breakdown")
    held_dn = _the(
        _events(
            [100, 100, 80, 80, 80, 80, 70],
            [*vols, 1000],
            lows={6: mirror_edge.trigger.edge},
            mirror=True,
        ),
        "breakdown",
    )
    assert held_dn.retest == "tested_held"


def test_bars_observed_and_broken_edges() -> None:
    """BRK-03: bars_observed counts bars after the trigger; broken_edges keeps confirmed+weak."""
    conf = _the(_events([100, 100, 120, 120, 120, 120, 120], [*STRONG_VOL, 1000]))
    assert conf.bars_observed == 4
    weak = _the(_events([100, 100, 120, 120, 120, 120]))
    failed = _the(_events([100, 100, 120, 120, 105], STRONG_VOL[:5]))
    dev = _the(_events([100, 100, 120], STRONG_VOL[:3]))
    assert broken_edges([failed, conf, dev, weak]) == [conf.trigger.edge, weak.trigger.edge]
    assert broken_edges([]) == []


# ---------------------------------------------------------------------------------------------
# Task 3: walk-forward on real fixtures and the follow-through-peek mutant
# ---------------------------------------------------------------------------------------------
type EventsFn = Callable[[Sequence[AdjustedBar], dt.date, Sequence[dt.date]], list[BreakoutEvent]]
type TriggersFn = Callable[
    [Sequence[AdjustedBar], dt.date, Sequence[dt.date]], list[BreakoutTrigger]
]
_DEEP_STEP = 25
_REPLAY_STEP = 5
TIMEFRAMES_: tuple[Timeframe, ...] = ("daily", "weekly", "monthly")


def _events_for(
    b: Sequence[AdjustedBar], d: dt.date, td: Sequence[dt.date], tf: Timeframe
) -> list[BreakoutEvent]:
    tfb = to_timeframe(b, timeframe=tf, as_of=d, trading_days=td)
    pv = pivots_from_bars(b, timeframe=tf, as_of=d, trading_days=td)
    ind = compute_tf_indicators(tfb, trading_days=[x for x in td if x <= d])
    ctx = level_context(tfb, pv, ind)
    return detect_breakouts(ctx, analyze_structure(tfb, pv, ind.atr14))


def _events_fn(tf: Timeframe) -> EventsFn:
    return lambda b, d, td: _events_for(b, d, td, tf)


def _triggers_fn(tf: Timeframe) -> TriggersFn:
    return lambda b, d, td: [e.trigger for e in _events_for(b, d, td, tf)]


def _follow_through_peek_fn(tf: Timeframe) -> EventsFn:
    """Models a classifier that reads follow-through bars after as_of (Pattern 6)."""

    def fn(b: Sequence[AdjustedBar], d: dt.date, td: Sequence[dt.date]) -> list[BreakoutEvent]:
        last = b[-1].ts
        return [e for e in _events_for(b, last, td, tf) if e.trigger.trigger_date <= d]

    return fn


@functools.cache
def _replay(ticker: str) -> tuple[list[AdjustedBar], list[dt.date]]:
    return load_replay_bars(ticker), load_replay_trading_days()


def _deep(name: str) -> tuple[list[AdjustedBar], list[dt.date]]:
    for p in deep_fixture_paths():
        t, bars, td = load_deep_fixture(p)
        if t == name:
            return bars, td
    raise AssertionError(f"no deep fixture for {name}")


@pytest.mark.parametrize("tf", TIMEFRAMES_)
@pytest.mark.parametrize("ticker", ["BBCA", "BBRI", "CBDK"])
def test_brk_walk_forward_replay(ticker: str, tf: Timeframe) -> None:
    """BRK-01: triggers are immutable and status is future-invariant, replay fixtures."""
    bars, td = _replay(ticker)
    dates = decimate(walk_forward_dates(bars), step=_REPLAY_STEP)
    assert len(dates) >= 25
    assert_events_walk_forward(
        _triggers_fn(tf), bars, td, dates, known_on=lambda t: t.trigger_date
    )
    for perturb in (spike_future, crash_future):
        assert_future_invariant(_events_fn(tf), bars, td, dates, perturb=perturb)


@pytest.mark.parametrize("tf", TIMEFRAMES_)
@pytest.mark.parametrize("path", deep_fixture_paths(), ids=lambda p: p.stem)
def test_brk_walk_forward_deep(path: Path, tf: Timeframe) -> None:
    """BRK-01: triggers immutable and status future-invariant on every deep fixture."""
    _t, bars, td = load_deep_fixture(path)
    dates = decimate(walk_forward_dates(bars), step=_DEEP_STEP)
    assert len(dates) >= 10
    assert_events_walk_forward(
        _triggers_fn(tf), bars, td, dates, known_on=lambda t: t.trigger_date
    )
    for perturb in (spike_future, crash_future):
        report = assert_future_invariant(_events_fn(tf), bars, td, dates, perturb=perturb)
        assert report.dates_with_future > 0


@pytest.mark.parametrize("name", ["BBCA", "BBRI"])
def test_brk_non_vacuous_and_firing_rate(name: str) -> None:
    """BRK-01: real daily history triggers breakouts; per-timeframe firing rate is recorded."""
    bars, td = _deep(name)
    last = bars[-1].ts
    daily = _events_for(bars, last, td, "daily")
    assert len(daily) >= 1
    for tf in TIMEFRAMES_:
        evs = _events_for(bars, last, td, tf)
        n_bars = len(to_timeframe(bars, timeframe=tf, as_of=last, trading_days=td))
        counts = Counter(e.status for e in evs)
        rate = len(evs) * 100 / n_bars
        print(f"FIRING {name} {tf}: events={len(evs)} per100={rate:.2f} {dict(counts)}")


def test_brk_follow_through_peek_mutant_fails() -> None:
    """BRK-03: a classifier that reads follow-through bars after as_of FAILS the harness."""
    bars, td = _deep("BBCA")
    dates = decimate(walk_forward_dates(bars), step=_DEEP_STEP)
    assert_future_invariant(_events_fn("daily"), bars, td, dates, perturb=spike_future)
    for perturb in (spike_future, crash_future):
        with pytest.raises(WalkForwardViolation):
            assert_future_invariant(
                _follow_through_peek_fn("daily"), bars, td, dates, perturb=perturb
            )


def test_brk_tests_are_hermetic() -> None:
    """Guard: no test in this file is marked integration."""
    src = Path(__file__).read_text(encoding="utf-8")
    assert "pytest.mark." + "integration" not in src


def _seq(tail: Sequence[int], *, mirror: bool = False) -> list[tuple[int, str]]:
    _c, _s, trig = _first(tail, mirror=mirror)
    return [(i, t.direction) for i, t in trig]


def test_brk09_recross_from_inside_does_not_refire() -> None:
    """BRK-09: a close back inside the zone then a re-cross yields no second trigger."""
    assert _seq([100, 100, 120, 110, 120]) == [(27, "breakout")]


def test_brk09_rearm_after_full_crossing() -> None:
    """BRK-09: a close well below the zone re-arms it for a second breakout."""
    assert _seq([100, 100, 120, 100, 120]) == [
        (27, "breakout"),
        (28, "breakdown"),
        (29, "breakout"),
    ]


def test_brk09_margin_blocks_shallow_rearm_and_is_live(monkeypatch: pytest.MonkeyPatch) -> None:
    """BRK-09: the REARM_MARGIN_ATR margin is read at call time and gates re-arming."""
    from engine.ta import params

    assert _seq([100, 100, 120, 108, 120]) == [(27, "breakout"), (28, "breakdown")]
    monkeypatch.setattr(params, "REARM_MARGIN_ATR", D(0))
    assert (29, "breakout") in _seq([100, 100, 120, 108, 120])


def test_brk09_mirror() -> None:
    """BRK-09: breakdown mirror of the re-arm rules."""
    assert _seq([100, 100, 80, 90, 80], mirror=True) == [(27, "breakdown")]
    assert _seq([100, 100, 80, 100, 80], mirror=True) == [
        (27, "breakdown"),
        (28, "breakout"),
        (29, "breakdown"),
    ]


def test_brk09_armed_helper_window() -> None:
    """BRK-09: only closes inside the lookback window count; no decisive close is not armed."""
    from engine.ta import params
    from engine.ta.breakouts import _armed
    from engine.ta.types import ZoneBand

    lb = params.LEVEL_LOOKBACK_BARS_DAILY
    n = lb + 5
    band = ZoneBand("daily", D(99), D(101), "single_source", (), 1)  # type: ignore[arg-type]

    def bars_with(closes: list[Decimal]) -> list:
        highs = [c + 1 for c in closes]
        lows = [c - 1 for c in closes]
        return list(
            to_timeframe(
                synthetic_bars(highs, lows, closes=closes)[0],
                timeframe="daily",
                as_of=synthetic_bars(highs, lows, closes=closes)[0][-1].ts,
                trading_days=synthetic_bars(highs, lows, closes=closes)[1],
            )
        )

    inside = [D(100)] * n
    b = bars_with(inside)
    assert not _armed(b, n - 1, band, "breakout", D(0))
    assert not _armed(b, n - 1, band, "breakdown", D(0))
    old = [D(50)] + [D(100)] * (n - 1)
    b = bars_with(old)
    assert not _armed(b, n - 1, band, "breakout", D(0))
    recent = [D(100)] * (n - 3) + [D(50)] + [D(100)] * 2
    b = bars_with(recent)
    assert _armed(b, n - 1, band, "breakout", D(0))


def _two_zone(mirror: bool) -> Bars:
    closes = [D(100)] * 25
    highs = [c + 1 for c in closes]
    lows = [c - 1 for c in closes]
    if mirror:
        closes[5], lows[5] = D(91), D(90)
        closes[12], lows[12] = D(86), D(85)
        tail = [100, 100, 80]
    else:
        closes[5], highs[5] = D(109), D(110)
        closes[12], highs[12] = D(114), D(115)
        tail = [100, 100, 120]
    for c in tail:
        closes.append(D(c))
        highs.append(D(c) + 1)
        lows.append(D(c) - 1)
    return synthetic_bars(highs, lows, closes=closes, volumes=[1000] * len(closes))


def test_brk10_two_zones_one_event() -> None:
    """BRK-10: one bar crossing two zones yields one event against the nearest broken edge."""
    for mirror in (False, True):
        bars, td = _two_zone(mirror)
        ctx, st = _ctx_for(bars, td)
        trig = detect_triggers(ctx, st)
        want = "breakdown" if mirror else "breakout"
        assert [(i, t.direction) for i, t in trig] == [(27, want)]
        i, t = trig[0]
        bands = zone_bands(ctx, end_index=i - 1)
        assert len(bands) >= 2
        if mirror:
            band = max((b for b in bands if b.price_low > t.close), key=lambda b: b.price_low)
            assert t.edge == band.price_low
        else:
            band = min((b for b in bands if b.price_high < t.close), key=lambda b: b.price_high)
            assert t.edge == band.price_high
        assert (t.zone_low, t.zone_high) == (band.price_low, band.price_high)


@pytest.mark.parametrize("tf", TIMEFRAMES_)
@pytest.mark.parametrize("path", deep_fixture_paths(), ids=lambda p: p.stem)
def test_brk10_one_event_per_bar_real_data(path: Path, tf: Timeframe) -> None:
    """BRK-10: no duplicate (bar, direction) and no bar with both directions on real data."""
    _t, bars, td = load_deep_fixture(path)
    d = bars[-1].ts
    tfb = to_timeframe(bars, timeframe=tf, as_of=d, trading_days=td)
    pv = pivots_from_bars(bars, timeframe=tf, as_of=d, trading_days=td)
    ind = compute_tf_indicators(tfb, trading_days=td)
    trig = detect_triggers(level_context(tfb, pv, ind), analyze_structure(tfb, pv, ind.atr14))
    idxs = [i for i, _t2 in trig]
    assert len(idxs) == len(set(idxs))
