"""Contract tests for engine.ta.types and TA_ENGINE_VER (20-01). Hermetic."""
from __future__ import annotations

import datetime as dt
import re
from dataclasses import FrozenInstanceError
from decimal import Decimal
from pathlib import Path

import pytest

from engine.compute.version import ENGINE_VER, RATIO_ENGINE_VER, TA_ENGINE_VER
from engine.ta.types import (
    PIVOT_KINDS,
    TA_PIVOT_COLUMNS,
    TIMEFRAMES,
    Pivot,
    TimeframeBar,
)

D = dt.date(2026, 1, 5)


def _bar() -> TimeframeBar:
    return TimeframeBar("daily", D, D, D, Decimal(1), Decimal(2), Decimal(1), Decimal(2), 10, 20, 1)


def _pivot() -> Pivot:
    return Pivot("daily", "high", D, dt.date(2026, 1, 7), Decimal(100))


def test_ta_engine_ver_is_semver() -> None:
    assert re.fullmatch(r"\d+\.\d+\.\d+", TA_ENGINE_VER)
    assert isinstance(ENGINE_VER, str) and isinstance(RATIO_ENGINE_VER, str)


def test_timeframes_and_kinds() -> None:
    assert TIMEFRAMES == ("daily", "weekly", "monthly")
    assert PIVOT_KINDS == ("high", "low")


def test_ta_pivot_columns() -> None:
    assert TA_PIVOT_COLUMNS == (
        "ticker", "timeframe", "formation_date", "kind", "confirmed_date",
        "price", "ta_engine_ver", "source", "computed_as_of",
    )


def test_timeframe_bar_is_frozen_and_hashable() -> None:
    b = _bar()
    with pytest.raises(FrozenInstanceError):
        b.volume = 1  # type: ignore[misc]
    assert len({b, _bar()}) == 1


def test_pivot_is_frozen_and_hashable() -> None:
    p = _pivot()
    with pytest.raises(FrozenInstanceError):
        p.price = Decimal(1)  # type: ignore[misc]
    assert len({p, _pivot()}) == 1


def test_version_doc_block_couples_engine_ver() -> None:
    text = (Path(__file__).resolve().parents[1] / "compute" / "version.py").read_text("utf-8")
    block = text.split("Phase 20 -- technical analysis", 1)[1]
    assert "TA_ENGINE_VER" in block
    assert "ENGINE_VER bump" in block


# ---- Phase 21 Tier 1 types (ZONE-03, STRUCT-01, D-21-11) ----
import dataclasses  # noqa: E402
import typing  # noqa: E402

from engine.ta import types as T  # noqa: E402
from engine.ta.pivots import swing_order  # noqa: E402


def _zone(low: str = "100", high: str = "101") -> T.Zone:
    return T.Zone(
        "daily", "support", Decimal(low), Decimal(high), "members", ("pivot_low",), 1, 1, None,
        (("touches", 1),), "weak", Decimal("-1.00"), None,
    )


def _band(low: str = "100", high: str = "101") -> T.ZoneBand:
    return T.ZoneBand("daily", Decimal(low), Decimal(high), "members", ("pivot_low",), 1)


@pytest.mark.parametrize("make", [_zone, _band])
def test_zone_requires_strict_low_below_high(make: typing.Any) -> None:
    make("100", "101")
    with pytest.raises(ValueError, match="ZONE-03"):
        make("100", "100")
    with pytest.raises(ValueError, match="ZONE-03"):
        make("101", "100")


def test_zone_has_no_single_price_field() -> None:
    assert "price" not in {f.name for f in dataclasses.fields(T.Zone)}
    assert "price" not in {f.name for f in dataclasses.fields(T.ZoneBand)}


def test_new_dataclasses_frozen_and_hashable() -> None:
    swing = T.LabeledSwing.from_pivot(_pivot(), label="HH", prev_price=Decimal(9))
    trig = T.BreakoutTrigger(
        "daily", "breakout", D, Decimal(1), Decimal(2), ("pivot_high",), Decimal(2),
        Decimal(3), None, None, "bullish",
    )
    ev = T.BreakoutEvent(trig, "developing", 0, None, None)
    state = T.TimeframeState("daily", "ok", D, 0, False)
    se = T.StructureEvent(
        "daily", "BOS", "bullish", "bullish", "high", Decimal(1), D, D, D, Decimal(2)
    )
    tfe = T.TimeframeEvidence(
        "daily", state, 1, None, None, "bullish", (swing,), (se,), se, (_zone(),), (ev,)
    )
    al = T.Alignment("mixed", (("daily", "bullish"),), (), False, False)
    ta = T.TAEvidence("BBCA", D, "1.0.0", (tfe,), al)
    for obj in (swing, se, _band(), _zone(), trig, ev, state, tfe, al, ta):
        assert hash(obj) is not None
        field = dataclasses.fields(obj)[0].name
        with pytest.raises(FrozenInstanceError):
            setattr(obj, field, None)


def test_literal_twins_match_literals() -> None:
    pairs = [
        (T.TRENDS, T.Trend), (T.SWING_LABELS, T.SwingLabel), (T.ZONE_TYPES, T.ZoneType),
        (T.ZONE_SOURCES, T.ZoneSource), (T.BAND_BASES, T.BandBasis),
        (T.ZONE_STRENGTHS, T.ZoneStrength), (T.BREAKOUT_DIRECTIONS, T.BreakoutDirection),
        (T.BREAKOUT_STATUSES, T.BreakoutStatus), (T.RETEST_STATUSES, T.RetestStatus),
        (T.ALIGNMENT_LABELS, T.AlignmentLabel),
    ]
    for twin, lit in pairs:
        assert twin == typing.get_args(lit)


def test_labeled_swing_from_pivot() -> None:
    p = _pivot()
    s = T.LabeledSwing.from_pivot(p, label="HH", prev_price=Decimal(9))
    assert (s.timeframe, s.kind, s.price, s.confirmed_date) == (
        p.timeframe, p.kind, p.price, p.confirmed_date,
    )
    assert s.formed_on == p.formation_date and s.label == "HH" and s.prev_price == Decimal(9)


def test_swing_order_sorts_without_mutation() -> None:
    a = Pivot("daily", "low", dt.date(2026, 1, 9), dt.date(2026, 1, 13), Decimal(1))
    b = Pivot("daily", "high", dt.date(2026, 1, 9), dt.date(2026, 1, 13), Decimal(2))
    c = Pivot("daily", "high", dt.date(2026, 1, 5), dt.date(2026, 1, 7), Decimal(3))
    src = [a, b, c]
    assert swing_order(src) == [c, b, a]
    assert src == [a, b, c]
    assert swing_order([]) == []


# ---- Phase 22 Tier 2 types (22-01) ----
def _line() -> T.TrendLine:
    return T.TrendLine(1, Decimal(1), 5, Decimal(2))


def test_tier2_literal_twins_match_literals() -> None:
    pairs = [
        (T.SWING_SCALES, T.SwingScale), (T.PATTERN_FAMILIES, T.PatternFamily),
        (T.PATTERN_STATUSES, T.PatternStatus), (T.CONFIDENCE_BANDS, T.Confidence),
        (T.TEXTBOOK_BIASES, T.TextbookBias), (T.LEVEL_ROLES, T.LevelRole),
        (T.LEVEL_SIDES, T.LevelSide), (T.ANCHOR_ROLES, T.AnchorRole),
        (T.CONFIDENCE_COMPONENTS, T.ConfidenceComponent),
    ]
    for twin, lit in pairs:
        assert twin == typing.get_args(lit)


def test_textbook_bias_table() -> None:
    assert len(T.PATTERN_FAMILIES) == 13
    assert set(T.TEXTBOOK_BIAS) == set(T.PATTERN_FAMILIES)
    assert T.TEXTBOOK_BIAS["cup_and_handle"] == "bullish"
    assert T.TEXTBOOK_BIAS["rising_wedge"] == "bearish"
    assert T.TEXTBOOK_BIAS["symmetrical_triangle"] == "neutral"
    assert T.TEXTBOOK_BIAS["pennant"] == "neutral"


def test_swing_from_pivot() -> None:
    p = _pivot()
    s = T.Swing.from_pivot(p, index=7)
    assert (s.timeframe, s.kind, s.price, s.confirmed_date) == (
        p.timeframe, p.kind, p.price, p.confirmed_date,
    )
    assert s.formed_on == p.formation_date and s.index == 7 and s.settled_on is None
    assert T.Swing.from_pivot(p, index=7, settled_on=D).settled_on == D


def test_trendline_requires_increasing_anchors() -> None:
    T.TrendLine(5, Decimal(1), 6, Decimal(2))
    for a, b in ((5, 5), (6, 5)):
        with pytest.raises(ValueError, match="^TL-01"):
            T.TrendLine(a, Decimal(1), b, Decimal(2))


def test_levelspec_price_xor_line() -> None:
    T.LevelSpec("breakout", "up", Decimal(1), None)
    T.LevelSpec("breakout", "up", None, _line())
    with pytest.raises(ValueError, match="^PSTAT-06"):
        T.LevelSpec("breakout", "up", None, None)
    with pytest.raises(ValueError, match="^PSTAT-06"):
        T.LevelSpec("breakout", "up", Decimal(1), _line())


def test_tier2_dataclasses_frozen_and_hashable() -> None:
    sw = T.Swing.from_pivot(_pivot(), index=1)
    pt = T.PatternPoint("p1", D, 1, Decimal(1))
    spec = T.LevelSpec("breakout", "up", Decimal(1), None)
    lvl = T.PatternLevel("breakout", "up", Decimal(1))
    pts: tuple[tuple[T.ConfidenceComponent, int], ...] = (("swing_prominence", 1),)
    cand = T.PatternCandidate(
        "daily", "double_top", "bearish", (pt,), (_line(),), (spec,), D, 3, Decimal(1),
        Decimal(2), pts,
    )
    ev = T.PatternEvent(cand, "developing", None, None, None, (lvl,), pts, "low", "high", False)
    rec = T.PatternRecord(ev, None, None, None, None)
    pset = T.PatternSet((ev,), (), 0, 0)
    ctx = T.PatternContext("daily", (_bar(),), (None,), (None,), ("bullish",), (sw,), (sw,), (sw,))
    for obj in (sw, _line(), pt, spec, lvl, cand, ev, rec, pset, ctx):
        assert hash(obj) is not None
        field = dataclasses.fields(obj)[0].name
        with pytest.raises(FrozenInstanceError):
            setattr(obj, field, None)


def test_timeframe_evidence_patterns_defaults_to_none() -> None:
    """Phase 22: the 12th field is optional so 11-argument constructions stay valid."""
    state = T.TimeframeState("daily", "ok", D, 0, False)
    base = ("daily", state, 0, None, None, "insufficient_data", (), (), None, (), ())
    assert T.TimeframeEvidence(*base).patterns is None  # type: ignore[arg-type]
    ps = T.PatternSet((), (), 0, 0)
    assert T.TimeframeEvidence(*base, ps).patterns == ps  # type: ignore[arg-type]
