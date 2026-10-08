"""TA-26 instrumentation tests (hermetic, committed fixtures only)."""
from __future__ import annotations

import re
import time
from collections.abc import Sequence
from decimal import Decimal
from pathlib import Path

import pytest

from engine.ta import pattern_params
from engine.ta.pattern_confidence import build_event
from engine.ta.types import (
    PATTERN_FAMILIES,
    TEXTBOOK_BIAS,
    ConfidenceComponent,
    LevelSpec,
    PatternCandidate,
    PatternContext,
    PatternFamily,
    PatternLevel,
    PatternPoint,
    PatternRecord,
    PatternStatus,
)
from engine.tests.ta_fixtures import load_replay_bars, load_replay_trading_days
from scripts import ta_pattern_report

POLICY = Path(__file__).resolve().parents[2] / "policy" / "ta-patterns.md"
_HIGH: tuple[int, ...] = (2, 2, 1, 2, 1)  # 8 static points -> high band
_LOW: tuple[int, ...] = (0, 0, 0, 0, 0)
_COMPONENTS: tuple[ConfidenceComponent, ...] = (
    "swing_prominence", "similarity", "duration", "reaction_depth", "trend_context",
)


def _fixture() -> list[ta_pattern_report.Fixture]:
    return [("BBCA", load_replay_bars("BBCA"), load_replay_trading_days())]


def _record(
    ctx: PatternContext, family: PatternFamily, *, status: PatternStatus, band_points: Sequence[int]
) -> PatternRecord:
    bar = ctx.tf_bars[0]
    candidate = PatternCandidate(
        timeframe=ctx.timeframe,
        family=family,
        textbook_bias=TEXTBOOK_BIAS[family],
        anchors=(PatternPoint("p1", bar.ts, 0, bar.close),),
        lines=(),
        level_specs=(
            LevelSpec("breakout", "up", Decimal(110), None),
            LevelSpec("invalidation", "down", Decimal(90), None),
        ),
        created_on=bar.closed_on,
        created_index=0,
        reference_atr=Decimal(1),
        height=Decimal(1),
        static_points=tuple(zip(_COMPONENTS, band_points, strict=True)),
    )
    confirmed = status == "confirmed"
    invalidated = status == "invalidated"
    event = build_event(
        candidate,
        status=status,
        confirmed_on=bar.closed_on if confirmed else None,
        confirmed_side="up" if confirmed else None,
        invalidated_on=bar.closed_on if invalidated else None,
        levels=(
            PatternLevel("breakout", "up", Decimal(110)),
            PatternLevel("invalidation", "down", Decimal(90)),
        ),
        breakout_points=0,
    )
    return PatternRecord(
        event=event,
        confirmed_index=1 if confirmed else None,
        invalidated_index=1 if invalidated else None,
        expired_index=None,
        end_index=None,
    )


def _every_family(ctx: PatternContext) -> list[PatternRecord]:
    if not ctx.tf_bars:
        return []
    return [
        _record(ctx, fam, status="developing", band_points=_LOW) for fam in PATTERN_FAMILIES
    ]


def _silent(ctx: PatternContext) -> list[PatternRecord]:
    return []


def _flags_section(text: str) -> str:
    return text.split("## Flags", 1)[1].strip()


def test_swing_report_smoke() -> None:
    start = time.monotonic()
    text = ta_pattern_report.build_swing_report(_fixture())
    assert time.monotonic() - start < 30
    assert "## Swings" in text and "BBCA" in text


def test_bite_every_day_detector_is_flagged() -> None:
    text = ta_pattern_report.build_report(_fixture(), detector=_every_family)
    flags = _flags_section(text)
    assert "IMPLAUSIBLE: BBCA daily double_top active on" in flags
    assert "IMPLAUSIBLE: BBCA daily any pattern active on" in flags


def test_silent_detector_has_no_flags() -> None:
    text = ta_pattern_report.build_report(_fixture(), detector=_silent)
    assert _flags_section(text) == "None"
    assert "TA_ENGINE_VER" in text and "## Family totals" in text


def _collapse_detector(
    status: PatternStatus, points: Sequence[int]
) -> ta_pattern_report.Detector:
    def detector(ctx: PatternContext) -> list[PatternRecord]:
        if ctx.timeframe != "daily" or not ctx.tf_bars:
            return []
        return [
            _record(ctx, "double_top", status=status, band_points=points) for _ in range(5)
        ]

    return detector


def test_collapse_high_band_flag() -> None:
    det = _collapse_detector("confirmed", _HIGH)
    text = ta_pattern_report.build_report(_fixture(), detector=det)
    assert "IMPLAUSIBLE: double_top confidence collapsed to 100% high" in text


def test_collapse_zero_confirmed_flag() -> None:
    det = _collapse_detector("invalidated", _LOW)
    text = ta_pattern_report.build_report(_fixture(), detector=det)
    assert "IMPLAUSIBLE: double_top has 0% confirmed" in text


def test_empty_fixture_list_raises() -> None:
    with pytest.raises(ValueError):
        ta_pattern_report.build_report([], detector=_silent)


def test_sensitivity_restores_params() -> None:
    start = time.monotonic()
    text = ta_pattern_report.build_sensitivity(
        _fixture(), detector=_silent, grid={"POLE_MIN_ATR": (Decimal("6.0"),)}
    )
    assert time.monotonic() - start < 30
    assert "## Sensitivity" in text and "POLE_MIN_ATR" in text
    restored = pattern_params.POLE_MIN_ATR
    assert restored == Decimal("5.0")


def test_sensitivity_rejects_unknown_name() -> None:
    with pytest.raises(ValueError):
        ta_pattern_report.build_sensitivity([], detector=_silent, grid={"NOT_A_PARAM": (1,)})


def test_policy_mirrors_report_caps() -> None:
    policy = POLICY.read_text(encoding="utf-8")
    for name in ("PATTERN_ACTIVE_SHARE_MAX", "ANY_PATTERN_ACTIVE_SHARE_MAX"):
        match = re.search(rf"`{name}` = ([0-9.]+)", policy)
        assert match is not None, name
        assert Decimal(match.group(1)) == getattr(ta_pattern_report, name)
