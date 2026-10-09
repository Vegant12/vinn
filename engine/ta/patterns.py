"""engine/ta/patterns.py -- TA-13 lifecycle and orchestration (PSTAT-01..07, PAT-01..09).

Candidates come from the four stateless family detectors, evaluated only on bars where a swing
settles or a raw pivot is confirmed (PAT-02). Identity and anchors are immutable (PAT-03); status
is replayed bar by bar on closes (PSTAT-01) so history never repaints. Evidence only, never a
rating; nothing is persisted and no I/O happens here (PAT-08).
"""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Final

from engine.ta import params
from engine.ta import pattern_params as pp
from engine.ta.indicators import TimeframeIndicators
from engine.ta.pattern_confidence import breakout_volume_points, build_event
from engine.ta.patterns_converging import detect_converging
from engine.ta.patterns_cup import detect_cup
from engine.ta.patterns_flags import detect_flags
from engine.ta.patterns_reversal import detect_reversal
from engine.ta.swings import pattern_context
from engine.ta.trendlines import level_at, lines_meet_index
from engine.ta.types import (
    PATTERN_FAMILIES,
    LevelSide,
    LevelSpec,
    PatternCandidate,
    PatternContext,
    PatternEvent,
    PatternLevel,
    PatternRecord,
    PatternSet,
    PatternStatus,
    Pivot,
    Timeframe,
    TimeframeBar,
    Trend,
)

_DETECTORS: Final = (detect_reversal, detect_converging, detect_flags, detect_cup)
_LINE_MEET_FAMILIES: Final = frozenset({
    "ascending_triangle", "descending_triangle", "symmetrical_triangle",
    "rising_wedge", "falling_wedge", "pennant",
})
_TRIANGLE_GROUP: Final = frozenset({
    "ascending_triangle", "descending_triangle", "symmetrical_triangle",
    "rising_wedge", "falling_wedge",
})
_FLAG_GROUP: Final = frozenset({"bull_flag", "bear_flag", "pennant"})
_WEDGES: Final = frozenset({"rising_wedge", "falling_wedge"})

Identity = tuple[str, str, tuple[tuple[str, object], ...]]


def _first_eval_index(candidate: PatternCandidate) -> int:
    return candidate.created_index + 1  # PSTAT-02: strictly after the creation bar


@dataclass
class _Live:
    candidate: PatternCandidate
    status: PatternStatus = "developing"
    confirmed_index: int | None = None
    confirmed_side: LevelSide | None = None
    invalidated_index: int | None = None
    expired_index: int | None = None
    end_index: int | None = None
    last_transition: int = 0
    frozen_invalidation: Decimal | None = None
    breakout_points: int = 0
    meet_index: int | None = None


def _spec_level(spec: LevelSpec, j: int) -> Decimal:
    if spec.price is not None:
        return spec.price
    assert spec.line is not None
    return level_at(spec.line, j)


def _spec_for(cand: PatternCandidate, role: str, side: LevelSide) -> LevelSpec | None:
    for spec in cand.level_specs:
        if spec.role == role and spec.side == side:
            return spec
    return None


def _breakout_spec(cand: PatternCandidate, side: LevelSide) -> LevelSpec | None:
    return _spec_for(cand, "breakout", side) or _spec_for(cand, "neckline", side)


def _is_two_sided(cand: PatternCandidate) -> bool:
    return len({s.side for s in cand.level_specs}) == 2


def _identity(cand: PatternCandidate) -> Identity:
    return (
        cand.family,
        cand.timeframe,
        tuple((a.role, a.formed_on) for a in cand.anchors),
    )  # PAT-03


def _pre_invalidated(ctx: PatternContext, cand: PatternCandidate) -> bool:
    """PAT-04: any close from the last anchor's bar through creation already beyond invalidation
    (or, two-sided, outside either line)."""
    start = max(a.index for a in cand.anchors)
    for j in range(start, cand.created_index + 1):
        close = ctx.tf_bars[j].close
        if _is_two_sided(cand):
            up_b = _breakout_spec(cand, "up")
            down_b = _breakout_spec(cand, "down")
            if up_b is not None and close > _spec_level(up_b, j):
                return True
            if down_b is not None and close < _spec_level(down_b, j):
                return True
            continue
        for spec in cand.level_specs:
            if spec.role != "invalidation":
                continue
            level = _spec_level(spec, j)
            if (spec.side == "up" and close < level) or (spec.side == "down" and close > level):
                return True
    return False


def _suppressed(live: Sequence[_Live], cand: PatternCandidate) -> bool:
    """PAT-09: one developing triangle/wedge, one developing flag/pennant, one cup per left rim."""
    fam = cand.family
    if fam in _TRIANGLE_GROUP:
        group: frozenset[str] | None = _TRIANGLE_GROUP
    elif fam in _FLAG_GROUP:
        group = _FLAG_GROUP
    else:
        group = None
    if group is not None:
        return any(
            s.candidate.family in group and s.status == "developing" and s.end_index is None
            for s in live
        )
    rim = {(a.role, a.formed_on) for a in cand.anchors if a.role == "left_rim"}
    return any(
        s.candidate.family == "cup_and_handle"
        and rim.issubset({(a.role, a.formed_on) for a in s.candidate.anchors})
        for s in live
    )


def _advance(ctx: PatternContext, st: _Live, j: int) -> None:
    cand = st.candidate
    close = ctx.tf_bars[j].close
    margin = pp.PATTERN_CONFIRM_MARGIN_ATR * cand.reference_atr
    tf = cand.timeframe
    if st.status == "developing":
        if _is_two_sided(cand):
            # PSTAT-07: either side may confirm; a developing two-sided pattern never invalidates
            for side in ("up", "down"):
                brk = _breakout_spec(cand, side)
                if brk is None:
                    continue
                level = _spec_level(brk, j)
                beyond = close > level + margin if side == "up" else close < level - margin
                if beyond:
                    _confirm(ctx, st, j, side)
                    return
        else:
            inv = next((s for s in cand.level_specs if s.role == "invalidation"), None)
            if inv is not None:
                inv_level = _spec_level(inv, j)
                if (inv.side == "up" and close < inv_level) or (
                    inv.side == "down" and close > inv_level
                ):  # PSTAT-03: invalidation is checked before confirmation
                    st.status = "invalidated"
                    st.invalidated_index = j
                    st.last_transition = j
                    return
            brk = next(
                (s for s in cand.level_specs if s.role in ("breakout", "neckline")), None
            )
            if brk is not None:
                level = _spec_level(brk, j)
                beyond = (
                    close > level + margin if brk.side == "up" else close < level - margin
                )  # PSTAT-02
                if beyond:
                    _confirm(ctx, st, j, brk.side)
                    return
        # PSTAT-05: still developing -> expiry
        if j - cand.created_index >= pp.per_timeframe("PATTERN_MAX_AGE_BARS", tf) or (
            st.meet_index is not None and j >= st.meet_index
        ):
            st.expired_index = j
            st.end_index = j
        return
    report = pp.per_timeframe("PATTERN_REPORT_BARS", tf)
    if j > st.last_transition + report:  # PAT-07
        st.end_index = st.last_transition + report + 1
        return
    if st.status == "confirmed" and st.frozen_invalidation is not None:
        cside = st.confirmed_side
        frozen = st.frozen_invalidation
        if (cside == "up" and close < frozen) or (cside == "down" and close > frozen):
            st.status = "invalidated"  # PSTAT-03 / PSTAT-04: against the frozen level
            st.invalidated_index = j
            st.last_transition = j


def _confirm(ctx: PatternContext, st: _Live, j: int, side: LevelSide) -> None:
    st.status = "confirmed"  # PSTAT-02
    st.confirmed_index = j
    st.confirmed_side = side
    inv = _spec_for(st.candidate, "invalidation", side)
    if inv is not None:
        st.frozen_invalidation = _spec_level(inv, j)  # PSTAT-04
    st.breakout_points = breakout_volume_points(ctx.vol_ratio[j])  # CONF-08
    st.last_transition = j


def _quant(value: Decimal) -> Decimal:
    return value.quantize(Decimal(1).scaleb(-params.PRICE_QUANT_DP))


def _levels(st: _Live, n: int) -> tuple[PatternLevel, ...]:
    """PSTAT-06: levels projected to the as_of bar (or the invalidation bar)."""
    # PSTAT-06
    at = st.invalidated_index if st.status == "invalidated" and st.invalidated_index is not None \
        else n - 1
    out: list[PatternLevel] = []
    for spec in st.candidate.level_specs:
        if st.confirmed_side is not None and spec.side != st.confirmed_side:
            continue  # PSTAT-07: only the confirmed side remains
        if spec.role == "invalidation" and st.frozen_invalidation is not None:
            price = st.frozen_invalidation
        else:
            price = _spec_level(spec, at)
        out.append(PatternLevel(spec.role, spec.side, _quant(price)))
    return tuple(out)


def _sort_key(cand: PatternCandidate) -> tuple[int, int, tuple[int, ...]]:
    return (
        cand.created_index,
        PATTERN_FAMILIES.index(cand.family),
        tuple(a.index for a in cand.anchors),
    )


def _record(ctx: PatternContext, st: _Live) -> PatternRecord:
    bars = ctx.tf_bars
    confirmed_on = bars[st.confirmed_index].closed_on if st.confirmed_index is not None else None
    invalidated_on = (
        bars[st.invalidated_index].closed_on if st.invalidated_index is not None else None
    )
    event = build_event(
        st.candidate,
        status=st.status,
        confirmed_on=confirmed_on,
        confirmed_side=st.confirmed_side,
        invalidated_on=invalidated_on,
        levels=_levels(st, len(bars)),
        breakout_points=st.breakout_points,
    )
    return PatternRecord(
        event, st.confirmed_index, st.invalidated_index, st.expired_index, st.end_index
    )


def detect_patterns(ctx: PatternContext) -> tuple[PatternRecord, ...]:
    # PAT-08: pure function of the context; no persistence, no I/O
    # PSTAT-01: status is replayed bar by bar on closes from the bar after creation
    n = len(ctx.tf_bars)
    # PAT-02: detectors run only on bars where a swing settles or a raw pivot is confirmed
    event_dates = {
        s.settled_on for s in (*ctx.reversal, *ctx.converging) if s.settled_on is not None
    } | {s.confirmed_date for s in ctx.raw}
    live: list[_Live] = []
    seen: set[Identity] = set()
    for j in range(n):
        for st in live:
            if j >= _first_eval_index(st.candidate) and st.end_index is None:
                _advance(ctx, st, j)
        if ctx.tf_bars[j].closed_on not in event_dates:
            continue
        for detector in _DETECTORS:  # PAT-01: detectors return () while ATR14 is unavailable
            for cand in detector(ctx, j):
                ident = _identity(cand)
                if ident in seen:  # PAT-03
                    continue
                if _suppressed(live, cand):  # PAT-09
                    continue
                if _pre_invalidated(ctx, cand):  # PAT-04
                    continue
                seen.add(ident)
                st = _Live(candidate=cand, last_transition=cand.created_index)
                if cand.family in _LINE_MEET_FAMILIES and len(cand.lines) == 2:
                    st.meet_index = lines_meet_index(cand.lines[0], cand.lines[1])
                live.append(st)
                for k in range(_first_eval_index(cand), j + 1):
                    if st.end_index is None:
                        _advance(ctx, st, k)
    ordered = sorted(live, key=lambda s: _sort_key(s.candidate))
    return tuple(_record(ctx, s) for s in ordered)  # PAT-05: failed candidates are simply absent


def _span(event: PatternEvent) -> tuple[int, int]:
    idx = [a.index for a in event.candidate.anchors]
    return min(idx), max(idx)


def pattern_set(records: Sequence[PatternRecord], ctx: PatternContext) -> PatternSet:
    # PAT-07: reported = still reported, ordered, the most recent MAX_PATTERNS_REPORTED
    live = [r for r in records if r.end_index is None and r.expired_index is None]
    live.sort(key=lambda r: _sort_key(r.event.candidate))
    events = tuple(r.event for r in live[-pp.MAX_PATTERNS_REPORTED:])
    # PAT-06: opposite-bias overlaps, wedges and neutral excluded; listed, never resolved
    pairs: set[tuple[int, int]] = set()
    active = [e for e in events if e.status in ("developing", "confirmed")]
    for i, a in enumerate(active):
        for b in active[i + 1:]:
            biases = {a.candidate.textbook_bias, b.candidate.textbook_bias}
            if biases != {"bullish", "bearish"}:
                continue
            if a.candidate.family in _WEDGES or b.candidate.family in _WEDGES:
                continue
            a_lo, a_hi = _span(a)
            b_lo, b_hi = _span(b)
            if a_lo > b_hi or b_lo > a_hi:
                continue
            ia = PATTERN_FAMILIES.index(a.candidate.family)
            ib = PATTERN_FAMILIES.index(b.candidate.family)
            pairs.add((min(ia, ib), max(ia, ib)))
    conflicts = tuple(
        f"{PATTERN_FAMILIES[x]}_vs_{PATTERN_FAMILIES[y]}" for x, y in sorted(pairs)
    )
    return PatternSet(
        events,
        conflicts,
        sum(1 for s in ctx.reversal if s.settled_on is not None),
        sum(1 for s in ctx.converging if s.settled_on is not None),
    )


@dataclass(frozen=True)
class PatternAnalysis:
    """One detector run for a timeframe (D-23-16): Tier 2 reports pattern_set; Tier 3 reads the
    context's settled swings and each record's confirmed_index."""

    ctx: PatternContext
    records: tuple[PatternRecord, ...]
    pattern_set: PatternSet


def pattern_analysis(
    tf_bars: Sequence[TimeframeBar], pivots: Sequence[Pivot], ind: TimeframeIndicators,
    trend_by_bar: Sequence[Trend], *, timeframe: Timeframe,
) -> PatternAnalysis:
    ctx = pattern_context(tf_bars, pivots, ind, trend_by_bar, timeframe=timeframe)
    records = detect_patterns(ctx)
    return PatternAnalysis(ctx, records, pattern_set(records, ctx))


def pattern_evidence(
    tf_bars: Sequence[TimeframeBar], pivots: Sequence[Pivot], ind: TimeframeIndicators,
    trend_by_bar: Sequence[Trend], *, timeframe: Timeframe,
) -> PatternSet:
    return pattern_analysis(tf_bars, pivots, ind, trend_by_bar, timeframe=timeframe).pattern_set


__all__ = [
    "PatternAnalysis",
    "detect_patterns",
    "pattern_analysis",
    "pattern_evidence",
    "pattern_set",
]
