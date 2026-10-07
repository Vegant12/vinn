"""Phase 21 Wave 0 measurement for operator sign-off of the [ASSUMED] Tier 1 parameters.

RESEARCH Pitfall 3: an implausible firing rate is a threshold bug, not a finding. This reads
committed fixtures only (no DB, no network), runs the real evidence pipeline and writes firing
rates per ticker and timeframe, flagging the implausible ones. Evidence only, never a rating.

    uv run python -m scripts.ta_tier1_report [--out PATH]
"""
from __future__ import annotations

import argparse
import datetime as dt
import statistics
import sys
from collections import Counter
from collections.abc import Sequence
from decimal import Decimal
from pathlib import Path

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
        f"Generated: {dt.date.today().isoformat()}  ",
        f"TA_ENGINE_VER: {TA_ENGINE_VER}  ",
        f"Alignment sampling: every {alignment_step}-th of the last {WINDOW} daily dates.",
        "",
        "Fixture windows:",
        *[f"- {w}" for w in windows],
        "",
        "Parameters under review (all [ASSUMED] until operator sign-off):",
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


def main(argv: Sequence[str]) -> int:
    parser = argparse.ArgumentParser(prog="python -m scripts.ta_tier1_report")
    parser.add_argument("--out", default=DEFAULT_OUT)
    parser.add_argument("--alignment-step", type=int, default=5)
    args = parser.parse_args(list(argv)[1:])
    fixtures = [load_deep_fixture(p) for p in deep_fixture_paths()]
    report = build_report(fixtures, alignment_step=args.alignment_step)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(report, encoding="utf-8")
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
