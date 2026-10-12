"""Phase 24 / 24-05: Tier 4 setup activations (SET-01..SET-08) and SYN-05 traceability."""
from __future__ import annotations

import ast
import dataclasses
import datetime as dt
from collections.abc import Callable
from decimal import Decimal
from pathlib import Path
from typing import NamedTuple

import pytest

from engine.ta import params
from engine.ta.setups import activations, risk_factors
from engine.ta.synth_evidence import resolve_evidence
from engine.ta.types import SETUP_TYPES, Alignment, SetupType, TimeframeEvidence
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
    mk_failure,
    mk_pattern,
    mk_swing,
    mk_timeframes,
    mk_trigger,
    mk_zone,
)
from engine.tests.test_ta_confirmation_vocab import verdict_offenders


class Case(NamedTuple):
    timeframes: tuple[TimeframeEvidence, ...]
    alignment: Alignment
    bar_dates: tuple[dt.date, ...]


D = bar_dates(60)


def _case(daily: TimeframeEvidence, alignment: Alignment | None = None) -> Case:
    return Case(mk_timeframes(daily), alignment or mk_alignment(), D)


def _bullish_breakout() -> Case:
    t = mk_trigger("breakout", on=D[-2], zone_low=960, zone_high=980, close=1000)
    return _case(
        mk_daily(
            close=1000, trend="bullish",
            zones=(mk_zone(960, 980, close=1000), mk_zone(1100, 1120, close=1000)),
            breakouts=(mk_breakout(t, status="developing", bars_observed=1),),
            confirmation=mk_confirmation(
                breakout_volumes=(mk_breakout_volume(t, quality="strong"),)
            ),
        )
    )


def _bearish_breakdown() -> Case:
    t = mk_trigger(
        "breakdown", on=D[-2], zone_low=1020, zone_high=1040, close=1000, trend="bearish"
    )
    return _case(
        mk_daily(
            close=1000, trend="bearish",
            zones=(mk_zone(1020, 1040, close=1000), mk_zone(880, 900, close=1000)),
            breakouts=(mk_breakout(t, status="developing", bars_observed=1),),
        ),
        mk_alignment("aligned_bearish"),
    )


def _bullish_reversal() -> Case:
    return _case(
        mk_daily(
            close=1000, trend="bullish",
            events=(mk_break("CHoCH", "bullish", on=D[-2], level_price=990, close=1000,
                             trend_at_break="bearish"),),
            swings=(mk_swing("low", "LL", on=D[-8], price=940),),
            zones=(mk_zone(930, 950, close=1000), mk_zone(1100, 1120, close=1000)),
        )
    )


def _bearish_reversal() -> Case:
    return _case(
        mk_daily(
            close=1000, trend="bearish",
            events=(mk_break("CHoCH", "bearish", on=D[-2], level_price=1010, close=1000,
                             trend_at_break="bullish"),),
            swings=(mk_swing("high", "HH", on=D[-8], price=1060),),
            zones=(mk_zone(1050, 1070, close=1000), mk_zone(880, 900, close=1000)),
        )
    )


def _trend_continuation() -> Case:
    return _case(
        mk_daily(
            close=1000, trend="bullish",
            events=(mk_break("BOS", "bullish", on=D[-2], level_price=990, close=1000),),
            swings=(mk_swing("low", "HL", on=D[-8], price=950),),
            zones=(mk_zone(940, 960, close=1000), mk_zone(1100, 1120, close=1000)),
        )
    )


def _range_bound() -> Case:
    return _case(
        mk_daily(
            close=1000, trend="sideways",
            zones=(mk_zone(900, 920, close=1000), mk_zone(1080, 1100, close=1000)),
        ),
        mk_alignment("mixed"),
    )


def _pullback_bullish() -> Case:
    return _case(
        mk_daily(
            close=1000, trend="bullish",
            swings=(mk_swing("high", "HH", on=D[-6], price=1100),),
            zones=(mk_zone(970, 990, close=1000), mk_zone(1100, 1120, close=1000)),
        )
    )


def _pullback_bearish() -> Case:
    return _case(
        mk_daily(
            close=1000, trend="bearish",
            swings=(mk_swing("low", "LL", on=D[-6], price=900),),
            zones=(mk_zone(1010, 1030, close=1000), mk_zone(880, 900, close=1000)),
        ),
        mk_alignment("aligned_bearish"),
    )


def _failed_breakout() -> Case:
    t = mk_trigger("breakout", on=D[-4], zone_low=980, zone_high=1000, close=1005)
    return _case(
        mk_daily(
            close=990, trend="bullish",
            breakouts=(mk_breakout(t, status="failed", bars_observed=3, resolved_on=D[-1]),),
            zones=(mk_zone(980, 1000, close=990), mk_zone(900, 920, close=990)),
            confirmation=mk_confirmation(
                failures=(mk_failure("failed_breakout", trigger=t, failed_on=D[-1],
                                     failure_close=990),)
            ),
        )
    )


def _failed_breakdown() -> Case:
    t = mk_trigger(
        "breakdown", on=D[-4], zone_low=1000, zone_high=1020, close=995, trend="bearish"
    )
    return _case(
        mk_daily(
            close=1010, trend="bearish",
            breakouts=(mk_breakout(t, status="failed", bars_observed=3, resolved_on=D[-1]),),
            zones=(mk_zone(1000, 1020, close=1010), mk_zone(1100, 1120, close=1010)),
            confirmation=mk_confirmation(
                failures=(mk_failure("failed_breakdown", trigger=t, failed_on=D[-1],
                                     failure_close=1010, trend="bearish"),)
            ),
        ),
        mk_alignment("aligned_bearish"),
    )


SETUP_CASES: dict[SetupType, Callable[[], Case]] = {
    "bullish_breakout": _bullish_breakout,
    "bearish_breakdown": _bearish_breakdown,
    "bullish_reversal": _bullish_reversal,
    "bearish_reversal": _bearish_reversal,
    "trend_continuation": _trend_continuation,
    "range_bound": _range_bound,
    "pullback_bullish_trend": _pullback_bullish,
    "pullback_bearish_trend": _pullback_bearish,
    "failed_breakout": _failed_breakout,
    "failed_breakdown": _failed_breakdown,
}

_EXPECT: dict[SetupType, tuple[str, dt.date]] = {
    "bullish_breakout": ("bullish", D[-2]),
    "bearish_breakdown": ("bearish", D[-2]),
    "bullish_reversal": ("bullish", D[-2]),
    "bearish_reversal": ("bearish", D[-2]),
    "trend_continuation": ("bullish", D[-2]),
    "range_bound": ("neutral", D[-1]),
    "pullback_bullish_trend": ("bullish", D[-1]),
    "pullback_bearish_trend": ("bearish", D[-1]),
    "failed_breakout": ("bearish", D[-1]),
    "failed_breakdown": ("bullish", D[-1]),
}


def _acts(c: Case) -> dict[SetupType, object]:
    return {a.type: a for a in activations(c.timeframes[0], c.bar_dates)}


def test_setup_cases_cover_taxonomy() -> None:
    """SET-08: SETUP_CASES has exactly one positive case per SetupType, in precedence order."""
    assert tuple(SETUP_CASES) != ()
    assert set(SETUP_CASES) == set(SETUP_TYPES)
    assert len(SETUP_CASES) == len(SETUP_TYPES)
    assert sorted(SETUP_CASES, key=SETUP_TYPES.index) == list(SETUP_TYPES)
    assert tuple(sorted(SETUP_CASES, key=SETUP_TYPES.index)) == SETUP_TYPES


@pytest.mark.parametrize("t", SETUP_TYPES)
def test_each_setup_activates_on_its_positive_case(t: SetupType) -> None:
    """SET-01..SET-06: each synthetic positive case activates its setup with side and date."""
    c = SETUP_CASES[t]()
    acts = {a.type: a for a in activations(c.timeframes[0], c.bar_dates)}
    assert t in acts
    side, on = _EXPECT[t]
    assert acts[t].side == side
    assert acts[t].activated_on == on


@pytest.mark.parametrize("t", SETUP_TYPES)
def test_every_evidence_ref_resolves_to_exactly_one_object(t: SetupType) -> None:
    """SYN-05: every cited reference resolves to exactly one input object."""
    c = SETUP_CASES[t]()
    daily = c.timeframes[0]
    for a in activations(daily, c.bar_dates):
        assert a.evidence
        for ref in a.evidence:
            assert len(resolve_evidence(ref, daily, c.alignment)) == 1, (a.type, ref)


def _breakout_daily(**kw: object) -> TimeframeEvidence:
    t = mk_trigger("breakout", on=D[-2], zone_low=960, zone_high=980, close=1000)
    bo = mk_breakout(
        t, status=str(kw.get("status", "developing")),  # type: ignore[arg-type]
        bars_observed=int(kw.get("bars", 1)),  # type: ignore[call-overload]
    )
    return mk_daily(
        close=kw.get("close", 1000),  # type: ignore[arg-type]
        zones=(mk_zone(960, 980, close=1000),),
        breakouts=(bo,),
        confirmation=mk_confirmation(breakout_volumes=(mk_breakout_volume(t),)),
    )


def test_set01_breakout_rules_and_evidence() -> None:
    """SET-01: live breakout activates with event, volume, trend and live up patterns cited."""
    pat = mk_pattern("bull_flag", confirmed_on=D[-3], trigger_price=1010,
                     invalidation_price=950, height=60)
    t = mk_trigger("breakout", on=D[-2], zone_low=960, zone_high=980, close=1000)
    daily = mk_daily(
        close=1000, patterns=(pat,),
        breakouts=(mk_breakout(t),),
        confirmation=mk_confirmation(breakout_volumes=(mk_breakout_volume(t),)),
    )
    a = {x.type: x for x in activations(daily, D)}["bullish_breakout"]
    assert [r.kind for r in a.evidence] == ["breakout", "breakout_volume", "trend", "pattern"]
    assert a.pattern is pat and a.trigger == t
    # no volume reported -> omitted
    daily2 = mk_daily(close=1000, breakouts=(mk_breakout(t),))
    a2 = {x.type: x for x in activations(daily2, D)}["bullish_breakout"]
    assert [r.kind for r in a2.evidence] == ["breakout", "trend"]
    assert a2.pattern is None


def test_set01_breakout_negatives() -> None:
    """SET-01: too many bars, failed status, or close back at the edge are not live."""
    for daily in (
        _breakout_daily(bars=14),
        _breakout_daily(status="failed"),
        _breakout_daily(close=980),
    ):
        assert "bullish_breakout" not in {a.type for a in activations(daily, D)}
    assert "bullish_breakout" in {a.type for a in activations(_breakout_daily(), D)}


def test_set02_reversal_rules() -> None:
    """SET-02: stale CHoCH inactive; confirmed double_bottom activates; wedge alone does not."""
    stale = mk_daily(
        close=1000,
        events=(mk_break("CHoCH", "bullish", on=D[-11], level_price=990, close=1000),),
    )
    assert "bullish_reversal" not in {a.type for a in activations(stale, D)}
    db = mk_pattern("double_bottom", confirmed_on=D[-3], trigger_price=1010,
                    invalidation_price=940, height=70)
    a = {x.type: x for x in activations(mk_daily(close=1000, patterns=(db,)), D)}[
        "bullish_reversal"
    ]
    assert a.pattern_activated is True and a.pattern is db
    assert a.activated_on == D[-3]
    wedge = mk_pattern("falling_wedge", confirmed_on=D[-3], trigger_price=1010,
                       invalidation_price=940, height=70)
    assert "bullish_reversal" not in {
        x.type for x in activations(mk_daily(close=1000, patterns=(wedge,)), D)
    }
    # CHoCH alone: pattern_activated False
    c = _bullish_reversal()
    a2 = {x.type: x for x in activations(c.timeframes[0], D)}["bullish_reversal"]
    assert a2.pattern_activated is False and a2.pattern is None


def test_set03_continuation_rules() -> None:
    """SET-03: sideways or counter-trend BOS inactive; bull_flag in a bullish trend activates."""
    bos = mk_break("BOS", "bullish", on=D[-2], level_price=990, close=1000)
    for trend in ("sideways", "bearish"):
        daily = mk_daily(close=1000, trend=trend, events=(bos,))  # type: ignore[arg-type]
        assert "trend_continuation" not in {a.type for a in activations(daily, D)}
    flag = mk_pattern("bull_flag", confirmed_on=D[-3], trigger_price=1010,
                      invalidation_price=950, height=60)
    a = {x.type: x for x in activations(mk_daily(close=1000, patterns=(flag,)), D)}[
        "trend_continuation"
    ]
    assert a.pattern is flag and a.side == "bullish" and a.activated_on == D[-3]


def test_set04_range_needs_both_zones() -> None:
    """SET-04: sideways trend with only a support zone is inactive."""
    daily = mk_daily(close=1000, trend="sideways", zones=(mk_zone(900, 920, close=1000),))
    assert "range_bound" not in {a.type for a in activations(daily, D)}
    a = {x.type: x for x in activations(*_args(_range_bound()))}["range_bound"]
    assert len(a.range_zones) == 2


def _args(c: Case) -> tuple[TimeframeEvidence, tuple[dt.date, ...]]:
    return c.timeframes[0], c.bar_dates


def test_set05_pullback_rules(monkeypatch: pytest.MonkeyPatch) -> None:
    """SET-05: swing gate, entry order and call-time MTF_NEAR_ATR."""
    sw_high = mk_swing("high", "HH", on=D[-6], price=1100)
    # close at/above the swing high -> inactive
    above = mk_daily(close=1100, swings=(sw_high,),
                     zones=(mk_zone(1090, 1110, close=1100),))
    assert "pullback_bullish_trend" not in {a.type for a in activations(above, D)}
    # contested zone beats nearest-support
    daily = mk_daily(
        close=1000, swings=(sw_high,),
        zones=(mk_zone(990, 1010, close=1000), mk_zone(940, 960, close=1000)),
    )
    a = {x.type: x for x in activations(daily, D)}["pullback_bullish_trend"]
    assert a.zone is not None and a.zone.price_low == Decimal(990) and a.trigger is None
    # tested_held retest beats nearest support
    t = mk_trigger("breakout", on=D[-4], zone_low=960, zone_high=980, close=1000)
    daily2 = mk_daily(
        close=1000, swings=(sw_high,),
        zones=(mk_zone(970, 990, close=1000),),
        breakouts=(mk_breakout(t, status="confirmed", retest="tested_held"),),
    )
    a2 = {x.type: x for x in activations(daily2, D)}["pullback_bullish_trend"]
    assert a2.trigger == t and a2.zone is None
    # far support alone -> inactive; params read at call time
    far = mk_daily(close=1000, swings=(sw_high,), zones=(mk_zone(930, 950, close=1000),))
    assert "pullback_bullish_trend" not in {a.type for a in activations(far, D)}
    monkeypatch.setattr(params, "MTF_NEAR_ATR", Decimal(3))
    assert "pullback_bullish_trend" in {a.type for a in activations(far, D)}


def test_set06_failed_move_rules() -> None:
    """SET-06: stale failure or close back beyond the edge is inactive; sides fixed."""
    t = mk_trigger("breakout", on=D[-14], zone_low=980, zone_high=1000, close=1005)
    stale = mk_daily(
        close=990,
        confirmation=mk_confirmation(
            failures=(mk_failure("failed_breakout", trigger=t, failed_on=D[-11],
                                 failure_close=990),)
        ),
    )
    assert "failed_breakout" not in {a.type for a in activations(stale, D)}
    t2 = mk_trigger("breakout", on=D[-4], zone_low=980, zone_high=1000, close=1005)
    back = mk_daily(
        close=1010,
        confirmation=mk_confirmation(
            failures=(mk_failure("failed_breakout", trigger=t2, failed_on=D[-1],
                                 failure_close=990),)
        ),
    )
    assert "failed_breakout" not in {a.type for a in activations(back, D)}
    c = _failed_breakout()
    assert _acts(c)["failed_breakout"].side == "bearish"  # type: ignore[attr-defined]
    c2 = _failed_breakdown()
    assert _acts(c2)["failed_breakdown"].side == "bullish"  # type: ignore[attr-defined]


def test_set08_precedence_and_uniqueness() -> None:
    """SET-08: activations come out in SETUP_TYPES order, at most one per type."""
    t = mk_trigger("breakout", on=D[-4], zone_low=980, zone_high=1000, close=1005)
    t2 = mk_trigger("breakout", on=D[-2], zone_low=940, zone_high=960, close=1000)
    daily = mk_daily(
        close=990, trend="sideways",
        zones=(mk_zone(940, 960, close=990), mk_zone(1050, 1070, close=990)),
        breakouts=(mk_breakout(t2),),
        confirmation=mk_confirmation(
            failures=(mk_failure("failed_breakout", trigger=t, failed_on=D[-1],
                                 failure_close=990),)
        ),
    )
    types = [a.type for a in activations(daily, D)]
    assert types == ["failed_breakout", "bullish_breakout", "range_bound"]
    assert len(set(types)) == len(types)
    assert types == sorted(types, key=SETUP_TYPES.index)


def _rf_daily() -> TimeframeEvidence:
    return mk_daily(
        close=1000,
        confirmation=mk_confirmation(
            conflicts=(
                mk_conflict("bullish_breakout_vs_weak_volume", on=D[-1]),
                mk_conflict("bullish_structure_vs_deteriorating_momentum", on=D[-1]),
            ),
            divergences=(
                mk_divergence("bearish", detected_on=D[-3]),
                mk_divergence(
                    "bearish", detected_on=D[-30], status="expired", resolved_on=D[-20], live=False
                ),
                mk_divergence("bullish", detected_on=D[-2], indicator="macd"),
            ),
        ),
    )


def test_set07_risk_factors_bullish() -> None:
    """SET-07: conflicts verbatim, live bearish divergences, then the opposing alignment."""
    daily = _rf_daily()
    al = mk_alignment("daily_counter_trend_to_higher_timeframe")
    rf = risk_factors(daily, al, "bullish")
    kinds = [r.kind for r in rf]
    assert kinds == ["conflict", "conflict", "divergence", "alignment"]
    assert rf[2].name == "rsi_bearish"
    al2 = mk_alignment("bullish_short_term_with_higher_timeframe_resistance")
    assert [r.kind for r in risk_factors(daily, al2, "bullish")][-1] == "alignment"
    assert "alignment" not in [
        r.kind for r in risk_factors(daily, mk_alignment("aligned_bullish"), "bullish")
    ]


def test_set07_risk_factors_bearish_and_neutral() -> None:
    """SET-07: bearish mirrors divergences and labels; neutral lists conflicts only."""
    daily = _rf_daily()
    rf = risk_factors(daily, mk_alignment("bearish_short_term_with_higher_timeframe_support"),
                      "bearish")
    assert [r.kind for r in rf] == ["conflict", "conflict", "divergence", "alignment"]
    assert rf[2].name == "macd_bullish"
    al = mk_alignment("daily_counter_trend_to_higher_timeframe")
    assert [r.kind for r in risk_factors(daily, al, "neutral")] == ["conflict", "conflict"][:2] + [
        "alignment"
    ]


def test_set07_risk_factors_never_change_activations() -> None:
    """SET-07: CFL-01 risk inputs never demote, rank, select or remove a setup."""
    for t, build in SETUP_CASES.items():
        c = build()
        base = activations(c.timeframes[0], c.bar_dates)
        d = c.timeframes[0]
        noisy = mk_daily(
            close=d.close, atr=d.atr14, trend=d.trend, dates=c.bar_dates,
            swings=d.swings, events=d.structure_events, zones=d.zones, breakouts=d.breakouts,
            patterns=d.patterns.events if d.patterns else (),
            confirmation=mk_confirmation(
                breakout_volumes=d.confirmation.volume.breakouts if d.confirmation else (),
                failures=d.confirmation.failures if d.confirmation else (),
                conflicts=(mk_conflict("bullish_breakout_vs_weak_volume", on=D[-1]),),
                divergences=(mk_divergence("bearish", detected_on=D[-2]),),
            ),
        )
        assert activations(noisy, c.bar_dates) == base, t


def _fn_mentions(name: str) -> set[str]:
    tree = ast.parse(Path("engine/ta/setups.py").read_text("utf-8"))
    hits: set[str] = set()
    for fn in ast.walk(tree):
        if isinstance(fn, ast.FunctionDef):
            idents = {n.id for n in ast.walk(fn) if isinstance(n, ast.Name)}
            idents |= {n.attr for n in ast.walk(fn) if isinstance(n, ast.Attribute)}
            idents |= {a.arg for a in (*fn.args.args, *fn.args.kwonlyargs)}
            if name in idents:
                hits.add(fn.name)
    return hits


def test_only_risk_factors_reads_conflicts() -> None:
    """CFL-01: risk_factors is the only function in setups.py that touches conflicts."""
    assert _fn_mentions("conflicts") == {"risk_factors"}
    assert "engine.ta.conflicts" not in Path("engine/ta/setups.py").read_text("utf-8")


def test_setups_source_has_no_verdict_offenders() -> None:
    """CFL-01: no function in setups.py reads conflicts and returns a directional type."""
    text = Path("engine/ta/setups.py").read_text("utf-8")
    assert verdict_offenders(text, "engine/ta/setups.py") == []


def test_syn01_activations_without_close_report_nothing() -> None:
    """SYN-01: a daily timeframe with no close activates no setup (explicit guard)."""
    c = SETUP_CASES["bullish_breakout"]()
    daily = dataclasses.replace(c.timeframes[0], close=None)
    assert activations(daily, c.bar_dates) == ()
