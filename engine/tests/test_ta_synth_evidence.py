"""Tier 4 evidence layer tests (SYN-01..SYN-05) on synth_fixtures builders."""
from __future__ import annotations

import datetime as dt
from decimal import Decimal

import pytest

from engine.ta import params
from engine.ta import synth_evidence as se
from engine.ta import synth_params as sp
from engine.ta.types import PATTERN_FAMILIES, REF_NAMES, SetupType
from engine.tests.synth_fixtures import (
    bar_dates,
    mk_alignment,
    mk_break,
    mk_breakout,
    mk_breakout_volume,
    mk_confirmation,
    mk_conflict,
    mk_daily,
    mk_divergence,
    mk_empty,
    mk_failure,
    mk_momentum,
    mk_pattern,
    mk_swing,
    mk_timeframes,
    mk_trend_volume,
    mk_trigger,
    mk_zone,
)

DATES = bar_dates(60)
LAST = DATES[-1]
CLOSE = Decimal(1000)


def _trig(direction: str = "breakout", *, on: dt.date | None = None, edge: int = 980):
    lo, hi = (960, edge) if direction == "breakout" else (edge, 1040)
    return mk_trigger(
        direction,  # type: ignore[arg-type]
        on=on or DATES[-3], zone_low=lo, zone_high=hi, close=CLOSE,
    )


# --- SYN-01 -----------------------------------------------------------------------------------
def test_syn01_daily_view() -> None:
    """SYN-01: daily evidence returned, None when empty or close missing, order enforced."""
    d = mk_daily(close=CLOSE)
    assert se.daily_evidence(mk_timeframes(d)) is d
    assert se.daily_evidence(mk_timeframes(mk_empty("daily"))) is None
    import dataclasses

    no_close = dataclasses.replace(d, close=None)
    assert se.daily_evidence((no_close, mk_empty("weekly"), mk_empty("monthly"))) is None
    with pytest.raises(ValueError):
        se.daily_evidence((mk_empty("weekly"), d, mk_empty("monthly")))


def test_syn01_bar_dates_match() -> None:
    """SYN-01: bar_dates must end at the as-of bar."""
    d = mk_daily(close=CLOSE)
    assert se.bar_dates_match(d, DATES)
    assert not se.bar_dates_match(d, DATES[:-1])
    assert not se.bar_dates_match(d, ())


# --- SYN-02 -----------------------------------------------------------------------------------
def test_syn02_live_breakout_window_and_edge() -> None:
    """SYN-02: live while within follow-through plus retest bars and close beyond the edge."""
    horizon = params.FOLLOW_THROUGH_BARS + params.RETEST_WINDOW_BARS
    t = _trig()
    for bars, live in ((1, True), (horizon, True), (horizon + 1, False)):
        d = mk_daily(close=CLOSE, breakouts=[mk_breakout(t, bars_observed=bars)])
        assert (se.live_breakout(d, "breakout") is not None) is live
    d = mk_daily(close=CLOSE, breakouts=[mk_breakout(t, status="failed", resolved_on=LAST)])
    assert se.live_breakout(d, "breakout") is None
    at_edge = mk_daily(close=980, breakouts=[mk_breakout(t)])
    assert se.live_breakout(at_edge, "breakout") is None


def test_syn02_latest_trigger_wins_and_breakdown_mirror() -> None:
    """SYN-02: later trigger_date wins; breakdown needs close below the edge."""
    a = mk_breakout(_trig(on=DATES[-6]))
    b = mk_breakout(_trig(on=DATES[-3]))
    d = mk_daily(close=CLOSE, breakouts=[a, b])
    assert se.live_breakout(d, "breakout") is b
    assert se.live_breakout(d, "breakdown") is None
    bd = mk_breakout(_trig("breakdown", edge=1020))
    d2 = mk_daily(close=CLOSE, breakouts=[bd])
    assert se.live_breakout(d2, "breakdown") is bd
    d3 = mk_daily(close=1030, breakouts=[bd])
    assert se.live_breakout(d3, "breakdown") is None


def test_syn02_reads_params_at_call_time(monkeypatch: pytest.MonkeyPatch) -> None:
    """SYN-02: RETEST_WINDOW_BARS is read at call time."""
    horizon = params.FOLLOW_THROUGH_BARS + params.RETEST_WINDOW_BARS
    d = mk_daily(close=CLOSE, breakouts=[mk_breakout(_trig(), bars_observed=horizon)])
    assert se.live_breakout(d, "breakout") is not None
    monkeypatch.setattr(params, "RETEST_WINDOW_BARS", params.RETEST_WINDOW_BARS - 1)
    assert se.live_breakout(d, "breakout") is None


# --- SYN-03 -----------------------------------------------------------------------------------
def test_syn03_is_recent() -> None:
    """SYN-03: the last SETUP_LIVE_BARS dates are recent, the as-of bar included."""
    assert sp.SETUP_LIVE_BARS == 10
    assert se.is_recent(DATES, DATES[-10], 10)
    assert not se.is_recent(DATES, DATES[-11], 10)
    assert not se.is_recent(DATES, dt.date(2000, 1, 1), 10)
    assert not se.is_recent(DATES, DATES[-1], 0)


def test_syn03_live_patterns_filter_and_order() -> None:
    """SYN-03: confirmed, recent, on side; newest first then family order."""
    p_old = mk_pattern("double_bottom", confirmed_on=DATES[-11], trigger_price=1010,
                       invalidation_price=950, height=50)
    p_a = mk_pattern("inverse_head_and_shoulders", confirmed_on=DATES[-2], trigger_price=1010,
                     invalidation_price=950, height=50)
    p_b = mk_pattern("double_bottom", confirmed_on=DATES[-2], trigger_price=1010,
                     invalidation_price=950, height=50)
    p_c = mk_pattern("bull_flag", confirmed_on=DATES[-1], trigger_price=1010,
                     invalidation_price=950, height=50)
    p_down = mk_pattern("double_top", confirmed_on=DATES[-1], side="down", trigger_price=990,
                        invalidation_price=1050, height=50)
    p_forming = mk_pattern("double_bottom", confirmed_on=DATES[-1], status="forming",
                           trigger_price=1010, invalidation_price=950, height=50)
    d = mk_daily(close=CLOSE, patterns=[p_old, p_a, p_b, p_c, p_down, p_forming])
    got = se.live_patterns(d, DATES, "up")
    assert got == (p_c, p_b, p_a)
    assert PATTERN_FAMILIES.index("double_bottom") < PATTERN_FAMILIES.index(
        "inverse_head_and_shoulders"
    )
    assert se.live_patterns(d, DATES, "up", ["double_bottom"]) == (p_b,)
    assert se.live_patterns(d, DATES, "down") == (p_down,)


def test_syn03_live_break() -> None:
    """SYN-03: last_break live only on type, direction and recency."""
    e = mk_break("CHoCH", "bullish", on=DATES[-4], level_price=990, close=1000)
    d = mk_daily(close=CLOSE, events=[e])
    assert se.live_break(d, DATES, "CHoCH", "bullish") is e
    assert se.live_break(d, DATES, "BOS", "bullish") is None
    assert se.live_break(d, DATES, "CHoCH", "bearish") is None
    old = mk_break("CHoCH", "bullish", on=DATES[-11], level_price=990, close=1000)
    assert se.live_break(mk_daily(close=CLOSE, events=[old]), DATES, "CHoCH", "bullish") is None
    assert se.live_break(mk_daily(close=CLOSE), DATES, "BOS", "bullish") is None


# --- SYN-04 -----------------------------------------------------------------------------------
def _fail(move: str, *, on: dt.date, edge: int):
    direction = "breakout" if move == "failed_breakout" else "breakdown"
    t = _trig(direction, edge=edge)
    return mk_failure(move, trigger=t, failed_on=on, failure_close=edge)  # type: ignore[arg-type]


def test_syn04_live_failure() -> None:
    """SYN-04: recent failure with close back at or inside the edge; latest wins."""
    f1 = _fail("failed_breakout", on=DATES[-1], edge=1000)
    d = mk_daily(close=CLOSE, confirmation=mk_confirmation(failures=[f1]))
    assert se.live_failure(d, DATES, "failed_breakout") is f1
    above = mk_daily(close=1001, confirmation=mk_confirmation(failures=[f1]))
    assert se.live_failure(above, DATES, "failed_breakout") is None
    old = _fail("failed_breakout", on=DATES[-11], edge=1000)
    d_old = mk_daily(close=CLOSE, confirmation=mk_confirmation(failures=[old]))
    assert se.live_failure(d_old, DATES, "failed_breakout") is None
    f2 = _fail("failed_breakout", on=DATES[-4], edge=1000)
    d2 = mk_daily(close=CLOSE, confirmation=mk_confirmation(failures=[f2, f1]))
    assert se.live_failure(d2, DATES, "failed_breakout") is f1


def test_syn04_failed_breakdown_mirror() -> None:
    """SYN-04: failed_breakdown needs close at or above the edge."""
    f = _fail("failed_breakdown", on=DATES[-2], edge=1000)
    ok = mk_daily(close=CLOSE, confirmation=mk_confirmation(failures=[f]))
    assert se.live_failure(ok, DATES, "failed_breakdown") is f
    below = mk_daily(close=999, confirmation=mk_confirmation(failures=[f]))
    assert se.live_failure(below, DATES, "failed_breakdown") is None


# --- helpers ----------------------------------------------------------------------------------
def test_zone_and_swing_helpers() -> None:
    """SYN-02: nearest zones, contested zones and latest swing selection."""
    z_hi1 = mk_zone(1050, 1060, close=CLOSE)
    z_hi2 = mk_zone(1100, 1110, close=CLOSE)
    z_lo1 = mk_zone(900, 910, close=CLOSE)
    z_lo2 = mk_zone(950, 960, close=CLOSE)
    c2 = mk_zone(990, 1010, close=CLOSE)
    c1 = mk_zone(980, 1020, close=CLOSE)
    s1 = mk_swing("low", "HL", on=DATES[-20], price=940)
    s2 = mk_swing("low", "HL", on=DATES[-8], price=960)
    s3 = mk_swing("low", "LL", on=DATES[-3], price=930)
    s4 = mk_swing("high", "HH", on=DATES[-5], price=1100)
    d = mk_daily(close=CLOSE, zones=[z_hi2, z_hi1, z_lo1, z_lo2, c2, c1],
                 swings=[s1, s2, s3, s4])
    assert se.nearest_above(d) is z_hi1
    assert se.nearest_below(d) is z_lo2
    assert se.contested_zones(d) == (c1, c2)
    assert se.latest_swing(d, kind="low", labels=("HL",)) is s2
    assert se.latest_swing(d, kind="low") is s3
    assert se.latest_swing(d, kind="high", labels=("LH",)) is None


def test_breakout_volume_for() -> None:
    """SYN-02: the Tier 3 breakout volume is found by trigger."""
    t = _trig()
    bv = mk_breakout_volume(t)
    d = mk_daily(close=CLOSE, breakouts=[mk_breakout(t)],
                 confirmation=mk_confirmation(breakout_volumes=[bv]))
    assert se.breakout_volume_for(d, t) is bv
    assert se.breakout_volume_for(d, _trig(on=DATES[-9])) is None


def test_activation_contract() -> None:
    """SYN-05: an activation needs evidence; fixed sides are enforced."""
    d = mk_daily(close=CLOSE)
    ref = se.ref_trend(d)
    ok = se.Activation("bullish_breakout", "bullish", LAST, (ref,))
    assert ok.range_zones == ()
    with pytest.raises(ValueError, match="SYN-05"):
        se.Activation("bullish_breakout", "bullish", LAST, ())
    with pytest.raises(ValueError, match="SET-08"):
        se.Activation("bullish_breakout", "bearish", LAST, (ref,))
    with pytest.raises(ValueError, match="SET-08"):
        se.Activation("trend_continuation", "neutral", LAST, (ref,))
    st: SetupType = "trend_continuation"
    se.Activation(st, "bearish", LAST, (ref,))


# --- SYN-05 -----------------------------------------------------------------------------------
def _full():
    t = _trig()
    brk = mk_breakout(t)
    bv = mk_breakout_volume(t)
    tv = mk_trend_volume("volume_supports_trend")
    div = mk_divergence("bearish", detected_on=DATES[-3], first_price=1000, second_price=1010)
    fail = _fail("failed_breakdown", on=DATES[-2], edge=1000)
    conflict = mk_conflict("bullish_structure_vs_deteriorating_momentum", on=DATES[-2])
    pat = mk_pattern("double_bottom", confirmed_on=DATES[-2], trigger_price=1010,
                     invalidation_price=950, height=50)
    bos = mk_break("BOS", "bullish", on=DATES[-4], level_price=990, close=1000)
    sw1 = mk_swing("low", "HL", on=DATES[-12], price=940)
    sw2 = mk_swing("high", None, on=DATES[-9], price=1100)
    zones = [mk_zone(900, 910, close=CLOSE), mk_zone(1050, 1060, close=CLOSE),
             mk_zone(990, 1010, close=CLOSE)]
    conf = mk_confirmation(
        momentum=mk_momentum(), breakout_volumes=[bv], trend_volume=tv,
        divergences=[div], failures=[fail], conflicts=[conflict],
    )
    d = mk_daily(close=CLOSE, swings=[sw1, sw2], events=[bos], zones=zones,
                 breakouts=[brk], patterns=[pat], confirmation=conf)
    return d, mk_alignment(), (brk, bv, tv, div, fail, conflict, pat, bos, sw1, sw2, *zones)


def test_syn05_every_ref_resolves_to_exactly_one_source_object() -> None:
    """SYN-05: each reference builder resolves to exactly the object it came from."""
    d, al, objs = _full()
    brk, bv, tv, div, fail, conflict, pat, bos, sw1, sw2, z1, z2, z3 = objs
    assert d.confirmation is not None
    cases = [
        (se.ref_trend(d), d),
        (se.ref_break(bos), bos),
        (se.ref_swing(sw1), sw1),
        (se.ref_swing(sw2), sw2),
        (se.ref_zone(z1), z1),
        (se.ref_zone(z2), z2),
        (se.ref_zone(z3), z3),
        (se.ref_breakout(brk), brk),
        (se.ref_breakout_volume(bv), bv),
        (se.ref_trend_volume(d, tv), tv),
        (se.ref_pattern(pat), pat),
        (se.ref_momentum(d), d.confirmation.momentum),
        (se.ref_divergence(div), div),
        (se.ref_failure(fail), fail),
        (se.ref_conflict(conflict), conflict),
        (se.ref_alignment(al), al),
    ]
    for ref, obj in cases:
        assert ref.name in REF_NAMES[ref.kind]
        got = se.resolve_evidence(ref, d, al)
        assert len(got) == 1 and got[0] is obj, ref
        for day in ref.dates:
            assert all(
                day != getattr(o, "formed_on", None) or o is sw1 or o is sw2
                for o in got
            )


def test_syn05_refs_never_use_formed_on() -> None:
    """SYN-05: swing reference dates are confirmed dates, not formed_on."""
    s = mk_swing("low", "HL", on=DATES[-12], price=940)
    ref = se.ref_swing(s)
    assert ref.dates == (s.confirmed_date,)
    assert s.formed_on not in ref.dates


def test_syn05_perturbed_refs_resolve_to_nothing() -> None:
    """SYN-05: a changed price or date resolves to zero objects."""
    import dataclasses

    d, al, objs = _full()
    brk = objs[0]
    ref = se.ref_breakout(brk)
    bad_price = dataclasses.replace(ref, prices=(ref.prices[0] + 1, ref.prices[1]))
    bad_date = dataclasses.replace(ref, dates=(ref.dates[0] + dt.timedelta(days=1),))
    assert se.resolve_evidence(bad_price, d, al) == ()
    assert se.resolve_evidence(bad_date, d, al) == ()
    zref = se.ref_zone(objs[10])
    bad_zone = dataclasses.replace(zref, prices=(zref.prices[0] + 1, zref.prices[1]))
    assert se.resolve_evidence(bad_zone, d, al) == ()


def test_syn05_zone_and_trigger_refs() -> None:
    """SYN-05: zone_ref and trigger_ref carry Tier 1 bounds verbatim."""
    z = mk_zone(1050, 1060, close=CLOSE, sources=("pivot_high",))
    zr = se.zone_ref(z)
    assert (zr.origin, zr.zone_type, zr.price_low, zr.price_high, zr.sources, zr.on) == (
        "tier1_zone", z.type, z.price_low, z.price_high, z.sources, None,
    )
    t = _trig()
    tr = se.trigger_ref(t)
    assert (tr.origin, tr.zone_type, tr.price_low, tr.price_high, tr.sources, tr.on) == (
        "breakout_trigger", None, t.zone_low, t.zone_high, t.zone_sources, t.trigger_date,
    )


def test_syn05_ref_pattern_requires_confirmed() -> None:
    """SYN-05: only confirmed patterns can be cited."""
    p = mk_pattern("double_bottom", confirmed_on=DATES[-1], status="forming",
                   trigger_price=1010, invalidation_price=950, height=50)
    with pytest.raises(ValueError, match="SYN-05"):
        se.ref_pattern(p)
