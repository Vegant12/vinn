"""engine/ta/volume.py -- TA-15 volume confirmation (VOL-01..VOL-06). Every number is read from
existing series: vol_ratio from engine.ta.indicators (MOM-03), OBV from engine.ta.momentum,
adtv20_idr from engine.ta.momentum.liquidity_adtv. Thresholds for the ladder are the Tier 1
(BRK-05) and Tier 2 (CONF-08) constants read at call time (D-23-04). Never changes a Tier 1 status
or a Tier 2 confidence. Windows end at the as-of bar (no look-ahead). A climax is named with raw
numbers only, never a reversal call."""
from __future__ import annotations

from collections.abc import Sequence
from decimal import Decimal
from typing import Final

from engine.ta import confirm_params as cp
from engine.ta import params
from engine.ta import pattern_params as pp
from engine.ta.indicators import TimeframeIndicators
from engine.ta.momentum import TimeframeMomentum, liquidity_adtv
from engine.ta.patterns import PatternAnalysis
from engine.ta.structure import StructureResult
from engine.ta.types import (
    BreakoutEvent,
    BreakoutVolume,
    ContractionBasis,
    PatternFamily,
    PatternVolume,
    TimeframeBar,
    TrendVolume,
    TrendVolumeLabel,
    VolumeClimax,
    VolumeContraction,
    VolumeQuality,
    VolumeSet,
)

_RATIO_Q: Final = Decimal(1).scaleb(-params.RATIO_QUANT_DP)
_MIN_CONTRACTION_BARS: Final = 4
_CONTRACTION_FAMILIES: Final[frozenset[PatternFamily]] = frozenset(
    {
        "ascending_triangle", "descending_triangle", "symmetrical_triangle",
        "rising_wedge", "falling_wedge", "bull_flag", "bear_flag", "pennant",
    }
)


def volume_quality(vol_ratio: Decimal | None) -> VolumeQuality:
    """VOL-01: one ladder shared with BRK-05 (adequate floor) and CONF-08 (strong floor)."""
    if vol_ratio is None:  # VOL-01
        return "unavailable"
    if vol_ratio >= pp.CONF_VOL_RATIO_HIGH:  # VOL-01
        return "strong"
    if vol_ratio >= params.BREAKOUT_VOL_RATIO_MIN:  # VOL-01
        return "adequate"
    return "weak"


def _check_aligned(
    tf_bars: Sequence[TimeframeBar],
    *,
    obv: Sequence[object] | None = None,
    vol_ratio: Sequence[object] | None = None,
) -> None:
    n = len(tf_bars)
    if obv is not None and len(obv) != n:
        raise ValueError("volume: obv not aligned to tf_bars")
    if vol_ratio is not None and len(vol_ratio) != n:
        raise ValueError("volume: vol_ratio not aligned to tf_bars")


def breakout_volume(
    tf_bars: Sequence[TimeframeBar],
    mom: TimeframeMomentum,
    events: Sequence[BreakoutEvent],
) -> tuple[BreakoutVolume, ...]:
    """VOL-02: price and volume confirmation reported separately for each Tier 1 event."""
    _check_aligned(tf_bars, obv=mom.obv)
    if not tf_bars:
        return ()
    index = {b.closed_on: i for i, b in enumerate(tf_bars)}
    n_obv = cp.per_timeframe("VOL_OBV_BARS", tf_bars[0].timeframe)
    out: list[BreakoutVolume] = []
    for e in events:
        t = e.trigger
        i = index.get(t.trigger_date)
        if i is None:
            raise ValueError(f"breakout_volume: trigger {t.trigger_date} not in tf_bars")
        obv_agrees: bool | None = None
        if i - n_obv >= 0:  # VOL-02
            now, then = mom.obv[i], mom.obv[i - n_obv]
            if now is not None and then is not None:
                change = now - then
                obv_agrees = change > 0 if t.direction == "breakout" else change < 0
        price_confirmed: bool | None
        if e.status == "developing":  # VOL-02
            price_confirmed = None
        else:
            price_confirmed = (
                e.status != "failed"
                and t.distance_atr is not None
                and t.distance_atr >= params.BREAKOUT_DIST_ATR_MIN
            )
        volume_confirmed = (
            None if t.vol_ratio is None else t.vol_ratio >= params.BREAKOUT_VOL_RATIO_MIN
        )
        out.append(
            BreakoutVolume(
                trigger=t,
                tier1_status=e.status,
                price_confirmed=price_confirmed,
                volume_confirmed=volume_confirmed,
                vol_ratio=t.vol_ratio,
                quality=volume_quality(t.vol_ratio),
                obv_agrees=obv_agrees,
            )
        )
    return tuple(out)


def pattern_volume(
    tf_bars: Sequence[TimeframeBar],
    ind: TimeframeIndicators,
    analysis: PatternAnalysis,
) -> tuple[PatternVolume, ...]:
    """VOL-03: volume at the confirmation bar of each reported, confirmed pattern."""
    _check_aligned(tf_bars, vol_ratio=ind.vol_ratio)
    reported = set(analysis.pattern_set.events)
    out: list[PatternVolume] = []
    for rec in analysis.records:
        j = rec.confirmed_index
        side = rec.event.confirmed_side
        if rec.event not in reported or j is None or side is None:
            continue
        ratio = ind.vol_ratio[j]  # VOL-03: ratio at the confirmation bar, read from Tier 1
        out.append(
            PatternVolume(
                family=rec.event.candidate.family,
                created_on=rec.event.candidate.created_on,
                confirmed_on=tf_bars[j].closed_on,
                confirmed_side=side,
                vol_ratio=ratio,
                quality=volume_quality(ratio),
            )
        )
    return tuple(out)


def _mean(values: Sequence[Decimal | None]) -> Decimal | None:
    got = [v for v in values if v is not None]
    if not got:
        return None
    return (sum(got, Decimal(0)) / len(got)).quantize(_RATIO_Q)


def trend_volume(
    tf_bars: Sequence[TimeframeBar],
    ind: TimeframeIndicators,
    mom: TimeframeMomentum,
    structure: StructureResult,
) -> TrendVolume | None:
    """VOL-04: does volume participate with the structural trend over the last N bars."""
    _check_aligned(tf_bars, obv=mom.obv, vol_ratio=ind.vol_ratio)
    trend = structure.trend
    if trend not in ("bullish", "bearish") or not tf_bars:
        return None
    n = len(tf_bars)
    window = cp.per_timeframe("TREND_VOLUME_BARS", tf_bars[0].timeframe)
    if n < window + 1:  # VOL-04
        return TrendVolume(trend, window, None, None, None, None, "unavailable")
    up = trend == "bullish"
    with_trend: list[Decimal | None] = []
    against: list[Decimal | None] = []
    for j in range(n - window, n):
        prev, cur = tf_bars[j - 1].close, tf_bars[j].close
        if cur == prev:
            continue
        if (cur > prev) == up:
            with_trend.append(ind.vol_ratio[j])
        else:
            against.append(ind.vol_ratio[j])
    w_mean, a_mean = _mean(with_trend), _mean(against)
    now, then = mom.obv[n - 1], mom.obv[n - 1 - window]
    obv_change = now - then if now is not None and then is not None else None
    obv_agrees = None if obv_change is None else (obv_change > 0 if up else obv_change < 0)
    label: TrendVolumeLabel
    if w_mean is None or a_mean is None:
        label = "unavailable"
    elif w_mean > a_mean and obv_agrees is True:
        label = "volume_supports_trend"
    elif w_mean < a_mean and obv_agrees is False:
        label = "volume_diverges_from_trend"
    else:
        label = "mixed"
    return TrendVolume(trend, window, obv_change, obv_agrees, w_mean, a_mean, label)


def volume_climaxes(
    tf_bars: Sequence[TimeframeBar],
    ind: TimeframeIndicators,
    structure: StructureResult,
) -> tuple[VolumeClimax, ...]:
    """VOL-05: heavy-volume wide-range bars closing with the trend, recent bars only. Raw
    numbers; never a reversal call."""
    _check_aligned(tf_bars, vol_ratio=ind.vol_ratio)
    n = len(tf_bars)
    if n == 0 or len(structure.trend_by_bar) != n or len(ind.atr14) != n:
        return ()
    report = cp.per_timeframe("VOL_REPORT_BARS", tf_bars[0].timeframe)
    out: list[VolumeClimax] = []
    for j in range(max(1, n - report), n):
        trend = structure.trend_by_bar[j]
        ratio, atr = ind.vol_ratio[j], ind.atr14[j - 1]
        if trend not in ("bullish", "bearish") or ratio is None:
            continue
        if atr is None or atr == 0 or ratio < cp.EXHAUST_VOL_RATIO_MIN:  # VOL-05
            continue
        prev, cur = tf_bars[j - 1].close, tf_bars[j].close
        if not (cur > prev if trend == "bullish" else cur < prev):
            continue
        range_atr = (tf_bars[j].high - tf_bars[j].low) / atr
        if range_atr < cp.EXHAUST_RANGE_ATR_MIN:  # VOL-05
            continue
        out.append(VolumeClimax(tf_bars[j].closed_on, trend, ratio, range_atr.quantize(_RATIO_Q)))
    return tuple(out)


def _contraction(
    tf_bars: Sequence[TimeframeBar],
    ind: TimeframeIndicators,
    start: int,
    *,
    basis: ContractionBasis,
    family: PatternFamily | None,
) -> VolumeContraction:
    window = list(ind.vol_ratio[start:])
    mean = first = second = None
    contracting: bool | None = None
    if len(window) >= _MIN_CONTRACTION_BARS:
        half = len(window) // 2
        mean, first, second = _mean(window), _mean(window[:half]), _mean(window[half:])
        if mean is not None and first is not None and second is not None:
            contracting = mean <= cp.CONTRACTION_VOL_RATIO_MAX and second <= first  # VOL-06
    return VolumeContraction(
        basis=basis,
        family=family,
        start_on=tf_bars[start].closed_on,
        window_bars=len(window),
        mean_vol_ratio=mean,
        first_half_vol_ratio=first,
        second_half_vol_ratio=second,
        contracting=contracting,
    )


def volume_contractions(
    tf_bars: Sequence[TimeframeBar],
    ind: TimeframeIndicators,
    structure: StructureResult,
    analysis: PatternAnalysis,
) -> tuple[VolumeContraction, ...]:
    """VOL-06: volume contraction inside developing consolidation patterns and sideways trend."""
    _check_aligned(tf_bars, vol_ratio=ind.vol_ratio)
    n = len(tf_bars)
    if n == 0:
        return ()
    out: list[VolumeContraction] = []
    for ev in analysis.pattern_set.events:
        cand = ev.candidate
        if ev.status != "developing" or cand.family not in _CONTRACTION_FAMILIES:
            continue
        if not cand.anchors:
            continue
        start = min(a.index for a in cand.anchors)
        if 0 <= start < n:
            out.append(_contraction(tf_bars, ind, start, basis="pattern", family=cand.family))
    if structure.trend == "sideways":
        width = cp.per_timeframe("CONTRACTION_BARS", tf_bars[0].timeframe)
        out.append(
            _contraction(tf_bars, ind, max(0, n - width), basis="sideways_trend", family=None)
        )
    return tuple(out)


def volume_evidence(
    tf_bars: Sequence[TimeframeBar],
    ind: TimeframeIndicators,
    mom: TimeframeMomentum,
    structure: StructureResult,
    events: Sequence[BreakoutEvent],
    analysis: PatternAnalysis,
) -> VolumeSet:
    """VOL-01..VOL-06 for one timeframe, as of its last closed bar."""
    if not tf_bars:
        return VolumeSet(None, None, (), (), None, (), ())
    _check_aligned(tf_bars, obv=mom.obv, vol_ratio=ind.vol_ratio)
    return VolumeSet(
        vol_ratio=ind.vol_ratio[-1],
        adtv20_idr=liquidity_adtv(tf_bars),
        breakouts=breakout_volume(tf_bars, mom, events[-params.MAX_BREAKOUTS_REPORTED :]),
        patterns=pattern_volume(tf_bars, ind, analysis),
        trend=trend_volume(tf_bars, ind, mom, structure),
        climaxes=volume_climaxes(tf_bars, ind, structure),
        contractions=volume_contractions(tf_bars, ind, structure, analysis),
    )
