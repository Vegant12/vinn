"""TA-11 / TA-12: decomposable confidence, family ceiling, single event constructor."""

from __future__ import annotations

import ast
import datetime as dt
import itertools
from decimal import Decimal
from pathlib import Path

import pytest

from engine.ta import pattern_confidence
from engine.ta.pattern_confidence import (
    COMPONENT_MAX,
    breakout_volume_points,
    build_event,
    compose,
    duration_points,
    move_points,
    similarity_points,
    touch_points,
    trend_context_points,
)
from engine.ta.types import (
    CONFIDENCE_BANDS,
    CONFIDENCE_COMPONENTS,
    PATTERN_FAMILIES,
    TEXTBOOK_BIAS,
    ConfidenceComponent,
    LevelSpec,
    PatternCandidate,
    PatternEvent,
    PatternFamily,
    PatternLevel,
    Trend,
)

D = Decimal


def _points(*values: int) -> tuple[tuple[ConfidenceComponent, int], ...]:
    return tuple(zip(CONFIDENCE_COMPONENTS, values, strict=True))


def _all_combinations() -> list[tuple[tuple[ConfidenceComponent, int], ...]]:
    ranges = (range(COMPONENT_MAX[c] + 1) for c in CONFIDENCE_COMPONENTS)
    return [_points(*combo) for combo in itertools.product(*ranges)]


def test_conf05_move_points_boundaries() -> None:
    """CONF-05: move points at the ATR multiples."""
    assert move_points(D(60), D(10)) == 2
    assert move_points(D("59.99"), D(10)) == 1
    assert move_points(D(40), D(10)) == 1
    assert move_points(D(39), D(10)) == 0
    assert move_points(D(-60), D(10)) == 2


def test_conf09_similarity_points_boundaries() -> None:
    """CONF-09: similarity gap against its gate tolerance."""
    tol = D(30)
    assert similarity_points(D("9.9"), tol) == 2
    assert similarity_points(D(10), tol) == 1
    assert similarity_points(D("20.1"), tol) == 1
    assert similarity_points(D("20.2"), tol) == 0
    assert similarity_points(D(0), D(0)) == 0
    assert similarity_points(D(0), D(-1)) == 0


def test_conf10_touch_points() -> None:
    """CONF-10: touches on both, one or no line."""
    assert touch_points(3, 3) == 2
    assert touch_points(3, 2) == 1
    assert touch_points(2, 3) == 1
    assert touch_points(2, 2) == 0


def test_conf06_duration_points_boundaries() -> None:
    """CONF-06: duration within the inner half of the family's range."""
    assert duration_points(40, 10, 130) == 1
    assert duration_points(39, 10, 130) == 0
    assert duration_points(100, 10, 130) == 1
    assert duration_points(101, 10, 130) == 0


_BULL_ONLY = (
    "double_top", "head_and_shoulders", "rising_wedge",
    "ascending_triangle", "bull_flag", "cup_and_handle",
)
_BEAR_ONLY = (
    "double_bottom", "inverse_head_and_shoulders", "falling_wedge",
    "descending_triangle", "bear_flag",
)
_TRENDS: tuple[Trend, ...] = ("bullish", "bearish", "sideways", "insufficient_data")


@pytest.mark.parametrize("family", PATTERN_FAMILIES)
def test_conf07_trend_context_table(family: PatternFamily) -> None:
    """CONF-07: trend context for every family and trend."""
    for trend in _TRENDS:
        got = trend_context_points(family, TEXTBOOK_BIAS[family], trend)
        if family in _BULL_ONLY:
            expected = int(trend == "bullish")
        elif family in _BEAR_ONLY:
            expected = int(trend == "bearish")
        elif family == "symmetrical_triangle":
            expected = int(trend in ("bullish", "bearish"))
        else:  # pennant with neutral bias
            expected = 0
        assert got == expected, (family, trend)


def test_conf07_pennant_follows_bias() -> None:
    """CONF-07: a pennant reads its pole's direction."""
    assert trend_context_points("pennant", "bullish", "bullish") == 1
    assert trend_context_points("pennant", "bullish", "bearish") == 0
    assert trend_context_points("pennant", "bearish", "bearish") == 1
    assert trend_context_points("pennant", "bearish", "sideways") == 0


def test_conf08_breakout_volume_points() -> None:
    """CONF-08: breakout volume ratio boundaries."""
    assert breakout_volume_points(None) == 0
    assert breakout_volume_points(D("1.49")) == 0
    assert breakout_volume_points(D("1.5")) == 1
    assert breakout_volume_points(D("1.99")) == 1
    assert breakout_volume_points(D("2.0")) == 2


def test_conf02_compose_validates_components() -> None:
    """CONF-02: names in order and points in range."""
    good = _points(1, 1, 1, 1, 1, 1)
    compose("double_top", good)
    with pytest.raises(ValueError, match="CONF-02"):
        compose("double_top", tuple(reversed(good)))
    with pytest.raises(ValueError, match="CONF-02"):
        compose("double_top", good[:5])
    with pytest.raises(ValueError, match="CONF-02"):
        compose("double_top", _points(-1, 1, 1, 1, 1, 1))
    with pytest.raises(ValueError, match="CONF-02"):
        compose("double_top", _points(3, 1, 1, 1, 1, 1))
    with pytest.raises(ValueError, match="CONF-02"):
        compose("double_top", _points(0, 0, 2, 0, 0, 0))


def test_conf03_band_thresholds() -> None:
    """CONF-03: total points to band."""
    assert compose("double_top", _points(2, 2, 1, 2, 1, 0)) == ("high", "high", False)
    assert compose("double_top", _points(2, 2, 1, 1, 1, 0)) == ("medium", "high", False)
    assert compose("double_top", _points(2, 2, 1, 0, 0, 0)) == ("medium", "high", False)
    assert compose("double_top", _points(2, 2, 0, 0, 0, 0)) == ("low", "high", False)


def test_conf04_cup_ceiling_applied() -> None:
    """CONF-04: the cup never exceeds medium."""
    assert compose("cup_and_handle", _points(2, 2, 1, 2, 1, 2)) == ("medium", "medium", True)
    assert compose("cup_and_handle", _points(2, 2, 1, 1, 0, 0)) == ("medium", "medium", False)


def test_conf01_every_band_is_ordinal() -> None:
    """CONF-01: exhaustive over all combinations, every band is an ordinal member."""
    combos = _all_combinations()
    assert len(combos) == 324
    for family in PATTERN_FAMILIES:
        for pts in combos:
            band, ceiling, _ = compose(family, pts)
            assert band in CONFIDENCE_BANDS
            assert ceiling in CONFIDENCE_BANDS


# --- Task 2: build_event, the cup property, the mutant and the single-constructor scan ---------

_TODAY = dt.date(2026, 1, 5)


def _candidate(
    family: PatternFamily = "double_top",
    static: tuple[tuple[ConfidenceComponent, int], ...] = _points(1, 1, 1, 1, 1, 0)[:5],
) -> PatternCandidate:
    return PatternCandidate(
        timeframe="daily", family=family, textbook_bias=TEXTBOOK_BIAS[family],
        anchors=(), lines=(), level_specs=(LevelSpec("neckline", "down", D(100), None),),
        created_on=_TODAY, created_index=10, reference_atr=D(2), height=D(10),
        static_points=static,
    )


_LEVELS = (
    PatternLevel("neckline", "down", D(100)),
    PatternLevel("invalidation", "up", D(110)),
)


def _build(candidate: PatternCandidate, *, breakout_points: int = 0, confirmed: bool = False,
           levels: tuple[PatternLevel, ...] = _LEVELS) -> PatternEvent:
    return build_event(
        candidate, status="confirmed" if confirmed else "developing",
        confirmed_on=_TODAY if confirmed else None,
        confirmed_side="down" if confirmed else None,
        invalidated_on=None, levels=levels, breakout_points=breakout_points,
    )


def test_conf02_build_event_composes_points() -> None:
    """CONF-02: build_event appends breakout_volume and matches compose."""
    cand = _candidate()
    ev = _build(cand)
    assert ev.confidence_points == (*cand.static_points, ("breakout_volume", 0))
    assert (ev.confidence, ev.confidence_ceiling, ev.ceiling_applied) == compose(
        "double_top", ev.confidence_points
    )
    ev2 = _build(cand, breakout_points=2, confirmed=True)
    assert ev2.confidence_points[-1] == ("breakout_volume", 2)


def test_conf08_build_event_rejects_early_breakout_points() -> None:
    """CONF-08: breakout points need a confirmation."""
    with pytest.raises(ValueError, match="CONF-08"):
        _build(_candidate(), breakout_points=1)


def test_conf02_build_event_rejects_bad_static_names() -> None:
    """CONF-02: static components must be the first five in order."""
    bad = (("similarity", 1), ("swing_prominence", 1), ("duration", 1),
           ("reaction_depth", 1), ("trend_context", 1))
    with pytest.raises(ValueError, match="CONF-02"):
        _build(_candidate(static=bad))  # type: ignore[arg-type]


def test_pstat06_build_event_requires_levels() -> None:
    """PSTAT-06: needs a breakout/neckline and an invalidation level."""
    with pytest.raises(ValueError, match="PSTAT-06"):
        _build(_candidate(), levels=(PatternLevel("invalidation", "up", D(110)),))
    with pytest.raises(ValueError, match="PSTAT-06"):
        _build(_candidate(), levels=(PatternLevel("neckline", "down", D(100)),))
    _build(_candidate(), levels=(
        PatternLevel("breakout", "up", D(100)), PatternLevel("invalidation", "down", D(90)),
    ))


def cup_band_violations() -> list[tuple[tuple[ConfidenceComponent, int], ...]]:
    """CONF-04 helper: combinations for which a cup reaches "high" via compose or build_event."""
    bad = []
    for pts in _all_combinations():
        via_compose = compose("cup_and_handle", pts)[0]
        cand = _candidate("cup_and_handle", static=pts[:5])
        via_event = _build(cand, breakout_points=pts[5][1], confirmed=pts[5][1] > 0).confidence
        if via_compose == "high" or via_event == "high":
            bad.append(pts)
    return bad


def test_conf04_cup_never_high_exhaustive() -> None:
    """CONF-04: no combination of points lets a cup be high; others can be."""
    assert cup_band_violations() == []
    combos = _all_combinations()
    for family in PATTERN_FAMILIES:
        if family == "cup_and_handle":
            continue
        assert any(compose(family, p)[0] == "high" for p in combos), family


def test_conf04_cup_mutant_is_caught(monkeypatch: pytest.MonkeyPatch) -> None:
    """CONF-04: removing the ceiling makes the property fail."""
    monkeypatch.setattr(
        pattern_confidence, "FAMILY_CEILING", {f: "high" for f in PATTERN_FAMILIES}
    )
    assert cup_band_violations() != []


REPO_ROOT = Path(__file__).resolve().parents[2]
_OWNER = "engine/ta/pattern_confidence.py"


def _event_constructors(root: Path) -> list[str]:
    found: list[str] = []
    files = [*(root / "engine").rglob("*.py"), *(root / "scripts").glob("*.py")]
    for path in sorted(files):
        rel = path.relative_to(root).as_posix()
        if rel.startswith("engine/tests/"):
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                fn = node.func
                if (isinstance(fn, ast.Name) and fn.id == "PatternEvent") or (
                    isinstance(fn, ast.Attribute) and fn.attr == "PatternEvent"
                ):
                    found.append(rel)
                    break
    return found


def test_conf04_single_event_constructor() -> None:
    """CONF-04: only pattern_confidence constructs PatternEvent."""
    assert _event_constructors(REPO_ROOT) == [_OWNER]


def test_conf04_scan_flags_another_module(tmp_path: Path) -> None:
    """CONF-04: the scanner bites on a second constructor and ignores tests."""
    for rel in (_OWNER, "engine/ta/other.py", "scripts/s.py", "engine/tests/test_x.py"):
        f = tmp_path / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text("x = PatternEvent(1)\ny = types.PatternEvent(2)\n", encoding="utf-8")
    assert _event_constructors(tmp_path) == ["engine/ta/other.py", _OWNER, "scripts/s.py"]
