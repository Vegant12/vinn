"""Phase 25 catalog of every citeable TA figure (PIPE-19, PIPE-20).

D-25-03: the MCP tool payload IS these rows; the numeric-equality verifier regenerates them from a
recompute, so tool and verifier cannot drift. D-25-06: a TA finding is one whose label starts with
`TA `. D-25-09: zones are ranked by proximity to the timeframe close (R above, S below,
C containing).

Presentation only -- no calculation lives here, so TA_ENGINE_VER does not move.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from decimal import Decimal
from types import MappingProxyType
from typing import Final

from engine.ta.finding_grammar import (
    TA_LABEL_MAX_LEN,
    TA_LABEL_RE,
    TA_SCALAR_VALUE_RE,
)
from engine.ta.types import (
    PATTERN_FAMILIES,
    TIMEFRAMES,
    TAEvidence,
    TimeframeEvidence,
    Zone,
)

SETUP_ZONES_PER_SIDE: Final = 2
CONTESTED_ZONES_MAX: Final = 2
LEVELS_ZONES_PER_SIDE: Final = 8
SWINGS_REPORTED: Final = 4
BREAKOUTS_REPORTED: Final = 2
PATTERNS_REPORTED: Final = 4
DIVERGENCES_REPORTED: Final = 2
FAILURES_REPORTED: Final = 2
CONFLICTS_REPORTED: Final = 4
SETUPS_REPORTED: Final = 3
SETUP_PAYLOAD_MAX_BYTES: Final = 16_000
LEVELS_PAYLOAD_MAX_BYTES: Final = 12_000


@dataclass(frozen=True)
class CatalogRow:
    label: str
    value: str


@dataclass(frozen=True)
class TACatalog:
    ticker: str
    as_of: dt.date
    ta_engine_ver: str
    rows: Mapping[str, str]


def render_value(v: Decimal | bool | int | dt.date | str) -> str:
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, Decimal):
        return format(v, "f")
    if isinstance(v, dt.date):
        return v.isoformat()
    if isinstance(v, int):
        return str(v)
    return v


def ranked_zones(tf: TimeframeEvidence) -> tuple[tuple[str, Zone], ...]:
    close = tf.close
    if close is None:
        return ()
    above = sorted((z for z in tf.zones if z.price_low > close), key=lambda z: z.price_low)
    below = sorted(
        (z for z in tf.zones if z.price_high < close), key=lambda z: z.price_high, reverse=True
    )
    inside = sorted(
        (z for z in tf.zones if z.price_low <= close <= z.price_high),
        key=lambda z: (z.price_low, z.price_high),
    )
    out: list[tuple[str, Zone]] = []
    out += [(f"R{i}", z) for i, z in enumerate(above, 1)]
    out += [(f"S{i}", z) for i, z in enumerate(below, 1)]
    out += [(f"C{i}", z) for i, z in enumerate(inside, 1)]
    return tuple(out)


def _row(label: str, value: Decimal | bool | int | dt.date | str) -> CatalogRow:
    if not TA_LABEL_RE.match(label) or len(label) > TA_LABEL_MAX_LEN:
        raise ValueError(f"PIPE-20: catalog label {label!r} breaks TA_LABEL_RE")
    rendered = render_value(value)
    if not TA_SCALAR_VALUE_RE.match(rendered):
        raise ValueError(f"PIPE-20: catalog value {rendered!r} for {label!r} is not one scalar")
    return CatalogRow(label, rendered)


def _cap(rank: str, per_side: int, contested: int) -> int:
    return contested if rank.startswith("C") else per_side


def _capped_zones(tf: TimeframeEvidence, per_side: int, contested: int) -> list[tuple[str, Zone]]:
    return [(r, z) for r, z in ranked_zones(tf) if int(r[1:]) <= _cap(r, per_side, contested)]


def _zone_rows(tf_name: str, rank: str, z: Zone, *, detail: bool) -> list[CatalogRow]:
    stem = f"TA {tf_name} zone {rank}"
    rows = [
        _row(f"{stem} type", z.type),
        _row(f"{stem} price_low", z.price_low),
        _row(f"{stem} price_high", z.price_high),
        _row(f"{stem} strength", z.strength),
        _row(f"{stem} touch_count", z.touch_count),
    ]
    if detail:
        rows.append(_row(f"{stem} distance_pct", z.distance_pct))
        if z.last_tested is not None:
            rows.append(_row(f"{stem} last_tested", z.last_tested))
    return rows


def _tier1_rows(tf: TimeframeEvidence) -> list[CatalogRow]:
    n = tf.timeframe
    rows = [
        _row(f"TA {n} state status", tf.state.status),
        _row(f"TA {n} state provisional", tf.state.provisional),
        _row(f"TA {n} trend", tf.trend),
    ]
    if tf.close is not None:
        rows.append(_row(f"TA {n} close", tf.close))
    if tf.atr14 is not None:
        rows.append(_row(f"TA {n} atr14", tf.atr14))
    lb = tf.last_break
    if lb is not None:
        rows += [
            _row(f"TA {n} last_break type", lb.type),
            _row(f"TA {n} last_break direction", lb.direction),
            _row(f"TA {n} last_break level_price", lb.level_price),
            _row(f"TA {n} last_break broken_on", lb.broken_on),
        ]
    for rank, z in _capped_zones(tf, SETUP_ZONES_PER_SIDE, CONTESTED_ZONES_MAX):
        rows += _zone_rows(n, rank, z, detail=False)
    for s in tf.swings[-SWINGS_REPORTED:]:
        stem = f"TA {n} swing {s.kind} {s.formed_on.isoformat()}"
        rows.append(_row(f"{stem} price", s.price))
        if s.label is not None:
            rows.append(_row(f"{stem} label", s.label))
    for b in tf.breakouts[-BREAKOUTS_REPORTED:]:
        t = b.trigger
        stem = f"TA {n} breakout {t.direction} {t.trigger_date.isoformat()}"
        rows.append(_row(f"{stem} status", b.status))
        rows.append(_row(f"{stem} edge", t.edge))
    return rows


def _pattern_rows(tf: TimeframeEvidence) -> list[CatalogRow]:
    if tf.patterns is None:
        return []
    events = sorted(
        (e for e in tf.patterns.events if e.status in ("developing", "confirmed")),
        key=lambda e: (e.candidate.created_on, PATTERN_FAMILIES.index(e.candidate.family)),
    )[-PATTERNS_REPORTED:]
    seen: dict[str, int] = {}
    rows: list[CatalogRow] = []
    for e in events:
        c = e.candidate
        token = c.created_on.isoformat()
        base = f"TA {tf.timeframe} pattern {c.family} {token}"
        seen[base] = seen.get(base, 0) + 1
        if seen[base] > 1:
            token = f"{token}#{seen[base]}"
        stem = f"TA {tf.timeframe} pattern {c.family} {token}"
        rows.append(_row(f"{stem} status", e.status))
        rows.append(_row(f"{stem} confidence", e.confidence))
        for lv in e.levels:
            rows.append(_row(f"{stem} {lv.role} {lv.side}", lv.price))
    return rows


def _confirmation_rows(tf: TimeframeEvidence) -> list[CatalogRow]:
    cs = tf.confirmation
    if cs is None:
        return []
    n = tf.timeframe
    rows: list[CatalogRow] = []
    divs = sorted((d for d in cs.divergences if d.live), key=lambda d: d.fact.second_formed_on)
    for d in divs[-DIVERGENCES_REPORTED:]:
        f = d.fact
        stem = f"TA {n} divergence {f.indicator} {f.kind} {f.second_formed_on.isoformat()}"
        rows.append(_row(f"{stem} status", d.status))
        rows.append(_row(f"{stem} second_price", f.second_price))
    fails = sorted(cs.failures, key=lambda x: x.failed_on)
    for x in fails[-FAILURES_REPORTED:]:
        stem = f"TA {n} failed_move {x.move} {x.failed_on.isoformat()}"
        rows.append(_row(f"{stem} edge", x.trigger.edge))
    for c in [c for c in cs.conflicts if c.evidence_on][:CONFLICTS_REPORTED]:
        rows.append(_row(f"TA {n} conflict {c.name} last_evidence_on", max(c.evidence_on)))
    return rows


def _zone_slot(stem: str, role: str, z: object) -> list[CatalogRow]:
    from engine.ta.types import SetupZone

    assert isinstance(z, SetupZone)
    if z.status == "available" and z.price_low is not None and z.price_high is not None:
        rows = [
            _row(f"{stem} {role} price_low", z.price_low),
            _row(f"{stem} {role} price_high", z.price_high),
        ]
        if z.label is not None:
            rows.append(_row(f"{stem} {role} label", z.label))
        return rows
    if z.reason is not None:
        return [_row(f"{stem} {role} reason", z.reason)]
    return []


def _synthesis_rows(ev: TAEvidence) -> list[CatalogRow]:
    syn = ev.synthesis
    if syn is None:
        return []
    rows = [_row("TA daily synthesis status", syn.status)]
    if syn.status != "available":
        if syn.reason is not None:
            rows.append(_row("TA daily synthesis reason", syn.reason))
        return rows
    for s in syn.setups[:SETUPS_REPORTED]:
        stem = f"TA daily setup {s.type}"
        rows += [
            _row(f"{stem} side", s.side),
            _row(f"{stem} primary", s.primary),
            _row(f"{stem} activated_on", s.activated_on),
        ]
        rows += _zone_slot(stem, "entry_zone", s.entry_zone)
        for i, tz in enumerate(s.target_zones):
            rows += _zone_slot(stem, f"target_zone{i + 1}", tz)
        rows += _zone_slot(stem, "invalidation_zone", s.invalidation_zone)
        if s.zone_distance_ratio is not None:
            rows.append(_row(f"{stem} zone_distance_ratio", s.zone_distance_ratio))
        elif s.zone_distance_ratio_reason is not None:
            rows.append(_row(f"{stem} zone_distance_ratio_reason", s.zone_distance_ratio_reason))
    for sc in syn.scenarios:
        stem = f"TA daily scenario {sc.side}"
        rows.append(_row(f"{stem} status", sc.status))
        if sc.status == "available":
            if sc.condition is not None:
                rows.append(_row(f"{stem} condition", sc.condition))
            if sc.implication is not None:
                rows.append(_row(f"{stem} implication", sc.implication))
            if sc.price_low is not None:
                rows.append(_row(f"{stem} price_low", sc.price_low))
            if sc.price_high is not None:
                rows.append(_row(f"{stem} price_high", sc.price_high))
            if sc.vol_ratio_min is not None:
                rows.append(_row(f"{stem} vol_ratio_min", sc.vol_ratio_min))
        elif sc.reason is not None:
            rows.append(_row(f"{stem} reason", sc.reason))
    for comp in syn.components:
        rows.append(_row(f"TA daily component {comp.name} reading", comp.reading))
    return rows


def _tf(ev: TAEvidence, timeframe: str) -> TimeframeEvidence:
    return next(t for t in ev.timeframes if t.timeframe == timeframe)


def setup_rows(ev: TAEvidence, timeframe: str) -> tuple[CatalogRow, ...]:
    tf = _tf(ev, timeframe)
    rows = _tier1_rows(tf) + _pattern_rows(tf) + _confirmation_rows(tf)
    rows.append(_row("TA all alignment label", ev.alignment.label))
    if timeframe == "daily":
        rows += _synthesis_rows(ev)
    return tuple(rows)


def levels_rows(
    ev: TAEvidence, timeframe: str, *, per_side: int = LEVELS_ZONES_PER_SIDE
) -> tuple[tuple[CatalogRow, ...], int, bool]:
    tf = _tf(ev, timeframe)
    rows: list[CatalogRow] = []
    if tf.close is not None:
        rows.append(_row(f"TA {tf.timeframe} close", tf.close))
    ranked = ranked_zones(tf)
    for rank, z in ranked:
        if int(rank[1:]) <= per_side:
            rows += _zone_rows(tf.timeframe, rank, z, detail=True)
    counts: dict[str, int] = {}
    for rank, _ in ranked:
        counts[rank[0]] = counts.get(rank[0], 0) + 1
    truncated = any(c > per_side for c in counts.values())
    return tuple(rows), len(ranked), truncated


_Builder = Callable[[TAEvidence, str], tuple[CatalogRow, ...]]


def _levels_only(ev: TAEvidence, timeframe: str) -> tuple[CatalogRow, ...]:
    return levels_rows(ev, timeframe)[0]


def full_catalog(ev: TAEvidence) -> TACatalog:
    rows: dict[str, str] = {}
    builders: tuple[_Builder, ...] = (setup_rows, _levels_only)
    for name in TIMEFRAMES:
        for builder in builders:
            for r in builder(ev, name):
                old = rows.get(r.label)
                if old is not None and old != r.value:
                    raise ValueError(
                        f"PIPE-20: catalog label collision {r.label!r}: {old!r} vs {r.value!r}"
                    )
                rows[r.label] = r.value
    return TACatalog(ev.ticker, ev.as_of, ev.ta_engine_ver, MappingProxyType(rows))
