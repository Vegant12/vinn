"""Phase 24 Tier 4 decomposed components (CMP-01..CMP-07)."""
from __future__ import annotations

import ast
import dataclasses
from decimal import Decimal
from pathlib import Path

import pytest

from engine.ta import confirm_params
from engine.ta.components import components, unavailable_components
from engine.ta.types import COMPONENT_NAMES, AlignmentLabel, TimeframeEvidence, TrendVolumeLabel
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
    mk_momentum,
    mk_pattern,
    mk_trend_volume,
    mk_trigger,
    mk_zone,
)

DATES = bar_dates(60)
LAST = DATES[-1]
IDX = {n: i for i, n in enumerate(COMPONENT_NAMES)}
SOURCE = Path(__file__).parent.parent / "ta" / "components.py"


def _comp(daily: TimeframeEvidence, name: str, label: AlignmentLabel = "aligned_bullish"):  # type: ignore[no-untyped-def]
    return components(daily, mk_alignment(label), DATES)[IDX[name]]


def _up_pattern():  # type: ignore[no-untyped-def]
    return mk_pattern(
        "double_bottom", confirmed_on=LAST, side="up", trigger_price=1050,
        invalidation_price=900, height=100,
    )


def _down_pattern():  # type: ignore[no-untyped-def]
    return mk_pattern(
        "double_top", confirmed_on=LAST, side="down", trigger_price=950,
        invalidation_price=1100, height=100,
    )


def test_eight_components_in_order() -> None:
    """CMP-01: components returns the eight readings in COMPONENT_NAMES order."""
    out = components(mk_daily(close=1000), mk_alignment(), DATES)
    assert tuple(c.name for c in out) == COMPONENT_NAMES


def test_unavailable_components() -> None:
    """CMP-01: unavailable_components has eight unavailable readings with no evidence."""
    out = unavailable_components()
    assert tuple(c.name for c in out) == COMPONENT_NAMES
    assert all(c.reading == "unavailable" and c.evidence == () for c in out)


def test_no_component_function_returns_a_number() -> None:
    """CMP-01: no function in components.py is annotated to return a number."""
    tree = ast.parse(SOURCE.read_text("utf-8"))
    for fn in ast.walk(tree):
        if isinstance(fn, ast.FunctionDef) and fn.returns is not None:
            ann = ast.unparse(fn.returns)
            assert not any(t in ann for t in ("int", "Decimal", "float")), fn.name


def test_trend_structure_readings() -> None:
    """CMP-02: trend_structure maps the trend and cites the trend and the last break."""
    brk = mk_break("BOS", "bullish", on=LAST, level_price=990, close=1000)
    d = mk_daily(close=1000, trend="bullish", events=[brk])
    c = _comp(d, "trend_structure")
    assert c.reading == "bullish"
    assert [r.kind for r in c.evidence] == ["trend", "structure_event"]
    assert _comp(mk_daily(close=1000, trend="bearish"), "trend_structure").reading == "bearish"
    assert _comp(mk_daily(close=1000, trend="sideways"), "trend_structure").reading == "neutral"
    u = _comp(mk_daily(close=1000, trend="insufficient_data"), "trend_structure")
    assert u.reading == "unavailable"


def test_pattern_readings() -> None:
    """CMP-02: pattern reads the sides of live confirmed patterns."""
    up, down = _up_pattern(), _down_pattern()
    assert _comp(mk_daily(close=1000, patterns=[up]), "pattern").reading == "bullish"
    assert _comp(mk_daily(close=1000, patterns=[down]), "pattern").reading == "bearish"
    both = _comp(mk_daily(close=1000, patterns=[up, down]), "pattern")
    assert both.reading == "mixed" and len(both.evidence) == 2
    assert _comp(mk_daily(close=1000), "pattern").reading == "neutral"
    none = dataclasses.replace(mk_daily(close=1000), patterns=None)
    assert _comp(none, "pattern").reading == "unavailable"


def test_divergence_readings() -> None:
    """CMP-02: divergence reads live divergences only; non-live are ignored."""
    bull = mk_divergence("bullish", detected_on=LAST)
    bear = mk_divergence("bearish", detected_on=LAST)
    dead = mk_divergence(
        "bearish", detected_on=LAST, status="invalidated", resolved_on=LAST, live=False
    )

    def d(*ds):  # type: ignore[no-untyped-def]
        return mk_daily(close=1000, confirmation=mk_confirmation(divergences=ds))

    assert _comp(d(bull), "divergence").reading == "bullish"
    assert _comp(d(bear), "divergence").reading == "bearish"
    assert _comp(d(bull, bear), "divergence").reading == "mixed"
    c = _comp(d(bull, dead), "divergence")
    assert c.reading == "bullish" and len(c.evidence) == 1
    assert _comp(d(), "divergence").reading == "neutral"
    none = dataclasses.replace(mk_daily(close=1000), confirmation=None)
    assert _comp(none, "divergence").reading == "unavailable"


def _breakout_daily(quality, *, direction="breakout", on=LAST, with_volume=True):  # type: ignore[no-untyped-def]
    if direction == "breakout":
        t = mk_trigger("breakout", on=on, zone_low=900, zone_high=950, close=1000)
    else:
        t = mk_trigger("breakdown", on=on, zone_low=1050, zone_high=1100, close=1000)
    vols = [mk_breakout_volume(t, quality=quality)] if with_volume else []
    return mk_daily(
        close=1000, breakouts=[mk_breakout(t)],
        confirmation=mk_confirmation(breakout_volumes=vols),
    ), t


@pytest.mark.parametrize(
    ("quality", "expected"),
    [("strong", "bullish"), ("adequate", "bullish"), ("weak", "neutral"),
     ("unavailable", "unavailable")],
)
def test_volume_live_breakout(quality: str, expected: str) -> None:
    """CMP-03: a live breakout reads its volume quality."""
    d, _ = _breakout_daily(quality)
    assert _comp(d, "volume_confirmation").reading == expected


def test_volume_breakdown_and_missing_volume() -> None:
    """CMP-03: a live breakdown reads bearish; no BreakoutVolume is unavailable."""
    d, _ = _breakout_daily("strong", direction="breakdown")
    c = _comp(d, "volume_confirmation")
    assert c.reading == "bearish"
    assert [r.kind for r in c.evidence] == ["breakout", "breakout_volume"]
    d2, _ = _breakout_daily("strong", with_volume=False)
    assert _comp(d2, "volume_confirmation").reading == "unavailable"


def test_volume_later_trigger_wins_and_breakout_wins_tie() -> None:
    """CMP-03: with both live, the later trigger wins and the breakout wins a tie."""
    up = mk_trigger("breakout", on=DATES[-3], zone_low=900, zone_high=950, close=1000)
    down = mk_trigger("breakdown", on=DATES[-1], zone_low=1050, zone_high=1100, close=1000)
    vols = [mk_breakout_volume(up), mk_breakout_volume(down)]
    d = mk_daily(
        close=1000, breakouts=[mk_breakout(up), mk_breakout(down)],
        confirmation=mk_confirmation(breakout_volumes=vols),
    )
    assert _comp(d, "volume_confirmation").reading == "bearish"
    up2 = mk_trigger("breakout", on=DATES[-1], zone_low=900, zone_high=950, close=1000)
    vols2 = [mk_breakout_volume(up2), mk_breakout_volume(down)]
    d2 = mk_daily(
        close=1000, breakouts=[mk_breakout(up2), mk_breakout(down)],
        confirmation=mk_confirmation(breakout_volumes=vols2),
    )
    assert _comp(d2, "volume_confirmation").reading == "bullish"


@pytest.mark.parametrize(
    ("label", "trend", "expected"),
    [
        ("volume_supports_trend", "bullish", "bullish"),
        ("volume_supports_trend", "bearish", "bearish"),
        ("volume_diverges_from_trend", "bullish", "mixed"),
        ("mixed", "bullish", "neutral"),
        ("unavailable", "bullish", "unavailable"),
    ],
)
def test_volume_trend_label(label: TrendVolumeLabel, trend: str, expected: str) -> None:
    """CMP-03: with no live event the trend volume label decides."""
    d = mk_daily(
        close=1000, trend=trend,  # type: ignore[arg-type]
        confirmation=mk_confirmation(trend_volume=mk_trend_volume(label, trend=trend)),  # type: ignore[arg-type]
    )
    c = _comp(d, "volume_confirmation")
    assert c.reading == expected
    none = _comp(mk_daily(close=1000), "volume_confirmation")
    assert none.reading == "unavailable"


def _mom(**kw):  # type: ignore[no-untyped-def]
    return mk_daily(close=1000, confirmation=mk_confirmation(momentum=mk_momentum(**kw)))


def test_momentum_readings() -> None:
    """CMP-04: momentum reads histogram run length and the RSI14 change."""
    base = {"rsi14": Decimal(55), "macd_hist": Decimal(1)}
    up = _mom(hist_rising_bars=3, rsi14_change=Decimal(2), **base)
    assert _comp(up, "momentum").reading == "bullish"
    down = _mom(hist_falling_bars=3, rsi14_change=Decimal(-2), **base)
    assert _comp(down, "momentum").reading == "bearish"
    short = _mom(hist_rising_bars=2, rsi14_change=Decimal(2), **base)
    assert _comp(short, "momentum").reading == "neutral"
    opposed = _mom(hist_rising_bars=3, rsi14_change=Decimal(-2), **base)
    assert _comp(opposed, "momentum").reading == "neutral"
    for missing in ("rsi14", "macd_hist", "rsi14_change"):
        kw = {"rsi14": Decimal(55), "macd_hist": Decimal(1), "rsi14_change": Decimal(2)}
        kw[missing] = None  # type: ignore[assignment]
        assert _comp(_mom(hist_rising_bars=3, **kw), "momentum").reading == "unavailable"


def test_momentum_uses_slope_bars_param(monkeypatch: pytest.MonkeyPatch) -> None:
    """CMP-04: MOMENTUM_SLOPE_BARS_DAILY is read at call time."""
    d = _mom(hist_rising_bars=2, rsi14=Decimal(55), macd_hist=Decimal(1), rsi14_change=Decimal(2))
    assert _comp(d, "momentum").reading == "neutral"
    monkeypatch.setattr(confirm_params, "MOMENTUM_SLOPE_BARS_DAILY", 2)
    assert _comp(d, "momentum").reading == "bullish"


def test_support_resistance_readings() -> None:
    """CMP-05: nearness to support and resistance within MTF_NEAR_ATR."""
    sup = mk_zone(960, 980, close=1000)  # distance 20/20 = -1 ATR
    res = mk_zone(1020, 1040, close=1000)  # +1 ATR
    far_sup = mk_zone(800, 820, close=1000)
    far_res = mk_zone(1300, 1320, close=1000)
    def sr(*zs):  # type: ignore[no-untyped-def]
        return _comp(mk_daily(close=1000, zones=zs), "support_resistance")

    assert sr(sup, far_res).reading == "bullish"
    assert sr(far_sup, res).reading == "bearish"
    both = _comp(mk_daily(close=1000, zones=[sup, res]), "support_resistance")
    assert both.reading == "mixed" and len(both.evidence) == 2
    assert sr(far_sup, far_res).reading == "neutral"
    inside = mk_zone(990, 1010, close=1000)
    assert _comp(mk_daily(close=1000, zones=[inside]), "support_resistance").reading == "mixed"
    for atr in (None, Decimal(0)):
        d = mk_daily(close=1000, zones=[sup], atr=None)
        d = dataclasses.replace(d, atr14=atr)
        assert _comp(d, "support_resistance").reading == "unavailable"


@pytest.mark.parametrize(
    ("label", "expected"),
    [
        ("aligned_bullish", "bullish"),
        ("aligned_bearish", "bearish"),
        ("insufficient_higher_timeframe", "unavailable"),
        ("insufficient_data", "unavailable"),
        ("mixed", "mixed"),
        ("daily_counter_trend_to_higher_timeframe", "mixed"),
        ("bullish_short_term_with_higher_timeframe_resistance", "mixed"),
        ("bearish_short_term_with_higher_timeframe_support", "mixed"),
    ],
)
def test_alignment_readings(label: AlignmentLabel, expected: str) -> None:
    """CMP-06: alignment label maps to a reading and is cited."""
    c = _comp(mk_daily(close=1000), "multi_timeframe_alignment", label)
    assert c.reading == expected
    assert [r.kind for r in c.evidence] == ["alignment"]


def test_conflicts_counted_only() -> None:
    """CMP-07: conflicts read only by count, citing each in order."""
    none = _comp(mk_daily(close=1000), "conflicts")
    assert none.reading == "none_listed" and none.evidence == ()
    a = mk_conflict("bullish_structure_vs_deteriorating_momentum", on=LAST)
    b = mk_conflict("bearish_structure_vs_improving_momentum", on=LAST)
    one_a = _comp(mk_daily(close=1000, confirmation=mk_confirmation(conflicts=[a])), "conflicts")
    one_b = _comp(mk_daily(close=1000, confirmation=mk_confirmation(conflicts=[b])), "conflicts")
    assert one_a.reading == one_b.reading == "listed"
    two = _comp(mk_daily(close=1000, confirmation=mk_confirmation(conflicts=[a, b])), "conflicts")
    assert [r.name for r in two.evidence] == [a.name, b.name]


def test_only_conflicts_component_reads_conflicts() -> None:
    """CMP-07: only _conflicts_component mentions conflicts (CFL-01)."""
    tree = ast.parse(SOURCE.read_text("utf-8"))
    readers = []
    for fn in tree.body:
        if not isinstance(fn, ast.FunctionDef):
            continue
        names = {n.id for n in ast.walk(fn) if isinstance(n, ast.Name)}
        names |= {n.attr for n in ast.walk(fn) if isinstance(n, ast.Attribute)}
        names |= {a.arg for a in fn.args.args}
        if "conflicts" in names:
            readers.append(fn.name)
    assert readers == ["_conflicts_component"]
