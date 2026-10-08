"""Phase 22 TA-26 firing-rate instrumentation for the [ASSUMED] Tier 2 parameters.

RESEARCH Pitfall 6: a family active on an implausible share of ticker-days is a threshold bug,
not a finding. Reads committed fixtures only (no DB, no network). Evidence only, never a rating.

`main` runs the real detector (engine.ta.patterns.detect_patterns) over the committed deep fixtures.
"""
from __future__ import annotations

import argparse
import datetime as dt
import sys
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from decimal import Decimal
from pathlib import Path
from typing import Final
from unittest import mock

from engine.compute.adjust import AdjustedBar
from engine.compute.version import TA_ENGINE_VER
from engine.ta import pattern_params
from engine.ta.indicators import TimeframeIndicators, compute_tf_indicators
from engine.ta.patterns import detect_patterns
from engine.ta.pivots import confirmed_as_of, detect_pivots
from engine.ta.structure import analyze_structure
from engine.ta.swings import pattern_context, settled_by
from engine.ta.timeframes import to_timeframe
from engine.ta.types import (
    PATTERN_FAMILIES,
    TIMEFRAMES,
    PatternContext,
    PatternRecord,
    Pivot,
    Timeframe,
    TimeframeBar,
    Trend,
)
from engine.tests.ta_fixtures import deep_fixture_paths, load_deep_fixture

DEFAULT_OUT = ".planning/phases/22-ta-tier-2-chart-patterns/22-PATTERN-MEASUREMENTS.md"
WINDOW = 250
PATTERN_ACTIVE_SHARE_MAX = Decimal("0.12")       # mirrored in policy/ta-patterns.md (D-22-14)
ANY_PATTERN_ACTIVE_SHARE_MAX = Decimal("0.50")   # mirrored in policy/ta-patterns.md (D-22-14)
COLLAPSE_MIN_INSTANCES = 5
SENSITIVITY_GRID: Final[dict[str, tuple[Decimal | int, ...]]] = {
    "SWING_MIN_ATR_REVERSAL": (Decimal("2.5"), Decimal("3.0"), Decimal("4.0")),
    "SWING_MIN_ATR_CONVERGING": (Decimal("1.5"), Decimal("2.0"), Decimal("3.0")),
    "TRENDLINE_TOL_ATR": (Decimal("0.25"), Decimal("0.5"), Decimal("1.0")),
    "DOUBLE_SIMILARITY_ATR": (Decimal("0.5"), Decimal("1.0"), Decimal("1.5")),
    "POLE_MIN_ATR": (Decimal("4.0"), Decimal("5.0"), Decimal("6.0")),
    "PATTERN_CONFIRM_MARGIN_ATR": (Decimal("0.1"), Decimal("0.25"), Decimal("0.5")),
}
Fixture = tuple[str, list[AdjustedBar], list[dt.date]]
Detector = Callable[[PatternContext], Sequence[PatternRecord]]

_WEDGES: Final = frozenset({"rising_wedge", "falling_wedge"})
_MIN_REVERSAL_SWINGS = 3


def _pct(n: int, d: int) -> str:
    return f"{(100 * n / d):.1f}%" if d else "n/a"


def tier1_inputs(
    fixture: Fixture, tf: Timeframe
) -> tuple[list[TimeframeBar], list[Pivot], TimeframeIndicators, tuple[Trend, ...]]:
    """Tier 1 inputs as of the fixture's last bar (as ta_tier1_report builds them)."""
    _ticker, bars, days = fixture
    last = bars[-1].ts
    tf_bars = to_timeframe(bars, timeframe=tf, as_of=last, trading_days=days)
    pv = confirmed_as_of(detect_pivots(tf_bars), last)
    ind = compute_tf_indicators(tf_bars, trading_days=days)
    trend_by_bar = tuple(analyze_structure(tf_bars, pv, ind.atr14).trend_by_bar)
    return tf_bars, pv, ind, trend_by_bar


def contexts(fixtures: Sequence[Fixture]) -> list[tuple[str, Timeframe, PatternContext]]:
    """One PatternContext per fixture and timeframe."""
    out: list[tuple[str, Timeframe, PatternContext]] = []
    for fixture in fixtures:
        for tf in TIMEFRAMES:
            tf_bars, pv, ind, trend = tier1_inputs(fixture, tf)
            out.append((fixture[0], tf, pattern_context(tf_bars, pv, ind, trend, timeframe=tf)))
    return out


def _span(rec: PatternRecord, n: int) -> range:
    end = rec.end_index if rec.end_index is not None else n
    return range(rec.event.candidate.created_index, end)


def active_indices(
    records: Sequence[PatternRecord], n: int, *, family: str | None = None
) -> set[int]:
    """Union of the bars on which a record is active (created_index <= j < end_index or n)."""
    out: set[int] = set()
    for rec in records:
        if family is not None and rec.event.candidate.family != family:
            continue
        out.update(j for j in _span(rec, n) if 0 <= j < n)
    return out


def _conflict_days(records: Sequence[PatternRecord], n: int) -> set[int]:
    out: set[int] = set()
    for i, a in enumerate(records):
        ca = a.event.candidate
        if ca.family in _WEDGES:
            continue
        for b in records[i + 1:]:
            cb = b.event.candidate
            if cb.family in _WEDGES:
                continue
            if {ca.textbook_bias, cb.textbook_bias} != {"bullish", "bearish"}:
                continue
            sa = [p.index for p in ca.anchors]
            sb = [p.index for p in cb.anchors]
            if not sa or not sb or max(sa) < min(sb) or max(sb) < min(sa):
                continue
            out |= set(_span(a, n)) & set(_span(b, n))
    return {j for j in out if 0 <= j < n}


def build_swing_report(fixtures: Sequence[Fixture]) -> str:
    rows: list[str] = []
    for ticker, tf, ctx in contexts(fixtures):
        rev = len(settled_by(ctx.reversal, ctx.tf_bars[-1].closed_on)) if ctx.tf_bars else 0
        conv = len(settled_by(ctx.converging, ctx.tf_bars[-1].closed_on)) if ctx.tf_bars else 0
        possible = "yes" if rev >= _MIN_REVERSAL_SWINGS else "insufficient"
        rows.append(
            f"| {ticker} | {tf} | {len(ctx.tf_bars)} | {len(ctx.raw)} | {rev} | {conv} | "
            f"{possible} |"
        )
    return "\n".join(
        [
            "## Swings",
            "",
            "Settled swing counts per scale; `insufficient` means fewer than "
            f"{_MIN_REVERSAL_SWINGS} settled reversal swings, a history limit and not a "
            "detector failure.",
            "",
            "| Ticker | TF | Bars | Raw pivots | Reversal settled | Converging settled "
            "| Reversal-scale patterns possible |",
            "|--------|----|------|------------|------------------|--------------------"
            "|----------------------------------|",
            *rows,
            "",
        ]
    )


def build_report(fixtures: Sequence[Fixture], *, detector: Detector) -> str:
    if not fixtures:
        raise ValueError("build_report needs at least one fixture")
    generated = max(f[1][-1].ts for f in fixtures)
    windows = [
        f"{t}: {b[0].ts} to {b[-1].ts} ({len(b)} daily bars)" for t, b, _d in fixtures
    ]
    flags: list[str] = []
    pattern_rows: list[str] = []
    any_rows: list[str] = []
    fam_instances: Counter[str] = Counter()
    fam_tickers: dict[str, set[str]] = {f: set() for f in PATTERN_FAMILIES}
    fam_conf: dict[str, Counter[str]] = {f: Counter() for f in PATTERN_FAMILIES}
    fam_status: dict[str, Counter[str]] = {f: Counter() for f in PATTERN_FAMILIES}
    fam_resolved: Counter[str] = Counter()

    for ticker, tf, ctx in contexts(fixtures):
        n = len(ctx.tf_bars)
        records = list(detector(ctx))
        lo = max(0, n - WINDOW)
        wlen = n - lo
        for fam in PATTERN_FAMILIES:
            recs = [r for r in records if r.event.candidate.family == fam]
            if not recs:
                continue
            status: Counter[str] = Counter(r.event.status for r in recs)
            expired = sum(1 for r in recs if r.expired_index is not None)
            conf: Counter[str] = Counter(r.event.confidence for r in recs)
            onsets = sum(1 for r in recs if r.event.candidate.created_index >= lo)
            act = {j for j in active_indices(recs, n) if j >= lo}
            share = Decimal(len(act)) / wlen if wlen else Decimal(0)
            pattern_rows.append(
                f"| {ticker} | {tf} | {fam} | {len(recs)} | "
                f"{(100 * onsets / wlen) if wlen else 0:.1f} | {_pct(len(act), wlen)} | "
                f"{status['developing']}/{status['confirmed']}/{status['invalidated']}/"
                f"{expired} | {conf['low']}/{conf['medium']}/{conf['high']} |"
            )
            if wlen and share > PATTERN_ACTIVE_SHARE_MAX:
                flags.append(
                    f"IMPLAUSIBLE: {ticker} {tf} {fam} active on {_pct(len(act), wlen)} "
                    f"of the last {wlen} bars"
                )
            fam_instances[fam] += len(recs)
            fam_tickers[fam].add(ticker)
            fam_conf[fam].update(conf)
            fam_status[fam].update(status)
            fam_resolved[fam] += sum(
                1 for r in recs
                if r.event.status in ("confirmed", "invalidated") or r.expired_index is not None
            )
        any_act = {j for j in active_indices(records, n) if j >= lo}
        conflict = {j for j in _conflict_days(records, n) if j >= lo}
        any_share = Decimal(len(any_act)) / wlen if wlen else Decimal(0)
        any_rows.append(
            f"| {ticker} | {tf} | {n} | {_pct(len(any_act), wlen)} | "
            f"{_pct(len(conflict), wlen)} |"
        )
        if wlen and any_share > ANY_PATTERN_ACTIVE_SHARE_MAX:
            flags.append(
                f"IMPLAUSIBLE: {ticker} {tf} any pattern active on {_pct(len(any_act), wlen)} "
                f"of the last {wlen} bars"
            )

    total_rows: list[str] = []
    for fam in PATTERN_FAMILIES:
        k = fam_instances[fam]
        total_rows.append(
            f"| {fam} | {k} | tickers={len(fam_tickers[fam])} of {len(fixtures)} |"
        )
        if k >= COLLAPSE_MIN_INSTANCES:
            if fam_conf[fam]["high"] == k:
                flags.append(
                    f"IMPLAUSIBLE: {fam} confidence collapsed to 100% high over {k} instances"
                )
            if fam_resolved[fam] and fam_status[fam]["confirmed"] == 0:
                flags.append(
                    f"IMPLAUSIBLE: {fam} has 0% confirmed over {fam_resolved[fam]} "
                    "resolved instances"
                )

    param_rows = [
        f"| `{k}` | {v} |"
        for k, v in vars(pattern_params).items()
        if k.isupper() and isinstance(v, (int, Decimal))
    ]
    out = [
        "# Phase 22 Tier 2 pattern firing-rate measurements",
        "",
        f"Generated: {generated.isoformat()}  ",
        f"TA_ENGINE_VER: {TA_ENGINE_VER}  ",
        f"Active share and onset rate are over the last {WINDOW} bars of each timeframe; "
        "instances are full history.",
        "",
        "Fixture windows:",
        *[f"- {w}" for w in windows],
        "",
        "Parameters (sign-off status lives in policy/ta-patterns.md):",
        "",
        "| Parameter | Value |",
        "|-----------|-------|",
        *param_rows,
        "",
        build_swing_report(fixtures),
        "## Patterns",
        "",
        "| Ticker | TF | Family | Instances | Onsets per 100 bars (last WINDOW) "
        "| Active share (last WINDOW) | developing/confirmed/invalidated/expired "
        "| low/medium/high |",
        "|--------|----|--------|-----------|-----------------------------------"
        "|----------------------------|------------------------------------------"
        "|------------------|",
        *pattern_rows,
        "",
        "## Any pattern",
        "",
        "| Ticker | TF | Bars | Any-family active share | Conflict-day share |",
        "|--------|----|------|-------------------------|--------------------|",
        *any_rows,
        "",
        "## Family totals",
        "",
        "A handful of tickers cannot prove a family never fires.",
        "",
        "| Family | Instances | Coverage |",
        "|--------|-----------|----------|",
        *total_rows,
        "",
        "## Flags",
        "",
        *([f"- {f}" for f in flags] if flags else ["None"]),
        "",
    ]
    return "\n".join(out)


def build_sensitivity(
    fixtures: Sequence[Fixture],
    *,
    detector: Detector,
    grid: Mapping[str, Sequence[Decimal | int]] = SENSITIVITY_GRID,
) -> str:
    """One-parameter-at-a-time grid over daily and weekly bars, summed across fixtures."""
    unknown = [k for k in grid if k not in vars(pattern_params)]
    if unknown:
        raise ValueError(f"unknown parameter(s) in sensitivity grid: {unknown}")
    tfs: tuple[Timeframe, ...] = ("daily", "weekly")
    pre: list[tuple[Timeframe, list[TimeframeBar], list[Pivot], TimeframeIndicators,
                    tuple[Trend, ...]]] = []
    for fixture in fixtures:
        for tf in tfs:
            tf_bars, pv, ind, trend = tier1_inputs(fixture, tf)
            pre.append((tf, tf_bars, pv, ind, trend))
    rows: list[str] = []
    for name, values in grid.items():
        real = getattr(pattern_params, name)
        for value in values:
            with mock.patch.object(pattern_params, name, value):
                for tf in tfs:
                    n_bars = instances = onsets = 0
                    act_total = 0
                    for ptf, tf_bars, pv, ind, trend in pre:
                        if ptf != tf:
                            continue
                        ctx = pattern_context(tf_bars, pv, ind, trend, timeframe=tf)
                        n = len(ctx.tf_bars)
                        lo = max(0, n - WINDOW)
                        records = list(detector(ctx))
                        instances += len(records)
                        onsets += sum(
                            1 for r in records if r.event.candidate.created_index >= lo
                        )
                        act_total += len({j for j in active_indices(records, n) if j >= lo})
                        n_bars += n - lo
                    label = f"{value}" + (" (current)" if value == real else "")
                    rows.append(
                        f"| `{name}` | {label} | {tf} | {instances} | "
                        f"{(100 * onsets / n_bars) if n_bars else 0:.1f} | "
                        f"{_pct(act_total, n_bars)} |"
                    )
    return "\n".join(
        [
            "## Sensitivity",
            "",
            "Each row changes exactly one parameter and holds the rest at the "
            "pattern_params.py values.",
            "",
            "| Parameter | Value | TF | Instances | Onsets per 100 bars | "
            "Any-family active share |",
            "|-----------|-------|----|-----------|---------------------|"
            "-------------------------|",
            *rows,
            "",
        ]
    )


def main(argv: Sequence[str]) -> int:
    parser = argparse.ArgumentParser(prog="python -m scripts.ta_pattern_report")
    parser.add_argument("--out", default=DEFAULT_OUT)
    parser.add_argument("--sensitivity", action="store_true")
    parser.add_argument(
        "--extra-fixtures",
        type=Path,
        default=None,
        help="directory of additional *_5y.json fixtures "
        "(e.g. operator-captured PANI/PTRO/AMMN/RAJA); not committed",
    )
    args = parser.parse_args(list(argv)[1:])
    paths = list(deep_fixture_paths())
    if args.extra_fixtures is not None:
        paths += sorted(args.extra_fixtures.glob("*_5y.json"))
    fixtures = [load_deep_fixture(p) for p in paths]
    report = build_report(fixtures, detector=detect_patterns)
    if args.sensitivity:
        report = (
            report.rstrip("\n") + "\n\n" + build_sensitivity(fixtures, detector=detect_patterns)
        )
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(report, encoding="utf-8")
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
