"""Tests for engine/compute/indicators.py -- IND-01/02/06.

Task 1 covers the connection-free trend/momentum/volatility arithmetic plus the
compute_from_bars/compute_indicators split (compute_from_bars is PURE -- no database --
which is what lets plan 04-06's golden-file tests run in CI, where there is no Postgres).
Task 2 adds the volume, structure and calendar-oracle 52-week window tests.
"""
from __future__ import annotations

import datetime as dt
import inspect
import math
import os
import statistics
from collections.abc import Iterator
from decimal import Decimal
from typing import Any, cast

import numpy as np
import psycopg
import pytest

from engine.compute import adjust, indicators
from engine.compute.adjust import AdjustedBar
from engine.compute.version import ENGINE_VER
from engine.etl import calendar, db
from engine.etl.db import SCHEMA_PATH

TICKER = "ZTST"


# ---------------------------------------------------------------------------
# Synthetic fixture helpers (no database)
# ---------------------------------------------------------------------------


def _bar(
    ts: dt.date,
    close: Decimal,
    *,
    high: Decimal | None = None,
    low: Decimal | None = None,
    open_: Decimal | None = None,
    volume: int = 1_000_000,
    value: int = 1_000_000_000,
) -> AdjustedBar:
    return AdjustedBar(
        ts=ts,
        open=open_ if open_ is not None else close,
        high=high if high is not None else close,
        low=low if low is not None else close,
        close=close,
        volume=volume,
        value=value,
        adj_factor=Decimal("1"),
    )


def _constant_series(
    n: int, price: Decimal, *, start: dt.date = dt.date(2020, 1, 1)
) -> list[AdjustedBar]:
    return [_bar(start + dt.timedelta(days=i), price) for i in range(n)]


def _ramp_series(
    n: int, *, start: dt.date = dt.date(2020, 1, 1), base: int = 100
) -> list[AdjustedBar]:
    return [_bar(start + dt.timedelta(days=i), Decimal(str(base + i))) for i in range(n)]


def _trading_days_for(bars: list[AdjustedBar]) -> list[dt.date]:
    return [bar.ts for bar in bars]


# ---------------------------------------------------------------------------
# Task 1: trend
# ---------------------------------------------------------------------------


def test_sma20_equals_constant_once_warmed_up() -> None:
    bars = _constant_series(60, Decimal("100.0000"))
    rows = indicators.compute_from_bars(
        bars, ticker=TICKER, trading_days=_trading_days_for(bars), as_of=bars[-1].ts
    )
    for row in rows[19:]:
        assert row["sma20"] == Decimal("100.0000")
    for row in rows[:19]:
        assert row["sma20"] is None


def test_warmup_rows_are_none_never_zero() -> None:
    bars = _constant_series(5, Decimal("100.0000"))
    rows = indicators.compute_from_bars(
        bars, ticker=TICKER, trading_days=_trading_days_for(bars), as_of=bars[-1].ts
    )
    for row in rows:
        assert row["sma200"] is None
        assert row["sma200"] != 0


def test_every_row_carries_engine_ver_and_ts() -> None:
    bars = _constant_series(25, Decimal("100.0000"))
    rows = indicators.compute_from_bars(
        bars, ticker=TICKER, trading_days=_trading_days_for(bars), as_of=bars[-1].ts
    )
    assert all(row["engine_ver"] == ENGINE_VER for row in rows)
    assert [row["ts"] for row in rows] == [bar.ts for bar in bars]


def test_macd_hist_equals_macd_minus_signal() -> None:
    bars = _ramp_series(60)
    rows = indicators.compute_from_bars(
        bars, ticker=TICKER, trading_days=_trading_days_for(bars), as_of=bars[-1].ts
    )
    warmed = [row for row in rows if row["macd_hist"] is not None]
    assert warmed
    for row in warmed:
        macd = row["macd"]
        signal = row["macd_signal"]
        hist = row["macd_hist"]
        assert isinstance(macd, Decimal)
        assert isinstance(signal, Decimal)
        assert isinstance(hist, Decimal)
        assert abs(hist - (macd - signal)) < Decimal("0.000001")


def test_rsi_and_stoch_are_bounded() -> None:
    bars = _ramp_series(60)
    rows = indicators.compute_from_bars(
        bars, ticker=TICKER, trading_days=_trading_days_for(bars), as_of=bars[-1].ts
    )
    for row in rows:
        for key in ("rsi14", "stoch_k", "stoch_d"):
            value = row[key]
            if value is not None:
                assert isinstance(value, Decimal)
                assert Decimal("0") <= value <= Decimal("100")


def test_bbands_ordering_on_warmed_rows() -> None:
    bars = _ramp_series(40)
    rows = indicators.compute_from_bars(
        bars, ticker=TICKER, trading_days=_trading_days_for(bars), as_of=bars[-1].ts
    )
    for row in rows:
        upper, mid, lower = row["bb_upper"], row["bb_mid"], row["bb_lower"]
        if upper is not None:
            assert isinstance(upper, Decimal)
            assert isinstance(mid, Decimal)
            assert isinstance(lower, Decimal)
            assert lower <= mid <= upper


# ---------------------------------------------------------------------------
# Task 1: realized_vol60
# ---------------------------------------------------------------------------


def test_realized_vol60_constant_price_is_zero() -> None:
    bars = _constant_series(65, Decimal("100.0000"))
    rows = indicators.compute_from_bars(
        bars, ticker=TICKER, trading_days=_trading_days_for(bars), as_of=bars[-1].ts
    )
    warmed = [row for row in rows if row["realized_vol60"] is not None]
    assert warmed
    assert all(row["realized_vol60"] == Decimal("0.000000") for row in warmed)


def test_realized_vol60_matches_hand_computed_stdev() -> None:
    factors = [1.0, 1.01, 0.99, 1.02, 0.98, 1.03, 0.97, 1.01, 0.995, 1.015] * 7  # 70 values
    close = [100.0]
    for factor in factors:
        close.append(close[-1] * factor)
    close_arr = np.array(close, dtype=np.float64)

    result = indicators.realized_vol60(close_arr)

    log_returns = [math.log(close[i] / close[i - 1]) for i in range(1, len(close))]
    window = log_returns[-indicators.REALIZED_VOL_WINDOW :]
    expected = statistics.stdev(window) * math.sqrt(indicators.TRADING_DAYS_PER_YEAR)
    assert abs(float(result[-1]) - expected) < 1e-9


# ---------------------------------------------------------------------------
# Task 1: NaN guard, empty input, source-inspection guards
# ---------------------------------------------------------------------------


def test_nan_input_raises_value_error() -> None:
    bars = _constant_series(5, Decimal("100.0000"))
    bad_bars = [
        *bars[:3],
        AdjustedBar(
            ts=bars[3].ts,
            open=Decimal("100"),
            high=Decimal("NaN"),
            low=Decimal("100"),
            close=Decimal("100"),
            volume=1_000_000,
            value=1_000_000_000,
            adj_factor=Decimal("1"),
        ),
        *bars[4:],
    ]
    with pytest.raises(ValueError, match="NaN"):
        indicators.compute_from_bars(
            bad_bars, ticker=TICKER, trading_days=_trading_days_for(bars), as_of=bars[-1].ts
        )


def test_compute_from_bars_empty_bars_raises() -> None:
    with pytest.raises(ValueError, match=TICKER):
        indicators.compute_from_bars(
            [], ticker=TICKER, trading_days=[], as_of=dt.date(2024, 1, 1)
        )


def test_never_calls_set_unstable_period() -> None:
    source = inspect.getsource(indicators)
    assert "set_unstable_period" not in source


def test_uses_function_api_not_abstract_api() -> None:
    source = inspect.getsource(indicators)
    assert "talib.abstract" not in source
    assert "from talib.abstract" not in source


def test_never_reindexes_to_a_continuous_calendar() -> None:
    source = inspect.getsource(indicators)
    assert "resample(" not in source
    assert "asfreq(" not in source


# ---------------------------------------------------------------------------
# Task 1: integration -- pg_conn (disposable) split-layer equivalence
# ---------------------------------------------------------------------------


def _seed_ohlcv_with_adj_factor(
    conn: psycopg.Connection[Any], *, ticker: str, rows: list[tuple[dt.date, Decimal]]
) -> None:
    payload = [
        {
            "ticker": ticker,
            "ts": ts,
            "open": close,
            "high": close,
            "low": close,
            "close": close,
            "volume": 1_000_000,
            "value": 1_000_000_000,
            "adj_factor": Decimal("1.00000000"),
            "source": "TEST",
            "as_of": ts,
        }
        for ts, close in rows
    ]
    db.upsert_many(
        conn,
        table="ohlcv",
        columns=(
            "ticker",
            "ts",
            "open",
            "high",
            "low",
            "close",
            "volume",
            "value",
            "adj_factor",
            "source",
            "as_of",
        ),
        conflict_key=("ticker", "ts"),
        rows=payload,
    )


def _seed_index_daily(conn: psycopg.Connection[Any], dates: list[dt.date]) -> None:
    payload = [
        {
            "index_code": "COMPOSITE",
            "ts": ts,
            "close": Decimal("7000.0000"),
            "source": "TEST",
            "as_of": ts,
        }
        for ts in dates
    ]
    db.upsert_many(
        conn,
        table="index_daily",
        columns=("index_code", "ts", "close", "source", "as_of"),
        conflict_key=("index_code", "ts"),
        rows=payload,
    )


@pytest.mark.integration
def test_compute_from_bars_matches_compute_indicators(pg_conn: psycopg.Connection[Any]) -> None:
    dates = [dt.date(2024, 1, 1) + dt.timedelta(days=i) for i in range(300)]
    rows_in = [(ts, Decimal("100.0000") + Decimal(i)) for i, ts in enumerate(dates)]
    _seed_ohlcv_with_adj_factor(pg_conn, ticker=TICKER, rows=rows_in)
    _seed_index_daily(pg_conn, dates)

    start, end = dates[280], dates[-1]
    via_shell = indicators.compute_indicators(pg_conn, ticker=TICKER, start=start, end=end)

    bars = adjust.adjusted_bars(pg_conn, ticker=TICKER, start=dates[0], end=end)
    trading_days = calendar.trading_days_between(pg_conn, dates[0], end)
    via_pure_full = indicators.compute_from_bars(
        bars, ticker=TICKER, trading_days=trading_days, as_of=end
    )
    via_pure = [row for row in via_pure_full if start <= row["ts"] <= end]  # type: ignore[operator]

    assert via_shell == via_pure
    assert len(via_shell) == len(dates) - 280


# ---------------------------------------------------------------------------
# Task 1: integration -- live_conn (read-mostly, mirrors test_adjust.py's live_conn)
# ---------------------------------------------------------------------------


@pytest.fixture
def live_conn() -> Iterator[psycopg.Connection[Any]]:
    dsn = os.environ.get("IDX_POSTGRES_DSN") or os.environ.get("IDX_POSTGRES_TEST_DSN")
    if not dsn:
        pytest.skip("IDX_POSTGRES_DSN and IDX_POSTGRES_TEST_DSN both unset")
    with psycopg.connect(dsn, autocommit=True) as conn:
        conn.execute(SCHEMA_PATH.read_text(encoding="utf-8"))
        yield conn


def _skip_if_ohlcv_empty(conn: psycopg.Connection[Any]) -> None:
    row = conn.execute("SELECT count(*) FROM ohlcv").fetchone()
    assert row is not None
    if row[0] == 0:
        pytest.skip("ohlcv is empty -- run the phase 3/4 ETL against a loaded database")


@pytest.mark.integration
def test_adjusted_not_raw(live_conn: psycopg.Connection[Any]) -> None:
    _skip_if_ohlcv_empty(live_conn)
    start, end = dt.date(2021, 9, 15), dt.date(2021, 11, 15)
    rows = indicators.compute_indicators(live_conn, ticker="BBCA", start=start, end=end)
    sma20_values = [
        cast(Decimal, row["sma20"]) for row in rows if row["sma20"] is not None
    ]
    assert sma20_values
    adjusted_ratio = float(max(sma20_values)) / float(min(sma20_values))
    assert adjusted_ratio < 1.5

    raw_rows = live_conn.execute(
        "SELECT close FROM ohlcv WHERE ticker = 'BBCA' AND ts BETWEEN %(start)s AND %(end)s "
        "ORDER BY ts",
        {"start": start, "end": end},
    ).fetchall()
    raw_closes = [float(row[0]) for row in raw_rows]
    raw_sma = [sum(raw_closes[i - 19 : i + 1]) / 20 for i in range(19, len(raw_closes))]
    assert raw_sma
    raw_ratio = max(raw_sma) / min(raw_sma)
    assert raw_ratio > 4


@pytest.mark.integration
def test_warmup_rows_are_loaded_before_start(live_conn: psycopg.Connection[Any]) -> None:
    _skip_if_ohlcv_empty(live_conn)
    rows = indicators.compute_indicators(
        live_conn, ticker="BBCA", start=dt.date(2024, 1, 2), end=dt.date(2024, 1, 31)
    )
    assert rows
    assert all(row["sma200"] is not None for row in rows)
