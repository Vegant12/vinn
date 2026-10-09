"""engine/tests/test_ta_momentum.py -- Phase 23 MOM-01..MOM-04. Hermetic."""
from __future__ import annotations

import datetime as dt
import functools
from pathlib import Path

import pytest

from engine.compute.adjust import AdjustedBar
from engine.compute.indicators import compute_from_bars
from engine.ta.momentum import TimeframeMomentum, compute_tf_momentum
from engine.ta.timeframes import to_timeframe
from engine.ta.types import Timeframe, TimeframeBar
from engine.tests.ta_fixtures import (
    deep_fixture_paths,
    load_deep_fixture,
    load_replay_bars,
    load_replay_trading_days,
)

KEYS = ("rsi14", "macd", "macd_signal", "macd_hist", "obv")
TA_DIR = Path(__file__).resolve().parents[1] / "ta"


@functools.cache
def _replay() -> tuple[list[AdjustedBar], list[dt.date]]:
    return load_replay_bars("BBCA"), load_replay_trading_days()


def _tf(
    bars: list[AdjustedBar], days: list[dt.date], timeframe: Timeframe = "daily"
) -> list[TimeframeBar]:
    return to_timeframe(bars, timeframe=timeframe, as_of=bars[-1].ts, trading_days=days)


def _assert_matches(bars: list[AdjustedBar], days: list[dt.date], ticker: str) -> None:
    rows = compute_from_bars(bars, ticker=ticker, trading_days=days, as_of=bars[-1].ts)
    got = compute_tf_momentum(_tf(bars, days))
    for key in KEYS:
        assert list(getattr(got, key)) == [r[key] for r in rows], key


def test_mom01_daily_parity_replay() -> None:
    """MOM-01: daily RSI14/MACD/OBV equal the stored indicators row on the BBCA replay fixture."""
    bars, days = _replay()
    _assert_matches(bars, days, "BBCA")


@pytest.mark.parametrize("path", deep_fixture_paths(), ids=lambda p: p.name)
def test_mom01_daily_parity_deep(path: Path) -> None:
    """MOM-01: daily momentum equals compute_from_bars on every deep fixture."""
    ticker, bars, days = load_deep_fixture(path)
    _assert_matches(bars, days, ticker)


@pytest.mark.parametrize("timeframe", ["weekly", "monthly"])
def test_mom01_short_history_is_unavailable(timeframe: Timeframe) -> None:
    """MOM-01: short history is None (never a shortened window) and never raises."""
    bars, days = _replay()
    tf = _tf(bars, days, timeframe)
    got = compute_tf_momentum(tf)
    assert all(len(getattr(got, k)) == len(tf) for k in KEYS)
    short = compute_tf_momentum(_tf(bars, days)[:10])
    assert set(short.rsi14) == {None} and set(short.macd) == {None}
    assert set(short.macd_signal) == {None} and set(short.macd_hist) == {None}
    assert short.obv[0] is not None


def test_mom01_validation() -> None:
    """MOM-01: empty input is empty; mixed timeframes or non-increasing ts raise ValueError."""
    got = compute_tf_momentum([])
    assert got == TimeframeMomentum((), (), (), (), ())
    bars, days = _replay()
    tf = _tf(bars, days)
    with pytest.raises(ValueError):
        compute_tf_momentum([tf[1], tf[0]])
    weekly = _tf(bars, days, "weekly")
    with pytest.raises(ValueError):
        compute_tf_momentum([tf[0], weekly[-1]])


@pytest.mark.parametrize("timeframe", ["daily", "weekly"])
def test_mom01_causal_prefix(timeframe: Timeframe) -> None:
    """MOM-01: the series is causal; truncating bars gives the prefix of the full series."""
    bars, days = _replay()
    tf = _tf(bars, days, timeframe)
    full = compute_tf_momentum(tf)
    n = len(tf)
    for k in (n // 3, n // 2, n - 1):
        part = compute_tf_momentum(tf[:k])
        for key in KEYS:
            assert list(getattr(part, key)) == list(getattr(full, key))[:k], (key, k)


def test_mom03_no_volume_ratio_recompute() -> None:
    """MOM-03: no Tier 3 module recomputes the volume moving average or ratio."""
    names = ("momentum", "volume", "divergence", "failures", "conflicts", "confirmation")
    existing = [TA_DIR / f"{n}.py" for n in names if (TA_DIR / f"{n}.py").exists()]
    assert TA_DIR / "momentum.py" in existing
    for path in existing:
        text = path.read_text(encoding="utf-8")
        assert "talib.SMA" not in text, path.name
        assert "vol_ma" not in text, path.name
