"""Phase 24 Tier 4 firing-rate instrumentation for the [ASSUMED] Tier 4 rules and parameters.

(D-24-16)

Reads committed fixtures only (no DB, no network). Evidence only, never a rating.

`main` runs the real evidence assembler (engine.ta.evidence.compute_ta_evidence) at sampled as-of
dates over the committed deep fixtures and reads TAEvidence.synthesis.
"""
from __future__ import annotations

import argparse
import dataclasses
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
from engine.ta import confirm_params, params, synth_params
from engine.ta.evidence import compute_ta_evidence
from engine.ta.types import (
    COMPONENT_NAMES,
    SETUP_TYPES,
    SYNTH_SIDES,
    Setup,
    SynthesisSet,
)
from engine.tests.ta_fixtures import deep_fixture_paths, load_deep_fixture
from engine.tests.walk_forward import decimate

DEFAULT_OUT = ".planning/phases/24-ta-tier-4-setup-synthesis/24-TIER4-MEASUREMENTS.md"
WINDOW = 250
REPORT_STEP = 5
SENSITIVITY_STEP = 25
SETUP_ACTIVE_SHARE_MAX = Decimal("0.50")  # mirrored in policy/ta-setups.md (D-24-16)
NO_SETUP_SHARE_MAX = Decimal("0.90")  # mirrored in policy/ta-setups.md (D-24-16)
NO_INVALIDATION_SHARE_MAX = Decimal("0.50")  # mirrored in policy/ta-setups.md (D-24-16)
SENSITIVITY_GRID: Final[dict[str, tuple[Decimal | int, ...]]] = {
    "SETUP_LIVE_BARS": (5, 10, 15),
    "MTF_NEAR_ATR": (Decimal("1.0"), Decimal("2.0"), Decimal("3.0")),
}
_GRID_MODULES: Final = {"SETUP_LIVE_BARS": synth_params, "MTF_NEAR_ATR": params}

Fixture = tuple[str, list[AdjustedBar], list[dt.date]]
SynthFn = Callable[[Fixture, dt.date], SynthesisSet]


def _pct(n: int, d: int) -> str:
    return f"{(100 * n / d):.1f}%" if d else "n/a"


def _share(n: int, d: int) -> Decimal:
    return Decimal(n) / d if d else Decimal(0)


def real_synth(fixture: Fixture, as_of: dt.date) -> SynthesisSet:
    ticker, bars, days = fixture
    synthesis = compute_ta_evidence(ticker, bars, days, as_of).synthesis
    if synthesis is None:
        raise ValueError(f"{ticker}: no synthesis at {as_of}")
    return synthesis


def sample_dates(fixture: Fixture, *, step: int) -> list[dt.date]:
    bars = fixture[1]
    return decimate([b.ts for b in bars[-WINDOW:]], step=step)


def _ratio_present(setup: Setup) -> bool:
    return dataclasses.asdict(setup)["zone_distance_ratio"] is not None


def _reasons(counter: Counter[str]) -> str:
    return ", ".join(f"{k}={v}" for k, v in sorted(counter.items())) or "none"


def build_report(
    fixtures: Sequence[Fixture],
    *,
    synth: SynthFn = real_synth,
    step: int = REPORT_STEP,
) -> str:
    if not fixtures:
        raise ValueError("build_report needs at least one fixture")
    flags: list[str] = []
    setup_rows: list[str] = []
    zone_rows: list[str] = []
    scn_rows: list[str] = []
    cmp_rows: list[str] = []

    for fixture in fixtures:
        ticker = fixture[0]
        dates = sample_dates(fixture, step=step)
        sets = [synth(fixture, d) for d in dates]
        n = len(sets)
        for t in SETUP_TYPES:
            active = sum(1 for s in sets if any(x.type == t for x in s.setups))
            primary = sum(1 for s in sets if any(x.type == t and x.primary for x in s.setups))
            setup_rows.append(
                f"| {ticker} | {t} | {_pct(active, n)} | {_pct(primary, n)} |"
            )
            if n and _share(active, n) > SETUP_ACTIVE_SHARE_MAX:
                flags.append(
                    f"IMPLAUSIBLE: {ticker} {t} active on {_pct(active, n)} of sampled dates "
                    f"> SETUP_ACTIVE_SHARE_MAX {SETUP_ACTIVE_SHARE_MAX}"
                )
        any_active = sum(1 for s in sets if s.setups)
        none_active = n - any_active
        setup_rows.append(f"| {ticker} | any setup | {_pct(any_active, n)} | n/a |")
        setup_rows.append(f"| {ticker} | no setup | {_pct(none_active, n)} | n/a |")
        if n and _share(none_active, n) > NO_SETUP_SHARE_MAX:
            flags.append(
                f"IMPLAUSIBLE: {ticker} no setup active on {_pct(none_active, n)} of sampled "
                f"dates > NO_SETUP_SHARE_MAX {NO_SETUP_SHARE_MAX}"
            )

        total_active = 0
        total_no_inval = 0
        for t in SETUP_TYPES:
            occ = [x for s in sets for x in s.setups if x.type == t]
            m = len(occ)
            total_active += m
            no_inval = sum(1 for x in occ if x.invalidation_zone.status == "unavailable")
            total_no_inval += no_inval
            entry_av = sum(1 for x in occ if x.entry_zone.status == "available")
            inval_av = m - no_inval
            nxt_av = sum(1 for x in occ if x.target_zones[0].status == "available")
            mm = [z for x in occ for z in x.target_zones[1:]]
            mm_av = sum(1 for z in mm if z.status == "available")
            ratio = sum(1 for x in occ if _ratio_present(x))
            reasons: Counter[str] = Counter()
            for x in occ:
                for z in (x.invalidation_zone, *x.target_zones):
                    if z.status == "unavailable" and z.reason is not None:
                        reasons[f"{z.role}:{z.reason}"] += 1
                why = x.zone_distance_ratio_reason  # ZON-09 marker, not the ratio itself (D-24-08)
                if why is not None:
                    reasons[f"zone_distance_ratio:{why}"] += 1
            zone_rows.append(
                f"| {ticker} | {t} | {m} | {_pct(entry_av, m)} | {_pct(inval_av, m)} | "
                f"{_pct(nxt_av, m)} | {_pct(len(mm), m)} | {_pct(mm_av, m)} | "
                f"{_pct(ratio, m)} | {_reasons(reasons)} |"
            )
        if total_active and _share(total_no_inval, total_active) > NO_INVALIDATION_SHARE_MAX:
            flags.append(
                f"IMPLAUSIBLE: {ticker} invalidation unavailable on "
                f"{_pct(total_no_inval, total_active)} of active setups "
                f"> NO_INVALIDATION_SHARE_MAX {NO_INVALIDATION_SHARE_MAX}"
            )

        for side in SYNTH_SIDES:
            scn = [sc for s in sets for sc in s.scenarios if sc.side == side]
            avail = sum(1 for sc in scn if sc.status == "available")
            sr: Counter[str] = Counter(
                sc.reason for sc in scn if sc.status == "unavailable" and sc.reason is not None
            )
            scn_rows.append(f"| {ticker} | {side} | {_pct(avail, len(scn))} | {_reasons(sr)} |")

        for name in COMPONENT_NAMES:
            readings: Counter[str] = Counter(
                c.reading for s in sets for c in s.components if c.name == name
            )
            cmp_rows.append(f"| {ticker} | {name} | {_reasons(readings)} |")

    out = [
        "## Setups",
        "",
        f"Share of sampled as-of dates (every {step}th of the last {WINDOW} daily dates) on which "
        "the setup type is active and on which it is the primary setup (SET-08).",
        "",
        "| Ticker | Setup type | Active share | Primary share |",
        "|--------|------------|--------------|---------------|",
        *setup_rows,
        "",
        "## Zones",
        "",
        "Over every active occurrence at the sampled dates: availability of the entry zone, "
        "invalidation zone and next_level target, presence and availability of the measured_move "
        "target, presence of zone_distance_ratio, and the reason codes of unavailable "
        "invalidation and target zones and of an "
        "unavailable zone_distance_ratio (zone_distance_ratio_reason).",
        "",
        "| Ticker | Setup type | Occurrences | Entry available | Invalidation available "
        "| next_level available | measured_move present | measured_move available "
        "| Ratio present | Unavailable reasons |",
        "|--------|------------|-------------|-----------------|------------------------"
        "|----------------------|-----------------------|-------------------------"
        "|---------------|---------------------|",
        *zone_rows,
        "",
        "## Scenarios",
        "",
        "| Ticker | Side | Available share | Unavailable reasons |",
        "|--------|------|-----------------|---------------------|",
        *scn_rows,
        "",
        "## Components",
        "",
        "| Ticker | Component | Reading counts |",
        "|--------|-----------|----------------|",
        *cmp_rows,
        "",
        "## Flags",
        "",
        *([f"- {f}" for f in flags] if flags else ["- none"]),
        "",
    ]
    return "\n".join(out)


def build_sensitivity(
    fixtures: Sequence[Fixture],
    *,
    synth: SynthFn = real_synth,
    grid: Mapping[str, Sequence[Decimal | int]] = SENSITIVITY_GRID,
    step: int = SENSITIVITY_STEP,
) -> str:
    """One-parameter-at-a-time grid; parameters are always restored."""
    unknown = [k for k in grid if k not in _GRID_MODULES]
    if unknown:
        raise ValueError(f"unknown parameter(s) in sensitivity grid: {unknown}")
    rows: list[str] = []
    for name, values in grid.items():
        module = _GRID_MODULES[name]
        real = getattr(module, name)
        for value in values:
            with mock.patch.object(module, name, value):
                active = Counter[str]()
                samples = 0
                for fixture in fixtures:
                    for d in sample_dates(fixture, step=step):
                        s = synth(fixture, d)
                        samples += 1
                        for x in s.setups:
                            active[x.type] += 1
            label = f"{value}" + (" (current)" if value == real else "")
            cells = " | ".join(_pct(active[t], samples) for t in SETUP_TYPES)
            rows.append(f"| `{name}` | {label} | {samples} | {cells} |")
    return "\n".join(
        [
            "## Sensitivity",
            "",
            "Each row changes exactly one parameter and holds the rest at their committed values. "
            f"Shares are over every {step}th of the last {WINDOW} dates, summed across fixtures. "
            "MTF_NEAR_ATR also moves Tier 1 MTF-03 alignment, so it shifts Tier 4 through more "
            "than one path.",
            "",
            "| Parameter | Value | Samples | " + " | ".join(SETUP_TYPES) + " |",
            "|-----------|-------|---------|" + "|".join("---" for _ in SETUP_TYPES) + "|",
            *rows,
            "",
        ]
    )


def render(
    fixtures: Sequence[Fixture],
    *,
    sensitivity: bool,
    synth: SynthFn = real_synth,
    step: int = REPORT_STEP,
) -> str:
    if not fixtures:
        raise ValueError("render needs at least one fixture")
    generated = max(f[1][-1].ts for f in fixtures)
    windows = [f"{t}: {b[0].ts} to {b[-1].ts} ({len(b)} daily bars)" for t, b, _d in fixtures]
    param_rows = [
        f"| `SETUP_LIVE_BARS` | {synth_params.SETUP_LIVE_BARS} |",
        f"| `FOLLOW_THROUGH_BARS` | {params.FOLLOW_THROUGH_BARS} |",
        f"| `RETEST_WINDOW_BARS` | {params.RETEST_WINDOW_BARS} |",
        f"| `MTF_NEAR_ATR` | {params.MTF_NEAR_ATR} |",
        f"| `BREAKOUT_VOL_RATIO_MIN` | {params.BREAKOUT_VOL_RATIO_MIN} |",
        f"| `FAILED_MOVE_LIVE_BARS_DAILY` | {confirm_params.FAILED_MOVE_LIVE_BARS_DAILY} |",
        f"| `MOMENTUM_SLOPE_BARS_DAILY` | {confirm_params.MOMENTUM_SLOPE_BARS_DAILY} |",
    ]
    parts = [
        "\n".join(
            [
                "# Phase 24 Tier 4 firing-rate measurements",
                "",
                f"Generated: {generated.isoformat()}  ",
                f"TA_ENGINE_VER: {TA_ENGINE_VER}  ",
                f"Sampled as-of dates are every {step}th of the last {WINDOW} daily dates.",
                "",
                "Fixture windows:",
                *[f"- {w}" for w in windows],
                "",
                "Parameters (sign-off status lives in policy/ta-setups.md):",
                "",
                "| Parameter | Value |",
                "|-----------|-------|",
                *param_rows,
                "",
            ]
        ),
        build_report(fixtures, synth=synth, step=step),
    ]
    if sensitivity:
        parts.append(build_sensitivity(fixtures, synth=synth))
    parts.append("## Reviewer notes\n")
    return "\n".join(p.rstrip("\n") + "\n" for p in parts)


def main(argv: Sequence[str]) -> int:
    parser = argparse.ArgumentParser(prog="python -m scripts.ta_tier4_report")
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
