"""TA-06 tests: oracle pins, loaders, and (Task 2) closed-only weekly/monthly aggregation."""
from __future__ import annotations

import datetime as dt
import json
from decimal import Decimal
from pathlib import Path

import pytest

from engine.tests.ta_fixtures import (
    bars_from_raw_rows,
    deep_fixture_paths,
    has_internal_gap,
    iso_week_days,
    load_bbca_2022_2023,
    load_deep_fixture,
    load_replay_bars,
    load_replay_trading_days,
)

D = dt.date.fromisoformat


def test_load_replay_bars_bbca() -> None:
    bars = load_replay_bars("BBCA")
    assert len(bars) == 252
    assert bars[0].ts == D("2025-07-15")
    assert bars[0].high == Decimal("8600.0000")
    assert bars[-1].ts == D("2026-07-31")
    assert all(b.adj_factor == Decimal("1") for b in bars)


def test_replay_trading_days_match_ticker_days() -> None:
    days = load_replay_trading_days()
    assert len(days) == 252
    assert days == sorted(days)
    assert days[0] == D("2025-07-15") and days[-1] == D("2026-07-31")
    for t in ("BBCA", "BBRI", "CBDK"):
        assert [b.ts for b in load_replay_bars(t)] == days


def test_bars_from_raw_rows_runs_real_adjustment() -> None:
    row = (
        D("2024-01-02"), Decimal("100"), Decimal("110"), Decimal("90"), Decimal("105"),
        1000, 123456, Decimal("0.5"),
    )
    (bar,) = bars_from_raw_rows([row])
    assert (bar.open, bar.high, bar.low, bar.close) == (
        Decimal("50.0000"), Decimal("55.0000"), Decimal("45.0000"), Decimal("52.5000"),
    )
    assert bar.volume == 2000
    assert bar.value == 123456
    assert bars_from_raw_rows([]) == []


def test_load_bbca_2022_2023() -> None:
    bars, days = load_bbca_2022_2023()
    assert len(bars) == 522 and len(days) == 529


def test_deep_fixture_loader(tmp_path: Path) -> None:
    payload = {
        "ticker": "ZZZZ",
        "columns": ["ts", "open", "high", "low", "close", "volume", "value", "adj_factor"],
        "rows": [["2024-01-02", "100.0000", "110.0000", "90.0000", "105.0000", 1000, 5000,
                  "0.50000000"]],
        "trading_days": ["2024-01-02"],
    }
    p = tmp_path / "ZZZZ_5y.json"
    p.write_text(json.dumps(payload), encoding="utf-8")
    ticker, bars, days = load_deep_fixture(p)
    assert ticker == "ZZZZ"
    assert bars[0].open == Decimal("50.0000") and bars[0].volume == 2000
    assert days == [D("2024-01-02")]


def test_deep_fixture_paths_is_list() -> None:
    assert isinstance(deep_fixture_paths(), list)


@pytest.mark.parametrize(
    ("label", "expected"),
    [
        ("2025-W52", ["2025-12-22", "2025-12-23", "2025-12-24"]),
        ("2026-W01", ["2025-12-29", "2025-12-30", "2026-01-02"]),
        ("2026-W12", ["2026-03-16", "2026-03-17"]),
        ("2026-W13", ["2026-03-25", "2026-03-26", "2026-03-27"]),
        ("2026-W22", ["2026-05-25", "2026-05-26", "2026-05-29"]),
        ("2026-W25", ["2026-06-15", "2026-06-17", "2026-06-18", "2026-06-19"]),
    ],
)
def test_committed_oracle_pins_holiday_weeks(label: str, expected: list[str]) -> None:
    assert iso_week_days(load_replay_trading_days(), label) == [D(e) for e in expected]


def test_oracle_march_2026_and_december_2025() -> None:
    days = load_replay_trading_days()
    assert len([d for d in days if (d.year, d.month) == (2026, 3)]) == 17
    assert max(d for d in days if (d.year, d.month) == (2025, 12)) == D("2025-12-30")


def test_mid_week_holiday_weeks_have_internal_gap() -> None:
    days = load_replay_trading_days()
    for label in ("2026-W01", "2026-W22", "2026-W25"):
        assert has_internal_gap(iso_week_days(days, label)), label
    assert not has_internal_gap(iso_week_days(days, "2025-W52"))
