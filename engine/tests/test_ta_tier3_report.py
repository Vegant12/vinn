"""TA-15..18 instrumentation tests (hermetic, committed fixtures only)."""
from __future__ import annotations

import datetime as dt
import re
import time
from collections.abc import Mapping
from decimal import Decimal
from pathlib import Path

import pytest

from engine.compute.version import TA_ENGINE_VER
from engine.ta import confirm_params, params
from engine.ta.types import (
    CONFLICT_NAMES,
    TIMEFRAMES,
    ConfirmationSet,
    Conflict,
    DivergenceEvent,
    DivergenceFact,
    MomentumState,
    Timeframe,
    VolumeClimax,
    VolumeSet,
)
from engine.tests.ta_fixtures import (
    deep_fixture_paths,
    load_deep_fixture,
    load_replay_bars,
    load_replay_trading_days,
)
from scripts import ta_tier3_report as report

POLICY = Path(__file__).resolve().parents[2] / "policy" / "ta-confirmation.md"


def _fixture() -> list[report.Fixture]:
    return [("BBCA", load_replay_bars("BBCA"), load_replay_trading_days())]


def _empty_set() -> ConfirmationSet:
    return ConfirmationSet(
        MomentumState(None, None, None, None, 0, 0, None, None),
        VolumeSet(None, None, (), (), None, (), ()),
        (),
        (),
        (),
    )


def _silent(_f: report.Fixture, _d: dt.date) -> Mapping[Timeframe, ConfirmationSet]:
    return {tf: _empty_set() for tf in TIMEFRAMES}


def _every_conflict(_f: report.Fixture, d: dt.date) -> Mapping[Timeframe, ConfirmationSet]:
    out: dict[Timeframe, ConfirmationSet] = {}
    for tf in TIMEFRAMES:
        fact = DivergenceFact(
            tf, "rsi", "bearish", d, d, 0, 10, Decimal(100), Decimal(110), Decimal(70),
            Decimal(60), 10, d,
        )
        out[tf] = ConfirmationSet(
            MomentumState(None, None, None, None, 0, 0, None, None),
            VolumeSet(
                None, None, (), (), None, (VolumeClimax(d, "bullish", Decimal(4), Decimal(2)),), ()
            ),
            (DivergenceEvent(fact, "detected", None, None, None, True),),
            (),
            tuple(Conflict(name, tf, (d,)) for name in CONFLICT_NAMES),
        )
    return out


def _expired_only(_f: report.Fixture, d: dt.date) -> Mapping[Timeframe, ConfirmationSet]:
    out: dict[Timeframe, ConfirmationSet] = {}
    for tf in TIMEFRAMES:
        fact = DivergenceFact(
            tf, "rsi", "bearish", d, d, 0, 10, Decimal(100), Decimal(110), Decimal(70),
            Decimal(60), 10, d,
        )
        out[tf] = ConfirmationSet(
            MomentumState(None, None, None, None, 0, 0, None, None),
            VolumeSet(None, None, (), (), None, (), ()),
            (DivergenceEvent(fact, "expired", d, None, None, False),),
            (),
            (),
        )
    return out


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
    for token in ("## Divergences", "## Volume", "## Failures", "## Conflicts", "## Flags"):
        assert token in text, token
    assert "BBCA" in text


def test_bite_every_conflict_fake_is_flagged() -> None:
    flags = _flags(report.build_report(_fixture(), confirm=_every_conflict, step=5))
    assert "IMPLAUSIBLE: BBCA daily rsi divergence active on" in flags
    assert "IMPLAUSIBLE: BBCA daily any conflict active on" in flags
    assert "IMPLAUSIBLE: BBCA daily volume climax on" in flags
    for name in CONFLICT_NAMES:
        assert f"IMPLAUSIBLE: BBCA daily conflict {name} active on" in flags, name


def test_silent_fake_has_no_flags() -> None:
    flags = _flags(report.build_report(_fixture(), confirm=_silent, step=50))
    assert "IMPLAUSIBLE: BBCA daily rsi divergence" not in flags
    assert "any conflict" not in flags
    assert "volume climax" not in flags


def test_failure_flag_bites_when_cap_lowered(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(report, "FAILURE_SHARE_MAX", Decimal(-1))
    monkeypatch.setattr(report, "FAILURE_MIN_TRIGGERS", 1)
    flags = _flags(report.build_report(_fixture(), confirm=_silent, step=50))
    assert "failure share" in flags


def test_anchor_comparison_smoke() -> None:
    text = report.build_anchor_comparison(_fixture())
    assert "## Divergence anchors" in text
    assert "Settled-anchor divergences" in text and "Raw-pivot divergences" in text
    for ind in ("rsi", "macd"):
        assert re.search(rf"\| BBCA \| daily \| {ind} \| \d+ \| \d+ \|", text), ind
    assert "Share above DIV_MAX_SPAN_BARS" in text


def test_distributions_smoke() -> None:
    text = report.build_distributions(_fixture())
    assert "## Distributions" in text and "BBCA" in text
    assert "5: " in text and "10: " in text and "15: " in text
    assert confirm_params.FAIL_LATE_WINDOW_BARS_DAILY == 10


def test_sensitivity_restores_params() -> None:
    start = time.monotonic()
    text = report.build_sensitivity(
        _fixture(), confirm=_silent, grid={"DIV_RSI_MIN_DELTA": (Decimal("5.0"),)}
    )
    assert time.monotonic() - start < 60
    assert "## Sensitivity" in text and "DIV_RSI_MIN_DELTA" in text
    assert Decimal("3.0") == confirm_params.DIV_RSI_MIN_DELTA


def test_sensitivity_rejects_unknown_name() -> None:
    with pytest.raises(ValueError):
        report.build_sensitivity([], confirm=_silent, grid={"NOT_A_PARAM": (1,)})


def test_policy_mirrors_report_caps() -> None:
    policy = POLICY.read_text(encoding="utf-8")
    for name in (
        "DIVERGENCE_ACTIVE_SHARE_MAX",
        "CLIMAX_BAR_SHARE_MAX",
        "CONFLICT_ACTIVE_SHARE_MAX",
        "ANY_CONFLICT_ACTIVE_SHARE_MAX",
        "FAILURE_SHARE_MAX",
    ):
        match = re.search(rf"`{name}` = ([0-9.]+)", policy)
        assert match is not None, name
        assert Decimal(match.group(1)) == getattr(report, name), name


def test_empty_fixture_list_raises() -> None:
    with pytest.raises(ValueError):
        report.build_report([], confirm=_silent)


def test_report_tests_are_not_integration_marked() -> None:
    text = Path(__file__).read_text("utf-8")
    marker = "pytest.mark." + "integration"
    assert marker not in text


def test_main_writes_report(tmp_path: Path) -> None:
    out = tmp_path / "r.md"
    assert report.main(["prog", "--out", str(out), "--step", "50"]) == 0
    text = out.read_text("utf-8")
    for token in (
        "BBCA", "BBRI", "CBDK", "## Divergence anchors", "## Distributions", "## Divergences",
        "## Volume", "## Failures", "## Conflicts", "## Flags", "## Reviewer notes",
        f"TA_ENGINE_VER: {TA_ENGINE_VER}",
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


def test_unreviewed_flags_bite_on_every_conflict_fake() -> None:
    text = report.build_report(_fixture(), confirm=_every_conflict, step=5)
    policy = POLICY.read_text(encoding="utf-8")
    assert unreviewed_flags(text, policy) != []
    accepted = "\n".join(
        f"- Accepted flag: {ln.strip()[2:]}"
        for ln in _flags(text).splitlines()
        if ln.startswith("- IMPLAUSIBLE: ")
    )
    assert unreviewed_flags(text, accepted) == []


def test_reported_vs_live_divergence_columns() -> None:
    """Reported share counts any status; active share counts live divergences only (DIV-08)."""
    text = report.build_report(_fixture(), confirm=_expired_only, step=50)
    assert "Reported share (any status)" in text
    assert re.search(r"\| BBCA \| daily \| rsi \| 100\.0% \| 0\.0% \|", text)
    assert "BBCA daily rsi divergence active on" not in _flags(text)


def test_sensitivity_grid_covers_gap_closure_params() -> None:
    grid = report.SENSITIVITY_GRID
    for name in grid:
        assert name in vars(confirm_params), name
    assert grid["DIV_CONFIRMED_LIVE_BARS_DAILY"] == (0, 10, 20, 1300)
    assert grid["FAILED_MOVE_LIVE_BARS_DAILY"] == (4, 10, 20)
    assert grid["WEAK_VOLUME_CONFLICT_RATIO_MAX"] == (
        Decimal("0.8"), Decimal("1.0"), Decimal("1.2"), Decimal("1.5"),
    )
    assert "DIV_RSI_MIN_DELTA" in grid and len(grid) == 9


def test_sensitivity_has_gap_closure_columns() -> None:
    text = report.build_sensitivity(
        _fixture(), confirm=_silent, grid={"WEAK_VOLUME_CONFLICT_RATIO_MAX": (Decimal("1.0"),)}
    )
    cols = ("Divergence live share", "Weak-volume conflict share", "Failed-move conflict share")
    for col in cols:
        assert col in text, col
    assert Decimal("1.0") == confirm_params.WEAK_VOLUME_CONFLICT_RATIO_MAX


def test_sensitivity_grid_rejects_weak_volume_above_tier1_floor() -> None:
    """CFL-04: the sensitivity grid never sets WEAK_VOLUME_CONFLICT_RATIO_MAX above BREAKOUT_VOL_RATIO_MIN."""  # noqa: E501
    with pytest.raises(ValueError, match=r"^CFL-04"):
        report.build_sensitivity(
            _fixture(),
            confirm=_silent,
            grid={"WEAK_VOLUME_CONFLICT_RATIO_MAX": (Decimal("1.6"),)},
        )
    assert Decimal("1.0") == confirm_params.WEAK_VOLUME_CONFLICT_RATIO_MAX
    text = report.build_sensitivity(
        _fixture(),
        confirm=_silent,
        grid={"WEAK_VOLUME_CONFLICT_RATIO_MAX": (params.BREAKOUT_VOL_RATIO_MIN,)},
    )
    assert "Weak-volume conflict share" in text


def test_sensitivity_grid_weak_volume_values_within_ceiling() -> None:
    """CFL-04: every grid value for WEAK_VOLUME_CONFLICT_RATIO_MAX is at most BREAKOUT_VOL_RATIO_MIN."""  # noqa: E501
    assert all(
        v <= params.BREAKOUT_VOL_RATIO_MIN
        for v in report.SENSITIVITY_GRID["WEAK_VOLUME_CONFLICT_RATIO_MAX"]
    )
