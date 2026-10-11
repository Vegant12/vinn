"""Phase 24: Tier 4 synthesis passes the Phase 20 walk-forward harness through
compute_ta_evidence. Hermetic, no integration mark.
"""
from __future__ import annotations

import datetime as dt
from collections.abc import Sequence
from functools import cache
from pathlib import Path

import pytest

from engine.compute.adjust import AdjustedBar
from engine.ta.evidence import compute_ta_evidence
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


@cache
def _replay(ticker: str) -> tuple[list[AdjustedBar], list[dt.date]]:
    return load_replay_bars(ticker), load_replay_trading_days()


@cache
def _deep(path: Path) -> tuple[str, list[AdjustedBar], list[dt.date]]:
    return load_deep_fixture(path)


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


def _synthesis(b: Sequence[AdjustedBar], d: dt.date, td: Sequence[dt.date]) -> object:
    return compute_ta_evidence("BBCA", b, td, d).synthesis


def _leaky_synthesis(b: Sequence[AdjustedBar], d: dt.date, td: Sequence[dt.date]) -> object:
    """Leak mutant: synthesise as of the last passed bar, not d."""
    return compute_ta_evidence("BBCA", b, [x for x in td if x <= b[-1].ts], b[-1].ts).synthesis


@pytest.mark.parametrize("perturb", PERTURBS)
@pytest.mark.parametrize(("name", "step"), _cases())
def test_synthesis_is_future_invariant(name: str, step: int, perturb: PerturbFn) -> None:
    bars, days = _load(name)
    dates = decimate(walk_forward_dates(bars), step=step)
    assert len(dates) >= 10
    report = assert_future_invariant(_synthesis, bars, days, dates, perturb=perturb)
    assert report.dates_with_future == report.dates_checked - 1


def test_synthesis_leak_mutant_is_rejected() -> None:
    bars, days = _replay("BBCA")
    dates = decimate(walk_forward_dates(bars), step=REPLAY_STEP)
    # positive control: the real path passes the same dates
    assert_future_invariant(_synthesis, bars, days, dates, perturb=spike_future)
    with pytest.raises(WalkForwardViolation):
        assert_future_invariant(_leaky_synthesis, bars, days, dates, perturb=spike_future)


def test_synthesis_is_not_vacuous() -> None:
    types: set[str] = set()
    invalidation = next_level = 0
    for path in deep_fixture_paths():
        name = path.stem
        bars, days = _load(name)
        for d in decimate(walk_forward_dates(bars), step=DEEP_STEP):
            ev = compute_ta_evidence(_ticker(name), [b for b in bars if b.ts <= d], days, d)
            for s in ev.synthesis.setups:
                types.add(s.type)
                invalidation += s.invalidation_zone.status == "available"
                next_level += any(
                    z.status == "available" and z.label == "next_level" for z in s.target_zones
                )
    assert len(types) >= 3, sorted(types)
    assert invalidation >= 1
    assert next_level >= 1, sorted(types)
