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


def test_timeframe_evidence_confirmation_defaults_to_none() -> None:
    """Phase 23: the 13th field is optional so 11- and 12-argument constructions stay valid."""
    state = T.TimeframeState("daily", "ok", D, 0, False)
    base = ("daily", state, 0, None, None, "insufficient_data", (), (), None, (), ())
    ps = T.PatternSet((), (), 0, 0)
    assert T.TimeframeEvidence(*base).confirmation is None  # type: ignore[arg-type]
    assert T.TimeframeEvidence(*base, ps).confirmation is None  # type: ignore[arg-type]
    cs = T.ConfirmationSet(
        T.MomentumState(None, None, None, None, 0, 0, None, None),
        T.VolumeSet(None, None, (), (), None, (), ()),
        (), (), (),
    )
    assert T.TimeframeEvidence(*base, ps, cs).confirmation == cs  # type: ignore[arg-type]


# ---- Phase 23 Tier 3 types ----
def _trig(direction: str = "breakout") -> T.BreakoutTrigger:
    return T.BreakoutTrigger(
        "daily", direction, D, Decimal(1), Decimal(2), ("pivot_high",), Decimal(2),  # type: ignore[arg-type]
        Decimal(3), None, None, "bullish",
    )


def _sref() -> T.StructureRef:
    return T.StructureRef("BOS", "bullish", "high", D, D)


def _fact() -> T.DivergenceFact:
    return T.DivergenceFact(
        "daily", "rsi", "bearish", D, D, 1, 9, Decimal(10), Decimal(11), Decimal(70),
        Decimal(60), 8, D,
    )


def _tier3_instances() -> list[object]:
    mom = T.MomentumState(None, None, None, None, 0, 0, None, None)
    vs = T.VolumeSet(None, None, (), (), None, (), ())
    return [
        mom, _sref(),
        T.BreakoutVolume(_trig(), "confirmed", True, True, Decimal(2), "strong", True),
        T.PatternVolume("double_top", D, D, "down", None, "unavailable"),
        T.TrendVolume("bullish", 5, 1, True, None, None, "mixed"),
        T.VolumeClimax(D, "bullish", Decimal(3), Decimal(2)),
        T.VolumeContraction("pattern", "bull_flag", D, 5, None, None, None, None),
        vs, _fact(),
        T.DivergenceEvent(_fact(), "detected", None, None, None, True),
        T.FailedBreakout(
            "failed_breakout", "within_follow_through", _trig(), D, 2, Decimal(1),
            "bullish", None, None,
        ),
        T.Conflict("bullish_breakout_vs_weak_volume", "daily", (D,)),
        T.ConfirmationSet(mom, vs, (), (), ()),
    ]


def test_tier3_literal_twins_match_literals() -> None:
    pairs = [
        (T.VOLUME_QUALITIES, T.VolumeQuality), (T.TREND_VOLUME_LABELS, T.TrendVolumeLabel),
        (T.CONTRACTION_BASES, T.ContractionBasis),
        (T.DIVERGENCE_INDICATORS, T.DivergenceIndicator),
        (T.DIVERGENCE_KINDS, T.DivergenceKind), (T.DIVERGENCE_STATUSES, T.DivergenceStatus),
        (T.FAILED_MOVES, T.FailedMove), (T.FAILURE_KINDS, T.FailureKind),
        (T.CONFLICT_NAMES, T.ConflictName),
    ]
    for twin, lit in pairs:
        assert twin == typing.get_args(lit)


def test_tier3_dataclasses_frozen_and_hashable() -> None:
    objs = _tier3_instances()
    assert len(objs) == 13
    for obj in objs:
        assert hash(obj) is not None
        field = dataclasses.fields(obj)[0].name  # type: ignore[arg-type]
        with pytest.raises(FrozenInstanceError):
            setattr(obj, field, None)


def test_divergence_event_invariants() -> None:
    f = _fact()
    T.DivergenceEvent(f, "detected", None, None, None, True)
    T.DivergenceEvent(f, "confirmed", D, _sref(), None, True)
    T.DivergenceEvent(f, "confirmed", D, None, _trig(), True)
    T.DivergenceEvent(f, "invalidated", D, None, None, False)
    T.DivergenceEvent(f, "expired", D, None, None, False)
    bad = [
        ("detected", D, None, None), ("detected", None, _sref(), None),
        ("confirmed", None, _sref(), None), ("confirmed", D, None, None),
        ("confirmed", D, _sref(), _trig()), ("invalidated", None, None, None),
        ("expired", D, _sref(), None),
    ]
    for status, res, sref, trig in bad:
        with pytest.raises(ValueError, match="^DIV-06"):
            T.DivergenceEvent(  # type: ignore[arg-type]
                f, status, res, sref, trig, status in ("detected", "confirmed")
            )


def test_divergence_event_live_invariant() -> None:
    """DIV-08: detected is always live; invalidated and expired never are; confirmed either."""
    f = _fact()
    with pytest.raises(ValueError, match="^DIV-08"):
        T.DivergenceEvent(f, "detected", None, None, None, False)
    with pytest.raises(ValueError, match="^DIV-08"):
        T.DivergenceEvent(f, "invalidated", D, None, None, True)
    with pytest.raises(ValueError, match="^DIV-08"):
        T.DivergenceEvent(f, "expired", D, None, None, True)
    for live in (True, False):
        T.DivergenceEvent(f, "confirmed", D, _sref(), None, live)


def test_failed_breakout_move_matches_trigger() -> None:
    def make(move: str, direction: str) -> T.FailedBreakout:
        return T.FailedBreakout(
            move, "within_follow_through", _trig(direction), D, 1, Decimal(1),  # type: ignore[arg-type]
            "bullish", None, None,
        )

    make("failed_breakout", "breakout")
    make("failed_breakdown", "breakdown")
    for move, direction in (("failed_breakout", "breakdown"), ("failed_breakdown", "breakout")):
        with pytest.raises(ValueError, match="^FAIL-05"):
            make(move, direction)


def test_conflict_evidence_dates_ordered() -> None:
    name = "bullish_breakout_vs_weak_volume"
    T.Conflict(name, "daily", (D, D + dt.timedelta(days=1)))  # type: ignore[arg-type]
    for bad in ((), (D + dt.timedelta(days=1), D)):
        with pytest.raises(ValueError, match="^CFL-08"):
            T.Conflict(name, "daily", bad)  # type: ignore[arg-type]


def test_structure_ref_from_event() -> None:
    se = T.StructureEvent(
        "daily", "CHoCH", "bearish", "bullish", "low", Decimal(1), D,
        D + dt.timedelta(days=2), D + dt.timedelta(days=5), Decimal(2),
    )
    ref = T.StructureRef.from_event(se)
    assert (ref.type, ref.direction, ref.level_kind) == ("CHoCH", "bearish", "low")
    assert (ref.level_formed_on, ref.broken_on) == (se.level_formed_on, se.broken_on)


def _mirror(name: str) -> str:
    out = name
    for a, b in (
        ("bullish", "\0"), ("bearish", "bullish"), ("\0", "bearish"),
        ("above", "\1"), ("below", "above"), ("\1", "below"),
        ("improving", "\2"), ("deteriorating", "improving"), ("\2", "deteriorating"),
        ("breakout", "\3"), ("breakdown", "breakout"), ("\3", "breakdown"),
    ):
        out = out.replace(a, b)
    return out


def test_conflict_names_vocabulary() -> None:
    names = T.CONFLICT_NAMES
    assert len(names) == 12 and len(set(names)) == 12
    for n in names:
        assert re.fullmatch(r"(bullish|bearish)_(structure|breakout|breakdown)_vs_[a-z0-9_]+", n)
        assert _mirror(n) in names, n


# ---- Phase 24 Tier 4 types (TA-19..TA-22) ----
def _zref(low: str = "10", high: str = "11") -> T.ZoneRef:
    return T.ZoneRef(
        "tier1_zone", "daily", "support", Decimal(low), Decimal(high), ("pivot_low",), None
    )


def _szone(
    role: T.ZoneRole = "target_zone", label: T.ZoneLabel | None = "next_level"
) -> T.SetupZone:
    return T.SetupZone(
        role, label, "available", None, (_zref(),), Decimal(10), Decimal(11), Decimal(1), None
    )


def _uzone(
    role: T.ZoneRole = "target_zone",
    label: T.ZoneLabel | None = "next_level",
    reason: T.ReasonCode = "no_zone_beyond_price",
) -> T.SetupZone:
    return T.SetupZone(role, label, "unavailable", reason, (), None, None, None, None)


def _eref() -> T.EvidenceRef:
    return T.EvidenceRef("trend", "daily", "bullish", (D,), ())


def _setup(**kw: object) -> T.Setup:
    base: dict[str, object] = {
        "type": "bullish_breakout", "side": "bullish", "primary": True, "activated_on": D,
        "evidence": (_eref(),), "risk_factors": (),
        "entry_zone": _uzone("entry_zone", None, "not_defined_for_setup"),
        "target_zones": (_szone(),),
        "invalidation_zone": _szone("invalidation_zone", "broken_level"),
        "zone_distance_ratio": Decimal(1), "zone_distance_ratio_reason": None,
    }
    base.update(kw)
    return T.Setup(**base)  # type: ignore[arg-type]


def _scn(side: T.SynthSide, reason: T.ReasonCode = "no_daily_evidence") -> T.Scenario:
    return T.Scenario(side, "unavailable", reason, None, None, (), None, None, None, None)


def _cmps(reading: T.ComponentReading = "unavailable") -> tuple[T.EvidenceComponent, ...]:
    return tuple(
        T.EvidenceComponent(
            n, ("none_listed" if n == "conflicts" and reading != "unavailable" else reading), ()
        )
        for n in T.COMPONENT_NAMES
    )


def _synth(**kw: object) -> T.SynthesisSet:
    base: dict[str, object] = {
        "timeframe": "daily", "status": "unavailable", "reason": "no_daily_evidence",
        "setups": (), "scenarios": tuple(_scn(s) for s in T.SYNTH_SIDES),
        "components": _cmps(),
    }
    base.update(kw)
    return T.SynthesisSet(**base)  # type: ignore[arg-type]


def test_tier4_literal_twins_match_literals() -> None:
    pairs = [
        (T.SETUP_TYPES, T.SetupType), (T.SYNTH_SIDES, T.SynthSide),
        (T.AVAILABILITIES, T.Availability), (T.REASON_CODES, T.ReasonCode),
        (T.EVIDENCE_KINDS, T.EvidenceKind), (T.ZONE_ROLES, T.ZoneRole),
        (T.ZONE_LABELS, T.ZoneLabel), (T.ZONE_ORIGINS, T.ZoneOrigin),
        (T.SCENARIO_CONDITIONS, T.ScenarioCondition),
        (T.SCENARIO_IMPLICATIONS, T.ScenarioImplication),
        (T.COMPONENT_NAMES, T.ComponentName), (T.COMPONENT_READINGS, T.ComponentReading),
    ]
    assert len(pairs) == 12
    for twin, lit in pairs:
        assert twin == typing.get_args(lit)


def test_tier4_constant_tables() -> None:
    assert tuple(T.REF_NAMES) == T.EVIDENCE_KINDS
    assert tuple(T.SETUP_FIXED_SIDES) == T.SETUP_TYPES
    assert set(T.PULLBACK_SETUPS) <= set(T.SETUP_TYPES)


def test_tier4_dataclasses_frozen_and_hashable() -> None:
    objs = [
        _eref(), _zref(), _szone(), _setup(), _scn("bullish"),
        T.EvidenceComponent("trend_structure", "bullish", ()), _synth(),
    ]
    assert len(objs) == 7
    for obj in objs:
        assert hash(obj) is not None
        field = dataclasses.fields(obj)[0].name  # type: ignore[arg-type]
        with pytest.raises(FrozenInstanceError):
            setattr(obj, field, None)


def test_zone_never_a_single_price() -> None:
    """ZON-01: an available zone has price_low strictly below price_high."""
    with pytest.raises(ValueError, match="^ZON-01"):
        _zref("11", "11")
    with pytest.raises(ValueError, match="^ZON-01"):
        T.SetupZone(
            "target_zone", "next_level", "available", None, (_zref(),),
            Decimal(11), Decimal(10), Decimal(1), None,
        )
    with pytest.raises(ValueError, match="^ZON-01"):
        T.SetupZone(
            "target_zone", "next_level", "unavailable", "no_zone_beyond_price", (),
            Decimal(10), None, None, None,
        )
    with pytest.raises(ValueError, match="^ZON-01"):
        T.SetupZone("target_zone", "next_level", "unavailable", None, (), None, None, None, None)
    with pytest.raises(ValueError, match="^ZON-01"):
        T.ZoneRef("breakout_trigger", "daily", "support", Decimal(1), Decimal(2), (), D)


def test_evidence_ref_name_in_vocabulary() -> None:
    """SYN-05: a reference name must belong to its kind's closed vocabulary."""
    with pytest.raises(ValueError, match="^SYN-05"):
        T.EvidenceRef("trend", "daily", "BOS", (D,), ())
    with pytest.raises(ValueError, match="^SYN-05"):
        _setup(evidence=())


def test_setup_entry_and_invalidation_invariants() -> None:
    """ZON-05: only a pullback has an entry zone; ZON-04: no invalidation voids targets."""
    with pytest.raises(ValueError, match="^ZON-05"):
        _setup(entry_zone=_szone("entry_zone", "level"))
    _setup(type="pullback_bullish_trend", entry_zone=_szone("entry_zone", "level"))
    with pytest.raises(ValueError, match="^ZON-04"):
        _setup(invalidation_zone=_uzone("invalidation_zone", "broken_level", "no_invalidation"))
    _setup(
        invalidation_zone=_uzone("invalidation_zone", "broken_level", "no_invalidation"),
        target_zones=(_uzone(reason="no_invalidation"),),
        zone_distance_ratio=None, zone_distance_ratio_reason="no_invalidation",
    )
    with pytest.raises(ValueError, match="^ZON-09"):
        _setup(zone_distance_ratio=Decimal(-1))
    with pytest.raises(ValueError, match="^ZON-09"):
        _setup(target_zones=(_uzone(),), zone_distance_ratio=Decimal(1))


def _zero_inv() -> T.SetupZone:
    return T.SetupZone(
        "invalidation_zone", "range_bounds", "available", None, (_zref(),),
        Decimal(9), Decimal(12), Decimal(0), None,
    )


def test_zon09_ratio_reason_invariants() -> None:
    """ZON-09: exactly one of ratio and reason; each reason keeps its precondition."""
    no_target = {"target_zones": (_uzone(),)}
    # valid forms
    _setup(zone_distance_ratio=None, zone_distance_ratio_reason="no_zone_beyond_price", **no_target)
    _setup(
        invalidation_zone=_zero_inv(), zone_distance_ratio=None,
        zone_distance_ratio_reason="close_inside_invalidation_zone",
    )
    bad: list[dict[str, object]] = [
        {"zone_distance_ratio_reason": "no_zone_beyond_price"},  # both set
        {"zone_distance_ratio": None},  # neither set
        {"zone_distance_ratio": None, "zone_distance_ratio_reason": "no_zone_at_level"},
        {
            "invalidation_zone": _uzone("invalidation_zone", "broken_level", "no_invalidation"),
            "target_zones": (_uzone(reason="no_invalidation"),),
            "zone_distance_ratio": None, "zone_distance_ratio_reason": "no_zone_beyond_price",
        },
        {
            "zone_distance_ratio": None,
            "zone_distance_ratio_reason": "close_inside_invalidation_zone",
        },
        {"invalidation_zone": _zero_inv()},  # ratio set at zero distance
        {"zone_distance_ratio": None, "zone_distance_ratio_reason": "no_zone_beyond_price"},
    ]
    for kw in bad:
        with pytest.raises(ValueError, match="^ZON-09"):
            _setup(**kw)


def test_setup_side_invariants() -> None:
    """SET-08: a fixed-side type keeps its side; trend_continuation is bullish or bearish."""
    with pytest.raises(ValueError, match="^SET-08"):
        _setup(side="bearish")
    with pytest.raises(ValueError, match="^SET-08"):
        _setup(type="trend_continuation", side="neutral")
    _setup(type="trend_continuation", side="bearish")


def test_scenario_invariants() -> None:
    """SCN-01: available needs text and bounds; unavailable carries only a reason."""
    with pytest.raises(ValueError, match="^SCN-01"):
        T.Scenario(
            "bullish", "available", None, "close_below_support", "bearish_structure_weakens",
            (_zref(),), Decimal(1), Decimal(2), None, None,
        )
    with pytest.raises(ValueError, match="^SCN-01"):
        T.Scenario(
            "bearish", "unavailable", "no_support_zone", "close_below_support", None,
            (), None, None, None, None,
        )
    T.Scenario(
        "bearish", "available", None, "close_below_support",
        "bearish_continuation_evidence_strengthens", (_zref(),), Decimal(1), Decimal(2),
        None, "text",
    )


def test_component_invariants() -> None:
    """CMP-01: conflicts reads listed/none_listed; every other component is directional."""
    with pytest.raises(ValueError, match="^CMP-01"):
        T.EvidenceComponent("conflicts", "bullish", ())
    with pytest.raises(ValueError, match="^CMP-01"):
        T.EvidenceComponent("momentum", "listed", ())


def test_syn01_bar_dates_mismatch_unavailable_invariant() -> None:
    """SYN-01: bar_dates_mismatch is an accepted unavailable reason; scenarios must carry it."""
    ok = _synth(
        reason="bar_dates_mismatch",
        scenarios=tuple(_scn(s, "bar_dates_mismatch") for s in T.SYNTH_SIDES),
    )
    assert ok.reason == "bar_dates_mismatch"
    with pytest.raises(ValueError, match="^SYN-01"):
        _synth(reason="bar_dates_mismatch")
    with pytest.raises(ValueError, match="^SYN-01"):
        _synth(
            reason="no_zone_beyond_price",
            scenarios=tuple(_scn(s, "no_zone_beyond_price") for s in T.SYNTH_SIDES),
        )


def test_synthesis_set_invariants() -> None:
    """SCN-01 / CMP-01 / SET-08 / SYN-01: ordering, primary and unavailable-state invariants."""
    with pytest.raises(ValueError, match="^SCN-01"):
        _synth(scenarios=(_scn("bullish"), _scn("neutral")))
    with pytest.raises(ValueError, match="^SCN-01"):
        _synth(scenarios=(_scn("neutral"), _scn("bullish"), _scn("bearish")))
    with pytest.raises(ValueError, match="^CMP-01"):
        _synth(components=tuple(reversed(_cmps())))
    first = _setup(type="failed_breakdown", side="bullish")
    second = _setup(primary=False)
    avail: dict[str, object] = {
        "status": "available", "reason": None, "components": _cmps("neutral"),
    }
    ok = _synth(setups=(first, second), **avail)
    assert ok.setups[0].primary
    with pytest.raises(ValueError, match="^SET-08"):
        _synth(setups=(first, first), **avail)
    with pytest.raises(ValueError, match="^SET-08"):
        _synth(setups=(_setup(primary=False),), **avail)
    with pytest.raises(ValueError, match="^SET-08"):
        _synth(setups=(second, first), **avail)
    with pytest.raises(ValueError, match="^SYN-01"):
        _synth(setups=(first,))
    with pytest.raises(ValueError, match="^SYN-01"):
        _synth(timeframe="weekly")
    with pytest.raises(ValueError, match="^SYN-01"):
        _synth(status="available", reason="no_daily_evidence", components=_cmps("neutral"))
