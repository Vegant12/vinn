"""Hermetic loaders for the committed REAL fixtures used by the TA tests (plans 20-03+).

Raw fixture rows are routed through the real `engine.compute.adjust.adjusted_bars` via a stub
connection, so the adjustment arithmetic under test is never reimplemented here.
"""
from __future__ import annotations

import datetime as dt
import json
from collections.abc import Mapping, Sequence
from decimal import Decimal
from pathlib import Path
from typing import Any, Final, cast

from engine.compute import adjust
from engine.compute.adjust import AdjustedBar

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"
REPLAY_DIR = FIXTURES_DIR / "trigger_replay"
TA_FIXTURES_DIR = FIXTURES_DIR / "ta"
BBCA_2022_2023_FIXTURE = FIXTURES_DIR / "indicators_bbca_2024_01.json"

RawRow = tuple[dt.date, Decimal, Decimal, Decimal, Decimal, int, int, Decimal]

DEEP_COLUMNS = ["ts", "open", "high", "low", "close", "volume", "value", "adj_factor"]


class _Result:
    def __init__(self, rows: list[RawRow]) -> None:
        self._rows = rows

    def fetchall(self) -> list[RawRow]:
        return self._rows


class _FixtureConn:
    def __init__(self, rows: Sequence[RawRow]) -> None:
        self._rows = list(rows)

    def execute(self, query: str, params: Mapping[str, object]) -> _Result:
        assert "FROM ohlcv" in query, query
        start = cast(dt.date, params["start"])
        end = cast(dt.date, params["end"])
        return _Result([r for r in self._rows if start <= r[0] <= end])


def bars_from_raw_rows(rows: Sequence[RawRow], *, ticker: str = "TEST") -> list[AdjustedBar]:
    # The REAL adjustment code runs; never reimplement the factor arithmetic here.
    if not rows:
        return []
    return adjust.adjusted_bars(
        cast(Any, _FixtureConn(rows)), ticker=ticker, start=rows[0][0], end=rows[-1][0]
    )


def load_replay_bars(ticker: str) -> list[AdjustedBar]:
    with (REPLAY_DIR / f"ohlcv_{ticker}.json").open(encoding="utf-8") as fh:
        payload = json.load(fh)
    idx = {name: i for i, name in enumerate(payload["columns"])}
    rows: list[RawRow] = []
    for r in payload["rows"]:
        rows.append(
            (
                dt.date.fromisoformat(r[idx["ts"]]),
                Decimal(str(r[idx["open"]])),
                Decimal(str(r[idx["high"]])),
                Decimal(str(r[idx["low"]])),
                Decimal(str(r[idx["close"]])),
                int(r[idx["volume"]]),
                int(r[idx["value"]]),
                Decimal(str(r[idx["adj_factor"]])),
            )
        )
    return bars_from_raw_rows(rows, ticker=ticker)


def load_replay_trading_days() -> list[dt.date]:
    with (REPLAY_DIR / "index_daily.json").open(encoding="utf-8") as fh:
        payload = json.load(fh)
    idx = {name: i for i, name in enumerate(payload["columns"])}
    return sorted(
        dt.date.fromisoformat(r[idx["ts"]])
        for r in payload["rows"]
        if r[idx["index_code"]] == "COMPOSITE"
    )


def load_bbca_2022_2023() -> tuple[list[AdjustedBar], list[dt.date]]:
    with BBCA_2022_2023_FIXTURE.open(encoding="utf-8") as fh:
        payload = json.load(fh)
    bars = [
        AdjustedBar(
            ts=dt.date.fromisoformat(b["ts"]),
            open=Decimal(b["open"]),
            high=Decimal(b["high"]),
            low=Decimal(b["low"]),
            close=Decimal(b["close"]),
            volume=b["volume"],
            value=b["value"],
            adj_factor=Decimal(b["adj_factor"]),
        )
        for b in payload["bars"]
    ]
    return bars, [dt.date.fromisoformat(d) for d in payload["trading_days"]]


def deep_fixture_paths() -> list[Path]:
    return sorted(TA_FIXTURES_DIR.glob("*_5y.json"))


def load_deep_fixture(path: Path) -> tuple[str, list[AdjustedBar], list[dt.date]]:
    with path.open(encoding="utf-8") as fh:
        payload = json.load(fh)
    assert payload["columns"] == DEEP_COLUMNS
    rows: list[RawRow] = [
        (
            dt.date.fromisoformat(r[0]),
            Decimal(r[1]),
            Decimal(r[2]),
            Decimal(r[3]),
            Decimal(r[4]),
            int(r[5]),
            int(r[6]),
            Decimal(r[7]),
        )
        for r in payload["rows"]
    ]
    ticker = str(payload["ticker"])
    bars = bars_from_raw_rows(rows, ticker=ticker)
    trading_days = [dt.date.fromisoformat(d) for d in payload["trading_days"]]
    return ticker, bars, trading_days


def iso_week_days(days: Sequence[dt.date], label: str) -> list[dt.date]:
    year_s, week_s = label.split("-W")
    year, week = int(year_s), int(week_s)
    return [d for d in days if d.isocalendar()[:2] == (year, week)]


def has_internal_gap(days: Sequence[dt.date]) -> bool:
    by_week: dict[tuple[int, int], list[dt.date]] = {}
    for d in sorted(days):
        by_week.setdefault(d.isocalendar()[:2], []).append(d)
    for wk in by_week.values():
        for a, b in zip(wk, wk[1:], strict=False):
            if (b - a).days > 1:
                return True
    return False


# ---------------------------------------------------------------------------------------------
# Synthetic builders (Phase 21). These construct already-adjusted bars directly with
# adj_factor == 1, so routing them through adjust.adjusted_bars would add nothing.
# Decimal-exact and deterministic; each returns (bars, trading_days) with trading_days == the
# bar dates.
# ---------------------------------------------------------------------------------------------

Num = int | str | Decimal
_PX_Q = Decimal("0.0001")
_DEFAULT_START = dt.date(2024, 1, 1)


def weekday_calendar(start: dt.date, n: int) -> list[dt.date]:
    days: list[dt.date] = []
    d = start
    while len(days) < n:
        if d.weekday() < 5:
            days.append(d)
        d += dt.timedelta(days=1)
    return days


def synthetic_bars(
    highs: Sequence[Num],
    lows: Sequence[Num],
    *,
    closes: Sequence[Num] | None = None,
    opens: Sequence[Num] | None = None,
    volumes: Sequence[int] | None = None,
    start: dt.date = _DEFAULT_START,
) -> tuple[list[AdjustedBar], list[dt.date]]:
    n = len(highs)
    if len(lows) != n:
        raise ValueError("highs and lows must have equal length")
    for name, seq in (("closes", closes), ("opens", opens), ("volumes", volumes)):
        if seq is not None and len(seq) != n:
            raise ValueError(f"{name} length must equal highs length")
    days = weekday_calendar(start, n)
    bars: list[AdjustedBar] = []
    for i, ts in enumerate(days):
        high, low = Decimal(highs[i]), Decimal(lows[i])
        if high < low:
            raise ValueError(f"bar {i}: high {high} < low {low}")
        close = Decimal(closes[i]) if closes is not None else (high + low) / 2
        if not low <= close <= high:
            raise ValueError(f"bar {i}: close {close} outside [{low}, {high}]")
        open_ = Decimal(opens[i]) if opens is not None else close
        volume = volumes[i] if volumes is not None else 1000
        bars.append(
            AdjustedBar(
                ts=ts, open=open_, high=high, low=low, close=close,
                volume=volume, value=volume * int(close), adj_factor=Decimal(1),
            )
        )
    return bars, days


def zigzag_bars(
    points: Sequence[Num],
    *,
    leg_bars: int = 4,
    volumes: Sequence[int] | None = None,
    start: dt.date = _DEFAULT_START,
) -> tuple[list[AdjustedBar], list[dt.date]]:
    """Close path piecewise-linear through points, leg_bars bars per leg.

    high = close + 1, low = close - 1. Points must alternate direction so every turning point
    is a strict k=2 fractal.
    """
    pts = [Decimal(p) for p in points]
    if len(pts) < 2 or leg_bars < 1:
        raise ValueError("need >= 2 points and leg_bars >= 1")
    dirs = [(b > a) - (b < a) for a, b in zip(pts, pts[1:], strict=False)]
    if any(d == 0 for d in dirs) or any(a == b for a, b in zip(dirs, dirs[1:], strict=False)):
        raise ValueError("points must alternate direction")
    closes: list[Decimal] = [pts[0]]
    for a, b in zip(pts, pts[1:], strict=False):
        for j in range(1, leg_bars + 1):
            closes.append((a + (b - a) * j / leg_bars).quantize(_PX_Q))
    return synthetic_bars(
        [c + 1 for c in closes], [c - 1 for c in closes],
        closes=closes, volumes=volumes, start=start,
    )


def flat_bars(
    n: int, *, price: Num = 100, volume: int = 0, start: dt.date = _DEFAULT_START
) -> tuple[list[AdjustedBar], list[dt.date]]:
    return synthetic_bars(
        [price] * n, [price] * n, volumes=[volume] * n, start=start
    )


def staircase_bars(
    *,
    steps: int,
    step: Decimal,
    bars_per_step: int,
    base: Decimal = Decimal(100),
    start: dt.date = _DEFAULT_START,
) -> tuple[list[AdjustedBar], list[dt.date]]:
    closes = [base + step * (i // bars_per_step) for i in range(steps * bars_per_step)]
    return synthetic_bars(
        [c + 1 for c in closes], [c - 1 for c in closes], closes=closes, start=start
    )


# ---------------------------------------------------------------------------------------------
# Phase 22 -- Tier 2 builders (chart-pattern geometry). Same conventions as above.
# ---------------------------------------------------------------------------------------------

WARMUP_BARS: Final = 20  # ATR14 needs 14 bars; a first leg this long warms it before the first turn


def turn_indices(legs: Sequence[int]) -> list[int]:
    """Bar index of each point of a path_bars path: [0, legs[0], legs[0]+legs[1], ...]."""
    out = [0]
    for leg in legs:
        out.append(out[-1] + leg)
    return out


def path_bars(
    points: Sequence[Num],
    legs: Sequence[int],
    *,
    spread: Num = 1,
    volumes: Sequence[int] | None = None,
    start: dt.date = _DEFAULT_START,
) -> tuple[list[AdjustedBar], list[dt.date]]:
    """Close path piecewise-linear through points with legs[i] bars from points[i] to points[i+1].

    Unlike zigzag_bars, consecutive legs may move the same way (no turning point at that joint).
    Every leg has >= 2 bars, so every direction change is a strict k=2 fractal: a high at a local
    maximum, a low at a local minimum, none at the first or last bar. high = close + spread,
    low = close - spread. Decimal-exact (quantized to 0.0001) and deterministic.
    """
    pts = [Decimal(p) for p in points]
    sp = Decimal(spread)
    if len(pts) < 2:
        raise ValueError("need at least 2 points")
    if len(legs) != len(pts) - 1:
        raise ValueError("len(legs) must equal len(points) - 1")
    if any(leg < 2 for leg in legs):
        raise ValueError("every leg needs at least 2 bars")
    if any(a == b for a, b in zip(pts, pts[1:], strict=False)):
        raise ValueError("consecutive points must differ")
    if sp <= 0:
        raise ValueError("spread must be positive")
    closes: list[Decimal] = [pts[0]]
    for (a, b), leg in zip(zip(pts, pts[1:], strict=False), legs, strict=True):
        for j in range(1, leg + 1):
            closes.append((a + (b - a) * j / leg).quantize(_PX_Q))
    if any(c - sp <= 0 for c in closes):
        raise ValueError("path produces a non-positive low")
    return synthetic_bars(
        [c + sp for c in closes], [c - sp for c in closes],
        closes=closes, volumes=volumes, start=start,
    )


def mirror_points(points: Sequence[Num], *, axis: Num) -> list[Decimal]:
    """Reflect a path about axis (2 * axis - p): a top-shaped path becomes the matching bottom."""
    ax = Decimal(axis)
    return [2 * ax - Decimal(p) for p in points]


def spike_volumes(n: int, *, at: Sequence[int], base: int = 1000, spike: int = 5000) -> list[int]:
    """Volume series of n bars: `spike` at the given indices, `base` elsewhere (vol_ratio)."""
    idx = set(at)
    return [spike if i in idx else base for i in range(n)]
