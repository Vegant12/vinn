"""engine/tests/test_ta_swings.py -- SWING-01..05 (Phase 22).

Hermetic: committed fixtures and synthetic builders only, no integration mark.
"""
from __future__ import annotations

import datetime as dt
from decimal import Decimal
from functools import cache
from pathlib import Path

import pytest

from engine.compute.adjust import AdjustedBar
from engine.ta.pivots import confirmed_as_of, detect_pivots, swing_order
from engine.ta.timeframes import to_timeframe
from engine.ta.types import TIMEFRAMES, Pivot, Timeframe
from engine.tests.ta_fixtures import (
    deep_fixture_paths,
    load_deep_fixture,
    load_replay_bars,
    load_replay_trading_days,
)

TICKERS = ("BBCA", "BBRI", "CBDK")


@cache
def _replay(ticker: str) -> tuple[list[AdjustedBar], list[dt.date]]:
    return load_replay_bars(ticker), load_replay_trading_days()


@cache
def _deep(path: Path) -> tuple[list[AdjustedBar], list[dt.date]]:
    _, bars, days = load_deep_fixture(path)
    return bars, days


def _confirmed(bars: list[AdjustedBar], days: list[dt.date], tf: Timeframe) -> list[Pivot]:
    last = bars[-1].ts
    tf_bars = to_timeframe(bars, timeframe=tf, as_of=last, trading_days=days)
    return confirmed_as_of(detect_pivots(tf_bars), last)


def _order_ok(pv: list[Pivot]) -> bool:
    if sorted(pv, key=lambda p: (p.confirmed_date, p.kind)) != swing_order(pv):
        return False
    by_formation = swing_order(pv)
    for a, b in zip(by_formation, by_formation[1:], strict=False):
        if a.formation_date < b.formation_date:
            if not a.confirmed_date < b.confirmed_date:
                return False
        elif a.confirmed_date != b.confirmed_date:
            return False
    return True


@pytest.mark.parametrize("tf", TIMEFRAMES)
@pytest.mark.parametrize("ticker", TICKERS)
def test_swing_01_confirmation_order_equals_formation_order_replay(
    ticker: str, tf: Timeframe
) -> None:
    """SWING-01 confirmation order equals formation order on the replay fixtures (A14, D-22-03)."""
    bars, days = _replay(ticker)
    pv = _confirmed(bars, days, tf)
    assert pv
    assert _order_ok(pv)


@pytest.mark.parametrize("tf", TIMEFRAMES)
@pytest.mark.parametrize("path", deep_fixture_paths(), ids=lambda p: p.name)
def test_swing_01_confirmation_order_equals_formation_order_deep(
    path: Path, tf: Timeframe
) -> None:
    """SWING-01 confirmation order equals formation order on the deep fixtures (A14, D-22-03)."""
    bars, days = _deep(path)
    pv = _confirmed(bars, days, tf)
    assert pv
    assert _order_ok(pv)


def test_swing_01_order_check_bites() -> None:
    """SWING-01 the order check rejects a later-formed pivot with an earlier confirmed date."""
    early = Pivot("daily", "high", dt.date(2024, 1, 2), dt.date(2024, 1, 10), Decimal(100))
    late = Pivot("daily", "low", dt.date(2024, 1, 5), dt.date(2024, 1, 8), Decimal(90))
    assert not _order_ok([early, late])
