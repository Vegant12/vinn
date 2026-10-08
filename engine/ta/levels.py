"""engine/ta/levels.py -- TA-04 support/resistance zones (ZONE-01..ZONE-09, D-21-12/13/15/16).

Zones are price BANDS, never single values (ZONE-03). Candidates are confirmed pivots (plus daily
SMA200 and 52-week bounds), clustered anchor-to-min so a staircase cannot chain into one giant
zone (ZONE-02). Strength is an ordinal derived from decomposable integer points (D-21-07).
`broken_level` is a tag added to an existing zone (D-21-13), fed plain Decimal edges.

Strictly causal: this module orders candidates by confirmed_date and price only and never reads
any pivot formation timestamp (D-03). `zone_bands` is the cheap per-bar entry point (bisect over
confirmed dates, no touch scan) that the breakout detector calls for every bar.
"""
from __future__ import annotations

import datetime as dt
from bisect import bisect_left, bisect_right
from collections.abc import Sequence
from dataclasses import dataclass, replace
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal
from typing import Final

from engine.ta import params
from engine.ta.indicators import TimeframeIndicators
from engine.ta.types import (
    BandBasis,
    Pivot,
    Timeframe,
    TimeframeBar,
    Zone,
    ZoneBand,
    ZoneSource,
    ZoneStrength,
    ZoneType,
)

_LOOKBACK: Final[dict[Timeframe, int]] = {
    "daily": params.LEVEL_LOOKBACK_BARS_DAILY,
    "weekly": params.LEVEL_LOOKBACK_BARS_WEEKLY,
    "monthly": params.LEVEL_LOOKBACK_BARS_MONTHLY,
}
Candidate = tuple[Decimal, ZoneSource]

_PRICE_Q: Final = Decimal(1).scaleb(-params.PRICE_QUANT_DP)
_RATIO_Q: Final = Decimal(1).scaleb(-params.RATIO_QUANT_DP)


@dataclass(frozen=True)
class LevelContext:
    tf_bars: tuple[TimeframeBar, ...]
    ind: TimeframeIndicators
    pivots: tuple[Pivot, ...]  # sorted by (confirmed_date, kind, price)
    confirmed: tuple[dt.date, ...]  # pivots' confirmed_date, same order (bisect)


def level_context(
    tf_bars: Sequence[TimeframeBar], pivots: Sequence[Pivot], ind: TimeframeIndicators
) -> LevelContext:
    bars = tuple(tf_bars)
    if bars:
        tf = bars[0].timeframe
        if any(b.timeframe != tf for b in bars):
            raise ValueError("level_context requires bars of a single timeframe")
        if any(a.ts >= b.ts for a, b in zip(bars, bars[1:], strict=False)):
            raise ValueError("level_context requires strictly increasing ts")
        if any(p.timeframe != tf for p in pivots):
            raise ValueError("level_context requires pivots of the bars' timeframe")
        last_closed = bars[-1].closed_on
        late = [p for p in pivots if p.confirmed_date > last_closed]
        if late:
            raise ValueError(
                f"STRUCT-04: pivot not confirmed by the last bar close ({late[0]})"
            )
    elif pivots:
        raise ValueError("level_context: pivots given without bars")
    if len(ind.atr14) != len(bars):
        raise ValueError("level_context: indicators not aligned to bars")
    ordered = tuple(sorted(pivots, key=lambda p: (p.confirmed_date, p.kind, p.price)))
    return LevelContext(bars, ind, ordered, tuple(p.confirmed_date for p in ordered))


def cluster_candidates(
    candidates: Sequence[Candidate], width: Decimal
) -> list[list[Candidate]]:
    """ZONE-02: anchor-to-min clustering over candidates sorted by (price, source)."""
    clusters: list[list[Candidate]] = []
    anchor: Decimal | None = None
    for cand in sorted(candidates, key=lambda c: (c[0], c[1])):
        # ZONE-02: join the open cluster only when within width of its LOWEST member
        if anchor is not None and cand[0] - anchor <= width:
            clusters[-1].append(cand)
        else:
            clusters.append([cand])
            anchor = cand[0]
    return clusters


def zone_bands(ctx: LevelContext, *, end_index: int) -> list[ZoneBand]:
    n = len(ctx.tf_bars)
    if not 0 <= end_index < n:
        raise IndexError(f"end_index {end_index} out of range for {n} bars")
    atr = ctx.ind.atr14[end_index]
    if atr is None:  # ZONE-02: no zones while ATR14 is unavailable
        return []
    tf = ctx.tf_bars[end_index].timeframe
    lookback = _LOOKBACK[tf]
    lo_date = ctx.tf_bars[max(0, end_index - lookback + 1)].closed_on  # ZONE-01
    hi_date = ctx.tf_bars[end_index].closed_on
    i0 = bisect_left(ctx.confirmed, lo_date)  # ZONE-01
    i1 = bisect_right(ctx.confirmed, hi_date)  # ZONE-01
    cands: list[Candidate] = [
        (p.price, "pivot_high" if p.kind == "high" else "pivot_low")
        for p in ctx.pivots[i0:i1]
    ]
    if tf == "daily":  # ZONE-01: daily-only structural levels
        tagged: tuple[tuple[ZoneSource, Sequence[Decimal | None]], ...] = (
            ("sma200", ctx.ind.sma200),
            ("52w_high", ctx.ind.high_52w),
            ("52w_low", ctx.ind.low_52w),
        )
        for tag, series in tagged:
            v = series[end_index]
            if v is not None:
                cands.append((v, tag))
    width = params.CLUSTER_WIDTH_ATR * atr  # ZONE-02
    bands: list[ZoneBand] = []
    for cluster in cluster_candidates(cands, width):
        lo_m = min(c[0] for c in cluster)
        hi_m = max(c[0] for c in cluster)
        mid = (lo_m + hi_m) / 2
        if mid <= 0:
            raise ValueError("ZONE-03: non-positive zone midpoint")
        h_atr = params.SINGLE_SOURCE_HALF_BAND_ATR * atr  # ZONE-03
        h_pct = params.MIN_ZONE_HALF_WIDTH_PCT / 100 * mid  # ZONE-03
        h = max(h_atr, h_pct)
        basis: BandBasis
        if (hi_m - lo_m) / 2 >= h:  # ZONE-03: members already wide enough
            low, high, basis = lo_m, hi_m, "members"
        else:  # ZONE-03: widen symmetrically about the midpoint
            low, high = mid - h, mid + h
            basis = "atr" if h_atr >= h_pct else "pct_floor"
        bands.append(
            ZoneBand(
                timeframe=tf,
                price_low=low.quantize(_PRICE_Q, rounding=ROUND_FLOOR),  # ZONE-03 outward
                price_high=high.quantize(_PRICE_Q, rounding=ROUND_CEILING),
                band_basis=basis,
                sources=tuple(sorted({c[1] for c in cluster})),
                member_count=len(cluster),
            )
        )
    return sorted(bands, key=lambda b: (b.price_low, b.price_high))


def _touches(
    band: ZoneBand, tf_bars: Sequence[TimeframeBar], lookback: int
) -> tuple[int, dt.date | None]:
    """ZONE-05: visits (cooldown-merged touching bars) within the lookback, and last touch."""
    n = len(tf_bars)
    visits = 0
    last_idx: int | None = None
    for i in range(max(0, n - lookback), n):
        bar = tf_bars[i]
        if bar.low <= band.price_high and bar.high >= band.price_low:  # ZONE-05
            if last_idx is None or i - last_idx > params.TOUCH_COOLDOWN_BARS:
                visits += 1
            last_idx = i
    last_tested = tf_bars[last_idx].closed_on if last_idx is not None else None
    return visits, last_tested


def _strength(
    touch_count: int,
    sources: tuple[ZoneSource, ...],
    last_tested: dt.date | None,
    tf_bars: Sequence[TimeframeBar],
) -> tuple[tuple[tuple[str, int], ...], ZoneStrength]:
    """ZONE-06: ordinal strength from decomposable integer points."""
    n = len(tf_bars)
    touches = min(touch_count, params.STRENGTH_TOUCH_CAP)  # ZONE-06
    src = min(max(len(set(sources)) - 1, 0), params.STRENGTH_SOURCE_CAP)
    recent = (
        last_tested is not None
        and n > 0
        and last_tested >= tf_bars[max(0, n - params.STRENGTH_RECENT_BARS)].closed_on
    )
    recency = 1 if recent else 0
    total = touches + src + recency
    strength: ZoneStrength
    if total >= params.STRENGTH_STRONG_MIN:
        strength = "strong"
    elif total >= params.STRENGTH_MODERATE_MIN:
        strength = "moderate"
    else:
        strength = "weak"
    return (("touches", touches), ("sources", src), ("recency", recency)), strength


def build_zones(ctx: LevelContext) -> list[Zone]:
    n = len(ctx.tf_bars)
    if n == 0:
        return []
    end = n - 1
    atr = ctx.ind.atr14[end]
    bands = zone_bands(ctx, end_index=end)
    if not bands or atr is None:
        return []
    close = ctx.tf_bars[end].close
    lookback = _LOOKBACK[ctx.tf_bars[end].timeframe]
    zones: list[Zone] = []
    for band in bands:
        ztype: ZoneType
        if band.price_high < close:  # ZONE-04
            ztype, num = "support", band.price_high - close
        elif band.price_low > close:
            ztype, num = "resistance", band.price_low - close
        else:
            ztype, num = "contested", Decimal(0)
        touch_count, last_tested = _touches(band, ctx.tf_bars, lookback)
        points, strength = _strength(touch_count, band.sources, last_tested, ctx.tf_bars)
        zones.append(
            Zone(
                timeframe=band.timeframe,
                type=ztype,
                price_low=band.price_low,
                price_high=band.price_high,
                band_basis=band.band_basis,
                sources=band.sources,
                member_count=band.member_count,
                touch_count=touch_count,
                last_tested=last_tested,
                strength_points=points,
                strength=strength,
                distance_pct=(num / close * 100).quantize(_RATIO_Q),  # ZONE-07
                distance_atr=(num / atr).quantize(_RATIO_Q) if atr != 0 else None,
            )
        )
    # ZONE-08: nearest MAX_ZONES_PER_SIDE per side plus every contested zone
    res = sorted((z for z in zones if z.type == "resistance"), key=lambda z: z.price_low)
    sup = sorted((z for z in zones if z.type == "support"), key=lambda z: -z.price_high)
    con = [z for z in zones if z.type == "contested"]
    kept = res[: params.MAX_ZONES_PER_SIDE] + sup[: params.MAX_ZONES_PER_SIDE] + con
    return sorted(kept, key=lambda z: (z.price_low, z.price_high))


def tag_broken_levels(
    zones: Sequence[Zone],
    broken_edges: Sequence[Decimal],
    *,
    tf_bars: Sequence[TimeframeBar],
) -> list[Zone]:
    """ZONE-09: add the broken_level source to zones containing a broken edge (idempotent)."""
    out: list[Zone] = []
    for z in zones:
        if any(z.price_low <= e <= z.price_high for e in broken_edges):  # ZONE-09
            sources: tuple[ZoneSource, ...] = tuple(
                sorted(set(z.sources) | {"broken_level"})
            )
            points, strength = _strength(z.touch_count, sources, z.last_tested, tf_bars)
            z = replace(z, sources=sources, strength_points=points, strength=strength)
        out.append(z)
    return out
