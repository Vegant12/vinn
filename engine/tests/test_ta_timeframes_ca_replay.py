"""engine/tests/test_ta_timeframes_ca_replay.py -- Phase 20 TA-06 / Pitfall 8.

Extends the IND-05 corporate-action replay gate (test_ca_replay.py) to weekly and monthly
bars: a weekly/monthly bar spanning a rights-issue ex-date must sit on the adjusted basis, not
show PANI's mechanical -89% weekly "crash".

Factor injection: the hermetic tests apply RIGHTS_FIXTURES' gate-verified factor to rows before
the ex-date and route the rows through the REAL adjust.adjusted_bars via
ta_fixtures.bars_from_raw_rows. test_hermetic_timeframes_match_real_pipeline (integration)
proves this equals the full seed -> write_adj_factors -> adjusted_bars pipeline.

Discriminating power, stated honestly: BBRI's dilution is mild (factor 0.9756), so its
UNADJUSTED weekly return also clears the floor. PANI is the fixture that distinguishes a working
adjustment from a missing one.
"""
from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import psycopg
import pytest

from engine.compute import adjust
from engine.compute.adjust import AdjustedBar
from engine.ta.timeframes import to_timeframe
from engine.ta.types import Timeframe, TimeframeBar
from engine.tests.ta_fixtures import RawRow, bars_from_raw_rows
from engine.tests.test_ca_replay import RIGHTS_FIXTURES, _load_fixture, _seed

# A genuine weekly/monthly move on IDX does not erase half a stock's value via one corporate action;
# PANI's missing-adjustment weekly step is -89.38% and monthly -86.00%, while the largest-magnitude
# adjusted ex-period move across both fixtures is +97.12% (PANI monthly, a real rally) and the most
# negative is -1.41% (BBRI weekly). -50% sits far from both sides.
CRASH_FLOOR = Decimal("-0.50")
RETURN_TOLERANCE = Decimal("0.0005")

PANI = ("pani_2022_08_09", dt.date(2022, 8, 9), Decimal("0.07104660"))
BBRI = ("bbri_2021_09_08", dt.date(2021, 9, 8), Decimal("0.97559867"))

ONE = Decimal("1.00000000")


def _raw_rows(
    fixture: dict[str, Any], ex_date: dt.date, factor: Decimal, *, adjusted: bool
) -> list[RawRow]:
    rows: list[RawRow] = []
    for r in fixture["ohlcv"]:
        ts = dt.date.fromisoformat(r["ts"])
        f = factor if (adjusted and ts < ex_date) else ONE
        rows.append(
            (
                ts,
                Decimal(str(r["open"])),
                Decimal(str(r["high"])),
                Decimal(str(r["low"])),
                Decimal(str(r["close"])),
                int(r["volume"]),
                int(r["value"]),
                f,
            )
        )
    return rows


def _bars(
    stem: str, ex_date: dt.date, factor: Decimal, *, adjusted: bool
) -> list[AdjustedBar]:
    fixture = _load_fixture(stem)
    return bars_from_raw_rows(
        _raw_rows(fixture, ex_date, factor, adjusted=adjusted), ticker=fixture["ticker"]
    )


def _tf(bars: list[AdjustedBar], timeframe: Timeframe) -> list[TimeframeBar]:
    return to_timeframe(
        bars, timeframe=timeframe, as_of=bars[-1].ts, trading_days=[b.ts for b in bars]
    )


def _ex_period_return(tf_bars: list[TimeframeBar], ex_date: dt.date) -> Decimal | None:
    for i, bar in enumerate(tf_bars):
        if bar.first_ts <= ex_date <= bar.ts:
            if i == 0:
                return None
            return bar.close / tf_bars[i - 1].close - Decimal(1)
    raise AssertionError(f"no bar contains {ex_date}")


def _near(actual: Decimal | None, expected: str) -> bool:
    assert actual is not None
    return abs(actual - Decimal(expected)) <= RETURN_TOLERANCE


@pytest.mark.parametrize("timeframe", ["weekly", "monthly"])
@pytest.mark.parametrize("stem,ticker,ex_date,expected_factor,expected_baseline", RIGHTS_FIXTURES)
def test_timeframe_value_is_raw_sum(
    stem: str,
    ticker: str,
    ex_date: dt.date,
    expected_factor: Decimal,
    expected_baseline: str,
    timeframe: Timeframe,
) -> None:
    fixture = _load_fixture(stem)
    tf_bars = _tf(_bars(stem, ex_date, expected_factor, adjusted=True), timeframe)
    assert tf_bars
    raw_by_ts = {dt.date.fromisoformat(r["ts"]): int(r["value"]) for r in fixture["ohlcv"]}
    lo, hi = tf_bars[0].first_ts, tf_bars[-1].ts
    expected = sum(v for ts, v in raw_by_ts.items() if lo <= ts <= hi)
    assert sum(b.value for b in tf_bars) == expected


def test_adjusted_ex_period_has_no_crash() -> None:
    pani = _bars(PANI[0], PANI[1], PANI[2], adjusted=True)
    bbri = _bars(BBRI[0], BBRI[1], BBRI[2], adjusted=True)
    pw = _ex_period_return(_tf(pani, "weekly"), PANI[1])
    pm = _ex_period_return(_tf(pani, "monthly"), PANI[1])
    bw = _ex_period_return(_tf(bbri, "weekly"), BBRI[1])
    assert _near(pw, "0.4949")
    assert _near(pm, "0.9712")
    assert _near(bw, "-0.0141")
    for r in (pw, pm, bw):
        assert r is not None and r >= CRASH_FLOOR


def test_bbri_monthly_ex_period_has_no_prior_month() -> None:
    bbri = _bars(BBRI[0], BBRI[1], BBRI[2], adjusted=True)
    monthly = _tf(bbri, "monthly")
    assert monthly[0].first_ts == dt.date(2021, 9, 1)
    assert _ex_period_return(monthly, BBRI[1]) is None


def test_negative_control_unadjusted_pani_crashes() -> None:
    raw = _bars(PANI[0], PANI[1], PANI[2], adjusted=False)
    w = _ex_period_return(_tf(raw, "weekly"), PANI[1])
    m = _ex_period_return(_tf(raw, "monthly"), PANI[1])
    assert _near(w, "-0.8938")
    assert _near(m, "-0.8600")
    assert w is not None and w < CRASH_FLOOR
    assert m is not None and m < CRASH_FLOOR


def test_bbri_alone_would_not_catch_a_missing_adjustment() -> None:
    raw = _bars(BBRI[0], BBRI[1], BBRI[2], adjusted=False)
    w = _ex_period_return(_tf(raw, "weekly"), BBRI[1])
    assert _near(w, "-0.0382")
    assert w is not None and w >= CRASH_FLOOR


def test_factor_change_is_local() -> None:
    stem, ex_date, factor = PANI
    fixture = _load_fixture(stem)
    rows = _raw_rows(fixture, ex_date, factor, adjusted=True)
    target = dt.date(2022, 3, 15)
    changed = [(*r[:7], r[7] * 2) if r[0] == target else r for r in rows]
    assert changed != rows
    base = bars_from_raw_rows(rows, ticker="PANI")
    alt = bars_from_raw_rows(changed, ticker="PANI")
    for timeframe in ("weekly", "monthly"):
        a = _tf(base, timeframe)
        b = _tf(alt, timeframe)
        assert len(a) == len(b)
        diffs = [x for x, y in zip(a, b, strict=True) if x != y]
        assert len(diffs) == 1
        assert diffs[0].first_ts <= target <= diffs[0].ts


@pytest.mark.integration
@pytest.mark.parametrize("stem,ticker,ex_date,expected_factor,expected_baseline", RIGHTS_FIXTURES)
def test_hermetic_timeframes_match_real_pipeline(
    pg_conn: psycopg.Connection[Any],
    stem: str,
    ticker: str,
    ex_date: dt.date,
    expected_factor: Decimal,
    expected_baseline: str,
) -> None:
    fixture = _load_fixture(stem)
    _seed(pg_conn, fixture)
    tss = [dt.date.fromisoformat(r["ts"]) for r in fixture["ohlcv"]]
    pipeline = adjust.adjusted_bars(pg_conn, ticker=ticker, start=tss[0], end=tss[-1])
    hermetic = _bars(stem, ex_date, expected_factor, adjusted=True)
    assert pipeline == hermetic
    for timeframe in ("weekly", "monthly"):
        assert _tf(pipeline, timeframe) == _tf(hermetic, timeframe)
