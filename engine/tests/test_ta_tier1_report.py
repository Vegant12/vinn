"""Smoke tests for the Tier 1 firing-rate report (hermetic, committed fixtures only)."""
from __future__ import annotations

import time
from pathlib import Path

import pytest

from engine.tests.ta_fixtures import load_replay_bars, load_replay_trading_days
from scripts import ta_tier1_report


def test_build_report_has_all_sections() -> None:
    bars = load_replay_bars("BBCA")
    days = load_replay_trading_days()
    start = time.monotonic()
    text = ta_tier1_report.build_report([("BBCA", bars, days)], alignment_step=50)
    assert time.monotonic() - start < 30
    for heading in ("## Structure", "## Zones", "## Breakouts", "## Alignment", "## Flags"):
        assert heading in text
    assert "BBCA" in text and "TA_ENGINE_VER" in text


def test_build_report_rejects_bad_step() -> None:
    with pytest.raises(ValueError):
        ta_tier1_report.build_report([], alignment_step=0)


def test_main_writes_report_for_deep_fixtures(tmp_path: Path) -> None:
    out = tmp_path / "m.md"
    assert ta_tier1_report.main(["prog", "--out", str(out), "--alignment-step", "50"]) == 0
    text = out.read_text(encoding="utf-8")
    for name in ("BBCA", "BBRI", "CBDK"):
        assert name in text


def test_build_sensitivity_restores_params() -> None:
    from engine.ta import params

    bars = load_replay_bars("BBCA")
    days = load_replay_trading_days()
    start = time.monotonic()
    text = ta_tier1_report.build_sensitivity(
        [("BBCA", bars, days)], grid={"FOLLOW_THROUGH_BARS": (5,)}
    )
    assert time.monotonic() - start < 30
    assert "## Sensitivity" in text and "FOLLOW_THROUGH_BARS" in text
    assert params.FOLLOW_THROUGH_BARS == 3


def test_build_sensitivity_rejects_unknown_name() -> None:
    with pytest.raises(ValueError):
        ta_tier1_report.build_sensitivity([], grid={"NOT_A_PARAM": (1,)})
