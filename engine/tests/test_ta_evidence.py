"""Phase 21 Tier 1 evidence: pure assembly, JSON form, advice-free guard, live shell and CLI."""
from __future__ import annotations

import contextlib
import datetime as dt
import functools
import json
import re
from collections.abc import Iterator
from decimal import Decimal
from typing import Any, cast

import psycopg
import pytest

from engine.compute.adjust import AdjustedBar
from engine.compute.version import TA_ENGINE_VER
from engine.etl import db
from engine.ta import evidence, params, store
from engine.ta.breakouts import detect_breakouts
from engine.ta.evidence import (
    StalePivotsError,
    compute_ta_evidence,
    compute_ta_evidence_for,
    evidence_to_jsonable,
)
from engine.ta.indicators import compute_tf_indicators
from engine.ta.levels import level_context
from engine.ta.pivots import confirmed_as_of, detect_pivots
from engine.ta.structure import analyze_structure
from engine.ta.timeframes import to_timeframe
from engine.ta.types import TIMEFRAMES, TAEvidence
from engine.tests.ta_fixtures import (
    deep_fixture_paths,
    load_deep_fixture,
    load_replay_bars,
    load_replay_trading_days,
)
from engine.tests.test_trigger_replay import FIXTURES_DIR as REPLAY_DIR
from engine.tests.test_trigger_replay import _seed_fixture_file

BANNED = re.compile(
    r"\b(buy|sell|hold|accumulate|overweight|underweight|target price|price target|"
    r"recommend\w*|undervalued|overvalued|fair value|outperform|underperform)\b",
    re.IGNORECASE,
)


@functools.cache
def _deep(name: str) -> tuple[str, list[AdjustedBar], list[dt.date]]:
    path = next(p for p in deep_fixture_paths() if p.name.lower().startswith(name.lower()))
    return load_deep_fixture(path)


@functools.cache
def _bbca_evidence() -> TAEvidence:
    ticker, bars, days = _deep("bbca")
    return compute_ta_evidence(ticker, bars, days, bars[-1].ts)


def test_shape_and_order() -> None:
    e = _bbca_evidence()
    _, bars, _ = _deep("bbca")
    assert e.ta_engine_ver == TA_ENGINE_VER
    assert e.as_of == bars[-1].ts
    assert tuple(t.timeframe for t in e.timeframes) == ("daily", "weekly", "monthly")
    assert tuple(tf for tf, _ in e.alignment.trends) == ("daily", "weekly", "monthly")


def test_bounds_and_last_n_semantics() -> None:
    ticker, bars, days = _deep("bbca")
    as_of = bars[-1].ts
    e = _bbca_evidence()
    for tfe in e.timeframes:
        assert len(tfe.swings) <= params.MAX_SWINGS_REPORTED
        assert len(tfe.structure_events) <= params.MAX_STRUCTURE_EVENTS_REPORTED
        assert len(tfe.breakouts) <= params.MAX_BREAKOUTS_REPORTED
        contested = sum(1 for z in tfe.zones if z.type == "contested")
        assert len(tfe.zones) <= 2 * params.MAX_ZONES_PER_SIDE + contested
        tf_bars = to_timeframe(bars, timeframe=tfe.timeframe, as_of=as_of, trading_days=days)
        pv = confirmed_as_of(detect_pivots(tf_bars), as_of)
        ind = compute_tf_indicators(tf_bars, trading_days=days)
        structure = analyze_structure(tf_bars, pv, ind.atr14)
        events = detect_breakouts(level_context(tf_bars, pv, ind), structure)
        assert tfe.swings == tuple(structure.swings[-params.MAX_SWINGS_REPORTED:])
        assert tfe.structure_events == tuple(
            structure.events[-params.MAX_STRUCTURE_EVENTS_REPORTED:]
        )
        assert tfe.breakouts == tuple(events[-params.MAX_BREAKOUTS_REPORTED:])
        assert tfe.last_break == (structure.events[-1] if structure.events else None)


def test_explicit_pivots_equal_default_path() -> None:
    ticker, bars, days = _deep("bbca")
    as_of = bars[-1].ts
    pv = {
        tf: confirmed_as_of(
            detect_pivots(to_timeframe(bars, timeframe=tf, as_of=as_of, trading_days=days)),
            as_of,
        )
        for tf in TIMEFRAMES
    }
    assert compute_ta_evidence(ticker, bars, days, as_of, pivots=pv) == _bbca_evidence()


def test_monthly_insufficient_on_one_year_replay() -> None:
    bars = load_replay_bars("BBCA")
    e = compute_ta_evidence("BBCA", bars, load_replay_trading_days(), bars[-1].ts)
    monthly = e.timeframes[2]
    assert monthly.trend == "insufficient_data"
    assert e.alignment.label


@pytest.mark.parametrize("ticker", ["bbca", "BBC", "BBCA; DROP", ""])
def test_invalid_ticker_raises(ticker: str) -> None:
    with pytest.raises(ValueError):
        compute_ta_evidence(ticker, [], [], dt.date(2026, 7, 31))


def test_datetime_as_of_raises() -> None:
    with pytest.raises(TypeError):
        compute_ta_evidence("BBCA", [], [], cast(Any, dt.datetime(2026, 7, 31, 1, 2)))


def test_jsonable_is_plain_and_round_trips() -> None:
    j = evidence_to_jsonable(_bbca_evidence())
    text = json.dumps(j)
    assert json.loads(text) == j
    assert list(j)[:3] == ["ticker", "as_of", "ta_engine_ver"]

    def walk(v: object) -> None:
        assert not isinstance(v, (Decimal, dt.date, tuple))
        if isinstance(v, dict):
            for x in v.values():
                walk(x)
        elif isinstance(v, list):
            for x in v:
                walk(x)
        else:
            assert v is None or isinstance(v, (str, int, bool))

    walk(j)


@pytest.mark.parametrize("path", deep_fixture_paths(), ids=lambda p: p.name)
def test_no_advice_language(path: Any) -> None:
    ticker, bars, days = load_deep_fixture(path)
    e = compute_ta_evidence(ticker, bars, days, bars[-1].ts)
    text = json.dumps(evidence_to_jsonable(e))
    assert BANNED.search(text) is None
    assert "target price" in BANNED.pattern  # the regex itself covers price targets


def test_confirmation_present_per_timeframe() -> None:
    j = evidence_to_jsonable(_bbca_evidence())
    tfs = cast("list[dict[str, Any]]", j["timeframes"])
    assert len(tfs) == 3
    for tf in tfs:
        conf = tf["confirmation"]
        assert isinstance(conf, dict)
        assert {"momentum", "volume", "divergences", "failures", "conflicts"} <= set(conf)


def test_confirmation_lists_are_bounded() -> None:
    from engine.ta import confirm_params as cp

    j = evidence_to_jsonable(_bbca_evidence())
    for tf in cast("list[dict[str, Any]]", j["timeframes"]):
        assert len(tf["confirmation"]["divergences"]) <= cp.MAX_DIVERGENCES_REPORTED
        assert len(tf["confirmation"]["failures"]) <= cp.MAX_FAILURES_REPORTED


def test_pattern_detector_runs_once_per_timeframe(monkeypatch: pytest.MonkeyPatch) -> None:
    from engine.ta import patterns as patterns_module

    calls: list[object] = []
    real = patterns_module.detect_patterns

    def counting(ctx: Any) -> Any:
        calls.append(ctx)
        return real(ctx)

    monkeypatch.setattr(patterns_module, "detect_patterns", counting)
    ticker, bars, days = _deep("bbca")
    compute_ta_evidence(ticker, bars, days, bars[-1].ts)
    assert len(calls) == 3


def test_deterministic() -> None:
    ticker, bars, days = _deep("bbca")
    assert compute_ta_evidence(ticker, bars, days, bars[-1].ts) == _bbca_evidence()


def test_evidence_source_does_not_persist() -> None:
    import inspect

    src = inspect.getsource(evidence)
    assert not re.search(r"INSERT|UPDATE|CREATE TABLE", src)
    assert not re.search(r"(FROM|JOIN)\s+ta_pivots", src, re.IGNORECASE)


# ---------------------------------------------------------------------------
# Live shell, hermetic
# ---------------------------------------------------------------------------


class _ExplodingConn:
    def execute(self, *args: object, **kwargs: object) -> object:
        raise AssertionError("conn touched before validation")


def test_for_rejects_bad_input_before_conn() -> None:
    conn = cast(Any, _ExplodingConn())
    with pytest.raises(ValueError):
        compute_ta_evidence_for(conn, ticker="bbca", as_of=dt.date(2026, 7, 31))
    with pytest.raises(TypeError):
        compute_ta_evidence_for(
            conn, ticker="BBCA", as_of=cast(Any, dt.datetime(2026, 7, 31, 1, 2))
        )


def _patch_cli(monkeypatch: pytest.MonkeyPatch, fail_for: set[str]) -> None:
    @contextlib.contextmanager
    def fake_connect(dsn: str | None = None) -> Iterator[object]:
        yield object()

    def fake_for(conn: object, *, ticker: str, as_of: dt.date) -> TAEvidence:
        if ticker in fail_for:
            raise RuntimeError("boom")
        e = _bbca_evidence()
        return TAEvidence(ticker, as_of, e.ta_engine_ver, e.timeframes, e.alignment)

    monkeypatch.setattr(db, "connect", fake_connect)
    monkeypatch.setattr(evidence, "compute_ta_evidence_for", fake_for)


def test_main_prints_json(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _patch_cli(monkeypatch, set())
    rc = evidence.main(
        ["prog", "--tickers", "BBCA", "--as-of", "2026-07-31", "--dsn", "x"]
    )
    assert rc == 0
    assert json.loads(capsys.readouterr().out)["ticker"] == "BBCA"


def test_main_continues_after_one_failure(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _patch_cli(monkeypatch, {"BBRI"})
    rc = evidence.main(
        ["prog", "--tickers", "BBRI,BBCA", "--as-of", "2026-07-31", "--dsn", "x"]
    )
    out = capsys.readouterr()
    assert rc == 1
    assert json.loads(out.out)["ticker"] == "BBCA"
    assert "BBRI: ERROR" in out.err


# ---------------------------------------------------------------------------
# Integration
# ---------------------------------------------------------------------------

AS_OF = dt.date(2026, 7, 31)


def _seed_bbca(conn: psycopg.Connection[Any]) -> None:
    _seed_fixture_file(conn, REPLAY_DIR / "index_daily.json")
    _seed_fixture_file(conn, REPLAY_DIR / "ohlcv_BBCA.json")


@pytest.mark.integration
def test_for_matches_pure(pg_conn: psycopg.Connection[Any]) -> None:
    _seed_bbca(pg_conn)
    store.write_ta_pivots(pg_conn, ticker="BBCA", as_of=AS_OF)
    live = compute_ta_evidence_for(pg_conn, ticker="BBCA", as_of=AS_OF)
    pure = compute_ta_evidence(
        "BBCA", load_replay_bars("BBCA"), load_replay_trading_days(), AS_OF
    )
    assert live == pure


@pytest.mark.integration
def test_stale_pivots_refused(pg_conn: psycopg.Connection[Any]) -> None:
    _seed_bbca(pg_conn)
    store.write_ta_pivots(pg_conn, ticker="BBCA", as_of=AS_OF)
    pg_conn.execute("TRUNCATE ta_pivots")
    with pytest.raises(StalePivotsError, match="python -m engine.ta.store"):
        compute_ta_evidence_for(pg_conn, ticker="BBCA", as_of=AS_OF)


@pytest.mark.integration
def test_no_ohlcv_rows(pg_conn: psycopg.Connection[Any]) -> None:
    _seed_bbca(pg_conn)
    with pytest.raises(ValueError, match="no ohlcv rows"):
        compute_ta_evidence_for(pg_conn, ticker="ZZZZ", as_of=AS_OF)
