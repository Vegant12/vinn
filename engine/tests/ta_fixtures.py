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
from typing import Any, cast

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
