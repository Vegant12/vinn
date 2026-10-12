"""Tests for engine/ta/synth_zones.py (ZON-01..ZON-09)."""
from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest

from engine.ta import params
from engine.ta.synth_evidence import Activation, ref_trend, trigger_ref, zone_ref
from engine.ta.synth_zones import (
    distance_ratio,
    distance_ratio_reason,
    distances,
    entry_zone,
    invalidation_zone,
    setup_zones,
    target_zones,
    zone_at_price,
)
from engine.ta.types import SETUP_TYPES, Setup, SetupType, SynthSide, TimeframeEvidence, Zone
from engine.tests.synth_fixtures import (
    D0,
    mk_daily,
    mk_pattern,
    mk_swing,
    mk_trigger,
    mk_zone,
)

CLOSE = Decimal(1000)
ATR = Decimal(20)


def _z(lo: int, hi: int) -> Zone:
    return mk_zone(lo, hi, close=CLOSE, atr=ATR)


def _daily(**kw: Any) -> TimeframeEvidence:
    return mk_daily(close=CLOSE, atr=ATR, **kw)


def _act(type_: SetupType, side: SynthSide, daily: TimeframeEvidence, **kw: Any) -> Activation:
    return Activation(type_, side, D0, (ref_trend(daily),), **kw)


def _trig(direction: Any = "breakout", lo: int = 960, hi: int = 980) -> Any:
    return mk_trigger(direction, on=D0, zone_low=lo, zone_high=hi, close=CLOSE)


def _pattern(inv: int = 900, height: int = 100) -> Any:
    return mk_pattern(
        "double_bottom", confirmed_on=D0, trigger_price=1000, invalidation_price=inv,
        height=height,
    )


def test_distances_match_tier1_zone() -> None:
    """ZON-08: distances equals the ZONE-07 formula for support, resistance, contested."""
    for lo, hi in ((900, 950), (1050, 1100), (980, 1020)):
        z = _z(lo, hi)
        assert distances(z.price_low, z.price_high, close=CLOSE, atr=ATR) == (
            z.distance_pct, z.distance_atr,
        )
    assert distances(Decimal(900), Decimal(950), close=CLOSE, atr=None)[1] is None
    assert distances(Decimal(900), Decimal(950), close=CLOSE, atr=Decimal(0))[1] is None


def test_zone_at_price() -> None:
    """ZON-02: lowest zone containing the price, bounds inclusive; None otherwise."""
    a, b = _z(900, 950), _z(940, 960)
    d = _daily(zones=[a, b])
    assert zone_at_price(d, Decimal(945)) == a
    assert zone_at_price(d, Decimal(960)) == b
    assert zone_at_price(d, Decimal(970)) is None


def test_invalidation_trigger_exact_bounds() -> None:
    """ZON-01: breakout invalidation is the trigger band verbatim with its ref."""
    t = _trig()
    d = _daily()
    inv = invalidation_zone(_act("bullish_breakout", "bullish", d, trigger=t), d)
    assert inv.status == "available" and inv.label == "broken_level"
    assert (inv.price_low, inv.price_high) == (t.zone_low, t.zone_high)
    assert inv.refs == (trigger_ref(t),)


def test_invalidation_pattern_boundary() -> None:
    """ZON-03: pattern-activated reversal invalidates at the zone containing the level."""
    z = _z(900, 930)
    d = _daily(zones=[z])
    p = _pattern(inv=910)
    act = _act("bullish_reversal", "bullish", d, pattern=p, pattern_activated=True)
    inv = invalidation_zone(act, d)
    assert inv.label == "pattern_boundary" and inv.refs == (zone_ref(z),)
    assert (inv.price_low, inv.price_high) == (z.price_low, z.price_high)
    d2 = _daily()
    act2 = _act("bullish_reversal", "bullish", d2, pattern=p, pattern_activated=True)
    inv2 = invalidation_zone(act2, d2)
    assert inv2.status == "unavailable" and inv2.reason == "no_zone_at_level"


def test_invalidation_swings() -> None:
    """ZON-03: CHoCH reversal and trend continuation use the latest swing's zone."""
    z = _z(900, 930)
    sw = mk_swing("low", "HL", on=D0, price=915)
    d = _daily(zones=[z], swings=[sw])
    inv = invalidation_zone(_act("bullish_reversal", "bullish", d), d)
    assert inv.label == "last_pivot" and inv.price_low == z.price_low
    inv = invalidation_zone(_act("trend_continuation", "bullish", d), d)
    assert inv.label == "last_pivot" and inv.price_low == z.price_low
    bear = _daily(zones=[_z(1050, 1080)], swings=[mk_swing("high", "LH", on=D0, price=1060)])
    assert invalidation_zone(_act("trend_continuation", "bearish", bear), bear).status == (
        "available"
    )
    none = _daily(zones=[z])
    inv = invalidation_zone(_act("bullish_reversal", "bullish", none), none)
    assert inv.reason == "no_qualifying_swing"
    far = _daily(swings=[sw])
    assert invalidation_zone(_act("bullish_reversal", "bullish", far), far).reason == (
        "no_zone_at_level"
    )
    wrong = _daily(zones=[z], swings=[mk_swing("low", "LL", on=D0, price=915)])
    assert invalidation_zone(_act("trend_continuation", "bullish", wrong), wrong).reason == (
        "no_qualifying_swing"
    )


def test_invalidation_range_bounds() -> None:
    """ZON-03: range_bound invalidation spans support low to resistance high."""
    s, r = _z(900, 950), _z(1050, 1100)
    d = _daily(zones=[s, r])
    inv = invalidation_zone(_act("range_bound", "neutral", d, range_zones=(s, r)), d)
    assert (inv.price_low, inv.price_high) == (Decimal(900), Decimal(1100))
    assert inv.label == "range_bounds"
    assert inv.refs == (zone_ref(s), zone_ref(r))


def test_entry_pullback_only() -> None:
    """ZON-05: pullbacks get an entry zone (zone or trigger); others do not."""
    z = _z(900, 950)
    d = _daily(zones=[z])
    pull = _act("pullback_bullish_trend", "bullish", d, zone=z)
    e = entry_zone(pull, d, invalidation_zone(pull, d))
    assert e.status == "available" and e.label == "level" and e.refs == (zone_ref(z),)
    t = _trig()
    pt = _act("pullback_bullish_trend", "bullish", d, trigger=t)
    e2 = entry_zone(pt, d, invalidation_zone(pt, d))
    assert e2.refs == (trigger_ref(t),)
    brk = _act("bullish_breakout", "bullish", d, trigger=t)
    e3 = entry_zone(brk, d, invalidation_zone(brk, d))
    assert e3.status == "unavailable" and e3.reason == "not_defined_for_setup"
    assert e3.label is None


def test_entry_no_invalidation() -> None:
    """ZON-04: a pullback without an invalidation has no entry zone."""
    d = _daily()
    pull = _act("pullback_bullish_trend", "bullish", d)
    inv = invalidation_zone(pull, d)
    assert inv.status == "unavailable"
    assert entry_zone(pull, d, inv).reason == "no_invalidation"


def test_target_next_level() -> None:
    """ZON-06: nearest zone beyond close per side; neutral and none are unavailable."""
    up1, up2, dn = _z(1050, 1080), _z(1200, 1250), _z(900, 950)
    d = _daily(zones=[up1, up2, dn])
    t = _trig()
    bull = _act("bullish_breakout", "bullish", d, trigger=t)
    tz = target_zones(bull, d, invalidation_zone(bull, d))
    assert len(tz) == 1 and tz[0].label == "next_level" and tz[0].refs == (zone_ref(up1),)
    bear = _act("failed_breakout", "bearish", d, trigger=t)
    assert target_zones(bear, d, invalidation_zone(bear, d))[0].refs == (zone_ref(dn),)
    only_dn = _daily(zones=[dn])
    b2 = _act("bullish_breakout", "bullish", only_dn, trigger=t)
    assert target_zones(b2, only_dn, invalidation_zone(b2, only_dn))[0].reason == (
        "no_zone_beyond_price"
    )
    rng = _act("range_bound", "neutral", d, range_zones=(dn, up1))
    assert target_zones(rng, d, invalidation_zone(rng, d))[0].reason == "not_defined_for_setup"


def test_target_measured_move() -> None:
    """ZON-07: measured move resolves through a Tier 1 zone; projection never emitted."""
    nxt, mm = _z(1050, 1060), _z(1090, 1110)
    d = _daily(zones=[nxt, mm])
    p = _pattern()
    act = _act("bullish_breakout", "bullish", d, trigger=_trig(), pattern=p)
    tz = target_zones(act, d, invalidation_zone(act, d))
    assert len(tz) == 2 and tz[1].label == "measured_move" and tz[1].refs == (zone_ref(mm),)
    d2 = _daily(zones=[nxt])
    act2 = _act("bullish_breakout", "bullish", d2, trigger=_trig(), pattern=p)
    tz2 = target_zones(act2, d2, invalidation_zone(act2, d2))
    assert tz2[1].reason == "no_zone_at_projection"
    pd = mk_pattern(
        "double_top", confirmed_on=D0, side="down", trigger_price=1000,
        invalidation_price=1100, height=100,
    )
    dz = _z(890, 910)
    d3 = _daily(zones=[_z(940, 960), dz])
    act3 = _act(
        "bearish_breakdown", "bearish", d3, trigger=_trig("breakdown", 1010, 1030), pattern=pd
    )
    tz3 = target_zones(act3, d3, invalidation_zone(act3, d3))
    assert tz3[1].refs == (zone_ref(dz),)
    act4 = _act("bullish_breakout", "bullish", d, trigger=_trig())
    assert len(target_zones(act4, d, invalidation_zone(act4, d))) == 1


def test_zon07_measured_move_lies_beyond_close_and_differs_from_next_level() -> None:
    """ZON-07: measured_move is wholly beyond the close and is not the next_level zone."""
    # up pattern, projection zone wholly below the close
    pb = mk_pattern(
        "double_bottom", confirmed_on=D0, trigger_price=850, invalidation_price=800, height=100
    )
    d = _daily(zones=[_z(940, 960), _z(1050, 1080)])
    act = _act("bullish_breakout", "bullish", d, trigger=_trig(), pattern=pb)
    tz = target_zones(act, d, invalidation_zone(act, d))
    assert tz[1].status == "unavailable" and tz[1].reason == "projection_not_beyond_price"
    # up pattern, projection zone straddles the close
    d = _daily(zones=[_z(1050, 1060), _z(990, 1110)])
    act = _act("bullish_breakout", "bullish", d, trigger=_trig(), pattern=_pattern())
    tz = target_zones(act, d, invalidation_zone(act, d))
    assert tz[1].reason == "projection_not_beyond_price"
    # up pattern, projection zone is the next_level zone
    only = _z(1050, 1150)
    d = _daily(zones=[only])
    act = _act("bullish_breakout", "bullish", d, trigger=_trig(), pattern=_pattern())
    tz = target_zones(act, d, invalidation_zone(act, d))
    assert tz[0].status == "available" and tz[0].refs == (zone_ref(only),)
    assert tz[1].reason == "projection_zone_is_next_level"
    # down pattern mirror
    pd = mk_pattern(
        "double_top", confirmed_on=D0, side="down", trigger_price=1000,
        invalidation_price=1100, height=100,
    )
    trig = _trig("breakdown", 1010, 1030)
    dz = _z(890, 910)
    d = _daily(zones=[dz])
    act = _act("bearish_breakdown", "bearish", d, trigger=trig, pattern=pd)
    assert target_zones(act, d, invalidation_zone(act, d))[1].reason == (
        "projection_zone_is_next_level"
    )
    d = _daily(zones=[_z(940, 960), dz])
    act = _act("bearish_breakdown", "bearish", d, trigger=trig, pattern=pd)
    tz = target_zones(act, d, invalidation_zone(act, d))
    assert tz[1].status == "available" and tz[1].refs == (zone_ref(dz),)


def test_targets_no_invalidation() -> None:
    """ZON-04: without an invalidation every target is unavailable, measured slot kept."""
    d = _daily(zones=[_z(1050, 1060)])
    act = _act("bullish_reversal", "bullish", d, pattern=_pattern())  # no swing
    inv = invalidation_zone(act, d)
    assert inv.status == "unavailable"
    tz = target_zones(act, d, inv)
    assert len(tz) == 2
    assert all(t.status == "unavailable" and t.reason == "no_invalidation" for t in tz)


def test_zon09_ratio_reason() -> None:
    """ZON-09: an unavailable ratio always carries a reason; the two are paired."""
    sup, res = _z(900, 950), _z(1050, 1100)
    cases: list[tuple[Activation, TimeframeEvidence, str | None]] = []
    d = _daily(zones=[sup, res])
    cases.append((
        _act("range_bound", "neutral", d, range_zones=(sup, res)), d,
        "close_inside_invalidation_zone",
    ))
    d = _daily(zones=[res])
    cases.append((
        _act("pullback_bullish_trend", "bullish", d, zone=_z(980, 1020)), d,
        "close_inside_invalidation_zone",
    ))
    d = _daily(zones=[res])
    cases.append((
        _act("bullish_breakout", "bullish", d, trigger=_trig(lo=990, hi=1010)), d,
        "close_inside_invalidation_zone",
    ))
    d = _daily(zones=[res])
    cases.append((_act("bullish_reversal", "bullish", d), d, "no_invalidation"))
    d = _daily(zones=[sup])
    cases.append((
        _act("bullish_breakout", "bullish", d, trigger=_trig()), d, "no_zone_beyond_price"
    ))
    d = _daily(zones=[_z(1050, 1080)])
    cases.append((_act("bullish_breakout", "bullish", d, trigger=_trig()), d, None))
    for act, daily, want in cases:
        sz = setup_zones(act, daily)
        assert sz.ratio_reason == want, act.type
        assert (sz.ratio is None) == (sz.ratio_reason is not None)
        assert (distance_ratio(sz.targets, sz.invalidation) is None) == (
            distance_ratio_reason(sz.targets, sz.invalidation) is not None
        )
    assert isinstance(setup_zones(cases[-1][0], cases[-1][1]).ratio, Decimal)


def test_distance_ratio() -> None:
    """ZON-09: descriptive Decimal ratio, None when undefined."""
    d = _daily(zones=[_z(1050, 1080)])
    act = _act("bullish_breakout", "bullish", d, trigger=_trig())
    inv = invalidation_zone(act, d)
    tz = target_zones(act, d, inv)
    r = distance_ratio(tz, inv)
    assert isinstance(r, Decimal)
    assert tz[0].distance_pct is not None and inv.distance_pct is not None
    q = Decimal(1).scaleb(-params.RATIO_QUANT_DP)
    assert r == (abs(tz[0].distance_pct) / abs(inv.distance_pct)).quantize(q)
    bad = _daily()
    bad_inv = invalidation_zone(_act("bullish_reversal", "bullish", bad), bad)
    assert distance_ratio(tz, bad_inv) is None
    assert distance_ratio((), inv) is None
    a0 = _act("bullish_breakout", "bullish", d, trigger=_trig(lo=990, hi=1010))
    i0 = invalidation_zone(a0, d)
    assert i0.distance_pct == 0
    assert distance_ratio(target_zones(a0, d, i0), i0) is None


def test_setup_zones_satisfy_setup_invariants() -> None:
    """ZON-01: setup_zones output builds a valid Setup for every SetupType."""
    sup, res = _z(900, 950), _z(1050, 1100)
    sw_lo = mk_swing("low", "HL", on=D0, price=925)
    sw_hi = mk_swing("high", "LH", on=D0, price=1075)
    d = _daily(zones=[sup, res], swings=[sw_lo, sw_hi])
    tb = _trig("breakout", 960, 980)
    td = _trig("breakdown", 1010, 1030)
    p = _pattern(inv=925)
    acts = [
        _act("failed_breakout", "bearish", d, trigger=tb),
        _act("failed_breakdown", "bullish", d, trigger=td),
        _act("bullish_reversal", "bullish", d, pattern=p, pattern_activated=True),
        _act("bearish_reversal", "bearish", d),
        _act("bullish_breakout", "bullish", d, trigger=tb, pattern=p),
        _act("bearish_breakdown", "bearish", d, trigger=td),
        _act("pullback_bullish_trend", "bullish", d, zone=sup),
        _act("pullback_bearish_trend", "bearish", d, trigger=td),
        _act("trend_continuation", "bullish", d),
        _act("range_bound", "neutral", d, range_zones=(sup, res)),
    ]
    assert {a.type for a in acts} == set(SETUP_TYPES)
    for a in acts:
        sz = setup_zones(a, d)
        Setup(
            a.type, a.side, True, a.activated_on, a.evidence, (), sz.entry, sz.targets,
            sz.invalidation, zone_distance_ratio=sz.ratio,
            zone_distance_ratio_reason=sz.ratio_reason,
        )


def test_setup_zones_unavailable_cases_valid() -> None:
    """ZON-04: setups with no zones still satisfy the invariants."""
    d = _daily()
    cases: list[tuple[SetupType, SynthSide]] = [
        ("bearish_reversal", "bearish"),
        ("trend_continuation", "bearish"),
        ("pullback_bullish_trend", "bullish"),
    ]
    for t, s in cases:
        a = _act(t, s, d)
        sz = setup_zones(a, d)
        Setup(
            a.type, a.side, True, a.activated_on, a.evidence, (), sz.entry, sz.targets,
            sz.invalidation, zone_distance_ratio=sz.ratio,
            zone_distance_ratio_reason=sz.ratio_reason,
        )


def test_no_padding_single_price_rejected() -> None:
    """ZON-01: a single-price band cannot be referenced."""
    with pytest.raises(ValueError):
        trigger_ref(mk_trigger("breakout", on=D0, zone_low=980, zone_high=980, close=CLOSE))
