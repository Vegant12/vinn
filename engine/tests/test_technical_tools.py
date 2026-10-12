"""Phase 25 plan 03: get_technical_setup / get_technical_levels (PIPE-19, PIPE-21 tool side)."""
from __future__ import annotations

import contextlib
import dataclasses
import datetime as dt
import json
import logging
import os
from collections.abc import Iterator
from decimal import Decimal
from typing import Any

import anyio
import psycopg
import pytest
from fastmcp import Client
from fastmcp.exceptions import ToolError

from engine.compute.version import TA_ENGINE_VER
from engine.config import get_settings
from engine.ta import store
from engine.ta.catalog import (
    LEVELS_PAYLOAD_MAX_BYTES,
    LEVELS_ZONES_PER_SIDE,
    SETUP_PAYLOAD_MAX_BYTES,
    levels_rows,
    ranked_zones,
    setup_rows,
)
from engine.ta.evidence import StalePivotsError, compute_ta_evidence, compute_ta_evidence_for
from engine.ta.finding_grammar import TA_SCALAR_VALUE_RE, TA_SOURCE_PREFIX
from engine.ta.types import TAEvidence
from engine.tests.synth_fixtures import mk_zone
from engine.tests.ta_fixtures import (
    deep_fixture_paths,
    load_deep_fixture,
    load_replay_bars,
    load_replay_trading_days,
)
from engine.tests.test_ta_evidence import AS_OF, _seed_bbca
from mcp_servers.envelope import SRC_TA

TECH = "mcp_servers.idx_data.tools.technical"


class _FakePool:
    def connection(self) -> contextlib.AbstractContextManager[object]:
        return contextlib.nullcontext(object())

    def close(self) -> None:
        return None


@pytest.fixture
def offline_server(monkeypatch: pytest.MonkeyPatch) -> Any:
    import mcp_servers.idx_data.server as server

    monkeypatch.setattr(server, "open_pool", lambda: _FakePool())
    return server.mcp


def call_tool(mcp_server: Any, name: str, **kwargs: object) -> dict[str, Any]:
    async def _run() -> dict[str, Any]:
        async with Client(mcp_server) as client:
            result = await client.call_tool(name, kwargs)
            return dict(result.structured_content or {})

    return anyio.run(_run)


@pytest.fixture(scope="module")
def bbca_ev() -> TAEvidence:
    return compute_ta_evidence("BBCA", load_replay_bars("BBCA"), load_replay_trading_days(), AS_OF)


def _patch_compute(
    monkeypatch: pytest.MonkeyPatch, ev: TAEvidence | Exception
) -> list[dict[str, Any]]:
    calls: list[dict[str, Any]] = []

    def fake(conn: object, *, ticker: str, as_of: dt.date) -> TAEvidence:
        calls.append({"ticker": ticker, "as_of": as_of})
        if isinstance(ev, Exception):
            raise ev
        return ev

    monkeypatch.setattr(f"{TECH}.compute_ta_evidence_for", fake)
    monkeypatch.setattr(f"{TECH}.latest_ohlcv_date", lambda conn, ticker: AS_OF)
    return calls


def _gap(source: str = SRC_TA) -> dict[str, Any]:
    return {"as_of": None, "source": source, "data": None}


def test_src_ta_parity() -> None:
    assert SRC_TA == TA_SOURCE_PREFIX == "computed:ta_engine"


def test_tools_registered(offline_server: Any) -> None:
    async def _run() -> set[str]:
        async with Client(offline_server) as client:
            return {t.name for t in await client.list_tools()}

    names = anyio.run(_run)
    assert {"get_technical_setup", "get_technical_levels"} <= names


@pytest.mark.parametrize(
    "exc",
    [
        StalePivotsError("stale: run python -m engine.ta.store"),
        ValueError("BBCA: no ohlcv rows on or before 2026-07-31"),
    ],
)
def test_stale_pivots_return_explicit_gap(
    offline_server: Any, monkeypatch: pytest.MonkeyPatch, exc: Exception
) -> None:
    _patch_compute(monkeypatch, exc)
    assert call_tool(offline_server, "get_technical_setup", ticker="BBCA") == _gap()
    assert call_tool(offline_server, "get_technical_levels", ticker="BBCA") == _gap()


@pytest.mark.parametrize(
    ("tool", "target"),
    [("get_technical_setup", "setup_rows"), ("get_technical_levels", "levels_rows")],
)
def test_catalog_defect_is_loud_not_a_gap(
    offline_server: Any,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    bbca_ev: TAEvidence,
    tool: str,
    target: str,
) -> None:
    _patch_compute(monkeypatch, bbca_ev)

    def broken(*a: Any, **k: Any) -> Any:
        raise ValueError("PIPE-20: catalog label 'TA daily x' breaks TA_LABEL_RE")

    monkeypatch.setattr(f"{TECH}.{target}", broken)
    with caplog.at_level(logging.ERROR, logger=TECH):
        with pytest.raises(ToolError, match="PIPE-20 CATALOG-ERROR"):
            call_tool(offline_server, tool, ticker="BBCA")
    assert any(
        r.levelno == logging.ERROR and "PIPE-20 CATALOG-ERROR" in r.getMessage()
        for r in caplog.records
    )


def test_missing_timeframe_is_catalog_error(
    offline_server: Any, monkeypatch: pytest.MonkeyPatch, bbca_ev: TAEvidence
) -> None:
    ev2 = dataclasses.replace(
        bbca_ev, timeframes=tuple(t for t in bbca_ev.timeframes if t.timeframe != "weekly")
    )
    _patch_compute(monkeypatch, ev2)
    with pytest.raises(ToolError, match="PIPE-20 CATALOG-ERROR.*no 'weekly' timeframe"):
        call_tool(offline_server, "get_technical_setup", ticker="BBCA", timeframe="weekly")


def test_no_ohlcv_is_gap_without_compute(
    offline_server: Any, monkeypatch: pytest.MonkeyPatch, bbca_ev: TAEvidence
) -> None:
    calls = _patch_compute(monkeypatch, bbca_ev)
    monkeypatch.setattr(f"{TECH}.latest_ohlcv_date", lambda conn, ticker: None)
    assert call_tool(offline_server, "get_technical_setup", ticker="BBCA") == _gap()
    assert calls == []


def test_setup_matches_catalog(
    offline_server: Any, monkeypatch: pytest.MonkeyPatch, bbca_ev: TAEvidence
) -> None:
    _patch_compute(monkeypatch, bbca_ev)
    out = call_tool(offline_server, "get_technical_setup", ticker="BBCA")
    assert out["as_of"] == "2026-07-31"
    assert out["source"] == "computed:ta_engine@" + TA_ENGINE_VER
    assert out["data"]["rows"] == [
        {"label": r.label, "value": r.value} for r in setup_rows(bbca_ev, "daily")
    ]
    assert out["data"]["synthesis_included"] is True


def test_date_forwarded_and_bad_ticker_rejected(
    offline_server: Any, monkeypatch: pytest.MonkeyPatch, bbca_ev: TAEvidence
) -> None:
    calls = _patch_compute(monkeypatch, bbca_ev)
    call_tool(offline_server, "get_technical_setup", ticker="BBCA", date="2026-07-30")
    assert calls == [{"ticker": "BBCA", "as_of": dt.date(2026, 7, 30)}]
    for bad in ("bbca", "BBC"):
        with pytest.raises(Exception):  # noqa: B017, PT011 -- ToolError from pattern validation
            call_tool(offline_server, "get_technical_setup", ticker=bad)
    assert len(calls) == 1


@pytest.mark.parametrize("tf", ["weekly", "monthly"])
def test_non_daily_has_no_synthesis(
    offline_server: Any, monkeypatch: pytest.MonkeyPatch, bbca_ev: TAEvidence, tf: str
) -> None:
    _patch_compute(monkeypatch, bbca_ev)
    out = call_tool(offline_server, "get_technical_setup", ticker="BBCA", timeframe=tf)
    assert out["data"]["synthesis_included"] is False
    for r in out["data"]["rows"]:
        banned = (" synthesis ", " setup ", " scenario ", " component ")
        assert not any(k in r["label"] for k in banned)


def test_levels_daily_matches_catalog(
    offline_server: Any, monkeypatch: pytest.MonkeyPatch, bbca_ev: TAEvidence
) -> None:
    _patch_compute(monkeypatch, bbca_ev)
    out = call_tool(offline_server, "get_technical_levels", ticker="BBCA")
    rows, total, truncated = levels_rows(bbca_ev, "daily")
    daily = next(t for t in bbca_ev.timeframes if t.timeframe == "daily")
    assert out["data"]["rows"] == [{"label": r.label, "value": r.value} for r in rows]
    assert out["data"]["zones_total"] == len(ranked_zones(daily)) == total
    assert out["data"]["truncated"] is truncated
    assert out["data"]["zone_limit_per_side"] == LEVELS_ZONES_PER_SIDE


def test_levels_over_cap_truncated(
    offline_server: Any, monkeypatch: pytest.MonkeyPatch, bbca_ev: TAEvidence
) -> None:
    daily = next(t for t in bbca_ev.timeframes if t.timeframe == "daily")
    close = Decimal(10000)
    zones = tuple(
        mk_zone(10100 + 100 * i, 10150 + 100 * i, close=close) for i in range(12)
    )
    new_daily = dataclasses.replace(daily, close=close, zones=zones)
    ev = dataclasses.replace(
        bbca_ev,
        timeframes=tuple(new_daily if t.timeframe == "daily" else t for t in bbca_ev.timeframes),
    )
    _patch_compute(monkeypatch, ev)
    out = call_tool(offline_server, "get_technical_levels", ticker="BBCA")
    assert out["data"]["truncated"] is True
    assert out["data"]["zones_total"] == 12
    assert out["data"]["zones_returned"] == LEVELS_ZONES_PER_SIDE


def _deep_evidences() -> Iterator[TAEvidence]:
    for path in deep_fixture_paths():
        ticker, bars, days = load_deep_fixture(path)
        yield compute_ta_evidence(ticker, bars, days, bars[-1].ts)


def test_deep_fixture_values_closed_vocabulary_and_bounded(
    offline_server: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    for ev in _deep_evidences():
        _patch_compute(monkeypatch, ev)
        for tf in ("daily", "weekly", "monthly"):
            setup = call_tool(offline_server, "get_technical_setup", ticker="BBCA", timeframe=tf)
            levels = call_tool(offline_server, "get_technical_levels", ticker="BBCA", timeframe=tf)
            for payload in (setup["data"], levels["data"]):
                for r in payload["rows"]:
                    assert TA_SCALAR_VALUE_RE.match(r["value"]), r
            assert len(json.dumps(setup["data"])) <= SETUP_PAYLOAD_MAX_BYTES
            assert len(json.dumps(levels["data"])) <= LEVELS_PAYLOAD_MAX_BYTES


_BANNED_PROPS = {
    "rating", "recommendation", "size", "position_size", "order", "orders", "quantity", "lots",
    "target_price", "price_target",
}
_BANNED_TOKENS = {
    "rating", "recommendation", "order", "orders", "quantity", "lots", "buy", "sell", "hold",
}


def _walk_props(node: Any) -> Iterator[str]:
    if isinstance(node, dict):
        props = node.get("properties")
        if isinstance(props, dict):
            yield from (str(k) for k in props)
        for v in node.values():
            yield from _walk_props(v)
    elif isinstance(node, list):
        for v in node:
            yield from _walk_props(v)


def test_output_schema_has_no_rating_shaped_fields(
    offline_server: Any, monkeypatch: pytest.MonkeyPatch, bbca_ev: TAEvidence
) -> None:
    async def _run() -> list[Any]:
        async with Client(offline_server) as client:
            return [t for t in await client.list_tools() if t.name.startswith("get_technical_")]

    tools = anyio.run(_run)
    assert len(tools) == 2
    for t in tools:
        names = {p.lower() for p in _walk_props(t.output_schema)}
        assert names, t.name
        assert not names & _BANNED_PROPS
    _patch_compute(monkeypatch, bbca_ev)
    for name in ("get_technical_setup", "get_technical_levels"):
        out = call_tool(offline_server, name, ticker="BBCA")
        for r in out["data"]["rows"]:
            tokens = set(r["label"].replace("_", " ").split())
            assert not tokens & _BANNED_TOKENS, r["label"]


@pytest.mark.integration
def test_integration_setup_matches_live_and_gap_after_truncate(
    pg_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("IDX_POSTGRES_DSN", os.environ["IDX_POSTGRES_TEST_DSN"])
    get_settings.cache_clear()
    try:
        from mcp_servers.idx_data.server import mcp

        _seed_bbca(pg_conn)
        store.write_ta_pivots(pg_conn, ticker="BBCA", as_of=AS_OF)
        ev = compute_ta_evidence_for(pg_conn, ticker="BBCA", as_of=AS_OF)
        out = call_tool(mcp, "get_technical_setup", ticker="BBCA", date="2026-07-31")
        assert out["data"]["rows"] == [
            {"label": r.label, "value": r.value} for r in setup_rows(ev, "daily")
        ]
        pg_conn.execute("TRUNCATE ta_pivots")
        out = call_tool(mcp, "get_technical_setup", ticker="BBCA", date="2026-07-31")
        assert out["data"] is None and out["as_of"] is None
    finally:
        get_settings.cache_clear()
