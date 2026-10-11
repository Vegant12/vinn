"""Self-tests for engine/tests/synth_fixtures.py (Phase 24)."""
from __future__ import annotations

import datetime as dt
from decimal import Decimal

import pytest

from engine.ta import params
from engine.ta.types import ConfirmationSet, PatternSet
from engine.tests import synth_fixtures as sf

Q = Decimal(1).scaleb(-params.RATIO_QUANT_DP)


def test_bar_dates_start_and_increasing() -> None:
    ds = sf.bar_dates(60)
    assert len(ds) == 60
    assert all(d.weekday() < 5 for d in ds)
    assert all(a < b for a, b in zip(ds, ds[1:], strict=False))
    assert ds[-1].weekday() < 5


def test_bar_dates_end() -> None:
    end = dt.date(2026, 3, 13)
    ds = sf.bar_dates(5, end=end)
    assert ds[-1] == end and len(ds) == 5
    assert all(d.weekday() < 5 for d in ds)


def test_zone_support_distances() -> None:
    z = sf.mk_zone("970", "990", close=Decimal(1000), atr=Decimal(20))
    assert z.type == "support"
    assert z.distance_pct == Decimal("-1.00")
    assert z.distance_atr == Decimal("-0.50")
    assert sf.mk_zone("970", "990", close=1000, atr=None).distance_atr is None


def test_zone_formula_three_cases() -> None:
    close, atr = Decimal(1000), Decimal(20)
    for lo, hi, typ, num in (
        (970, 990, "support", Decimal(990) - close),
        (1030, 1050, "resistance", Decimal(1030) - close),
        (990, 1010, "contested", Decimal(0)),
    ):
        z = sf.mk_zone(lo, hi, close=close, atr=atr)
        assert z.type == typ
        assert z.distance_pct == (num / close * 100).quantize(Q)
        assert z.distance_atr == (num / atr).quantize(Q)
    c = sf.mk_zone(990, 1010, close=close)
    assert c.distance_pct == Decimal("0.00") and c.distance_atr == Decimal("0.00")


def test_trigger_edge() -> None:
    on = dt.date(2026, 2, 2)
    b = sf.mk_trigger("breakout", on=on, zone_low=990, zone_high=1000, close=1010)
    d = sf.mk_trigger("breakdown", on=on, zone_low=990, zone_high=1000, close=980)
    assert b.edge == Decimal(1000)
    assert d.edge == Decimal(990)


def test_mk_daily() -> None:
    ds = sf.bar_dates(60)
    ev = sf.mk_break("BOS", "bullish", on=ds[-1], level_price=1000, close=1010)
    e = sf.mk_daily(close=1010, events=[ev])
    assert e.state == sf.TimeframeState("daily", "ok", ds[-1], 0, False)
    assert e.bar_count == 60
    assert e.last_break == ev
    assert sf.mk_daily(close=1010).last_break is None
    assert isinstance(e.patterns, PatternSet)
    assert isinstance(e.confirmation, ConfirmationSet)


def test_mk_empty_and_timeframes() -> None:
    w = sf.mk_empty("weekly")
    assert w.state.status == "no_closed_bars"
    assert w.close is None and w.trend == "insufficient_data"
    tfs = sf.mk_timeframes(sf.mk_daily(close=1000))
    assert tuple(t.timeframe for t in tfs) == ("daily", "weekly", "monthly")


def test_mk_alignment_and_swing() -> None:
    a = sf.mk_alignment()
    assert a.label == "aligned_bullish" and a.conflicts == ()
    on = dt.date(2026, 2, 10)
    s = sf.mk_swing("high", "HH", on=on, price=1000)
    assert s.confirmed_date == on and s.formed_on == on - dt.timedelta(days=3)


def test_mk_pattern_neckline() -> None:
    d = dt.date(2026, 3, 2)
    p = sf.mk_pattern(
        "double_bottom", confirmed_on=d, side="up", trigger_price="1000",
        invalidation_price="900", height="100",
    )
    assert p.status == "confirmed" and p.confirmed_side == "up"
    assert [(lv.role, lv.side, lv.price) for lv in p.levels] == [
        ("neckline", "up", Decimal(1000)), ("invalidation", "up", Decimal(900)),
    ]
    assert p.candidate.height == Decimal(100)


def test_mk_pattern_breakout_role() -> None:
    d = dt.date(2026, 3, 2)
    for fam in ("ascending_triangle", "bull_flag", "falling_wedge", "cup_and_handle"):
        p = sf.mk_pattern(
            fam, confirmed_on=d, trigger_price=1000, invalidation_price=900, height=50  # type: ignore[arg-type]
        )
        assert p.levels[0].role == "breakout"


def test_mk_divergence() -> None:
    d = dt.date(2026, 3, 2)
    det = sf.mk_divergence("bearish", detected_on=d)
    assert det.status == "detected" and det.live
    conf = sf.mk_divergence(
        "bullish", detected_on=d, status="confirmed", resolved_on=d, live=False
    )
    assert conf.confirmed_by_structure is not None


def test_mk_failure() -> None:
    d = dt.date(2026, 3, 2)
    up = sf.mk_trigger("breakout", on=d, zone_low=990, zone_high=1000, close=1010)
    f = sf.mk_failure("failed_breakout", trigger=up, failed_on=d, failure_close=995)
    assert f.trigger is up
    down = sf.mk_trigger("breakdown", on=d, zone_low=990, zone_high=1000, close=980)
    with pytest.raises(ValueError):
        sf.mk_failure("failed_breakout", trigger=down, failed_on=d, failure_close=995)


def test_mk_conflict_and_confirmation() -> None:
    d = dt.date(2026, 3, 2)
    c = sf.mk_conflict("bullish_breakout_vs_weak_volume", on=d)
    assert c.evidence_on == (d,)
    cs = sf.mk_confirmation()
    assert cs.divergences == () and cs.failures == () and cs.conflicts == ()
    m = cs.momentum
    assert (m.rsi14, m.macd_hist, m.hist_rising_bars, m.hist_falling_bars) == (None, None, 0, 0)
    assert m.rsi14_change is None
