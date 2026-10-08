"""TA-25 / criterion 4: 13 families x 7 case classes through the full pipeline.

Hermetic synthetic fixtures; no integration mark. Every cell runs detect_patterns and pattern_set
on a hand-built daily series with a known unambiguous answer (research Pitfall 9: golden tests
prove determinism only, these prove the geometry). The registry of 91 cells is guarded by
test_matrix_has_every_cell so the matrix cannot silently shrink.
"""
from __future__ import annotations

import datetime as dt
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Final

import pytest

from engine.compute.adjust import AdjustedBar
from engine.ta.indicators import compute_tf_indicators
from engine.ta.patterns import detect_patterns, pattern_set
from engine.ta.pivots import confirmed_as_of, detect_pivots
from engine.ta.structure import analyze_structure
from engine.ta.swings import pattern_context
from engine.ta.timeframes import to_timeframe
from engine.ta.types import (
    PATTERN_FAMILIES,
    TEXTBOOK_BIAS,
    LevelSide,
    PatternContext,
    PatternEvent,
    PatternFamily,
    PatternRecord,
    PatternSet,
)
from engine.tests.ta_fixtures import flat_bars, mirror_points, path_bars, staircase_bars

CASE_CLASSES: Final = (
    "detect", "reject", "developing_vs_confirmed", "invalidated", "multiple", "conflicting",
    "no_pattern",
)
Cell = Callable[[], None]
CASES: dict[tuple[PatternFamily, str], Cell] = {}


def cell(family: PatternFamily, case: str) -> Callable[[Cell], Cell]:
    """Register one (family, case class) matrix cell; a duplicate or unknown key is an error."""
    if family not in PATTERN_FAMILIES or case not in CASE_CLASSES:
        raise ValueError(f"unknown matrix cell ({family}, {case})")

    def register(fn: Cell) -> Cell:
        if (family, case) in CASES:
            raise ValueError(f"duplicate matrix cell ({family}, {case})")
        CASES[(family, case)] = fn
        return fn

    return register


# ---------------------------------------------------------------------------------------------
# Series builders
# ---------------------------------------------------------------------------------------------

_W = 20  # warm-up leg: ATR14 is available before the first turning point
_L = 8  # standard leg


@dataclass(frozen=True)
class Series:
    """A close path through `points` with `legs[i]` bars between consecutive points."""
    points: tuple[int | Decimal, ...]
    legs: tuple[int, ...]
    spread: int = 1

    def ext(self, point: int, leg: int = _L) -> Series:
        return Series((*self.points, point), (*self.legs, leg), self.spread)

    def drop_last(self) -> Series:
        return Series(self.points[:-1], self.legs[:-1], self.spread)

    def mirror(self, axis: int) -> Series:
        return Series(tuple(mirror_points(self.points, axis=axis)), self.legs, self.spread)


def _s(points: Sequence[int], legs: Sequence[int], spread: int = 1) -> Series:
    return Series(tuple(points), tuple(legs), spread)


_TL = [_W] + [_L] * 7  # nine-point triangle paths


def _context(bars: Sequence[AdjustedBar], days: Sequence[dt.date]) -> PatternContext:
    last = bars[-1].ts
    tf_bars = to_timeframe(bars, timeframe="daily", as_of=last, trading_days=list(days))
    pv = confirmed_as_of(detect_pivots(tf_bars), last)
    ind = compute_tf_indicators(tf_bars, trading_days=list(days))
    trend = analyze_structure(tf_bars, pv, ind.atr14).trend_by_bar
    return pattern_context(tf_bars, pv, ind, trend, timeframe="daily")


def _set(
    bars: Sequence[AdjustedBar], days: Sequence[dt.date]
) -> tuple[PatternSet, tuple[PatternRecord, ...]]:
    """Daily context as of the last bar -> (pattern_set, records)."""
    ctx = _context(bars, days)
    records = detect_patterns(ctx)
    return pattern_set(records, ctx), records


def _run(s: Series) -> tuple[PatternSet, tuple[PatternRecord, ...]]:
    bars, days = path_bars(s.points, s.legs, spread=s.spread)
    return _set(bars, days)


def _fam(records: Sequence[PatternRecord], family: str) -> list[PatternRecord]:
    return [r for r in records if r.event.candidate.family == family]


def _one(records: Sequence[PatternRecord], family: str) -> PatternRecord:
    found = _fam(records, family)
    assert len(found) == 1, [(r.event.candidate.family, r.event.status) for r in records]
    return found[0]


def _first(records: Sequence[PatternRecord], family: str) -> PatternRecord:
    """The earliest-created record of a family (records are ordered by creation)."""
    found = _fam(records, family)
    assert found, [(r.event.candidate.family, r.event.status) for r in records]
    return found[0]


def _families(events: Sequence[PatternEvent]) -> list[str]:
    return [e.candidate.family for e in events]


def _span(event: PatternEvent) -> tuple[int, int]:
    idx = [a.index for a in event.candidate.anchors]
    return min(idx), max(idx)


# ---------------------------------------------------------------------------------------------
# Fixtures: one table row per family
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Fixture:
    dev: Series  # textbook series, still developing at the last bar
    confirms: tuple[tuple[Series, LevelSide], ...]  # series extended with a breakout close
    invalid: Series  # series extended with a close beyond the invalidation level
    near_miss: Series  # one numeric gate missed
    multiple: Series  # at least two reported events, one of the family
    conflict: Series  # opposite-bias overlap (or the PAT-06 exclusion)
    conflict_string: str | None  # expected PatternSet.conflicts entry; None = PAT-06 exclusion


# Double bottom: L1 60, N 90, L2 58, rally to 80 settles L2; the neckline is 90.
_DB_DEV = _s([60, 100, 60, 90, 58, 80, 70], [_W, _L, _L, _L, _L, _L])
_TRIPLE_BOTTOM = _s([60, 100, 60, 90, 60, 90, 60, 80, 70], _TL)
_RANGE = _s([100, 60, 100, 60, 100, 70, 85], [_W] + [_L] * 5)  # equal highs and equal lows
# Head and shoulders: LS 90, T1 70, H 111, T2 70, RS 91, decline settles RS at the 70 neckline.
_HS_DEV = _s([100, 60, 90, 70, 111, 70, 91, 78, 84], _TL)
_HS_WEAK = _s([100, 60, 90, 70, 94, 70, 91, 78, 84], _TL)  # head 3 over the shoulder: too weak
# Cup: left rim 200, low 150, rounded dwell, right rim 199, handle low 190.
_CUP_DEV = _s([190, 200, 150, 152, 154, 199, 190, 195], [_W, 4, 8, 8, 20, 4, 4])
_CUP_V = _s([190, 200, 80, 82, 84, 199, 190, 195], [_W, 4, 8, 8, 20, 4, 4])  # depth above 50%
# Triangles and wedges.
_ASC = _s([100, 130, 110, 130, 114, 130, 118, 130, 122], _TL)
_ASC_VIOLATED = _s([100, 130, 110, 136, 114, 130, 118, 130, 122], _TL)
_ASC_FLAG = _s([100, 130, 110, 130, 114, 130, 118, 130, 122, 150, 143, 147, 140, 144],
               [*_TL, 5, 4, 4, 4, 4])
_SYM = _s([100, 140, 110, 136, 114, 132, 118, 128, 122], _TL)
_SYM_LOPSIDED = _s([100, 140, 110, 138, 120, 136, 130, 134, 138], _TL)
_SYM_WIDE = _s([100, 160, 115, 154, 121, 148, 127, 142, 133], _TL, spread=3)
_RW_DEV = _s([100, 130, 110, 134, 118, 138, 126, 130], [_W] + [_L] * 6)
_RW_PARALLEL = _s([100, 130, 110, 134, 114, 138, 118, 142, 122], _TL)
_RW_OVERLAP = _s([100, 130, 110, 134, 118, 138, 118, 130, 124], [_W] + [_L] * 7)
# Flags and pennant.
_BULL_DEV = _s([100, 102, 130, 123, 127, 120, 124], [20, 5, 4, 4, 4, 4])
_BULL_DEEP = _s([100, 102, 130, 113, 127, 110, 120], [20, 5, 4, 4, 4, 4])
_PEN_DEV = _s([100, 102, 130, 121, 127, 123, 125], [20, 5, 4, 4, 4, 4])
_DT_FLAG = _s([140, 150, 100, 150, 132, 148, 130, 136], [20, 8, 9, 4, 4, 4, 4])
_DT_PENNANT = _s([140, 150, 100, 150, 132, 146, 136, 142], [20, 8, 9, 4, 4, 4, 4])

_DB_FIX = Fixture(
    _DB_DEV, ((_DB_DEV.ext(110), "up"),), _DB_DEV.ext(40),
    _s([60, 100, 60, 90, 50, 80, 70], [_W, _L, _L, _L, _L, _L]),
    _TRIPLE_BOTTOM, _RANGE, "double_top_vs_double_bottom",
)
_DT_FIX = Fixture(
    _DB_DEV.mirror(80), ((_DB_DEV.ext(110).mirror(80), "down"),), _DB_DEV.ext(40).mirror(80),
    _s([60, 100, 60, 90, 50, 80, 70], [_W, _L, _L, _L, _L, _L]).mirror(80),
    _TRIPLE_BOTTOM.mirror(80), _RANGE, "double_top_vs_double_bottom",
)
_HS_FIX = Fixture(
    _HS_DEV, ((_HS_DEV.ext(60), "down"),), _HS_DEV.ext(120), _HS_WEAK, _HS_DEV, _HS_DEV,
    "double_bottom_vs_head_and_shoulders",
)
_IHS_FIX = Fixture(
    _HS_DEV.mirror(80), ((_HS_DEV.ext(60).mirror(80), "up"),), _HS_DEV.ext(120).mirror(80),
    _HS_WEAK.mirror(80), _HS_DEV.mirror(80), _HS_DEV.mirror(80),
    "double_top_vs_inverse_head_and_shoulders",
)
_CUP_FIX = Fixture(
    _CUP_DEV, ((_CUP_DEV.ext(215), "up"),), _CUP_DEV.ext(170), _CUP_V, _CUP_DEV, _CUP_DEV,
    "double_top_vs_cup_and_handle",
)
_ASC_FIX = Fixture(
    _ASC, ((_ASC.ext(145), "up"),), _ASC.ext(100), _ASC_VIOLATED, _ASC_FLAG, _ASC,
    "double_top_vs_ascending_triangle",
)
_DESC_FIX = Fixture(
    _ASC.mirror(115), ((_ASC.ext(145).mirror(115), "down"),), _ASC.ext(100).mirror(115),
    _ASC_VIOLATED.mirror(115), _ASC_FLAG.mirror(115), _ASC.mirror(115),
    "double_bottom_vs_descending_triangle",
)
_SYM_FIX = Fixture(
    _SYM, ((_SYM.ext(90), "down"), (_SYM.ext(150), "up")), _SYM.ext(90).ext(150),
    _SYM_LOPSIDED, _SYM_WIDE, _SYM_WIDE, None,
)
_RW_FIX = Fixture(
    _RW_DEV, ((_RW_DEV.ext(100), "down"),), _RW_DEV.ext(150), _RW_PARALLEL,
    _RW_OVERLAP, _RW_OVERLAP, None,
)
_FW_FIX = Fixture(
    _RW_DEV.mirror(115), ((_RW_DEV.ext(100).mirror(115), "up"),), _RW_DEV.ext(150).mirror(115),
    _RW_PARALLEL.mirror(115), _RW_OVERLAP.mirror(115), _RW_OVERLAP.mirror(115), None,
)
_BULL_FIX = Fixture(
    _BULL_DEV, ((_BULL_DEV.ext(145, 6), "up"),), _BULL_DEV.ext(100, 6), _BULL_DEEP,
    _ASC_FLAG, _DT_FLAG, "double_top_vs_bull_flag",
)
_BEAR_FIX = Fixture(
    _BULL_DEV.mirror(115), ((_BULL_DEV.ext(145, 6).mirror(115), "down"),),
    _BULL_DEV.ext(100, 6).mirror(115), _BULL_DEEP.mirror(115), _ASC_FLAG.mirror(115),
    _DT_FLAG.mirror(115), "double_bottom_vs_bear_flag",
)
_PEN_FIX = Fixture(
    _PEN_DEV, ((_PEN_DEV.ext(145, 6), "up"),), _PEN_DEV.ext(100, 6), _BULL_DEV,
    _DT_PENNANT, _DT_PENNANT, "double_top_vs_pennant",
)

FIX: Final[dict[PatternFamily, Fixture]] = {
    "double_top": _DT_FIX,
    "double_bottom": _DB_FIX,
    "head_and_shoulders": _HS_FIX,
    "inverse_head_and_shoulders": _IHS_FIX,
    "ascending_triangle": _ASC_FIX,
    "descending_triangle": _DESC_FIX,
    "symmetrical_triangle": _SYM_FIX,
    "rising_wedge": _RW_FIX,
    "falling_wedge": _FW_FIX,
    "bull_flag": _BULL_FIX,
    "bear_flag": _BEAR_FIX,
    "pennant": _PEN_FIX,
    "cup_and_handle": _CUP_FIX,
}


# ---------------------------------------------------------------------------------------------
# Generic checks (each runs the full orchestrated pipeline)
# ---------------------------------------------------------------------------------------------


def _check_detect(family: PatternFamily) -> None:
    out, records = _run(FIX[family].dev)
    found = _fam(records, family)
    assert found, [r.event.candidate.family for r in records]
    assert family in _families(out.events)
    bias = found[0].event.candidate.textbook_bias
    if family == "pennant":  # FLAG-06: a pennant's bias follows its pole (the fixture's is up)
        assert bias == "bullish"
    else:
        assert bias == TEXTBOOK_BIAS[family]


def _check_reject(family: PatternFamily) -> None:
    fx = FIX[family]
    # the textbook series must detect, else the near-miss assertion is vacuous
    assert _fam(_run(fx.dev)[1], family)
    out, records = _run(fx.near_miss)
    assert not _fam(records, family)
    assert family not in _families(out.events)


def _check_developing_vs_confirmed(family: PatternFamily) -> None:
    fx = FIX[family]
    _, dev = _run(fx.dev)
    rec = _first(dev, family)
    assert rec.event.status == "developing"
    assert rec.confirmed_index is None and rec.event.confirmed_on is None
    expected_side = None if TEXTBOOK_BIAS[family] == "neutral" else (
        "up" if TEXTBOOK_BIAS[family] == "bullish" else "down"
    )
    for series, side in fx.confirms:
        out, records = _run(series)
        done = _first(records, family)
        assert done.event.status == "confirmed"
        assert done.confirmed_index is not None
        assert done.confirmed_index > done.event.candidate.created_index
        assert done.event.confirmed_on is not None
        assert done.event.confirmed_on > done.event.candidate.created_on
        assert done.event.confirmed_side == side
        if expected_side is not None:
            assert side == expected_side
        assert done.event in out.events


def _check_invalidated(family: PatternFamily) -> None:
    out, records = _run(FIX[family].invalid)
    rec = _one(records, family)
    assert rec.event.status == "invalidated"
    assert rec.invalidated_index is not None
    assert rec.event.invalidated_on is not None
    assert rec.event in out.events


def _check_multiple(family: PatternFamily) -> None:
    out, _ = _run(FIX[family].multiple)
    assert len(out.events) >= 2, _families(out.events)
    assert family in _families(out.events)


def _check_conflicting(family: PatternFamily) -> None:
    fx = FIX[family]
    out, _ = _run(fx.conflict)
    assert family in _families(out.events)
    if fx.conflict_string is not None:
        assert fx.conflict_string in out.conflicts, (out.conflicts, _families(out.events))
        other = next(f for f in fx.conflict_string.split("_vs_") if f != family)
        assert other in _families(out.events)
        return
    # PAT-06 exclusion: wedges and neutral instances overlap opposite-bias instances but never
    # appear in a conflict string.
    mine = [e for e in out.events if e.candidate.family == family]
    others = [e for e in out.events if e.candidate.family != family]
    biases = {e.candidate.textbook_bias for e in others}
    if TEXTBOOK_BIAS[family] == "neutral":
        assert biases >= {"bullish", "bearish"}
        wanted = [e for e in others if e.candidate.textbook_bias != "neutral"]
    else:
        opposite = "bullish" if TEXTBOOK_BIAS[family] == "bearish" else "bearish"
        wanted = [e for e in others if e.candidate.textbook_bias == opposite]
    assert wanted, _families(out.events)
    lo, hi = _span(mine[0])
    assert any(_span(e)[0] <= hi and lo <= _span(e)[1] for e in wanted)
    assert not any(family in c for c in out.conflicts), out.conflicts


def _check_no_pattern(family: PatternFamily) -> None:
    flat = _set(*flat_bars(300, volume=1000))
    ramp = _set(*staircase_bars(steps=30, step=Decimal(1), bars_per_step=10))
    for out, records in (flat, ramp):
        assert not _fam(records, family)
        assert family not in _families(out.events)


# ---------------------------------------------------------------------------------------------
# The 91 cells: 13 families x 7 case classes
# ---------------------------------------------------------------------------------------------

# double_top ---------------------------------------------------------------------------------


@cell("double_top", "detect")
def dt_detect() -> None:
    """TA-25 double_top detect: P1 100-ish, N 70, P2 within one ATR, settled by a decline."""
    _check_detect("double_top")


@cell("double_top", "reject")
def dt_reject() -> None:
    """TA-25 double_top reject: a second peak 12 points off P1 fails DBL-02."""
    _check_reject("double_top")


@cell("double_top", "developing_vs_confirmed")
def dt_dev_conf() -> None:
    """TA-25 double_top lifecycle: developing above the neckline, confirmed by a close below."""
    _check_developing_vs_confirmed("double_top")


@cell("double_top", "invalidated")
def dt_invalid() -> None:
    """TA-25 double_top invalidated: a close above the higher peak."""
    _check_invalidated("double_top")


@cell("double_top", "multiple")
def dt_multiple() -> None:
    """TA-25 double_top multiple: a triple top yields two overlapping double tops and a bottom."""
    _check_multiple("double_top")


@cell("double_top", "conflicting")
def dt_conflicting() -> None:
    """TA-25 double_top conflicting: equal highs and lows also form a double bottom."""
    _check_conflicting("double_top")


@cell("double_top", "no_pattern")
def dt_none() -> None:
    """TA-25 double_top no_pattern: a flat series and a staircase ramp yield nothing."""
    _check_no_pattern("double_top")


# double_bottom ------------------------------------------------------------------------------


@cell("double_bottom", "detect")
def db_detect() -> None:
    """TA-25 double_bottom detect: L1, N 90, L2 within one ATR, settled by a rally."""
    _check_detect("double_bottom")


@cell("double_bottom", "reject")
def db_reject() -> None:
    """TA-25 double_bottom reject: a second low 8 points off L1 fails DBL-02."""
    _check_reject("double_bottom")


@cell("double_bottom", "developing_vs_confirmed")
def db_dev_conf() -> None:
    """TA-25 double_bottom lifecycle: developing under the neckline, confirmed above it."""
    _check_developing_vs_confirmed("double_bottom")


@cell("double_bottom", "invalidated")
def db_invalid() -> None:
    """TA-25 double_bottom invalidated: a close below the lower low."""
    _check_invalidated("double_bottom")


@cell("double_bottom", "multiple")
def db_multiple() -> None:
    """TA-25 double_bottom multiple: a triple bottom yields two overlapping double bottoms."""
    _check_multiple("double_bottom")


@cell("double_bottom", "conflicting")
def db_conflicting() -> None:
    """TA-25 double_bottom conflicting: equal highs and lows also form a double top."""
    _check_conflicting("double_bottom")


@cell("double_bottom", "no_pattern")
def db_none() -> None:
    """TA-25 double_bottom no_pattern: a flat series and a staircase ramp yield nothing."""
    _check_no_pattern("double_bottom")


# head_and_shoulders -------------------------------------------------------------------------


@cell("head_and_shoulders", "detect")
def hs_detect() -> None:
    """TA-25 head_and_shoulders detect: five settled swings with a prominent head."""
    _check_detect("head_and_shoulders")


@cell("head_and_shoulders", "reject")
def hs_reject() -> None:
    """TA-25 head_and_shoulders reject: a head only 3 above the shoulder fails HS-02."""
    _check_reject("head_and_shoulders")


@cell("head_and_shoulders", "developing_vs_confirmed")
def hs_dev_conf() -> None:
    """TA-25 head_and_shoulders lifecycle: developing above the neckline, then confirmed."""
    _check_developing_vs_confirmed("head_and_shoulders")


@cell("head_and_shoulders", "invalidated")
def hs_invalid() -> None:
    """TA-25 head_and_shoulders invalidated: a close above the head."""
    _check_invalidated("head_and_shoulders")


@cell("head_and_shoulders", "multiple")
def hs_multiple() -> None:
    """TA-25 head_and_shoulders multiple: the complex top also reports a double bottom."""
    _check_multiple("head_and_shoulders")


@cell("head_and_shoulders", "conflicting")
def hs_conflicting() -> None:
    """TA-25 head_and_shoulders conflicting: equal troughs form an overlapping double bottom."""
    _check_conflicting("head_and_shoulders")


@cell("head_and_shoulders", "no_pattern")
def hs_none() -> None:
    """TA-25 head_and_shoulders no_pattern: a flat series and a staircase ramp yield nothing."""
    _check_no_pattern("head_and_shoulders")


# inverse_head_and_shoulders -----------------------------------------------------------------


@cell("inverse_head_and_shoulders", "detect")
def ihs_detect() -> None:
    """TA-25 inverse_head_and_shoulders detect: the mirrored five-swing shape."""
    _check_detect("inverse_head_and_shoulders")


@cell("inverse_head_and_shoulders", "reject")
def ihs_reject() -> None:
    """TA-25 inverse_head_and_shoulders reject: a head only 3 under the shoulder fails HS-02."""
    _check_reject("inverse_head_and_shoulders")


@cell("inverse_head_and_shoulders", "developing_vs_confirmed")
def ihs_dev_conf() -> None:
    """TA-25 inverse_head_and_shoulders lifecycle: developing under the neckline, confirmed."""
    _check_developing_vs_confirmed("inverse_head_and_shoulders")


@cell("inverse_head_and_shoulders", "invalidated")
def ihs_invalid() -> None:
    """TA-25 inverse_head_and_shoulders invalidated: a close below the head."""
    _check_invalidated("inverse_head_and_shoulders")


@cell("inverse_head_and_shoulders", "multiple")
def ihs_multiple() -> None:
    """TA-25 inverse_head_and_shoulders multiple: the complex bottom also reports a double top."""
    _check_multiple("inverse_head_and_shoulders")


@cell("inverse_head_and_shoulders", "conflicting")
def ihs_conflicting() -> None:
    """TA-25 inverse_head_and_shoulders conflicting: equal peaks form an overlapping double top."""
    _check_conflicting("inverse_head_and_shoulders")


@cell("inverse_head_and_shoulders", "no_pattern")
def ihs_none() -> None:
    """TA-25 inverse_head_and_shoulders no_pattern: flat and staircase series yield nothing."""
    _check_no_pattern("inverse_head_and_shoulders")


# cup_and_handle -----------------------------------------------------------------------------


@cell("cup_and_handle", "detect")
def cup_detect() -> None:
    """TA-25 cup_and_handle detect: rounded cup, rims within tolerance, shallow handle."""
    _check_detect("cup_and_handle")


@cell("cup_and_handle", "reject")
def cup_reject() -> None:
    """TA-25 cup_and_handle reject: a cup deeper than CUP_DEPTH_PCT_MAX fails CUP-02."""
    _check_reject("cup_and_handle")


@cell("cup_and_handle", "developing_vs_confirmed")
def cup_dev_conf() -> None:
    """TA-25 cup_and_handle lifecycle: developing under the right rim, confirmed above it."""
    _check_developing_vs_confirmed("cup_and_handle")


@cell("cup_and_handle", "invalidated")
def cup_invalid() -> None:
    """TA-25 cup_and_handle invalidated: a close below the handle low."""
    _check_invalidated("cup_and_handle")


@cell("cup_and_handle", "multiple")
def cup_multiple() -> None:
    """TA-25 cup_and_handle multiple: the equal rims also report a double top."""
    _check_multiple("cup_and_handle")


@cell("cup_and_handle", "conflicting")
def cup_conflicting() -> None:
    """TA-25 cup_and_handle conflicting: the rims form a settled double top."""
    _check_conflicting("cup_and_handle")


@cell("cup_and_handle", "no_pattern")
def cup_none() -> None:
    """TA-25 cup_and_handle no_pattern: a flat series and a staircase ramp yield nothing."""
    _check_no_pattern("cup_and_handle")


# ascending_triangle -------------------------------------------------------------------------


@cell("ascending_triangle", "detect")
def asc_detect() -> None:
    """TA-25 ascending_triangle detect: flat highs on 130 over rising lows."""
    _check_detect("ascending_triangle")


@cell("ascending_triangle", "reject")
def asc_reject() -> None:
    """TA-25 ascending_triangle reject: a high 6 above the line violates containment."""
    _check_reject("ascending_triangle")


@cell("ascending_triangle", "developing_vs_confirmed")
def asc_dev_conf() -> None:
    """TA-25 ascending_triangle lifecycle: developing inside, confirmed by an upside close."""
    _check_developing_vs_confirmed("ascending_triangle")


@cell("ascending_triangle", "invalidated")
def asc_invalid() -> None:
    """TA-25 ascending_triangle invalidated: a close under the rising lower line."""
    _check_invalidated("ascending_triangle")


@cell("ascending_triangle", "multiple")
def asc_multiple() -> None:
    """TA-25 ascending_triangle multiple: the breakout pole also forms a bull flag."""
    _check_multiple("ascending_triangle")


@cell("ascending_triangle", "conflicting")
def asc_conflicting() -> None:
    """TA-25 ascending_triangle conflicting: the equal highs also form a double top."""
    _check_conflicting("ascending_triangle")


@cell("ascending_triangle", "no_pattern")
def asc_none() -> None:
    """TA-25 ascending_triangle no_pattern: a flat series and a staircase ramp yield nothing."""
    _check_no_pattern("ascending_triangle")


# descending_triangle ------------------------------------------------------------------------


@cell("descending_triangle", "detect")
def desc_detect() -> None:
    """TA-25 descending_triangle detect: flat lows on 100 under falling highs."""
    _check_detect("descending_triangle")


@cell("descending_triangle", "reject")
def desc_reject() -> None:
    """TA-25 descending_triangle reject: a low 6 under the line violates containment."""
    _check_reject("descending_triangle")


@cell("descending_triangle", "developing_vs_confirmed")
def desc_dev_conf() -> None:
    """TA-25 descending_triangle lifecycle: developing inside, confirmed by a downside close."""
    _check_developing_vs_confirmed("descending_triangle")


@cell("descending_triangle", "invalidated")
def desc_invalid() -> None:
    """TA-25 descending_triangle invalidated: a close over the falling upper line."""
    _check_invalidated("descending_triangle")


@cell("descending_triangle", "multiple")
def desc_multiple() -> None:
    """TA-25 descending_triangle multiple: the breakdown pole also forms a bear flag."""
    _check_multiple("descending_triangle")


@cell("descending_triangle", "conflicting")
def desc_conflicting() -> None:
    """TA-25 descending_triangle conflicting: the equal lows also form a double bottom."""
    _check_conflicting("descending_triangle")


@cell("descending_triangle", "no_pattern")
def desc_none() -> None:
    """TA-25 descending_triangle no_pattern: a flat series and a staircase ramp yield nothing."""
    _check_no_pattern("descending_triangle")


# symmetrical_triangle -----------------------------------------------------------------------


@cell("symmetrical_triangle", "detect")
def sym_detect() -> None:
    """TA-25 symmetrical_triangle detect: falling highs and rising lows of similar slope."""
    _check_detect("symmetrical_triangle")


@cell("symmetrical_triangle", "reject")
def sym_reject() -> None:
    """TA-25 symmetrical_triangle reject: a 0.2 slope ratio fails the TRI-03 symmetry band."""
    _check_reject("symmetrical_triangle")


@cell("symmetrical_triangle", "developing_vs_confirmed")
def sym_dev_conf() -> None:
    """TA-25 symmetrical_triangle lifecycle: two-sided while developing, then one side only."""
    _check_developing_vs_confirmed("symmetrical_triangle")


@cell("symmetrical_triangle", "invalidated")
def sym_invalid() -> None:
    """TA-25 symmetrical_triangle invalidated: a downside break reversed through the frozen line."""
    _check_invalidated("symmetrical_triangle")


@cell("symmetrical_triangle", "multiple")
def sym_multiple() -> None:
    """TA-25 symmetrical_triangle multiple: a wide triangle reports double tops and bottoms too."""
    _check_multiple("symmetrical_triangle")


@cell("symmetrical_triangle", "conflicting")
def sym_conflicting() -> None:
    """TA-25 symmetrical_triangle conflicting: PAT-06 excludes the neutral triangle."""
    _check_conflicting("symmetrical_triangle")


@cell("symmetrical_triangle", "no_pattern")
def sym_none() -> None:
    """TA-25 symmetrical_triangle no_pattern: a flat series and a staircase ramp yield nothing."""
    _check_no_pattern("symmetrical_triangle")


# rising_wedge -------------------------------------------------------------------------------


@cell("rising_wedge", "detect")
def rw_detect() -> None:
    """TA-25 rising_wedge detect: both lines rising, the lower steeper, converging."""
    _check_detect("rising_wedge")


@cell("rising_wedge", "reject")
def rw_reject() -> None:
    """TA-25 rising_wedge reject: parallel rising lines do not converge (TL-06)."""
    _check_reject("rising_wedge")


@cell("rising_wedge", "developing_vs_confirmed")
def rw_dev_conf() -> None:
    """TA-25 rising_wedge lifecycle: developing inside, confirmed under the lower line."""
    _check_developing_vs_confirmed("rising_wedge")


@cell("rising_wedge", "invalidated")
def rw_invalid() -> None:
    """TA-25 rising_wedge invalidated: a close above the last swing high."""
    _check_invalidated("rising_wedge")


@cell("rising_wedge", "multiple")
def rw_multiple() -> None:
    """TA-25 rising_wedge multiple: the wedge is reported beside an overlapping double bottom."""
    _check_multiple("rising_wedge")


@cell("rising_wedge", "conflicting")
def rw_conflicting() -> None:
    """TA-25 rising_wedge conflicting: PAT-06 excludes wedges from conflict strings."""
    _check_conflicting("rising_wedge")


@cell("rising_wedge", "no_pattern")
def rw_none() -> None:
    """TA-25 rising_wedge no_pattern: a flat series and a staircase ramp yield nothing."""
    _check_no_pattern("rising_wedge")


# falling_wedge ------------------------------------------------------------------------------


@cell("falling_wedge", "detect")
def fw_detect() -> None:
    """TA-25 falling_wedge detect: both lines falling, the upper steeper, converging."""
    _check_detect("falling_wedge")


@cell("falling_wedge", "reject")
def fw_reject() -> None:
    """TA-25 falling_wedge reject: parallel falling lines do not converge (TL-06)."""
    _check_reject("falling_wedge")


@cell("falling_wedge", "developing_vs_confirmed")
def fw_dev_conf() -> None:
    """TA-25 falling_wedge lifecycle: developing inside, confirmed over the upper line."""
    _check_developing_vs_confirmed("falling_wedge")


@cell("falling_wedge", "invalidated")
def fw_invalid() -> None:
    """TA-25 falling_wedge invalidated: a close below the last swing low."""
    _check_invalidated("falling_wedge")


@cell("falling_wedge", "multiple")
def fw_multiple() -> None:
    """TA-25 falling_wedge multiple: the wedge is reported beside an overlapping double top."""
    _check_multiple("falling_wedge")


@cell("falling_wedge", "conflicting")
def fw_conflicting() -> None:
    """TA-25 falling_wedge conflicting: PAT-06 excludes wedges from conflict strings."""
    _check_conflicting("falling_wedge")


@cell("falling_wedge", "no_pattern")
def fw_none() -> None:
    """TA-25 falling_wedge no_pattern: a flat series and a staircase ramp yield nothing."""
    _check_no_pattern("falling_wedge")


# bull_flag ----------------------------------------------------------------------------------


@cell("bull_flag", "detect")
def bull_detect() -> None:
    """TA-25 bull_flag detect: an upward pole then a falling parallel channel."""
    _check_detect("bull_flag")


@cell("bull_flag", "reject")
def bull_reject() -> None:
    """TA-25 bull_flag reject: a retracement beyond FLAG_MAX_RETRACE fails FLAG-03."""
    _check_reject("bull_flag")


@cell("bull_flag", "developing_vs_confirmed")
def bull_dev_conf() -> None:
    """TA-25 bull_flag lifecycle: developing in the channel, confirmed above the upper line."""
    _check_developing_vs_confirmed("bull_flag")


@cell("bull_flag", "invalidated")
def bull_invalid() -> None:
    """TA-25 bull_flag invalidated: a close under the lowest consolidation low."""
    _check_invalidated("bull_flag")


@cell("bull_flag", "multiple")
def bull_multiple() -> None:
    """TA-25 bull_flag multiple: a confirmed ascending triangle's breakout is the flag's pole."""
    _check_multiple("bull_flag")


@cell("bull_flag", "conflicting")
def bull_conflicting() -> None:
    """TA-25 bull_flag conflicting: a double top whose second peak is the pole end."""
    _check_conflicting("bull_flag")


@cell("bull_flag", "no_pattern")
def bull_none() -> None:
    """TA-25 bull_flag no_pattern: a flat series and a staircase ramp yield nothing."""
    _check_no_pattern("bull_flag")


# bear_flag ----------------------------------------------------------------------------------


@cell("bear_flag", "detect")
def bear_detect() -> None:
    """TA-25 bear_flag detect: a downward pole then a rising parallel channel."""
    _check_detect("bear_flag")


@cell("bear_flag", "reject")
def bear_reject() -> None:
    """TA-25 bear_flag reject: a retracement beyond FLAG_MAX_RETRACE fails FLAG-03."""
    _check_reject("bear_flag")


@cell("bear_flag", "developing_vs_confirmed")
def bear_dev_conf() -> None:
    """TA-25 bear_flag lifecycle: developing in the channel, confirmed under the lower line."""
    _check_developing_vs_confirmed("bear_flag")


@cell("bear_flag", "invalidated")
def bear_invalid() -> None:
    """TA-25 bear_flag invalidated: a close over the highest consolidation high."""
    _check_invalidated("bear_flag")


@cell("bear_flag", "multiple")
def bear_multiple() -> None:
    """TA-25 bear_flag multiple: a confirmed descending triangle's breakdown is the pole."""
    _check_multiple("bear_flag")


@cell("bear_flag", "conflicting")
def bear_conflicting() -> None:
    """TA-25 bear_flag conflicting: a double bottom whose second low is the pole end."""
    _check_conflicting("bear_flag")


@cell("bear_flag", "no_pattern")
def bear_none() -> None:
    """TA-25 bear_flag no_pattern: a flat series and a staircase ramp yield nothing."""
    _check_no_pattern("bear_flag")


# pennant ------------------------------------------------------------------------------------


@cell("pennant", "detect")
def pen_detect() -> None:
    """TA-25 pennant detect: an upward pole then converging consolidation lines."""
    _check_detect("pennant")


@cell("pennant", "reject")
def pen_reject() -> None:
    """TA-25 pennant reject: a parallel channel is a flag, not a pennant (FLAG-05)."""
    _check_reject("pennant")


@cell("pennant", "developing_vs_confirmed")
def pen_dev_conf() -> None:
    """TA-25 pennant lifecycle: developing between the lines, confirmed above the upper line."""
    _check_developing_vs_confirmed("pennant")


@cell("pennant", "invalidated")
def pen_invalid() -> None:
    """TA-25 pennant invalidated: a close under the lower line."""
    _check_invalidated("pennant")


@cell("pennant", "multiple")
def pen_multiple() -> None:
    """TA-25 pennant multiple: the pole end is also the second peak of a double top."""
    _check_multiple("pennant")


@cell("pennant", "conflicting")
def pen_conflicting() -> None:
    """TA-25 pennant conflicting: an upward pennant overlaps a double top at the pole end."""
    _check_conflicting("pennant")


@cell("pennant", "no_pattern")
def pen_none() -> None:
    """TA-25 pennant no_pattern: a flat series and a staircase ramp yield nothing."""
    _check_no_pattern("pennant")


# ---------------------------------------------------------------------------------------------
# Parametrized matrix and coverage
# ---------------------------------------------------------------------------------------------


@pytest.mark.parametrize("key", sorted(CASES), ids=lambda k: f"{k[0]}-{k[1]}")
def test_matrix_cell(key: tuple[PatternFamily, str]) -> None:
    CASES[key]()


def test_matrix_has_every_cell() -> None:
    """TA-25: the registry is exactly the 13 x 7 product, so the matrix cannot shrink."""
    expected = {(f, k) for f in PATTERN_FAMILIES for k in CASE_CLASSES}
    missing = sorted(expected - set(CASES))
    extra = sorted(set(CASES) - expected)
    assert not missing, f"missing matrix cells: {missing}"
    assert not extra, f"unknown matrix cells: {extra}"
    assert len(CASES) == len(PATTERN_FAMILIES) * len(CASE_CLASSES) == 91
