"""Contract tests for engine.ta.types and TA_ENGINE_VER (20-01). Hermetic."""
from __future__ import annotations

import datetime as dt
import re
from dataclasses import FrozenInstanceError
from decimal import Decimal
from pathlib import Path

import pytest

from engine.compute.version import ENGINE_VER, RATIO_ENGINE_VER, TA_ENGINE_VER
from engine.ta.types import (
    PIVOT_KINDS,
    TA_PIVOT_COLUMNS,
    TIMEFRAMES,
    Pivot,
    TimeframeBar,
)

D = dt.date(2026, 1, 5)


def _bar() -> TimeframeBar:
    return TimeframeBar("daily", D, D, D, Decimal(1), Decimal(2), Decimal(1), Decimal(2), 10, 20, 1)


def _pivot() -> Pivot:
    return Pivot("daily", "high", D, dt.date(2026, 1, 7), Decimal(100))


def test_ta_engine_ver_is_semver() -> None:
    assert re.fullmatch(r"\d+\.\d+\.\d+", TA_ENGINE_VER)
    assert isinstance(ENGINE_VER, str) and isinstance(RATIO_ENGINE_VER, str)


def test_timeframes_and_kinds() -> None:
    assert TIMEFRAMES == ("daily", "weekly", "monthly")
    assert PIVOT_KINDS == ("high", "low")


def test_ta_pivot_columns() -> None:
    assert TA_PIVOT_COLUMNS == (
        "ticker", "timeframe", "formation_date", "kind", "confirmed_date",
        "price", "ta_engine_ver", "source", "computed_as_of",
    )


def test_timeframe_bar_is_frozen_and_hashable() -> None:
    b = _bar()
    with pytest.raises(FrozenInstanceError):
        b.volume = 1  # type: ignore[misc]
    assert len({b, _bar()}) == 1


def test_pivot_is_frozen_and_hashable() -> None:
    p = _pivot()
    with pytest.raises(FrozenInstanceError):
        p.price = Decimal(1)  # type: ignore[misc]
    assert len({p, _pivot()}) == 1


def test_version_doc_block_couples_engine_ver() -> None:
    text = (Path(__file__).resolve().parents[1] / "compute" / "version.py").read_text("utf-8")
    block = text.split("Phase 20 -- technical analysis", 1)[1]
    assert "TA_ENGINE_VER" in block
    assert "ENGINE_VER bump" in block
