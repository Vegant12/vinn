"""Phase 23 Tier 3 firing-rate instrumentation for the [ASSUMED] Tier 3 parameters (D-23-17).

RESEARCH Pitfall 6: a detector or conflict active on an implausible share of dates is a threshold
bug, not a finding. Reads committed fixtures only (no DB, no network). Evidence only, never a
rating.

`main` runs the real evidence assembler (engine.ta.evidence.compute_ta_evidence) at sampled as-of
dates over the committed deep fixtures and reads TimeframeEvidence.confirmation.
"""
from __future__ import annotations

import argparse
import datetime as dt
import statistics
import sys
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Final
from unittest import mock

from engine.compute.adjust import AdjustedBar
from engine.compute.version import TA_ENGINE_VER
from engine.ta import confirm_params
from engine.ta import params as tier1_params
from engine.ta.breakouts import detect_breakouts
from engine.ta.divergence import _anchors, divergence_facts, pair_divergence
from engine.ta.evidence import compute_ta_evidence
from engine.ta.failures import detect_failures
from engine.ta.indicators import TimeframeIndicators, compute_tf_indicators
from engine.ta.levels import level_context
from engine.ta.momentum import TimeframeMomentum, compute_tf_momentum
from engine.ta.patterns import PatternAnalysis, pattern_analysis
from engine.ta.pivots import confirmed_as_of, detect_pivots
from engine.ta.structure import StructureResult, analyze_structure
from engine.ta.timeframes import to_timeframe
from engine.ta.types import (
    CONFLICT_NAMES,
    DIVERGENCE_INDICATORS,
    TIMEFRAMES,
    BreakoutEvent,
    ConfirmationSet,
    Timeframe,
    TimeframeBar,
)
from engine.tests.ta_fixtures import deep_fixture_paths, load_deep_fixture
from engine.tests.walk_forward import decimate

DEFAULT_OUT = ".planning/phases/23-ta-tier-3-confirmation-signals/23-TIER3-MEASUREMENTS.md"
WINDOW = 250
REPORT_STEP = 5
SENSITIVITY_STEP = 25
DIVERGENCE_ACTIVE_SHARE_MAX = Decimal("0.40")      # mirrored in policy/ta-confirmation.md (D-23-17)
CLIMAX_BAR_SHARE_MAX = Decimal("0.05")             # mirrored in policy/ta-confirmation.md (D-23-17)
CONFLICT_ACTIVE_SHARE_MAX = Decimal("0.30")        # mirrored in policy/ta-confirmation.md (D-23-17)
ANY_CONFLICT_ACTIVE_SHARE_MAX = Decimal("0.60")    # mirrored in policy/ta-confirmation.md (D-23-17)
FAILURE_SHARE_MAX = Decimal("0.80")                # mirrored in policy/ta-confirmation.md (D-23-17)
FAILURE_MIN_TRIGGERS = 5
SENSITIVITY_GRID: Final[dict[str, tuple[Decimal | int, ...]]] = {
    "DIV_RSI_MIN_DELTA": (Decimal("2.0"), Decimal("3.0"), Decimal("5.0")),
    "DIV_MAX_SPAN_BARS_DAILY": (60, 130, 200),
    "EXHAUST_VOL_RATIO_MIN": (Decimal("2.5"), Decimal("3.0"), Decimal("4.0")),
    "CONTRACTION_VOL_RATIO_MAX": (Decimal("0.7"), Decimal("0.8"), Decimal("0.9")),
    "EXTENSION_SMA200_PCT": (Decimal("15"), Decimal("25"), Decimal("35")),
    "FAIL_LATE_WINDOW_BARS_DAILY": (5, 10, 15),
    "DIV_CONFIRMED_LIVE_BARS_DAILY": (0, 10, 20, 1300),  # 1300: confirmed live forever (1.3.0)
    "FAILED_MOVE_LIVE_BARS_DAILY": (4, 10, 20),  # 20: old CONFLICT_RECENT_BARS_DAILY
    "WEAK_VOLUME_CONFLICT_RATIO_MAX": (
        # 1.5 = BREAKOUT_VOL_RATIO_MIN: the CFL-04 ceiling (1.3.0 threshold)
        Decimal("0.8"), Decimal("1.0"), Decimal("1.2"), Decimal("1.5"),
    ),
}
LATE_WINDOW_VALUES: Final = (5, 10, 15)

Fixture = tuple[str, list[AdjustedBar], list[dt.date]]
_EXTENSION_CONFLICTS: Final = frozenset(
    {
        "bullish_structure_vs_extended_above_sma200",
        "bearish_structure_vs_extended_below_sma200",
    }
)
_WEAK_VOLUME_CONFLICTS: Final = frozenset(
    {"bullish_breakout_vs_weak_volume", "bearish_breakdown_vs_weak_volume"}
)
_FAILED_MOVE_CONFLICTS: Final = frozenset(
    {"bullish_structure_vs_failed_breakout", "bearish_structure_vs_failed_breakdown"}
)
ConfirmFn = Callable[[Fixture, dt.date], Mapping[Timeframe, ConfirmationSet]]


def _pct(n: int, d: int) -> str:
    return f"{(100 * n / d):.1f}%" if d else "n/a"


def _share(n: int, d: int) -> Decimal:
    return Decimal(n) / d if d else Decimal(0)


def _rank(values: Sequence[Decimal], q: int) -> Decimal | None:
    """Nearest-rank percentile (q in 0..100) over a list of Decimals."""
    if not values:
        return None
    ordered = sorted(values)
    k = max(1, -(-q * len(ordered) // 100))  # ceil(q * n / 100)
    return ordered[k - 1]


def _fmt(value: Decimal | None) -> str:
    return "n/a" if value is None else f"{value:.2f}"


def real_confirm(fixture: Fixture, as_of: dt.date) -> Mapping[Timeframe, ConfirmationSet]:
    ticker, bars, days = fixture
    evidence = compute_ta_evidence(ticker, bars, days, as_of)
    out: dict[Timeframe, ConfirmationSet] = {}
    for te in evidence.timeframes:
        if te.confirmation is not None:
            out[te.timeframe] = te.confirmation
    return out


def sample_dates(fixture: Fixture, *, step: int) -> list[dt.date]:
    bars = fixture[1]
    return decimate([b.ts for b in bars[-WINDOW:]], step=step)


@dataclass(frozen=True)
class Inputs:
    """Full-history Tier 1/2 inputs for one fixture and timeframe, as of the last bar."""
    tf_bars: list[TimeframeBar]
    ind: TimeframeIndicators
    structure: StructureResult
    events: list[BreakoutEvent]
    analysis: PatternAnalysis
    mom: TimeframeMomentum


def tier3_inputs(fixture: Fixture, tf: Timeframe) -> Inputs:
    _ticker, bars, days = fixture
    last = bars[-1].ts
    tf_bars = to_timeframe(bars, timeframe=tf, as_of=last, trading_days=days)
    pv = confirmed_as_of(detect_pivots(tf_bars), last)
    ind = compute_tf_indicators(tf_bars, trading_days=days)
    structure = analyze_structure(tf_bars, pv, ind.atr14)
    events = detect_breakouts(level_context(tf_bars, pv, ind), structure)
    analysis = pattern_analysis(tf_bars, pv, ind, structure.trend_by_bar, timeframe=tf)
    return Inputs(tf_bars, ind, structure, events, analysis, compute_tf_momentum(tf_bars))


def _live_divergence_inds(cs: ConfirmationSet) -> set[str]:
    return {d.fact.indicator for d in cs.divergences if d.live}


def build_report(
    fixtures: Sequence[Fixture],
    *,
    confirm: ConfirmFn = real_confirm,
    step: int = REPORT_STEP,
) -> str:
    if not fixtures:
        raise ValueError("build_report needs at least one fixture")
    flags: list[str] = []
    div_rows: list[str] = []
    vol_rows: list[str] = []
    fail_rows: list[str] = []
    cfl_rows: list[str] = []
    fired: Counter[str] = Counter()

    for fixture in fixtures:
        ticker = fixture[0]
        dates = sample_dates(fixture, step=step)
        cache: dict[dt.date, Mapping[Timeframe, ConfirmationSet]] = {}
        for d in dates:  # one evidence computation per sampled date
            cache[d] = confirm(fixture, d)
        window_start = dates[0] if dates else fixture[1][-1].ts
        for tf in TIMEFRAMES:
            sets = [cache[d][tf] for d in dates if tf in cache[d]]
            inp = tier3_inputs(fixture, tf)

            # Divergences
            last_set = sets[-1] if sets else None
            for ind_name in DIVERGENCE_INDICATORS:
                active = sum(1 for cs in sets if ind_name in _live_divergence_inds(cs))
                reported = sum(
                    1 for cs in sets if any(d.fact.indicator == ind_name for d in cs.divergences)
                )
                status: Counter[str] = Counter(
                    d.status for d in (last_set.divergences if last_set else ())
                    if d.fact.indicator == ind_name
                )
                div_rows.append(
                    f"| {ticker} | {tf} | {ind_name} | {_pct(reported, len(sets))} | "
                    f"{_pct(active, len(sets))} | "
                    f"{status['detected']}/{status['confirmed']}/{status['invalidated']}/"
                    f"{status['expired']} |"
                )
                if sets and _share(active, len(sets)) > DIVERGENCE_ACTIVE_SHARE_MAX:
                    flags.append(
                        f"IMPLAUSIBLE: {ticker} {tf} {ind_name} divergence active on "
                        f"{_pct(active, len(sets))} of sampled dates"
                    )

            # Volume
            climax_dates = {c.on for cs in sets for c in cs.volume.climaxes}
            in_window = sum(1 for b in inp.tf_bars if b.closed_on >= window_start)
            climax_n = len({d for d in climax_dates if d >= window_start})
            contracting = (
                sum(1 for c in last_set.volume.contractions if c.contracting)
                if last_set else 0
            )
            quality: Counter[str] = Counter()
            seen: set[tuple[dt.date, str]] = set()
            for cs in sets:
                for bv in cs.volume.breakouts:
                    key = (bv.trigger.trigger_date, bv.trigger.direction)
                    if key not in seen:
                        seen.add(key)
                        quality[bv.quality] += 1
            vol_rows.append(
                f"| {ticker} | {tf} | {climax_n} | {_pct(climax_n, in_window)} | {contracting} | "
                f"{quality['strong']}/{quality['adequate']}/{quality['weak']}/"
                f"{quality['unavailable']} |"
            )
            if in_window and _share(climax_n, in_window) > CLIMAX_BAR_SHARE_MAX:
                flags.append(
                    f"IMPLAUSIBLE: {ticker} {tf} volume climax on {_pct(climax_n, in_window)} "
                    f"of the {in_window} bars since {window_start}"
                )

            # Failures (full history)
            failures = detect_failures(inp.tf_bars, inp.structure, inp.events)
            within = sum(1 for f in failures if f.failure_kind == "within_follow_through")
            after = len(failures) - within
            triggers = len(inp.events)
            fail_rows.append(
                f"| {ticker} | {tf} | {triggers} | {within} | {after} | "
                f"{_pct(len(failures), triggers)} |"
            )
            if (
                triggers >= FAILURE_MIN_TRIGGERS
                and _share(len(failures), triggers) > FAILURE_SHARE_MAX
            ):
                flags.append(
                    f"IMPLAUSIBLE: {ticker} {tf} failure share {_pct(len(failures), triggers)} "
                    f"over {triggers} triggers"
                )

            # Conflicts
            any_n = sum(1 for cs in sets if cs.conflicts)
            cfl_rows.append(
                f"| {ticker} | {tf} | any conflict | {_pct(any_n, len(sets))} |"
            )
            if sets and _share(any_n, len(sets)) > ANY_CONFLICT_ACTIVE_SHARE_MAX:
                flags.append(
                    f"IMPLAUSIBLE: {ticker} {tf} any conflict active on "
                    f"{_pct(any_n, len(sets))} of sampled dates"
                )
            for name in CONFLICT_NAMES:
                n_name = sum(1 for cs in sets if any(c.name == name for c in cs.conflicts))
                if n_name:
                    fired[name] += n_name
                    cfl_rows.append(f"| {ticker} | {tf} | {name} | {_pct(n_name, len(sets))} |")
                if sets and _share(n_name, len(sets)) > CONFLICT_ACTIVE_SHARE_MAX:
                    flags.append(
                        f"IMPLAUSIBLE: {ticker} {tf} conflict {name} active on "
                        f"{_pct(n_name, len(sets))} of sampled dates"
                    )

    never = [n for n in CONFLICT_NAMES if fired[n] == 0]
    out = [
        "## Divergences",
        "",
        f"Share of sampled as-of dates (every {step}th of the last {WINDOW} daily dates) with at "
        "least one reported divergence of any status (fact exists) and with at least one live "
        "divergence (DIV-08, the flagged figure); statuses are detected/confirmed/"
        "invalidated/expired at the last date.",
        "",
        "| Ticker | TF | Indicator | Reported share (any status) | Active share (live, DIV-08) "
        "| Status at last date |",
        "|--------|----|-----------|-----------------------------|-----------------------------"
        "|---------------------|",
        *div_rows,
        "",
        "## Volume",
        "",
        "Climax share is distinct climax dates over the timeframe's bars in the sampled window; "
        "breakout quality counts are distinct triggers seen, strong/adequate/weak/unavailable.",
        "",
        "| Ticker | TF | Climax dates | Climax bar share | Contracting at last date "
        "| Breakout quality |",
        "|--------|----|--------------|------------------|--------------------------"
        "|------------------|",
        *vol_rows,
        "",
        "## Failures",
        "",
        "Full history; failure share is failed moves over Tier 1 triggers.",
        "",
        "| Ticker | TF | Triggers | within_follow_through | after_follow_through "
        "| Failure share |",
        "|--------|----|----------|-----------------------|----------------------"
        "|---------------|",
        *fail_rows,
        "",
        "## Conflicts",
        "",
        "Share of sampled as-of dates on which the conflict is listed; names with no activity "
        "are omitted from the table and listed below.",
        "",
        "| Ticker | TF | Conflict | Active share |",
        "|--------|----|----------|--------------|",
        *cfl_rows,
        "",
        "Conflict names that never fired: " + (", ".join(f"`{n}`" for n in never) or "none"),
        "",
        "## Flags",
        "",
        *([f"- {f}" for f in flags] if flags else ["- none"]),
        "",
    ]
    return "\n".join(out)


def _settled_pairs(inp: Inputs) -> list[tuple[int, int]]:
    """(first_index, second_index) of consecutive same-kind settled reversal swings."""
    anchors = _anchors(inp.analysis.ctx)
    pairs: list[tuple[int, int]] = []
    for kind in ("high", "low"):
        same = [s for s in anchors if s.kind == kind]
        pairs += [(a.index, b.index) for a, b in zip(same, same[1:], strict=False)]
    return pairs


def build_anchor_comparison(fixtures: Sequence[Fixture]) -> str:
    if not fixtures:
        raise ValueError("build_anchor_comparison needs at least one fixture")
    count_rows: list[str] = []
    span_rows: list[str] = []
    for fixture in fixtures:
        ticker = fixture[0]
        for tf in TIMEFRAMES:
            inp = tier3_inputs(fixture, tf)
            ctx = inp.analysis.ctx
            facts = divergence_facts(ctx, inp.mom)
            for ind_name in DIVERGENCE_INDICATORS:
                settled = sum(1 for f in facts if f.indicator == ind_name)
                values = inp.mom.rsi14 if ind_name == "rsi" else inp.mom.macd
                raw = 0
                for kind in ("high", "low"):
                    same = [s for s in ctx.raw if s.kind == kind]
                    for a, b in zip(same, same[1:], strict=False):
                        if (
                            pair_divergence(
                                a, b, values, ctx.atr14, indicator=ind_name, timeframe=tf
                            )
                            is not None
                        ):
                            raw += 1
                count_rows.append(f"| {ticker} | {tf} | {ind_name} | {settled} | {raw} |")
            spans = [b - a for a, b in _settled_pairs(inp)]
            hi = confirm_params.per_timeframe("DIV_MAX_SPAN_BARS", tf)
            over = sum(1 for s in spans if s > hi)
            median = f"{statistics.median(spans):.1f}" if spans else "n/a"
            span_rows.append(
                f"| {ticker} | {tf} | {len(spans)} | {median} | {max(spans) if spans else 'n/a'} "
                f"| {_pct(over, len(spans))} |"
            )
    return "\n".join(
        [
            "## Divergence anchors",
            "",
            "Full-history divergence counts with settled anchors (as shipped) against raw-pivot "
            "anchors (consecutive same-kind raw swings, known on confirmed_date).",
            "",
            "| Ticker | TF | Indicator | Settled-anchor divergences | Raw-pivot divergences |",
            "|--------|----|-----------|----------------------------|-----------------------|",
            *count_rows,
            "",
            "Span of consecutive same-kind settled pairs (pivot bars apart).",
            "",
            "| Ticker | TF | Pairs | Median span | Max span | Share above DIV_MAX_SPAN_BARS |",
            "|--------|----|-------|-------------|----------|-------------------------------|",
            *span_rows,
            "",
        ]
    )


def build_distributions(fixtures: Sequence[Fixture]) -> str:
    if not fixtures:
        raise ValueError("build_distributions needs at least one fixture")
    rows: list[str] = []
    for fixture in fixtures:
        ticker = fixture[0]
        inp = tier3_inputs(fixture, "daily")
        ratios = [r for r in inp.ind.vol_ratio if r is not None]
        heavy = sum(1 for r in ratios if r >= confirm_params.EXHAUST_VOL_RATIO_MIN)
        dist: list[Decimal] = []
        for bar, sma in zip(inp.tf_bars, inp.ind.sma200, strict=True):
            if sma is not None and sma != 0:
                dist.append((bar.close / sma - 1) * 100)
        late: list[str] = []
        for window in LATE_WINDOW_VALUES:
            with mock.patch.object(confirm_params, "FAIL_LATE_WINDOW_BARS_DAILY", window):
                fails = detect_failures(inp.tf_bars, inp.structure, inp.events)
            late.append(
                f"{window}: {sum(1 for f in fails if f.failure_kind == 'after_follow_through')}"
            )
        rows.append(
            f"| {ticker} | {_fmt(_rank(ratios, 50))} | {_fmt(_rank(ratios, 90))} | "
            f"{_fmt(_rank(ratios, 99))} | {_pct(heavy, len(ratios))} | "
            f"{_fmt(_rank(dist, 10))} | {_fmt(_rank(dist, 50))} | {_fmt(_rank(dist, 90))} | "
            f"{', '.join(late)} |"
        )
    return "\n".join(
        [
            "## Distributions",
            "",
            "Daily, full history. vol_ratio share is bars at or above EXHAUST_VOL_RATIO_MIN; "
            "SMA200 distance is percent; late failures are after_follow_through counts for each "
            "FAIL_LATE_WINDOW_BARS_DAILY value.",
            "",
            "| Ticker | vol_ratio p50 | p90 | p99 | Share >= EXHAUST_VOL_RATIO_MIN "
            "| SMA200 dist p10 | p50 | p90 | Late failures by window |",
            "|--------|---------------|-----|-----|--------------------------------"
            "|-----------------|-----|-----|-------------------------|",
            *rows,
            "",
        ]
    )


def build_sensitivity(
    fixtures: Sequence[Fixture],
    *,
    confirm: ConfirmFn = real_confirm,
    grid: Mapping[str, Sequence[Decimal | int]] = SENSITIVITY_GRID,
    step: int = SENSITIVITY_STEP,
) -> str:
    """One-parameter-at-a-time grid, summed across fixtures; parameters are always restored."""
    unknown = [k for k in grid if k not in vars(confirm_params)]
    if unknown:
        raise ValueError(f"unknown parameter(s) in sensitivity grid: {unknown}")
    ceiling = tier1_params.BREAKOUT_VOL_RATIO_MIN
    over = [v for v in grid.get("WEAK_VOLUME_CONFLICT_RATIO_MAX", ()) if v > ceiling]
    if over:
        raise ValueError(
            f"CFL-04: WEAK_VOLUME_CONFLICT_RATIO_MAX grid value(s) {over} "
            f"above BREAKOUT_VOL_RATIO_MIN {ceiling}"
        )
    pre = {(f[0], tf): tier3_inputs(f, tf) for f in fixtures for tf in TIMEFRAMES}
    rows: list[str] = []
    for name, values in grid.items():
        real = getattr(confirm_params, name)
        for value in values:
            with mock.patch.object(confirm_params, name, value):
                div_n = Counter[Timeframe]()
                fail_n = Counter[Timeframe]()
                cfl_n = Counter[Timeframe]()
                ext_n = Counter[Timeframe]()
                contr_n = Counter[Timeframe]()
                climax_n = Counter[Timeframe]()
                samples = Counter[Timeframe]()
                live_n = Counter[Timeframe]()
                weak_n = Counter[Timeframe]()
                moved_n = Counter[Timeframe]()
                for fixture in fixtures:
                    for tf in TIMEFRAMES:
                        inp = pre[(fixture[0], tf)]
                        div_n[tf] += len(divergence_facts(inp.analysis.ctx, inp.mom))
                        fail_n[tf] += len(detect_failures(inp.tf_bars, inp.structure, inp.events))
                    climax_on: dict[Timeframe, set[dt.date]] = {tf: set() for tf in TIMEFRAMES}
                    for d in sample_dates(fixture, step=step):
                        per_tf = confirm(fixture, d)
                        for tf, cs in per_tf.items():
                            samples[tf] += 1
                            cfl_n[tf] += 1 if cs.conflicts else 0
                            ext_n[tf] += (
                                1 if any(c.name in _EXTENSION_CONFLICTS for c in cs.conflicts)
                                else 0
                            )
                            contr_n[tf] += (
                                1 if any(c.contracting for c in cs.volume.contractions) else 0
                            )
                            live_n[tf] += 1 if any(dv.live for dv in cs.divergences) else 0
                            weak_n[tf] += (
                                1 if any(c.name in _WEAK_VOLUME_CONFLICTS for c in cs.conflicts)
                                else 0
                            )
                            moved_n[tf] += (
                                1 if any(c.name in _FAILED_MOVE_CONFLICTS for c in cs.conflicts)
                                else 0
                            )
                            climax_on[tf].update(c.on for c in cs.volume.climaxes)
                    for tf in TIMEFRAMES:
                        climax_n[tf] += len(climax_on[tf])
            label = f"{value}" + (" (current)" if value == real else "")
            for tf in TIMEFRAMES:
                rows.append(
                    f"| `{name}` | {label} | {tf} | {div_n[tf]} | {fail_n[tf]} | "
                    f"{_pct(cfl_n[tf], samples[tf])} | {_pct(live_n[tf], samples[tf])} | "
                    f"{_pct(weak_n[tf], samples[tf])} | {_pct(moved_n[tf], samples[tf])} | "
                    f"{_pct(ext_n[tf], samples[tf])} | "
                    f"{_pct(contr_n[tf], samples[tf])} | {climax_n[tf]} |"
                )
    return "\n".join(
        [
            "## Sensitivity",
            "",
            "Each row changes exactly one parameter and holds the rest at the confirm_params.py "
            f"values. Conflict-active share is over every {step}th of the last {WINDOW} dates.",
            "",
            "| Parameter | Value | TF | Divergence facts (full history) "
            "| Failures (full history) | Any-conflict active share "
            "| Divergence live share | Weak-volume conflict share "
            "| Failed-move conflict share "
            "| Extension-conflict active share | Contracting active share "
            "| Distinct climax dates |",
            "|-----------|-------|----|---------------------------------"
            "|-------------------------|---------------------------"
            "|-----------------------|----------------------------"
            "|----------------------------"
            "|---------------------------------|--------------------------"
            "|-----------------------|",
            *rows,
            "",
        ]
    )


def render(
    fixtures: Sequence[Fixture],
    *,
    sensitivity: bool,
    confirm: ConfirmFn = real_confirm,
    step: int = REPORT_STEP,
) -> str:
    if not fixtures:
        raise ValueError("render needs at least one fixture")
    generated = max(f[1][-1].ts for f in fixtures)
    windows = [f"{t}: {b[0].ts} to {b[-1].ts} ({len(b)} daily bars)" for t, b, _d in fixtures]
    params = [
        f"| `{k}` | {v} |"
        for k, v in vars(confirm_params).items()
        if k.isupper() and isinstance(v, (int, Decimal)) and not isinstance(v, bool)
    ]
    parts = [
        "\n".join(
            [
                "# Phase 23 Tier 3 firing-rate measurements",
                "",
                f"Generated: {generated.isoformat()}  ",
                f"TA_ENGINE_VER: {TA_ENGINE_VER}  ",
                f"Sampled as-of dates are every {step}th of the last {WINDOW} daily dates; "
                "divergence, failure and distribution figures use full history.",
                "",
                "Fixture windows:",
                *[f"- {w}" for w in windows],
                "",
                "Parameters (sign-off status lives in policy/ta-confirmation.md):",
                "",
                "| Parameter | Value |",
                "|-----------|-------|",
                *params,
                "",
            ]
        ),
        build_anchor_comparison(fixtures),
        build_distributions(fixtures),
    ]
    parts.append(build_report(fixtures, confirm=confirm, step=step))
    if sensitivity:
        parts.append(build_sensitivity(fixtures, confirm=confirm))
    parts.append("## Reviewer notes\n")
    return "\n".join(p.rstrip("\n") + "\n" for p in parts)


def main(argv: Sequence[str]) -> int:
    parser = argparse.ArgumentParser(prog="python -m scripts.ta_tier3_report")
    parser.add_argument("--out", default=DEFAULT_OUT)
    parser.add_argument("--sensitivity", action="store_true")
    parser.add_argument(
        "--extra-fixtures",
        type=Path,
        default=None,
        help="directory of additional *_5y.json fixtures; not committed",
    )
    parser.add_argument("--step", type=int, default=REPORT_STEP)
    args = parser.parse_args(list(argv)[1:])
    paths = list(deep_fixture_paths())
    if args.extra_fixtures is not None:
        paths += sorted(args.extra_fixtures.glob("*_5y.json"))
    fixtures = [load_deep_fixture(p) for p in paths]
    report = render(fixtures, sensitivity=args.sensitivity, step=args.step)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(report, encoding="utf-8")
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
