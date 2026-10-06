"""TA-01 tests: confirmed-date pivots, D-02 (fixed k) and D-03 (formation_date source scan)."""
from __future__ import annotations

import datetime as dt
import inspect
import re
from decimal import Decimal
from pathlib import Path

import numpy as np
import pytest

from engine.compute.indicators import FRACTAL_K, fractal_pivots
from engine.compute.version import TA_ENGINE_VER
from engine.ta import pivots
from engine.ta.pivots import confirmed_as_of, detect_pivots, pivot_rows, pivots_from_bars
from engine.ta.timeframes import period_close_date, period_key, to_timeframe
from engine.ta.types import TA_PIVOT_COLUMNS, Pivot, Timeframe, TimeframeBar
from engine.tests.ta_fixtures import load_replay_bars, load_replay_trading_days

D = dt.date.fromisoformat
AS_OF = D("2026-07-31")
TICKERS = ("BBCA", "BBRI", "CBDK")


def _tf_bar(ts: str, high: int, low: int) -> TimeframeBar:
    d = D(ts)
    return TimeframeBar(
        timeframe="daily", first_ts=d, ts=d, closed_on=d,
        open=Decimal(low), high=Decimal(high), low=Decimal(low), close=Decimal(low),
        volume=1, value=1, bar_count=1,
    )


def _series(dates: list[str], highs: list[int], lows: list[int]) -> list[TimeframeBar]:
    return [_tf_bar(d, h, lo) for d, h, lo in zip(dates, highs, lows, strict=True)]


KA_DATES = ["2024-01-01", "2024-01-02", "2024-01-03", "2024-01-04",
            "2024-01-05", "2024-01-08", "2024-01-09", "2024-01-10"]


def _known() -> list[Pivot]:
    return detect_pivots(_series(KA_DATES, [10, 11, 15, 11, 10, 12, 10, 9],
                                 [5, 4, 3, 4, 5, 2, 6, 7]))


def test_known_answer() -> None:
    assert _known() == [
        Pivot("daily", "high", D("2024-01-03"), D("2024-01-05"), Decimal(15)),
        Pivot("daily", "low", D("2024-01-03"), D("2024-01-05"), Decimal(3)),
        Pivot("daily", "high", D("2024-01-08"), D("2024-01-10"), Decimal(12)),
        Pivot("daily", "low", D("2024-01-08"), D("2024-01-10"), Decimal(2)),
    ]


def test_confirmed_as_of_known() -> None:
    p = _known()
    assert confirmed_as_of(p, D("2024-01-04")) == []
    assert confirmed_as_of(p, D("2024-01-05")) == p[:2]
    assert confirmed_as_of(p, D("2024-01-09")) == p[:2]
    assert confirmed_as_of(p, D("2024-01-10")) == p


def test_ties_are_not_pivots() -> None:
    dates = [f"2024-01-0{i}" for i in range(1, 8)]
    out = detect_pivots(_series(dates, [10, 11, 15, 15, 10, 9, 8], [5, 5, 5, 5, 5, 5, 5]))
    assert [p for p in out if p.kind == "high"] == []


def test_too_few_bars() -> None:
    assert detect_pivots(_series(KA_DATES[:4], [1, 2, 3, 2], [1, 1, 1, 1])) == []
    assert detect_pivots([]) == []


def test_suspension_gap_counts_own_bars() -> None:
    out = detect_pivots(_series(
        ["2024-01-01", "2024-01-02", "2024-01-03", "2024-01-15", "2024-01-16"],
        [1, 2, 5, 2, 1], [0, 0, 0, 0, 0]))
    highs = [p for p in out if p.kind == "high"]
    assert highs == [Pivot("daily", "high", D("2024-01-03"), D("2024-01-16"), Decimal(5))]


def test_invalid_input_raises() -> None:
    mixed = _series(KA_DATES[:5], [1, 2, 3, 2, 1], [0] * 5)
    mixed[2] = TimeframeBar("weekly", D("2024-01-03"), D("2024-01-03"), D("2024-01-05"),
                            Decimal(0), Decimal(3), Decimal(0), Decimal(0), 1, 1, 1)
    with pytest.raises(ValueError):
        detect_pivots(mixed)
    dup = _series(["2024-01-01", "2024-01-02", "2024-01-02", "2024-01-03", "2024-01-04"],
                  [1, 2, 3, 2, 1], [0] * 5)
    with pytest.raises(ValueError):
        detect_pivots(dup)


def test_daily_matches_direct_fractal() -> None:
    bars = load_replay_bars("BBCA")
    days = load_replay_trading_days()
    got = pivots_from_bars(bars, timeframe="daily", as_of=AS_OF, trading_days=days)
    hi = np.array([float(b.high) for b in bars])
    lo = np.array([float(b.low) for b in bars])
    ph, pl = fractal_pivots(hi, lo)
    exp_h = {(bars[i].ts, bars[i].high) for i in np.flatnonzero(~np.isnan(ph)).tolist()}
    exp_l = {(bars[i].ts, bars[i].low) for i in np.flatnonzero(~np.isnan(pl)).tolist()}
    assert {(p.formation_date, p.price) for p in got if p.kind == "high"} == exp_h
    assert {(p.formation_date, p.price) for p in got if p.kind == "low"} == exp_l


@pytest.mark.parametrize("ticker", TICKERS)
@pytest.mark.parametrize("timeframe", ["weekly", "monthly"])
def test_higher_timeframe_confirmation(ticker: str, timeframe: Timeframe) -> None:
    bars = load_replay_bars(ticker)
    days = load_replay_trading_days()
    tf_bars = to_timeframe(bars, timeframe=timeframe, as_of=AS_OF, trading_days=days)
    got = pivots_from_bars(bars, timeframe=timeframe, as_of=AS_OF, trading_days=days)
    assert got
    pos = {b.ts: i for i, b in enumerate(tf_bars)}
    for p in got:
        i = pos[p.formation_date]
        assert p.confirmed_date > p.formation_date
        assert p.confirmed_date == tf_bars[i + 2].closed_on
        assert p.confirmed_date == period_close_date(
            period_key(tf_bars[i + 2].ts, timeframe), timeframe  # type: ignore[arg-type]
        )
        assert p.price == (tf_bars[i].high if p.kind == "high" else tf_bars[i].low)
        if timeframe == "weekly":
            assert p.confirmed_date.weekday() == 4


def test_as_of_filter_with_future_bars() -> None:
    bars = load_replay_bars("BBRI")
    days = load_replay_trading_days()
    early = D("2026-03-31")
    got = pivots_from_bars(bars, timeframe="daily", as_of=early, trading_days=days)
    assert got and all(p.confirmed_date <= early for p in got)


def test_pivot_rows() -> None:
    p = _known()
    rows = pivot_rows("BBCA", p, computed_as_of=D("2024-01-10"))
    assert len(rows) == 4
    for r in rows:
        assert set(r) == set(TA_PIVOT_COLUMNS)
        assert r["ta_engine_ver"] == TA_ENGINE_VER
        assert r["source"] == "COMPUTED"
        assert r["computed_as_of"] == D("2024-01-10")
        assert r["ticker"] == "BBCA"
        assert isinstance(r["price"], Decimal)


def test_k_fixed_and_no_reimplementation() -> None:
    assert FRACTAL_K == 2
    assert list(inspect.signature(detect_pivots).parameters) == ["bars"]
    assert "k" not in inspect.signature(pivots_from_bars).parameters
    src = inspect.getsource(pivots)
    assert "fractal_pivots(" in src
    assert "range(" not in src


# --- D-03 source scan -------------------------------------------------------------------------

REPO_ROOT = Path(__file__).resolve().parents[2]
SCAN_ROOTS = ("engine", "mcp_servers", "scripts")
EXCLUDED_PREFIXES = ("engine/tests/",)
# D-03. Extending either allowlist is a reviewed decision: a Phase 21+ module that needs
# formation_date for NON-as-of purposes (e.g. labelling swing order) is added here with a comment
# saying why. As-of logic never qualifies -- it goes through engine.ta.store.pivots_as_of.
FORMATION_DATE_ALLOWLIST = frozenset({"engine/ta/types.py", "engine/ta/pivots.py", "engine/ta/store.py"})  # noqa: E501
TA_PIVOTS_TABLE_ALLOWLIST = frozenset({"engine/ta/store.py"})
_TABLE_RE = re.compile(r"\b(FROM|JOIN|INTO|UPDATE)\s+ta_pivots\b", re.IGNORECASE)
_FORMATION_RE = re.compile(r"\bformation_date\b")


def _offenders(root: Path, pattern: re.Pattern[str], allow: frozenset[str]) -> list[str]:
    found: list[str] = []
    for top in SCAN_ROOTS:
        base = root / top
        if not base.is_dir():
            continue
        for path in sorted(base.rglob("*.py")):
            rel = path.relative_to(root).as_posix()
            if rel.startswith(EXCLUDED_PREFIXES) or rel in allow:
                continue
            if pattern.search(path.read_text(encoding="utf-8")):
                found.append(rel)
    return found


def test_formation_date_only_in_allowlist() -> None:
    bad = _offenders(REPO_ROOT, _FORMATION_RE, FORMATION_DATE_ALLOWLIST)
    assert bad == [], f"D-03: formation_date used outside allowlist: {bad}"


def test_ta_pivots_table_read_only_in_store() -> None:
    bad = _offenders(REPO_ROOT, _TABLE_RE, TA_PIVOTS_TABLE_ALLOWLIST)
    assert bad == [], f"D-03: ta_pivots queried outside engine/ta/store.py: {bad}"


def test_scanner_flags_an_offender(tmp_path: Path) -> None:
    text = "x.formation_date <= as_of\n"
    for rel in ("engine/foo.py", "engine/ta/store.py", "engine/tests/test_x.py"):
        f = tmp_path / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text, encoding="utf-8")
    got = _offenders(tmp_path, _FORMATION_RE, FORMATION_DATE_ALLOWLIST)
    assert got == ["engine/foo.py"], "D-03 scanner must flag exactly engine/foo.py"


def test_confirmed_as_of_keys_off_confirmed_date() -> None:
    src = inspect.getsource(pivots.confirmed_as_of)
    assert "confirmed_date" in src
    assert "formation_date" not in src
