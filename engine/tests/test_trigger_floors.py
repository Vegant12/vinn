"""Tests for engine/triggers/floors.py -- TRIG-04 / D-01 / D-02.

Offline section (no DB): hand-built AdjustedBar sequences with known move/volume
distributions, exercising floors_from_bars's percentile arithmetic, the MIN_FLOOR_SAMPLE_ROWS
gate, the no-lookahead `as_of` filter, the sample_rows-vs-bar-count distinction, the
adjusted-not-raw-series discipline (D-01/D-02), and the ts-gap (suspension) behavior.

Integration section (@pytest.mark.integration, needs --run-integration + a live Postgres):
compute_floors and floors_series against seeded ohlcv rows, proving the DB shells reproduce
floors_from_bars exactly.
"""
from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import psycopg
import pytest

from engine.compute.adjust import AdjustedBar, adjusted_bars
from engine.triggers.floors import Floors, compute_floors, floors_from_bars, floors_series
from engine.triggers.thresholds import FLOOR_PERCENTILE, MIN_FLOOR_SAMPLE_ROWS

TICKER = "ZFLR"


def _bar(
    ts: dt.date,
    close: Decimal,
    *,
    volume: int = 1_000_000,
) -> AdjustedBar:
    return AdjustedBar(
        ts=ts,
        open=close,
        high=close,
        low=close,
        close=close,
        volume=volume,
        value=1_000_000_000,
        adj_factor=Decimal("1"),
    )


def _linear_move_bars(n: int, *, start: dt.date = dt.date(2024, 1, 1)) -> list[AdjustedBar]:
    """`n` bars whose closes step by 1, 2, 3, ... IDR each day, so the move sample is exactly
    `[1, 2, ..., n-1]` and the volume sample is `[1_001_000, 1_002_000, ..., 1_00(n-1)_000]`
    (bar 0's volume is never sampled -- it has no preceding bar)."""
    closes = [Decimal("1000")]
    for i in range(1, n):
        closes.append(closes[-1] + Decimal(i))
    volumes = [500_000] + [1_000_000 + i * 1_000 for i in range(1, n)]
    return [
        _bar(start + dt.timedelta(days=i), closes[i], volume=volumes[i]) for i in range(n)
    ]


# Hand/statistics-module-computed once and pinned here (61 bars -> 60 moves [1..60],
# P90 via statistics.quantiles(n=100, method="inclusive") = 54.1; same computation for the
# paired volume sample [1_001_000..1_060_000] = 1_054_100). Was P75 = 45.25 / 1_045_250 before
# plan 05-10's D-04 hand-tuning loop moved FLOOR_PERCENTILE 0.75 -> 0.90
# (engine/triggers/thresholds.py) -- recomputed here, not merely re-asserted, since these
# fixtures test floors_from_bars's own percentile arithmetic against FLOOR_PERCENTILE, whatever
# its current value is.
EXPECTED_MOVE_FLOOR_60 = Decimal("54.1")
EXPECTED_VOLUME_FLOOR_60 = 1_054_100


# ---------------------------------------------------------------------------
# Offline: floors_from_bars
# ---------------------------------------------------------------------------


def test_floors_from_bars_matches_known_percentile() -> None:
    bars = _linear_move_bars(61)
    result = floors_from_bars(bars, ticker=TICKER, as_of=bars[-1].ts)
    assert result is not None
    assert abs(result.move_floor_idr - EXPECTED_MOVE_FLOOR_60) < Decimal("0.0001")
    assert result.volume_floor_shares == EXPECTED_VOLUME_FLOOR_60
    assert result.percentile == FLOOR_PERCENTILE
    assert result.sample_rows == 60


def test_floors_from_bars_below_min_sample_returns_none() -> None:
    # 59 bars -> 58 moves, below MIN_FLOOR_SAMPLE_ROWS (60).
    bars = _linear_move_bars(59)
    assert MIN_FLOOR_SAMPLE_ROWS == 60
    assert floors_from_bars(bars, ticker=TICKER, as_of=bars[-1].ts) is None


def test_floors_from_bars_at_min_sample_returns_floors() -> None:
    # 61 bars -> 60 moves, exactly at MIN_FLOOR_SAMPLE_ROWS.
    bars = _linear_move_bars(61)
    result = floors_from_bars(bars, ticker=TICKER, as_of=bars[-1].ts)
    assert result is not None
    assert result.sample_rows == 60


def test_floors_from_bars_as_of_excludes_later_bars() -> None:
    # 70 bars total, but as_of pinned to the 61st bar (index 60) -- must reproduce the exact
    # 61-bar result above, ignoring the 9 later bars entirely (no lookahead).
    bars = _linear_move_bars(70)
    result = floors_from_bars(bars, ticker=TICKER, as_of=bars[60].ts)
    assert result is not None
    assert result.sample_rows == 60
    assert abs(result.move_floor_idr - EXPECTED_MOVE_FLOOR_60) < Decimal("0.0001")
    assert result.volume_floor_shares == EXPECTED_VOLUME_FLOOR_60


def test_floors_from_bars_sample_rows_is_move_count_not_bar_count() -> None:
    bars = _linear_move_bars(65)
    result = floors_from_bars(bars, ticker=TICKER, as_of=bars[-1].ts)
    assert result is not None
    assert result.sample_rows == 64  # 65 bars, 64 moves
    assert result.sample_rows != len(bars)


def test_floors_from_bars_uses_adjusted_series_not_a_raw_discontinuity() -> None:
    # D-01/D-02: floors_from_bars only ever receives AdjustedBar objects -- there is no raw
    # `ohlcv.close` in this function's signature at all. This test builds the bars exactly as
    # they would look AFTER a 1:5 split has been correctly adjusted (a smooth, continuous
    # 1000 -> 1000+sum(1..60) ramp straight through where the split's ex-date would fall,
    # bar index 30) and asserts the floor matches the plain continuous-series percentile
    # (EXPECTED_MOVE_FLOOR_60) exactly -- proving no artificial 4x-5x jump leaks into the
    # sample the way it would if this function were ever handed raw, unadjusted closes.
    bars = _linear_move_bars(61)
    result = floors_from_bars(bars, ticker=TICKER, as_of=bars[-1].ts)
    assert result is not None
    assert abs(result.move_floor_idr - EXPECTED_MOVE_FLOOR_60) < Decimal("0.0001")


def test_floors_from_bars_ts_gap_counts_only_actual_row_to_row_moves() -> None:
    # A 10-calendar-day gap (a suspension) between bar index 29 and 30 -- the bars list is
    # still 61 elements with 60 row-to-row moves; the gap changes ts spacing, not sample count.
    bars = _linear_move_bars(61)
    gapped = list(bars)
    gapped[30:] = [
        AdjustedBar(
            ts=bar.ts + dt.timedelta(days=10),
            open=bar.open,
            high=bar.high,
            low=bar.low,
            close=bar.close,
            volume=bar.volume,
            value=bar.value,
            adj_factor=bar.adj_factor,
        )
        for bar in bars[30:]
    ]
    result = floors_from_bars(gapped, ticker=TICKER, as_of=gapped[-1].ts)
    assert result is not None
    assert result.sample_rows == 60  # still exactly 60 moves, gap or not
    # The move AT the gap is still just |close[30] - close[29]| = 30 IDR, per _linear_move_bars.
    assert abs(gapped[30].close - gapped[29].close) == Decimal("30")
    assert abs(result.move_floor_idr - EXPECTED_MOVE_FLOOR_60) < Decimal("0.0001")


def test_floors_returns_none_type_not_zero_floor() -> None:
    bars = _linear_move_bars(2)
    result = floors_from_bars(bars, ticker=TICKER, as_of=bars[-1].ts)
    assert result is None  # never a Floors with a floor of 0


# ---------------------------------------------------------------------------
# Integration: compute_floors / floors_series against a live Postgres
# ---------------------------------------------------------------------------


def _seed_ohlcv(
    conn: psycopg.Connection[Any], *, ticker: str, rows: list[tuple[dt.date, Decimal]]
) -> None:
    from engine.etl import db

    payload = [
        {
            "ticker": ticker,
            "ts": ts,
            "open": close,
            "high": close,
            "low": close,
            "close": close,
            "volume": 1_000_000 + i * 1_000,
            "value": 1_000_000_000,
            "adj_factor": Decimal("1.00000000"),
            "source": "TEST",
            "as_of": ts,
        }
        for i, (ts, close) in enumerate(rows)
    ]
    db.upsert_many(
        conn,
        table="ohlcv",
        columns=(
            "ticker", "ts", "open", "high", "low", "close", "volume", "value", "adj_factor",
            "source", "as_of",
        ),
        conflict_key=("ticker", "ts"),
        rows=payload,
    )


@pytest.mark.integration
def test_floors_against_live_history(pg_conn: psycopg.Connection[Any]) -> None:
    dates = [dt.date(2024, 1, 1) + dt.timedelta(days=i) for i in range(120)]
    rows = [(ts, Decimal("100.0000") + Decimal(i)) for i, ts in enumerate(dates)]
    _seed_ohlcv(pg_conn, ticker=TICKER, rows=rows)
    end = dates[-1]

    via_shell = compute_floors(pg_conn, ticker=TICKER, as_of=end)

    bars = adjusted_bars(pg_conn, ticker=TICKER, start=dates[0], end=end)
    via_pure = floors_from_bars(bars, ticker=TICKER, as_of=end)

    assert via_shell is not None
    assert via_shell == via_pure


@pytest.mark.integration
def test_floors_series_expanding_window_agrees_with_single_date_path(
    pg_conn: psycopg.Connection[Any],
) -> None:
    dates = [dt.date(2024, 1, 1) + dt.timedelta(days=i) for i in range(120)]
    rows = [(ts, Decimal("100.0000") + Decimal(i)) for i, ts in enumerate(dates)]
    _seed_ohlcv(pg_conn, ticker=TICKER, rows=rows)

    # dates[60] is the first date with exactly 60 moves (61 bars) -- every date in
    # [dates[60], dates[119]] is individually floor-computable.
    start, end = dates[60], dates[-1]
    series = floors_series(pg_conn, ticker=TICKER, start=start, end=end)

    assert len(series) == 60
    assert set(series) == {dates[i] for i in range(60, 120)}

    via_single_date = compute_floors(pg_conn, ticker=TICKER, as_of=end)
    assert series[end] == via_single_date


@pytest.mark.integration
def test_floors_series_empty_before_min_sample_reached(
    pg_conn: psycopg.Connection[Any],
) -> None:
    dates = [dt.date(2024, 1, 1) + dt.timedelta(days=i) for i in range(30)]
    rows = [(ts, Decimal("100.0000") + Decimal(i)) for i, ts in enumerate(dates)]
    _seed_ohlcv(pg_conn, ticker=TICKER, rows=rows)

    series = floors_series(pg_conn, ticker=TICKER, start=dates[0], end=dates[-1])
    assert series == {}  # only 29 possible moves at most, below MIN_FLOOR_SAMPLE_ROWS


def test_floors_dataclass_is_frozen() -> None:
    f = Floors(
        ticker=TICKER,
        as_of=dt.date(2026, 8, 17),
        move_floor_idr=Decimal("100"),
        volume_floor_shares=1_000_000,
        sample_rows=60,
        percentile=FLOOR_PERCENTILE,
    )
    with pytest.raises(Exception):  # noqa: B017 -- FrozenInstanceError, dataclasses-internal
        f.ticker = "OTHR"  # type: ignore[misc]
