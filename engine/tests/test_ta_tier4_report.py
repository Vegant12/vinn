"""TA-19..TA-22 instrumentation tests (hermetic, committed fixtures only)."""
from __future__ import annotations

import datetime as dt
import re
import time
from decimal import Decimal
from pathlib import Path

import pytest

from engine.compute.version import TA_ENGINE_VER
from engine.ta import params, synth_params
from engine.ta.types import (
    COMPONENT_NAMES,
    SETUP_FIXED_SIDES,
    SETUP_TYPES,
    SYNTH_SIDES,
    EvidenceComponent,
    EvidenceRef,
    ReasonCode,
    Scenario,
    Setup,
    SetupType,
    SetupZone,
    SynthesisSet,
    ZoneRef,
)
from engine.tests.ta_fixtures import (
    deep_fixture_paths,
    load_deep_fixture,
    load_replay_bars,
    load_replay_trading_days,
)
from scripts import ta_tier4_report as report

POLICY = Path(__file__).resolve().parents[2] / "policy" / "ta-setups.md"


def _fixture() -> list[report.Fixture]:
    return [("BBCA", load_replay_bars("BBCA"), load_replay_trading_days())]


def _scenarios() -> tuple[Scenario, ...]:
    return tuple(
        Scenario(s, "unavailable", "no_daily_evidence", None, None, (), None, None, None, None)
        for s in SYNTH_SIDES
    )


def _components() -> tuple[EvidenceComponent, ...]:
    return tuple(EvidenceComponent(n, "unavailable", ()) for n in COMPONENT_NAMES)


def _avail(role: str, label: str) -> SetupZone:
    ref = ZoneRef("tier1_zone", "daily", "resistance", Decimal(100), Decimal(110), (), None)
    return SetupZone(
        role,  # type: ignore[arg-type]
        label,  # type: ignore[arg-type]
        "available", None, (ref,), Decimal(100), Decimal(110), Decimal(2), Decimal(1),
    )


def _gone(role: str, reason: str) -> SetupZone:
    return SetupZone(
        role,  # type: ignore[arg-type]
        None, "unavailable",
        reason,  # type: ignore[arg-type]
        (), None, None, None, None,
    )


def _inside_invalidation() -> SetupZone:
    ref = ZoneRef("tier1_zone", "daily", "resistance", Decimal(100), Decimal(110), (), None)
    return SetupZone(
        "invalidation_zone", "last_pivot", "available", None, (ref,),
        Decimal(100), Decimal(110), Decimal(0), Decimal(0),
    )


def _setup(
    t: SetupType,
    d: dt.date,
    *,
    primary: bool,
    invalidation: bool,
    inside: bool = False,
) -> Setup:
    fixed = SETUP_FIXED_SIDES[t]
    side = fixed if fixed is not None else "bullish"
    ev = EvidenceRef("trend", "daily", "bullish", (), ())
    entry = _gone("entry_zone", "not_defined_for_setup")
    ratio: Decimal | None = Decimal(1)
    ratio_reason: ReasonCode | None = None
    if inside:
        targets = (
            SetupZone(
                "target_zone", "next_level", "unavailable", "not_defined_for_setup",
                (), None, None, None, None,
            ),
        )
        return Setup(
            t, side, primary, d, (ev,), (), entry, targets, _inside_invalidation(),
            None, "close_inside_invalidation_zone",
        )
    if invalidation:
        targets = (_avail("target_zone", "next_level"),)
        inval = _avail("invalidation_zone", "last_pivot")
    else:
        targets = (
            SetupZone(
                "target_zone", "next_level", "unavailable", "no_invalidation",
                (), None, None, None, None,
            ),
        )
        inval = _gone("invalidation_zone", "no_invalidation")
        ratio, ratio_reason = None, "no_invalidation"
    return Setup(t, side, primary, d, (ev,), (), entry, targets, inval, ratio, ratio_reason)


def _synthesis(types: tuple[SetupType, ...], d: dt.date, *, invalidation: bool) -> SynthesisSet:
    ordered = sorted(types, key=SETUP_TYPES.index)
    setups = tuple(
        _setup(t, d, primary=i == 0, invalidation=invalidation) for i, t in enumerate(ordered)
    )
    return SynthesisSet("daily", "available", None, setups, _scenarios(), _components())


def _every_setup(_f: report.Fixture, d: dt.date) -> SynthesisSet:
    return _synthesis(SETUP_TYPES, d, invalidation=True)


def _silent(_f: report.Fixture, d: dt.date) -> SynthesisSet:
    return _synthesis((), d, invalidation=True)


def _no_invalidation(_f: report.Fixture, d: dt.date) -> SynthesisSet:
    return _synthesis(("bullish_breakout",), d, invalidation=False)


def _range_bound_inside(_f: report.Fixture, d: dt.date) -> SynthesisSet:
    setups = (_setup("range_bound", d, primary=True, invalidation=True, inside=True),)
    return SynthesisSet("daily", "available", None, setups, _scenarios(), _components())


def _zone_rows(text: str, setup_type: str) -> list[str]:
    body = text.split("## Zones", 1)[1].split("## Scenarios", 1)[0]
    return [ln for ln in body.splitlines() if ln.startswith(f"| BBCA | {setup_type} |")]


def test_bite_ratio_reason_is_counted() -> None:
    inside = report.build_report(_fixture(), synth=_range_bound_inside, step=5)
    rows = _zone_rows(inside, "range_bound")
    assert rows
    assert "zone_distance_ratio:close_inside_invalidation_zone=" in rows[0]
    none = report.build_report(_fixture(), synth=_no_invalidation, step=5)
    assert "zone_distance_ratio:no_invalidation=" in _zone_rows(none, "bullish_breakout")[0]
    every = report.build_report(_fixture(), synth=_every_setup, step=5)
    assert "zone_distance_ratio:" not in every


def _flags(text: str) -> str:
    return text.split("## Flags", 1)[1].split("\n## ", 1)[0].strip()


def unreviewed_flags(report_text: str, policy_text: str) -> list[str]:
    """IMPLAUSIBLE lines under `## Flags` that the policy does not accept by name."""
    section = report_text.split("## Flags", 1)[1]
    section = section.split("\n## ", 1)[0]
    flags = [
        ln.strip()[2:] for ln in section.splitlines() if ln.startswith("- IMPLAUSIBLE: ")
    ]
    accepted = {
        ln.strip()[len("- Accepted flag: "):].strip()
        for ln in policy_text.splitlines()
        if ln.startswith("- Accepted flag: ")
    }
    return [f for f in flags if f not in accepted]


def test_report_smoke() -> None:
    start = time.monotonic()
    text = report.build_report(_fixture(), step=50)
    assert time.monotonic() - start < 60
    for token in ("## Setups", "## Zones", "## Scenarios", "## Components", "## Flags"):
        assert token in text, token
    assert "BBCA" in text


def test_bite_every_setup_fake_is_flagged() -> None:
    flags = _flags(report.build_report(_fixture(), synth=_every_setup, step=5))
    for t in SETUP_TYPES:
        assert f"IMPLAUSIBLE: BBCA {t} active on" in flags, t
    assert "SETUP_ACTIVE_SHARE_MAX" in flags


def test_bite_no_setup_fake_is_flagged() -> None:
    flags = _flags(report.build_report(_fixture(), synth=_silent, step=5))
    assert "IMPLAUSIBLE: BBCA no setup active on" in flags
    assert "NO_SETUP_SHARE_MAX" in flags


def test_bite_no_invalidation_fake_is_flagged() -> None:
    flags = _flags(report.build_report(_fixture(), synth=_no_invalidation, step=5))
    assert "IMPLAUSIBLE: BBCA invalidation unavailable on" in flags
    assert "NO_INVALIDATION_SHARE_MAX" in flags


def test_policy_mirrors_report_caps() -> None:
    policy = POLICY.read_text(encoding="utf-8")
    for name in ("SETUP_ACTIVE_SHARE_MAX", "NO_SETUP_SHARE_MAX", "NO_INVALIDATION_SHARE_MAX"):
        match = re.search(rf"`{name}` = ([0-9.]+)", policy)
        assert match is not None, name
        assert Decimal(match.group(1)) == getattr(report, name), name


def test_sensitivity_restores_params() -> None:
    before = (synth_params.SETUP_LIVE_BARS, params.MTF_NEAR_ATR)
    text = report.build_sensitivity(
        _fixture(), synth=_silent,
        grid={"SETUP_LIVE_BARS": (3,), "MTF_NEAR_ATR": (Decimal("9.0"),)},
    )
    assert "## Sensitivity" in text
    assert "SETUP_LIVE_BARS" in text and "MTF_NEAR_ATR" in text
    assert before == (synth_params.SETUP_LIVE_BARS, params.MTF_NEAR_ATR)


def test_sensitivity_rejects_unknown_name() -> None:
    with pytest.raises(ValueError):
        report.build_sensitivity([], synth=_silent, grid={"NOT_A_PARAM": (1,)})


def test_empty_fixture_list_raises() -> None:
    with pytest.raises(ValueError):
        report.build_report([], synth=_silent)
    with pytest.raises(ValueError):
        report.render([], sensitivity=False, synth=_silent)


def test_report_tests_are_not_integration_marked() -> None:
    text = Path(__file__).read_text("utf-8")
    marker = "pytest.mark." + "integration"
    assert marker not in text


def test_main_writes_report(tmp_path: Path) -> None:
    out = tmp_path / "r.md"
    assert report.main(["prog", "--out", str(out), "--step", "50"]) == 0
    text = out.read_text("utf-8")
    for token in (
        "BBCA", "BBRI", "CBDK", "## Setups", "## Zones", "## Scenarios", "## Components",
        "## Flags", "## Reviewer notes", f"TA_ENGINE_VER: {TA_ENGINE_VER}",
    ):
        assert token in text, token
    assert "## Sensitivity" not in text


def test_real_report_runs_under_budget() -> None:
    fixtures = [load_deep_fixture(p) for p in deep_fixture_paths()]
    start = time.monotonic()
    report.build_report(fixtures, step=25)
    assert time.monotonic() - start < 120


def test_committed_fixtures_have_no_unreviewed_flags() -> None:
    """Criterion: a flag the operator has not accepted by name fails the build."""
    fixtures = [load_deep_fixture(p) for p in deep_fixture_paths()]
    start = time.monotonic()
    text = report.build_report(fixtures, step=report.REPORT_STEP)
    assert time.monotonic() - start < 120
    unreviewed = unreviewed_flags(text, POLICY.read_text(encoding="utf-8"))
    assert unreviewed == [], "unreviewed IMPLAUSIBLE flags:\n" + "\n".join(unreviewed)


def test_unreviewed_flags_bite_on_every_setup_fake() -> None:
    text = report.build_report(_fixture(), synth=_every_setup, step=5)
    policy = POLICY.read_text(encoding="utf-8")
    assert unreviewed_flags(text, policy) != []
    accepted = "\n".join(
        f"- Accepted flag: {ln.strip()[2:]}"
        for ln in _flags(text).splitlines()
        if ln.startswith("- IMPLAUSIBLE: ")
    )
    assert unreviewed_flags(text, accepted) == []
