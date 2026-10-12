"""Phase 21 criterion 5: all Tier 1 output passes the Phase 20 walk-forward harness, end to end.

Hermetic: committed fixtures only, no database, no integration mark.
"""
from __future__ import annotations

import datetime as dt
import re
from collections.abc import Sequence
from dataclasses import dataclass
from functools import cache
from pathlib import Path

import pytest

import engine.ta.evidence as evidence_module
from engine.compute.adjust import AdjustedBar
from engine.ta.breakouts import detect_triggers
from engine.ta.evidence import compute_ta_evidence
from engine.ta.indicators import compute_tf_indicators
from engine.ta.levels import level_context
from engine.ta.pivots import confirmed_as_of, detect_pivots
from engine.ta.structure import StructureResult, analyze_structure
from engine.ta.timeframes import HigherTimeframe, period_close_date, period_key, to_timeframe
from engine.ta.types import (
    TIMEFRAMES,
    BreakoutTrigger,
    LabeledSwing,
    StructureEvent,
    Timeframe,
    TimeframeBar,
)
from engine.tests.ta_fixtures import (
    deep_fixture_paths,
    load_deep_fixture,
    load_replay_bars,
    load_replay_trading_days,
)
from engine.tests.walk_forward import (
    PerturbFn,
    WalkForwardViolation,
    assert_future_invariant,
    crash_future,
    decimate,
    spike_future,
    walk_forward_dates,
)

TICKERS = ("BBCA", "BBRI", "CBDK")
PERTURBS = (spike_future, crash_future)
REPLAY_STEP = 5
DEEP_STEP = 25
# Files that hold the DB-backed (integration) tests; every other Tier 1 test must run in CI.
INTEGRATION_ALLOWLIST = frozenset(
    {
        "test_ta_store.py",
        "test_ta_timeframes_ca_replay.py",
        "test_ta_evidence.py",
        "test_ta_evidence_check.py",
    }
)


@cache
def _replay(ticker: str) -> tuple[list[AdjustedBar], list[dt.date]]:
    return load_replay_bars(ticker), load_replay_trading_days()


@cache
def _deep(path: Path) -> tuple[str, list[AdjustedBar], list[dt.date]]:
    return load_deep_fixture(path)


@dataclass(frozen=True)
class _Full:
    swings: tuple[LabeledSwing, ...]
    events: tuple[StructureEvent, ...]
    triggers: tuple[BreakoutTrigger, ...]


def _build_full(
    bars: Sequence[AdjustedBar], days: Sequence[dt.date], tf: Timeframe
) -> _Full:
    last = bars[-1].ts
    dd = [d for d in days if d <= last]
    tf_bars = to_timeframe(bars, timeframe=tf, as_of=last, trading_days=dd)
    pv = confirmed_as_of(detect_pivots(tf_bars), last)
    ind = compute_tf_indicators(tf_bars, trading_days=dd)
    structure: StructureResult = analyze_structure(tf_bars, pv, ind.atr14)
    ctx = level_context(tf_bars, pv, ind)
    return _Full(
        structure.swings,
        structure.events,
        tuple(t for _, t in detect_triggers(ctx, structure)),
    )


_FULL_CACHE: dict[tuple[str, Timeframe], _Full] = {}


def _full_cached(
    name: str, bars: Sequence[AdjustedBar], days: Sequence[dt.date], tf: Timeframe
) -> _Full:
    key = (name, tf)
    if key not in _FULL_CACHE:
        _FULL_CACHE[key] = _build_full(bars, days, tf)
    return _FULL_CACHE[key]


def _cases() -> list[tuple[str, int]]:
    return [(t, REPLAY_STEP) for t in TICKERS] + [
        (p.stem, DEEP_STEP) for p in deep_fixture_paths()
    ]


def _load(name: str) -> tuple[list[AdjustedBar], list[dt.date]]:
    if name in TICKERS:
        return _replay(name)
    path = next(p for p in deep_fixture_paths() if p.stem == name)
    _, bars, days = _deep(path)
    return bars, days


def _ticker(name: str) -> str:
    return name if name in TICKERS else name.split("_")[0].upper()


@pytest.mark.parametrize("perturb", PERTURBS)
@pytest.mark.parametrize(("name", "step"), _cases())
def test_evidence_is_future_invariant(name: str, step: int, perturb: PerturbFn) -> None:
    bars, days = _load(name)
    ticker = _ticker(name)
    dates = decimate(walk_forward_dates(bars), step=step)
    assert len(dates) >= 10
    report = assert_future_invariant(
        lambda b, d, td: compute_ta_evidence(ticker, b, td, d),
        bars, days, dates, perturb=perturb,
    )
    assert report.dates_with_future == report.dates_checked - 1


@pytest.mark.parametrize(("name", "step"), _cases())
def test_capped_lists_equal_full_history_known_by_date(name: str, step: int) -> None:
    from engine.ta import params

    bars, days = _load(name)
    ticker = _ticker(name)
    dates = decimate(walk_forward_dates(bars), step=step)
    nonempty = 0
    for d in dates:
        tb = [b for b in bars if b.ts <= d]
        ev = compute_ta_evidence(ticker, tb, days, d)
        for tfe in ev.timeframes:
            full = _full_cached(name, bars, days, tfe.timeframe)
            swings = tuple(s for s in full.swings if s.confirmed_date <= d)
            events = tuple(e for e in full.events if e.broken_on <= d)
            trigs = [t for t in full.triggers if t.trigger_date <= d]
            assert tfe.swings == swings[-params.MAX_SWINGS_REPORTED:], (d, tfe.timeframe)
            assert tfe.structure_events == events[-params.MAX_STRUCTURE_EVENTS_REPORTED:], (
                d, tfe.timeframe,
            )
            assert [b.trigger for b in tfe.breakouts] == trigs[
                -params.MAX_BREAKOUTS_REPORTED:
            ], (d, tfe.timeframe)
            nonempty += bool(tfe.swings) + bool(tfe.structure_events) + bool(tfe.breakouts)
    assert nonempty > 0  # non-vacuity


def _higher(tf: Timeframe) -> HigherTimeframe:
    if tf == "weekly":
        return "weekly"
    if tf == "monthly":
        return "monthly"
    raise ValueError(tf)


def _leaky_to_timeframe(
    bars: Sequence[AdjustedBar],
    *,
    timeframe: Timeframe,
    as_of: dt.date,
    trading_days: Sequence[dt.date],
) -> list[TimeframeBar]:
    """Weekly/monthly as-of the period close taken from the (full oracle) last day; daily
    as-of the last bar in the series, which a poisoned tail pushes into the future."""
    if timeframe == "daily":
        eff = bars[-1].ts if bars else as_of
    elif trading_days:
        eff = period_close_date(period_key(max(trading_days), _higher(timeframe)),
                                _higher(timeframe))
    else:
        eff = as_of
    return to_timeframe(bars, timeframe=timeframe, as_of=eff, trading_days=trading_days)


def test_evidence_mutant_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    bars, days = _replay("BBCA")
    dates = decimate(walk_forward_dates(bars), step=REPLAY_STEP)

    def fn(
        b: Sequence[AdjustedBar], d: dt.date, td: Sequence[dt.date]
    ) -> object:
        return compute_ta_evidence("BBCA", b, td, d)

    # positive control on identical inputs
    assert_future_invariant(fn, bars, days, dates, perturb=spike_future)
    monkeypatch.setattr(evidence_module, "to_timeframe", _leaky_to_timeframe)
    # either the harness (output depends on the future) or the MTF-01 closed-bar guard rejects it
    with pytest.raises((WalkForwardViolation, ValueError)):
        assert_future_invariant(fn, bars, days, dates, perturb=spike_future)


def test_timeframes_constant_is_complete() -> None:
    assert TIMEFRAMES == ("daily", "weekly", "monthly")


def test_no_tier1_test_is_integration_marked_outside_allowlist() -> None:
    """A mark.integration decorator would drop Tier 1 from the CI tests job (T-21-40)."""
    tests_dir = Path(__file__).resolve().parent
    files = sorted(tests_dir.glob("test_ta_*.py"))
    assert files
    checked = 0
    for path in files:
        if path.name in INTEGRATION_ALLOWLIST:
            continue
        source = path.read_text(encoding="utf-8")
        for name in re.findall(r"^def (test_\w+)\(", source, flags=re.MULTILINE):
            index = source.index(f"def {name}(")
            preceding = source[:index].rsplit("\n\n", 1)[-1]
            assert "mark.integration" not in preceding, f"{path.name}::{name} must run in CI"
            checked += 1
    assert checked > 0
