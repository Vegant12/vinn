"""Phase 21 Wave 0 measurement for operator sign-off of the [ASSUMED] Tier 1 parameters.

RESEARCH Pitfall 3: an implausible firing rate is a threshold bug, not a finding. This reads
committed fixtures only (no DB, no network), runs the real evidence pipeline and writes firing
rates per ticker and timeframe, flagging the implausible ones. Evidence only, never a rating.

    uv run python -m scripts.ta_tier1_report [--out PATH] [--sensitivity]
"""
from __future__ import annotations

import argparse
import datetime as dt
import statistics
import sys
from collections import Counter
from collections.abc import Mapping, Sequence
from decimal import Decimal
from pathlib import Path
from typing import Final
from unittest import mock

from engine.compute.adjust import AdjustedBar
from engine.compute.version import TA_ENGINE_VER
from engine.ta import params
from engine.ta.breakouts import detect_breakouts, detect_triggers
from engine.ta.evidence import compute_ta_evidence
from engine.ta.indicators import compute_tf_indicators
from engine.ta.levels import level_context, zone_bands
from engine.ta.pivots import confirmed_as_of, detect_pivots
from engine.ta.structure import analyze_structure
from engine.ta.timeframes import to_timeframe
from engine.ta.types import TIMEFRAMES
from engine.tests.ta_fixtures import deep_fixture_paths, load_deep_fixture

DEFAULT_OUT = ".planning/phases/21-ta-tier-1-market-structure-levels/21-TIER1-MEASUREMENTS.md"
WINDOW = 250
TRIGGER_SHARE_MAX = Decimal("0.20")
SIDEWAYS_SHARE_MAX = Decimal("0.80")
ALIGN_SHARE_MAX = Decimal("0.90")

SENSITIVITY_GRID: Final[dict[str, tuple[Decimal | int, ...]]] = {
    "REARM_MARGIN_ATR": (Decimal("0.25"), Decimal("0.5"), Decimal("1.0")),
    "BREAKOUT_VOL_RATIO_MIN": (Decimal("1.2"), Decimal("1.5"), Decimal("2.0")),
    "BREAKOUT_DIST_ATR_MIN": (Decimal("0.25"), Decimal("0.5"), Decimal("1.0")),
    "FOLLOW_THROUGH_BARS": (2, 3, 5),
    "RETEST_WINDOW_BARS": (5, 10, 20),
    "CLUSTER_WIDTH_ATR": (Decimal("0.75"), Decimal("1.0"), Decimal("1.25")),
}

Fixture = tuple[str, list[AdjustedBar], list[dt.date]]


def _pct(n: int, d: int) -> str:
    return f"{(100 * n / d):.1f}%" if d else "n/a"


def _med(values: Sequence[Decimal]) -> str:
    return f"{statistics.median(values):.2f}" if values else "n/a"


def _max(values: Sequence[Decimal]) -> str:
    return f"{max(values):.2f}" if values else "n/a"


def build_report(fixtures: Sequence[Fixture], *, alignment_step: int) -> str:
    if alignment_step < 1:
        raise ValueError("alignment_step must be >= 1")
    structure_rows: list[str] = []
    zone_rows: list[str] = []
    brk_rows: list[str] = []
    align_rows: list[str] = []
    flags: list[str] = []
    windows: list[str] = []
    # Deterministic header date: the last fixture bar, not the wall clock (IN-05).
    generated = max(f[1][-1].ts for f in fixtures)

    for ticker, bars, days in fixtures:
        last = bars[-1].ts
        windows.append(f"{ticker}: {bars[0].ts} to {last} ({len(bars)} daily bars)")
        evidence = compute_ta_evidence(ticker, bars, days, last)
        by_tf = {t.timeframe: t for t in evidence.timeframes}
        for tf in TIMEFRAMES:
            tf_bars = to_timeframe(bars, timeframe=tf, as_of=last, trading_days=days)
            pv = confirmed_as_of(detect_pivots(tf_bars), last)
            ind = compute_tf_indicators(tf_bars, trading_days=days)
            st = analyze_structure(tf_bars, pv, ind.atr14)
            ctx = level_context(tf_bars, pv, ind)
            n = len(tf_bars)

            labels = Counter(s.label or "unlabelled" for s in st.swings)
            label_txt = ", ".join(f"{k}={v}" for k, v in sorted(labels.items())) or "none"
            events = Counter(e.type for e in st.events)
            recent = st.trend_by_bar[-WINDOW:]
            shares = {
                t: _pct(sum(1 for x in recent if x == t), len(recent))
                for t in ("bullish", "bearish", "sideways", "insufficient_data")
            }
            structure_rows.append(
                f"| {ticker} | {tf} | {n} | {label_txt} | {st.trend} | {events['BOS']} | "
                f"{events['CHoCH']} | {shares['bullish']} / {shares['bearish']} / "
                f"{shares['sideways']} / {shares['insufficient_data']} |"
            )
            sideways = sum(1 for x in recent if x == "sideways")
            if recent and Decimal(sideways) / len(recent) > SIDEWAYS_SHARE_MAX:
                flags.append(
                    f"IMPLAUSIBLE: {ticker} {tf} sideways share "
                    f"{_pct(sideways, len(recent))} over the last {len(recent)} bars"
                )

            bands = zone_bands(ctx, end_index=n - 1) if n else []
            atr = ind.atr14[-1] if n else None
            widths = (
                [(b.price_high - b.price_low) / atr for b in bands]
                if atr is not None and atr != 0
                else []
            )
            reported = by_tf[tf].zones
            touches = [Decimal(z.touch_count) for z in reported]
            zone_rows.append(
                f"| {ticker} | {tf} | {len(bands)} | {len(reported)} | {_med(widths)} | "
                f"{_max(widths)} | {_med(touches)} |"
            )
            if tf == "daily" and not reported:
                flags.append(f"IMPLAUSIBLE: {ticker} daily has zero reported zones at the last bar")

            triggers = detect_triggers(ctx, st)
            evs = detect_breakouts(ctx, st)
            trig_bars = len({i for i, _ in triggers})
            status = Counter(e.status for e in evs)
            retest = Counter(e.retest if e.retest is not None else "not_applicable" for e in evs)
            brk_rows.append(
                f"| {ticker} | {tf} | {len(triggers)} | "
                f"{(100 * len(triggers) / n) if n else 0:.1f} | {_pct(trig_bars, n)} | "
                f"{', '.join(f'{k}={v}' for k, v in sorted(status.items())) or 'none'} | "
                f"{', '.join(f'{k}={v}' for k, v in sorted(retest.items())) or 'none'} |"
            )
            if n and Decimal(trig_bars) / n > TRIGGER_SHARE_MAX:
                flags.append(
                    f"IMPLAUSIBLE: {ticker} {tf} has a trigger on {_pct(trig_bars, n)} of bars "
                    f"({len(triggers)} triggers over {n} bars)"
                )

        sampled = [b.ts for b in bars][-WINDOW:][::alignment_step]
        dist: Counter[str] = Counter()
        for d in sampled:
            tb = [b for b in bars if b.ts <= d]
            dist[compute_ta_evidence(ticker, tb, days, d).alignment.label] += 1
        total = sum(dist.values())
        align_rows.append(
            f"| {ticker} | {total} | "
            f"{', '.join(f'{k}={v} ({_pct(v, total)})' for k, v in sorted(dist.items()))} |"
        )
        if total and dist and Decimal(max(dist.values())) / total > ALIGN_SHARE_MAX:
            top = max(dist, key=lambda k: dist[k])
            flags.append(
                f"IMPLAUSIBLE: {ticker} alignment label '{top}' on "
                f"{_pct(dist[top], total)} of {total} sampled dates"
            )

    param_rows = [
        f"| `{k}` | {v} |"
        for k, v in vars(params).items()
        if k.isupper() and isinstance(v, (int, Decimal))
    ]
    out = [
        "# Phase 21 Tier 1 firing-rate measurements",
        "",
        f"Generated: {generated.isoformat()}  ",
        f"TA_ENGINE_VER: {TA_ENGINE_VER}  ",
        f"Alignment sampling: every {alignment_step}-th of the last {WINDOW} daily dates.",
        "",
        "Fixture windows:",
        *[f"- {w}" for w in windows],
        "",
        "Parameters (sign-off status lives in policy/ta-structure.md):",
        "",
        "| Parameter | Value |",
        "|-----------|-------|",
        *param_rows,
        "",
        "## Structure",
        "",
        "Trend share is bullish / bearish / sideways / insufficient over the last "
        f"{WINDOW} bars of each timeframe.",
        "",
        "| Ticker | TF | Bars | Swings by label | Final trend | BOS | CHoCH | Trend share |",
        "|--------|----|------|-----------------|-------------|-----|-------|-------------|",
        *structure_rows,
        "",
        "## Zones",
        "",
        "Bands are at the last bar, uncapped; reported is after the per-side cap. Width is in "
        "ATR14 units.",
        "",
        "| Ticker | TF | Bands | Reported | Median width (ATR) | Max width (ATR) "
        "| Median touches |",
        "|--------|----|-------|----------|--------------------|-----------------|"
        "----------------|",
        *zone_rows,
        "",
        "## Breakouts",
        "",
        "| Ticker | TF | Triggers | Per 100 bars | Bars with a trigger | Status | Retest |",
        "|--------|----|----------|--------------|---------------------|--------|--------|",
        *brk_rows,
        "",
        "## Alignment",
        "",
        "| Ticker | Sampled dates | Label distribution |",
        "|--------|---------------|--------------------|",
        *align_rows,
        "",
        "## Flags",
        "",
        *(
            [f"- {f}" for f in flags]
            if flags
            else ["None"]
        ),
        "",
    ]
    return "\n".join(out)


def build_sensitivity(
    fixtures: Sequence[Fixture],
    grid: Mapping[str, Sequence[Decimal | int]] = SENSITIVITY_GRID,
) -> str:
    """One-parameter-at-a-time grid over daily and weekly bars, summed across fixtures."""
    unknown = [k for k in grid if k not in vars(params)]
    if unknown:
        raise ValueError(f"unknown parameter(s) in sensitivity grid: {unknown}")
    pre = []
    for _ticker, bars, days in fixtures:
        last = bars[-1].ts
        for tf in ("daily", "weekly"):
            tf_bars = to_timeframe(bars, timeframe=tf, as_of=last, trading_days=days)
            pv = confirmed_as_of(detect_pivots(tf_bars), last)
            ind = compute_tf_indicators(tf_bars, trading_days=days)
            st = analyze_structure(tf_bars, pv, ind.atr14)
            pre.append((tf, level_context(tf_bars, pv, ind), st))
    rows: list[str] = []
    for name, values in grid.items():
        real = getattr(params, name)
        for value in values:
            with mock.patch.object(params, name, value):
                for tf in ("daily", "weekly"):
                    n_bars = n_trig = n_trig_bars = multi = bands_n = 0
                    status: Counter[str] = Counter()
                    retest: Counter[str] = Counter()
                    for ptf, ctx, st in pre:
                        if ptf != tf:
                            continue
                        n = len(ctx.tf_bars)
                        triggers = detect_triggers(ctx, st)
                        evs = detect_breakouts(ctx, st)
                        n_bars += n
                        n_trig += len(triggers)
                        n_trig_bars += len({i for i, _ in triggers})
                        status.update(e.status for e in evs)
                        retest.update(e.retest for e in evs if e.retest is not None)
                        bands = zone_bands(ctx, end_index=n - 1) if n else []
                        bands_n += len(bands)
                        multi += sum(1 for b in bands if b.member_count >= 2)
                    resolved = status["confirmed"] + status["weak"] + status["failed"]
                    label = f"{value}" + (" (current)" if value == real else "")
                    rows.append(
                        f"| `{name}` | {label} | {tf} | {n_trig} | {_pct(n_trig_bars, n_bars)} | "
                        f"{status['confirmed']}/{status['weak']}/{status['failed']}/"
                        f"{status['developing']} | {_pct(status['failed'], resolved)} | "
                        f"{retest['tested_held']}/{retest['tested_failed']}/{retest['none']}/"
                        f"{retest['pending']} | {multi} / {bands_n} |"
                    )
    return "\n".join(
        [
            "## Sensitivity",
            "",
            "Each row changes exactly one parameter and holds the rest at the params.py values.",
            "",
            "| Parameter | Value | TF | Triggers | Bars with a trigger | "
            "Confirmed/weak/failed/developing | Failed % of resolved | "
            "Retest held/failed/none/pending | Multi-member bands / bands at last bar |",
            "|-----------|-------|----|----------|---------------------|"
            "----------------------------------|----------------------|"
            "---------------------------------|-----------------------------------------|",
            *rows,
            "",
        ]
    )


def main(argv: Sequence[str]) -> int:
    parser = argparse.ArgumentParser(prog="python -m scripts.ta_tier1_report")
    parser.add_argument("--out", default=DEFAULT_OUT)
    parser.add_argument("--alignment-step", type=int, default=5)
    parser.add_argument("--sensitivity", action="store_true")
    args = parser.parse_args(list(argv)[1:])
    fixtures = [load_deep_fixture(p) for p in deep_fixture_paths()]
    report = build_report(fixtures, alignment_step=args.alignment_step)
    if args.sensitivity:
        report = report.rstrip("\n") + "\n\n" + build_sensitivity(fixtures)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(report, encoding="utf-8")
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
