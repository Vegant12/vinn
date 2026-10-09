"""engine/tests/test_ta_momentum.py -- Phase 23 MOM-01..MOM-04. Hermetic."""
from __future__ import annotations

import datetime as dt
import functools
from collections.abc import Callable
from dataclasses import replace
from decimal import Decimal
from pathlib import Path

import pytest

from engine.compute.adjust import AdjustedBar
from engine.compute.indicators import adtv20_idr, compute_from_bars
from engine.ta.indicators import compute_tf_indicators
from engine.ta.momentum import (
    TimeframeMomentum,
    compute_tf_momentum,
    liquidity_adtv,
    momentum_state,
)
from engine.ta.timeframes import to_timeframe
from engine.ta.types import MomentumState, Timeframe, TimeframeBar
from engine.tests.ta_fixtures import (
    deep_fixture_paths,
    load_deep_fixture,
    load_replay_bars,
    load_replay_trading_days,
    path_bars,
    synthetic_bars,
)
from engine.tests.walk_forward import (
    assert_future_invariant,
    crash_future,
    decimate,
    spike_future,
    walk_forward_dates,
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


def _daily_bars_with(**kw: object) -> list[TimeframeBar]:
    bars, days = synthetic_bars([101 + i % 5 for i in range(30)], [99] * 30)
    bars = [replace(b, **kw) if kw else b for b in bars]  # type: ignore[arg-type]
    return to_timeframe(bars, timeframe="daily", as_of=bars[-1].ts, trading_days=days)


def test_mom02_adtv_is_raw_value_median() -> None:
    """MOM-02: ADTV is the median of RAW value, ignoring volume and close."""
    base = _daily_bars_with()
    assert liquidity_adtv(base) == adtv20_idr([b.value for b in base[-20:]])
    changed = [replace(b, value=b.value * 3 + i) for i, b in enumerate(base)]
    assert liquidity_adtv(changed) != liquidity_adtv(base)
    doubled = [replace(b, volume=b.volume * 2) for b in base]
    assert liquidity_adtv(doubled) == liquidity_adtv(base)


@pytest.mark.parametrize("path", deep_fixture_paths(), ids=lambda p: p.name)
def test_mom02_adtv_parity_deep(path: Path) -> None:
    """MOM-02: liquidity_adtv equals the stored adtv20_idr at the last bar on deep fixtures."""
    ticker, bars, days = load_deep_fixture(path)
    rows = compute_from_bars(bars, ticker=ticker, trading_days=days, as_of=bars[-1].ts)
    assert liquidity_adtv(_tf(bars, days)) == rows[-1]["adtv20_idr"]


def test_mom02_adtv_daily_only() -> None:
    """MOM-02: ADTV is None below 20 bars and on weekly/monthly bars."""
    base = _daily_bars_with()
    assert liquidity_adtv(base[:19]) is None
    assert liquidity_adtv(base) is not None
    bars, days = _replay()
    assert liquidity_adtv(_tf(bars, days, "weekly")) is None
    assert liquidity_adtv(_tf(bars, days, "monthly")) is None
    assert liquidity_adtv([]) is None


def test_mom02_ca_replay_no_discontinuity() -> None:
    """MOM-02: a 1:5 split step leaves RAW-value ADTV continuous and OBV on adjusted volume."""
    bars, days = synthetic_bars(
        [101 + i % 4 for i in range(40)],
        [99] * 40,
        volumes=[1000 + 10 * (i % 7) for i in range(40)],
    )
    ex = 20
    adjusted = [replace(b, volume=b.volume * 5) if i < ex else b for i, b in enumerate(bars)]
    tf = to_timeframe(adjusted, timeframe="daily", as_of=adjusted[-1].ts, trading_days=days)
    window = tf[-24:-4]  # spans the ex-date
    assert liquidity_adtv(tf[:-4]) == adtv20_idr([b.value for b in window])
    rows = compute_from_bars(adjusted, ticker="TEST", trading_days=days, as_of=adjusted[-1].ts)
    assert list(compute_tf_momentum(tf).obv) == [r["obv"] for r in rows]


def _hist_bars() -> tuple[list[AdjustedBar], list[dt.date]]:
    pts = [100, 110, 100, 101, 103, 107, 115]
    return path_bars(pts, [10, 10, 6, 6, 4, 4])


def test_mom04_state_fields() -> None:
    """MOM-04: histogram rising run, no falling run, and RSI change at the as-of bar."""
    bars, days = _hist_bars()
    tf = to_timeframe(bars, timeframe="daily", as_of=bars[-1].ts, trading_days=days)
    mom = compute_tf_momentum(tf)
    ind = compute_tf_indicators(tf, trading_days=days)
    st = momentum_state(tf, mom, ind)
    assert st.hist_rising_bars >= 1 and st.hist_falling_bars == 0
    assert st.rsi14 == mom.rsi14[-1] and st.macd_hist == mom.macd_hist[-1]
    assert st.rsi14_change is not None and st.rsi14 is not None
    assert st.rsi14_change == (st.rsi14 - mom.rsi14[-4]).quantize(Decimal("0.01"))
    assert st.dist_to_sma200_pct is None  # fewer than 200 bars


@pytest.mark.parametrize("path", deep_fixture_paths(), ids=lambda p: p.name)
def test_mom04_dist_to_sma200_matches_stored(path: Path) -> None:
    """MOM-04: distance from SMA200 is within 0.01 of the stored value at the last bar."""
    ticker, bars, days = load_deep_fixture(path)
    rows = compute_from_bars(bars, ticker=ticker, trading_days=days, as_of=bars[-1].ts)
    tf = _tf(bars, days)
    ind = compute_tf_indicators(tf, trading_days=days)
    st = momentum_state(tf, compute_tf_momentum(tf), ind)
    stored = rows[-1]["dist_to_sma200_pct"]
    assert st.dist_to_sma200_pct is not None and stored is not None
    assert abs(st.dist_to_sma200_pct - stored) <= Decimal("0.01")
    weekly = _tf(bars, days, "weekly")
    wst = momentum_state(
        weekly, compute_tf_momentum(weekly), compute_tf_indicators(weekly, trading_days=days)
    )
    assert wst.dist_to_sma200_pct is None


def test_mom04_empty_and_misaligned() -> None:
    """MOM-04: empty bars give the empty state; misaligned series raise ValueError."""
    empty = momentum_state([], compute_tf_momentum([]), compute_tf_indicators([], trading_days=[]))
    assert empty == MomentumState(None, None, None, None, 0, 0, None, None)
    bars, days = _replay()
    tf = _tf(bars, days)
    ind = compute_tf_indicators(tf, trading_days=days)
    with pytest.raises(ValueError):
        momentum_state(tf, compute_tf_momentum(tf[:-1]), ind)
    with pytest.raises(ValueError):
        momentum_state(tf[:-1], compute_tf_momentum(tf[:-1]), ind)


StateFn = Callable[[list[AdjustedBar], dt.date, list[dt.date]], MomentumState]


def _state_fn(tf: Timeframe) -> StateFn:
    def fn(b: list[AdjustedBar], d: dt.date, td: list[dt.date]) -> MomentumState:
        t = to_timeframe(b, timeframe=tf, as_of=d, trading_days=td)
        ind = compute_tf_indicators(t, trading_days=[x for x in td if x <= d])
        return momentum_state(t, compute_tf_momentum(t), ind)

    return fn


@pytest.mark.parametrize("perturb", [spike_future, crash_future], ids=lambda f: f.__name__)
@pytest.mark.parametrize("tf", ["daily", "weekly"])
def test_mom04_future_invariant(perturb: object, tf: Timeframe) -> None:
    """MOM-04: the as-of momentum state is identical when later bars are absent or adversarial."""
    bars, days = _replay()
    dates = decimate(walk_forward_dates(bars), step=5)
    assert_future_invariant(_state_fn(tf), bars, days, dates, perturb=perturb)  # type: ignore[arg-type]
