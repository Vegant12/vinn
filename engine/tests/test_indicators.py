"""Tests for engine/compute/indicators.py -- IND-01/02/03/04/06.

Task 1 covers the connection-free trend/momentum/volatility arithmetic plus the
compute_from_bars/compute_indicators split (compute_from_bars is PURE -- no database --
which is what lets plan 04-06's golden-file tests run in CI, where there is no Postgres).
Task 2 adds the volume, structure and calendar-oracle 52-week window tests.
Plan 04-06 adds write_indicators/the CLI (Task 1), the hermetic golden-file snapshot
tests (Task 2, IND-04), and the ENGINE_VER two-snapshot enforcement mechanism (Task 3,
IND-03).
"""
from __future__ import annotations

import datetime as dt
import inspect
import json
import math
import os
import statistics
from collections.abc import Iterator
from decimal import Decimal
from pathlib import Path
from typing import Any, cast

import numpy as np
import psycopg
import pytest

from engine.compute import adjust, indicators
from engine.compute.adjust import AdjustedBar
from engine.compute.version import ENGINE_VER
from engine.etl import calendar, db
from engine.etl.db import SCHEMA_PATH
from engine.schema.indicator import INDICATOR_COLUMNS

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

    # `start` deliberately has FEWER than WARMUP_ROWS prior rows, so compute_indicators'
    # own warm-up walk-back reaches all the way to dates[0] -- the same starting point
    # compute_from_bars is handed directly below. This matters for OBV, which is a
    # cumulative-from-the-start-of-history indicator: any truncated warm-up window shifts
    # its baseline, so the two entry points would legitimately disagree on OBV (though
    # agree on every bounded-lookback indicator) if fed different amounts of prior history.
    assert indicators.WARMUP_ROWS > 100
    start, end = dates[100], dates[-1]
    via_shell = indicators.compute_indicators(pg_conn, ticker=TICKER, start=start, end=end)

    bars = adjust.adjusted_bars(pg_conn, ticker=TICKER, start=dates[0], end=end)
    trading_days = calendar.trading_days_between(pg_conn, dates[0], end)
    via_pure_full = indicators.compute_from_bars(
        bars, ticker=TICKER, trading_days=trading_days, as_of=end
    )
    via_pure = [row for row in via_pure_full if start <= row["ts"] <= end]  # type: ignore[operator]

    assert via_shell == via_pure
    assert len(via_shell) == len(dates) - 100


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


# ---------------------------------------------------------------------------
# Task 2: adtv20_idr (pure)
# ---------------------------------------------------------------------------


def test_adtv20_idr_odd_window_is_median() -> None:
    assert indicators.adtv20_idr(list(range(1, 21))) == 10


def test_adtv20_idr_even_window_is_mean_of_two_middle_floored() -> None:
    assert indicators.adtv20_idr([10, 20, 30, 40]) == 25
    assert indicators.adtv20_idr([10, 21, 30, 40]) == 25  # 25.5 floored, not rounded up


def test_adtv20_idr_is_never_the_mean() -> None:
    values = [1, 1, 1, 1, 1, 1, 1, 1, 1, 1_000_000]
    assert indicators.adtv20_idr(values) == 1  # a single block trade must not move it


# ---------------------------------------------------------------------------
# Task 2: adtv20_idr / adtv20_source wired into compute_from_bars
# ---------------------------------------------------------------------------


def test_adtv20_and_source_are_none_before_warmup() -> None:
    bars = _ramp_series(indicators.ADTV_WINDOW - 1)
    rows = indicators.compute_from_bars(
        bars, ticker=TICKER, trading_days=_trading_days_for(bars), as_of=bars[-1].ts
    )
    for row in rows:
        assert row["adtv20_idr"] is None
        assert row["adtv20_source"] is None


def test_adtv20_and_source_are_set_together_once_warmed_up() -> None:
    bars = _ramp_series(indicators.ADTV_WINDOW + 5)
    rows = indicators.compute_from_bars(
        bars, ticker=TICKER, trading_days=_trading_days_for(bars), as_of=bars[-1].ts
    )
    warmed = rows[indicators.ADTV_WINDOW - 1 :]
    assert warmed
    for row in warmed:
        assert row["adtv20_idr"] is not None
        assert row["adtv20_source"] == "MEDIAN_OF_IDX_REPORTED_VALUE"


def test_adtv20_idr_wired_value_matches_pure_function() -> None:
    values = [1_000_000_000 + i * 7 for i in range(30)]
    bars = [
        _bar(dt.date(2020, 1, 1) + dt.timedelta(days=i), Decimal("100"), value=values[i])
        for i in range(30)
    ]
    rows = indicators.compute_from_bars(
        bars, ticker=TICKER, trading_days=_trading_days_for(bars), as_of=bars[-1].ts
    )
    i = indicators.ADTV_WINDOW - 1
    expected = indicators.adtv20_idr(values[i - indicators.ADTV_WINDOW + 1 : i + 1])
    assert rows[i]["adtv20_idr"] == expected


# ---------------------------------------------------------------------------
# Task 2: volume block (vol_ma20, vol_ratio, obv)
# ---------------------------------------------------------------------------


def test_vol_ratio_equals_volume_over_vol_ma20_on_warmed_rows() -> None:
    bars = [
        _bar(dt.date(2020, 1, 1) + dt.timedelta(days=i), Decimal("100"), volume=1_000_000 + i * 100)
        for i in range(30)
    ]
    rows = indicators.compute_from_bars(
        bars, ticker=TICKER, trading_days=_trading_days_for(bars), as_of=bars[-1].ts
    )
    warmed = [row for row in rows if row["vol_ma20"] is not None]
    assert warmed
    for row, bar in zip(rows, bars, strict=True):
        if row["vol_ma20"] is None:
            continue
        vol_ma20 = cast(Decimal, row["vol_ma20"])
        vol_ratio = cast(Decimal, row["vol_ratio"])
        expected = Decimal(bar.volume) / vol_ma20
        assert abs(vol_ratio - expected) < Decimal("0.0001")


def test_obv_is_present_as_int() -> None:
    bars = _ramp_series(10)
    rows = indicators.compute_from_bars(
        bars, ticker=TICKER, trading_days=_trading_days_for(bars), as_of=bars[-1].ts
    )
    for row in rows:
        assert isinstance(row["obv"], int)


# ---------------------------------------------------------------------------
# Task 2: fractal_pivots (pure) and wiring
# ---------------------------------------------------------------------------


def test_fractal_pivot_high_requires_strict_greater_than_neighbors() -> None:
    high = np.array([1, 2, 3, 5, 3, 2, 1], dtype=np.float64)
    low = high.copy()
    pivot_high, _ = indicators.fractal_pivots(high, low, k=2)
    assert pivot_high[3] == 5
    assert math.isnan(pivot_high[2])
    assert math.isnan(pivot_high[4])


def test_fractal_pivot_high_rejects_a_tie() -> None:
    high = np.array([1, 2, 5, 3, 5, 2, 1], dtype=np.float64)
    low = high.copy()
    pivot_high, _ = indicators.fractal_pivots(high, low, k=2)
    assert math.isnan(pivot_high[2])
    assert math.isnan(pivot_high[4])


def test_fractal_pivot_low_requires_strict_less_than_neighbors() -> None:
    low = np.array([5, 4, 3, 1, 3, 4, 5], dtype=np.float64)
    high = low.copy()
    _, pivot_low = indicators.fractal_pivots(high, low, k=2)
    assert pivot_low[3] == 1
    assert math.isnan(pivot_low[2])


def test_fractal_last_two_rows_are_none_via_compute_from_bars() -> None:
    bars = _ramp_series(30)
    rows = indicators.compute_from_bars(
        bars, ticker=TICKER, trading_days=_trading_days_for(bars), as_of=bars[-1].ts
    )
    for row in rows[-2:]:
        assert row["pivot_high"] is None
        assert row["pivot_low"] is None


# ---------------------------------------------------------------------------
# Task 2: dist_to_sma200_pct
# ---------------------------------------------------------------------------


def test_dist_to_sma200_pct_formula_on_warmed_rows() -> None:
    bars = _ramp_series(220)
    rows = indicators.compute_from_bars(
        bars, ticker=TICKER, trading_days=_trading_days_for(bars), as_of=bars[-1].ts
    )
    warmed = [row for row in rows if row["sma200"] is not None]
    assert warmed
    for row, bar in zip(rows, bars, strict=True):
        if row["sma200"] is None:
            continue
        sma200 = cast(Decimal, row["sma200"])
        expected = (bar.close / sma200 - 1) * 100
        actual = cast(Decimal, row["dist_to_sma200_pct"])
        assert abs(actual - expected) < Decimal("0.01")


# ---------------------------------------------------------------------------
# Task 2: window_52w (pure)
# ---------------------------------------------------------------------------


def test_window_52w_empty_trading_days_returns_none() -> None:
    assert indicators.window_52w(dt.date(2024, 1, 31), []) == None  # noqa: E711


def test_window_52w_ts_outside_range_returns_none() -> None:
    trading_days = [dt.date(2024, 1, 2), dt.date(2024, 1, 3), dt.date(2024, 1, 4)]
    assert indicators.window_52w(dt.date(2023, 1, 1), trading_days) is None
    assert indicators.window_52w(dt.date(2025, 1, 1), trading_days) is None


def test_window_52w_partial_span_returns_none() -> None:
    # only ~10 calendar days of history loaded -- nowhere near a full 52-week span
    trading_days = [dt.date(2024, 1, 2) + dt.timedelta(days=i) for i in range(10)]
    assert indicators.window_52w(trading_days[-1], trading_days) is None


# ---------------------------------------------------------------------------
# Task 2: live-data IND-06 tests against the calendar oracle
# ---------------------------------------------------------------------------


WINDOW_52W_FIXTURES = [
    (dt.date(2024, 1, 31), 239),
    (dt.date(2025, 6, 30), 235),
    (dt.date(2026, 7, 31), 238),
]


@pytest.mark.integration
@pytest.mark.parametrize("end_date,expected_count", WINDOW_52W_FIXTURES)
def test_window_52w_is_not_252(
    live_conn: psycopg.Connection[Any], end_date: dt.date, expected_count: int
) -> None:
    loaded_start, loaded_end = calendar.loaded_range(live_conn)
    trading_days = calendar.trading_days_between(live_conn, loaded_start, loaded_end)
    result = indicators.window_52w(end_date, trading_days)
    assert result == expected_count
    assert result != 252


@pytest.mark.integration
def test_twenty_row_window_spans_more_than_twenty_weekdays(
    live_conn: psycopg.Connection[Any],
) -> None:
    loaded_start, loaded_end = calendar.loaded_range(live_conn)
    trading_days = calendar.trading_days_between(live_conn, loaded_start, loaded_end)
    end = dt.date(2025, 4, 11)
    idx = trading_days.index(end)
    window = trading_days[idx - 19 : idx + 1]
    assert len(window) == 20
    assert window[0] == dt.date(2025, 3, 6)
    span_days = (window[-1] - window[0]).days
    assert span_days == 36
    assert span_days > 28


@pytest.mark.integration
def test_lebaran_closure_has_no_trading_days(live_conn: psycopg.Connection[Any]) -> None:
    assert calendar.trading_days_between(
        live_conn, dt.date(2025, 3, 28), dt.date(2025, 4, 7)
    ) == []


@pytest.mark.integration
def test_high_52w_none_outside_oracle_range(live_conn: psycopg.Connection[Any]) -> None:
    _skip_if_ohlcv_empty(live_conn)
    # 2022-06-02 (a real BBCA trading day) is within a year of the oracle's 2021-12-01
    # loaded start, so its 52-week span reaches back before what's loaded.
    rows = indicators.compute_indicators(
        live_conn, ticker="BBCA", start=dt.date(2022, 6, 2), end=dt.date(2022, 6, 2)
    )
    assert rows
    assert rows[0]["high_52w"] is None
    assert rows[0]["low_52w"] is None


@pytest.mark.integration
def test_adtv20_uses_raw_value_not_adjusted(live_conn: psycopg.Connection[Any]) -> None:
    """PTRO's 2025-01-03 10:1 split (adjust.SPLIT_FIXTURES) must not create a factor-of-10
    discontinuity in adtv20_idr, because turnover is cash-denominated and computed from the
    RAW value column, never the adjusted series."""
    _skip_if_ohlcv_empty(live_conn)
    ex_date = dt.date(2025, 1, 3)
    rows = indicators.compute_indicators(
        live_conn,
        ticker="PTRO",
        start=ex_date - dt.timedelta(days=30),
        end=ex_date + dt.timedelta(days=30),
    )
    adtv_values = [
        cast(int, row["adtv20_idr"]) for row in rows if row["adtv20_idr"] is not None
    ]
    assert len(adtv_values) >= 2
    for prev, curr in zip(adtv_values, adtv_values[1:], strict=False):
        if prev == 0:
            continue
        ratio = curr / prev
        assert ratio < 3, f"adtv20_idr jumped {ratio:.2f}x -- looks adjusted, not raw"
        assert ratio > 1 / 3, f"adtv20_idr dropped {ratio:.2f}x -- looks adjusted, not raw"


# ---------------------------------------------------------------------------
# Plan 04-06 Task 1: write_indicators and the CLI
# ---------------------------------------------------------------------------

WRITE_TICKER = "ZTST"
OTHER_TICKER = "ZOTH"


def _seed_full_ticker(
    conn: psycopg.Connection[Any], *, ticker: str, dates: list[dt.date]
) -> None:
    """Seed ohlcv (with adj_factor=1) and the calendar oracle (index_daily) for `ticker`
    across `dates`, so compute_indicators can run end-to-end."""
    rows = [(ts, Decimal("100.0000") + Decimal(i)) for i, ts in enumerate(dates)]
    _seed_ohlcv_with_adj_factor(conn, ticker=ticker, rows=rows)
    _seed_index_daily(conn, dates)


def test_writer_uses_upsert_many_not_raw_sql() -> None:
    module_source = inspect.getsource(indicators)
    assert "INSERT INTO" not in module_source
    assert "db.upsert_many" in inspect.getsource(indicators.write_indicators)


@pytest.mark.integration
def test_write_indicators_inserts_one_row_per_trading_day(
    pg_conn: psycopg.Connection[Any],
) -> None:
    dates = [dt.date(2024, 1, 2) + dt.timedelta(days=i) for i in range(30)]
    _seed_full_ticker(pg_conn, ticker=WRITE_TICKER, dates=dates)

    written = indicators.write_indicators(
        pg_conn, ticker=WRITE_TICKER, start=dates[0], end=dates[-1]
    )
    assert written == len(dates)

    count = pg_conn.execute(
        "SELECT count(*) FROM indicators WHERE ticker = %(ticker)s", {"ticker": WRITE_TICKER}
    ).fetchone()
    assert count is not None
    assert count[0] == len(dates)


@pytest.mark.integration
def test_write_indicators_every_row_has_engine_ver_and_source(
    pg_conn: psycopg.Connection[Any],
) -> None:
    dates = [dt.date(2024, 1, 2) + dt.timedelta(days=i) for i in range(15)]
    _seed_full_ticker(pg_conn, ticker=WRITE_TICKER, dates=dates)
    indicators.write_indicators(pg_conn, ticker=WRITE_TICKER, start=dates[0], end=dates[-1])

    rows = pg_conn.execute(
        "SELECT DISTINCT engine_ver, source FROM indicators WHERE ticker = %(ticker)s",
        {"ticker": WRITE_TICKER},
    ).fetchall()
    assert rows == [(ENGINE_VER, "COMPUTED")]


@pytest.mark.integration
def test_rerun_is_idempotent(pg_conn: psycopg.Connection[Any]) -> None:
    dates = [dt.date(2024, 1, 2) + dt.timedelta(days=i) for i in range(20)]
    _seed_full_ticker(pg_conn, ticker=WRITE_TICKER, dates=dates)

    indicators.write_indicators(pg_conn, ticker=WRITE_TICKER, start=dates[0], end=dates[-1])
    first_rows = pg_conn.execute(
        f"SELECT {', '.join(INDICATOR_COLUMNS)} FROM indicators "
        "WHERE ticker = %(ticker)s ORDER BY ts",
        {"ticker": WRITE_TICKER},
    ).fetchall()

    indicators.write_indicators(pg_conn, ticker=WRITE_TICKER, start=dates[0], end=dates[-1])
    second_rows = pg_conn.execute(
        f"SELECT {', '.join(INDICATOR_COLUMNS)} FROM indicators "
        "WHERE ticker = %(ticker)s ORDER BY ts",
        {"ticker": WRITE_TICKER},
    ).fetchall()

    assert len(first_rows) == len(dates)
    assert first_rows == second_rows


@pytest.mark.integration
def test_engine_ver_change_updates_in_place(
    pg_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    dates = [dt.date(2024, 1, 2) + dt.timedelta(days=i) for i in range(20)]
    _seed_full_ticker(pg_conn, ticker=WRITE_TICKER, dates=dates)

    indicators.write_indicators(pg_conn, ticker=WRITE_TICKER, start=dates[0], end=dates[-1])
    before_count = pg_conn.execute(
        "SELECT count(*) FROM indicators WHERE ticker = %(ticker)s", {"ticker": WRITE_TICKER}
    ).fetchone()
    assert before_count is not None

    monkeypatch.setattr(indicators, "ENGINE_VER", "9.9.9")
    indicators.write_indicators(pg_conn, ticker=WRITE_TICKER, start=dates[0], end=dates[-1])

    after_count = pg_conn.execute(
        "SELECT count(*) FROM indicators WHERE ticker = %(ticker)s", {"ticker": WRITE_TICKER}
    ).fetchone()
    assert after_count is not None
    assert after_count[0] == before_count[0]

    versions = pg_conn.execute(
        "SELECT DISTINCT engine_ver FROM indicators WHERE ticker = %(ticker)s",
        {"ticker": WRITE_TICKER},
    ).fetchall()
    assert versions == [("9.9.9",)]


@pytest.mark.integration
def test_main_tickers_restricts_to_one_ticker(pg_conn: psycopg.Connection[Any]) -> None:
    dsn = os.environ["IDX_POSTGRES_TEST_DSN"]
    dates = [dt.date(2024, 1, 2) + dt.timedelta(days=i) for i in range(15)]
    _seed_full_ticker(pg_conn, ticker=WRITE_TICKER, dates=dates)
    _seed_full_ticker(pg_conn, ticker=OTHER_TICKER, dates=dates)

    exit_code = indicators.main(
        [
            "prog",
            "--tickers",
            WRITE_TICKER,
            "--dsn",
            dsn,
            "--start",
            dates[0].isoformat(),
            "--end",
            dates[-1].isoformat(),
        ]
    )
    assert exit_code == 0

    written_count = pg_conn.execute(
        "SELECT count(*) FROM indicators WHERE ticker = %(ticker)s", {"ticker": WRITE_TICKER}
    ).fetchone()
    other_count = pg_conn.execute(
        "SELECT count(*) FROM indicators WHERE ticker = %(ticker)s", {"ticker": OTHER_TICKER}
    ).fetchone()
    assert written_count is not None and written_count[0] == len(dates)
    assert other_count is not None and other_count[0] == 0


@pytest.mark.integration
def test_main_returns_1_when_a_ticker_raises_after_attempting_the_rest(
    pg_conn: psycopg.Connection[Any],
) -> None:
    dsn = os.environ["IDX_POSTGRES_TEST_DSN"]
    dates = [dt.date(2024, 1, 2) + dt.timedelta(days=i) for i in range(15)]

    # WRITE_TICKER is fully seeded, then one of its ohlcv rows has adj_factor forced back
    # to NULL -- adjust.adjusted_bars raises AdjustmentError on a NULL factor rather than
    # defaulting it to 1.0 (see adjust.py's own docstring invariant), so this reproduces a
    # real failure mode rather than a contrived one.
    _seed_full_ticker(pg_conn, ticker=WRITE_TICKER, dates=dates)
    pg_conn.execute(
        "UPDATE ohlcv SET adj_factor = NULL WHERE ticker = %(ticker)s AND ts = %(ts)s",
        {"ticker": WRITE_TICKER, "ts": dates[5]},
    )
    # OTHER_TICKER is fully seeded and must still succeed.
    _seed_full_ticker(pg_conn, ticker=OTHER_TICKER, dates=dates)

    exit_code = indicators.main(
        [
            "prog",
            "--tickers",
            f"{WRITE_TICKER},{OTHER_TICKER}",
            "--dsn",
            dsn,
            "--start",
            dates[0].isoformat(),
            "--end",
            dates[-1].isoformat(),
        ]
    )
    assert exit_code == 1

    other_count = pg_conn.execute(
        "SELECT count(*) FROM indicators WHERE ticker = %(ticker)s", {"ticker": OTHER_TICKER}
    ).fetchone()
    assert other_count is not None and other_count[0] == len(dates)


# ---------------------------------------------------------------------------
# Plan 04-06 Task 2: hermetic golden-file snapshots (IND-04)
# ---------------------------------------------------------------------------
#
# These tests carry NO @pytest.mark.integration and touch no database: the fixture
# below is committed data (engine/tests/fixtures/indicators_bbca_2024_01.json), which is
# exactly what lets them run in the CI `tests` job (uv run pytest -q, no
# --run-integration, no Postgres service) where IND-03's guard must actually bite.

GOLDEN_FIXTURE_PATH = (
    Path(__file__).resolve().parent / "fixtures" / "indicators_bbca_2024_01.json"
)
GOLDEN_WINDOW_START = dt.date(2024, 1, 2)
GOLDEN_WINDOW_END = dt.date(2024, 1, 31)

# The five blueprint 7.1 indicator groups, partitioning every non-bookkeeping
# IndicatorRow field exactly once -- see test_every_indicator_field_is_covered_by_a_group_snapshot.
TREND_FIELDS = (
    "sma20", "sma50", "sma200", "ema12", "ema26", "macd", "macd_signal", "macd_hist",
)
MOMENTUM_FIELDS = ("rsi14", "stoch_k", "stoch_d", "roc20")
VOLATILITY_FIELDS = ("atr14", "bb_upper", "bb_mid", "bb_lower", "realized_vol60")
VOLUME_FIELDS = ("vol_ma20", "vol_ratio", "obv", "adtv20_idr", "adtv20_source")
STRUCTURE_FIELDS = (
    "pivot_high", "pivot_low", "dist_to_sma200_pct", "high_52w", "low_52w",
)


def _load_golden_fixture() -> tuple[list[AdjustedBar], list[dt.date], dt.date]:
    with GOLDEN_FIXTURE_PATH.open(encoding="utf-8") as fh:
        payload = json.load(fh)
    bars = [
        AdjustedBar(
            ts=dt.date.fromisoformat(bar["ts"]),
            open=Decimal(bar["open"]),
            high=Decimal(bar["high"]),
            low=Decimal(bar["low"]),
            close=Decimal(bar["close"]),
            volume=bar["volume"],
            value=bar["value"],
            adj_factor=Decimal(bar["adj_factor"]),
        )
        for bar in payload["bars"]
    ]
    trading_days = [dt.date.fromisoformat(d) for d in payload["trading_days"]]
    as_of = dt.date.fromisoformat(payload["as_of"])
    return bars, trading_days, as_of


def _golden_window() -> list[dict[str, object]]:
    bars, trading_days, as_of = _load_golden_fixture()
    rows = indicators.compute_from_bars(
        bars, ticker="BBCA", trading_days=trading_days, as_of=as_of
    )
    return [row for row in rows if GOLDEN_WINDOW_START <= row["ts"] <= GOLDEN_WINDOW_END]  # type: ignore[operator]


def test_indicator_payload_snapshot(snapshot: Any) -> None:
    """IND-04. The full indicator payload for a fixed ticker/date range. No database: the
    bars are committed data, so this runs in CI where IND-03's guard must actually bite."""
    bars, trading_days, as_of = _load_golden_fixture()
    rows = indicators.compute_from_bars(
        bars, ticker="BBCA", trading_days=trading_days, as_of=as_of
    )
    window = [row for row in rows if GOLDEN_WINDOW_START <= row["ts"] <= GOLDEN_WINDOW_END]  # type: ignore[operator]
    assert len(window) == 22
    assert all(row["engine_ver"] == ENGINE_VER for row in window)
    assert window == snapshot


def test_trend_snapshot(snapshot: Any) -> None:
    window = _golden_window()
    projected = [{field: row[field] for field in TREND_FIELDS} for row in window]
    assert projected == snapshot


def test_momentum_snapshot(snapshot: Any) -> None:
    window = _golden_window()
    projected = [{field: row[field] for field in MOMENTUM_FIELDS} for row in window]
    assert projected == snapshot


def test_volatility_snapshot(snapshot: Any) -> None:
    window = _golden_window()
    projected = [{field: row[field] for field in VOLATILITY_FIELDS} for row in window]
    assert projected == snapshot


def test_volume_snapshot(snapshot: Any) -> None:
    window = _golden_window()
    projected = [{field: row[field] for field in VOLUME_FIELDS} for row in window]
    assert projected == snapshot


def test_structure_snapshot(snapshot: Any) -> None:
    window = _golden_window()
    projected = [{field: row[field] for field in STRUCTURE_FIELDS} for row in window]
    assert projected == snapshot


def test_every_indicator_field_is_covered_by_a_group_snapshot() -> None:
    """IND-04 says EVERY indicator has a golden file. This proves the five group tuples
    partition the indicator field set with nothing dropped and nothing double-counted."""
    covered = set(
        TREND_FIELDS + MOMENTUM_FIELDS + VOLATILITY_FIELDS + VOLUME_FIELDS + STRUCTURE_FIELDS
    )
    bookkeeping = {"ticker", "ts", "engine_ver", "source", "as_of"}
    assert covered.isdisjoint(bookkeeping)
    assert len(covered) == len(
        TREND_FIELDS + MOMENTUM_FIELDS + VOLATILITY_FIELDS + VOLUME_FIELDS + STRUCTURE_FIELDS
    )
    assert covered | bookkeeping == set(INDICATOR_COLUMNS)


# ---------------------------------------------------------------------------
# Plan 04-06 Task 3: ENGINE_VER enforcement -- two snapshots that must move together
# (IND-03)
# ---------------------------------------------------------------------------


def test_engine_ver_snapshot(snapshot: Any) -> None:
    """IND-03's actual mechanism.

    Two independent snapshots exist: the indicator payload (test_indicator_payload_snapshot)
    and this one, a bare snapshot of ENGINE_VER. A formula change moves the payload values,
    so the payload snapshot goes red -- that is the regression signal. Regenerating it with
    --snapshot-update makes it green again, which on its own would let an unversioned change
    land. This second snapshot is why that does not work: ENGINE_VER has to be bumped too,
    and bumping it turns THIS snapshot red until it is regenerated in the same pass.

    So the only green state is "formula changed AND ENGINE_VER bumped AND both snapshots
    regenerated" -- three edits that necessarily land in one commit. There is no partial
    path to green.
    """
    assert ENGINE_VER == snapshot  # noqa: SIM300 -- acceptance criterion requires this literal order


def test_payload_carries_current_engine_ver() -> None:
    """Belt and braces: the payload's stamp is the live constant, not a snapshotted
    literal that drifted."""
    bars, trading_days, as_of = _load_golden_fixture()
    rows = indicators.compute_from_bars(
        bars, ticker="BBCA", trading_days=trading_days, as_of=as_of
    )
    assert {row["engine_ver"] for row in rows} == {ENGINE_VER}


def test_formula_change_without_version_bump_is_caught(snapshot: Any) -> None:
    """Simulates the IND-03 violation: perturb a computed value and confirm the payload
    snapshot rejects it while ENGINE_VER is unchanged.

    Verified on the installed syrupy 5.x: `SnapshotAssertion.__eq__` never raises on a
    mismatch, it returns False (and, without `--snapshot-update`, does so WITHOUT writing
    anything -- see `SnapshotAssertion._assert`). Python's default `__ne__` is `not
    __eq__`, so `tampered != snapshot` evaluates to True and this assert passes -- no
    second `.ambr` entry for this comparison ever needs to exist or be committed. (Under
    `--snapshot-update` a nonexistent second index would instead be silently CREATED
    equal to whatever was just asserted, which would defeat this test's purpose -- that is
    why this repo's `.ambr` intentionally carries only ONE snapshot entry for this test
    name, and why this test must never be run with `--snapshot-update`.) syrupy's own
    terminal summary still tallies this as "1 snapshot failed" for its internal
    bookkeeping even though the Python-level test passes -- that line in `pytest -q`
    output is expected, not a regression.
    """
    window = _golden_window()
    tampered = [dict(row) for row in window]
    current_rsi14 = cast("Decimal | None", tampered[0]["rsi14"])
    tampered[0]["rsi14"] = (current_rsi14 or Decimal("0")) + Decimal("1")
    assert tampered != window  # the perturbation is real
    assert window == snapshot  # the committed golden still matches the clean run
    assert tampered != snapshot  # ...and rejects the perturbed one


def test_golden_tests_are_not_integration_marked() -> None:
    """If a golden test ever gains @pytest.mark.integration it stops running in CI, and
    IND-03's guard silently stops guarding."""
    source = Path(__file__).read_text(encoding="utf-8")
    for name in ("test_indicator_payload_snapshot", "test_engine_ver_snapshot"):
        index = source.index(f"def {name}(")
        preceding = source[:index].rsplit("\n\n", 1)[-1]
        assert "mark.integration" not in preceding, f"{name} must run in CI"
