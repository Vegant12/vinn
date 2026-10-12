"""Phase 25 plan 04: PIPE-20 numeric-equality verifier for A2 TA findings."""

from __future__ import annotations

import datetime as dt
import logging
from decimal import Decimal
from typing import Any

import psycopg
import pytest

from engine.analysis import ta_evidence_check as mod
from engine.analysis.ta_evidence_check import (
    ta_findings,
    values_equal,
    verify_ta_findings,
    verify_ta_findings_live,
)
from engine.schema.analysis_artifact import AnalysisArtifact, Finding, GapNote
from engine.ta import store
from engine.ta.catalog import TACatalog, full_catalog
from engine.ta.evidence import StalePivotsError, compute_ta_evidence, compute_ta_evidence_for
from engine.ta.finding_grammar import ta_source
from engine.tests.ta_fixtures import load_replay_bars, load_replay_trading_days
from engine.tests.test_ta_evidence import AS_OF, _seed_bbca

PENNANT_BREAKOUT = "TA daily pattern pennant 2026-07-13 breakout up"
PENNANT_INVALIDATION = "TA daily pattern pennant 2026-07-13 invalidation up"


@pytest.fixture(scope="module")
def ev() -> Any:
    return compute_ta_evidence("BBCA", load_replay_bars("BBCA"), load_replay_trading_days(), AS_OF)


@pytest.fixture(scope="module")
def catalog(ev: Any) -> TACatalog:
    return full_catalog(ev)


def _a2_with(findings: list[Finding]) -> AnalysisArtifact:
    return AnalysisArtifact(
        ticker="BBCA",
        date=AS_OF,
        agent_id="A2",
        data_confidence=4,
        data_asof=AS_OF,
        sources=["computed:ta_engine"],
        findings=findings,
        narrative="Short technical read.",
        changes_since_last_run="None.",
        data_gaps=[GapNote(tier="STRUCTURAL", detail="No gaps")],
    )


def _f(label: str, value: str, ev: Any, **o: Any) -> Finding:
    kw: dict[str, Any] = {
        "label": label,
        "value": value,
        "as_of": ev.as_of,
        "source": ta_source(ev.ta_engine_ver),
    }
    kw.update(o)
    return Finding(**kw)


def _first(catalog: TACatalog, pred: Any) -> str:
    return next(lbl for lbl in catalog.rows if pred(lbl))


def _bump(value: str) -> str:
    d = Decimal(value)
    exp = d.as_tuple().exponent
    assert isinstance(exp, int)
    return format(d + Decimal(1).scaleb(exp), "f")


def _kind_label(kind: str, catalog: TACatalog) -> str:
    if kind == "zone_bound":
        return _first(catalog, lambda x: x.startswith("TA daily zone") and x.endswith("price_low"))
    if kind == "neckline_or_breakout":
        return PENNANT_BREAKOUT
    if kind == "pivot":
        return _first(catalog, lambda x: x.startswith("TA daily swing") and x.endswith(" price"))
    for lbl in catalog.rows:
        if "setup" in lbl and lbl.endswith("invalidation_zone price_low"):
            return lbl
    return PENNANT_INVALIDATION


def test_faithful_artifact_is_ok(ev: Any, catalog: TACatalog) -> None:
    rows = list(catalog.rows.items())[:10]
    art = _a2_with([_f(k, v, ev) for k, v in rows])
    assert verify_ta_findings(art, {ev.as_of: catalog}) == []


@pytest.mark.parametrize(
    "kind", ["zone_bound", "neckline_or_breakout", "pivot", "invalidation_price"]
)
def test_tampered_value_is_mismatch(ev: Any, catalog: TACatalog, kind: str) -> None:
    label = _kind_label(kind, catalog)
    art = _a2_with([_f(label, _bump(catalog.rows[label]), ev)])
    problems = verify_ta_findings(art, {ev.as_of: catalog})
    assert len(problems) == 1
    assert problems[0].startswith("PIPE-20 MISMATCH")


def test_formatting_only_difference_is_ok(ev: Any, catalog: TACatalog) -> None:
    assert catalog.rows[PENNANT_BREAKOUT] == "6218.7500"
    ok = _a2_with([_f(PENNANT_BREAKOUT, "6,218.75", ev)])
    assert verify_ta_findings(ok, {ev.as_of: catalog}) == []
    bad = _a2_with([_f(PENNANT_BREAKOUT, "6218.7501", ev)])
    assert verify_ta_findings(bad, {ev.as_of: catalog})[0].startswith("PIPE-20 MISMATCH")


def test_unresolved_label(ev: Any, catalog: TACatalog) -> None:
    art = _a2_with([_f("TA daily zone R9 price_low", "1", ev)])
    (p,) = verify_ta_findings(art, {ev.as_of: catalog})
    assert p.startswith("PIPE-20 UNRESOLVED")


def test_unverifiable_when_no_catalog_for_as_of(ev: Any, catalog: TACatalog) -> None:
    art = _a2_with([_f(PENNANT_BREAKOUT, "6218.7500", ev, as_of=dt.date(2026, 7, 30))])
    (p,) = verify_ta_findings(art, {ev.as_of: catalog})
    assert p.startswith("PIPE-20 UNVERIFIABLE")


def test_source_mismatch(ev: Any, catalog: TACatalog) -> None:
    art = _a2_with([_f(PENNANT_BREAKOUT, "6218.7500", ev, source="computed:ta_engine@0.0.0")])
    (p,) = verify_ta_findings(art, {ev.as_of: catalog})
    assert p.startswith("PIPE-20 SOURCE")


def test_enum_and_date_values(ev: Any, catalog: TACatalog) -> None:
    enum_label = _first(catalog, lambda x: x.endswith(" status") and catalog.rows[x] == "confirmed")
    bad = _a2_with([_f(enum_label, "developing", ev)])
    assert verify_ta_findings(bad, {ev.as_of: catalog})[0].startswith("PIPE-20 MISMATCH")
    date_label = _first(catalog, lambda x: x.endswith("broken_on"))
    good = _a2_with([_f(date_label, catalog.rows[date_label], ev)])
    assert verify_ta_findings(good, {ev.as_of: catalog}) == []


def test_non_ta_findings_ignored(ev: Any, catalog: TACatalog) -> None:
    art = _a2_with(
        [Finding(label="close", value="1", as_of=AS_OF, source="postgres:ohlcv")]
    )
    assert ta_findings(art) == ()
    assert verify_ta_findings(art, {}) == []


def test_values_equal_unit_strict() -> None:
    assert values_equal("8,050", "8050.0000")
    assert not values_equal("8050%", "8050")
    assert not values_equal("abc", "1")


def test_live_shell_with_monkeypatched_compute(
    monkeypatch: pytest.MonkeyPatch, ev: Any, catalog: TACatalog
) -> None:
    art = _a2_with([_f(PENNANT_BREAKOUT, "6218.7500", ev), _f(PENNANT_INVALIDATION, "6140", ev)])

    def stale(*a: Any, **k: Any) -> Any:
        raise StalePivotsError("stale")

    monkeypatch.setattr(mod, "compute_ta_evidence_for", stale)
    problems = verify_ta_findings_live(None, art)  # type: ignore[arg-type]
    assert len(problems) == 2
    assert all(p.startswith("PIPE-20 UNVERIFIABLE") for p in problems)

    monkeypatch.setattr(mod, "compute_ta_evidence_for", lambda *a, **k: ev)
    assert verify_ta_findings_live(None, art) == []  # type: ignore[arg-type]


def test_live_shell_catalog_defect_is_not_reported_as_stale(
    monkeypatch: pytest.MonkeyPatch, ev: Any, caplog: pytest.LogCaptureFixture
) -> None:
    art = _a2_with([_f(PENNANT_BREAKOUT, "6218.7500", ev), _f(PENNANT_INVALIDATION, "6140", ev)])
    monkeypatch.setattr(mod, "compute_ta_evidence_for", lambda *a, **k: ev)

    def broken(_ev: Any) -> Any:
        raise ValueError("PIPE-20: catalog label collision 'TA daily close': '1' vs '2'")

    monkeypatch.setattr(mod, "full_catalog", broken)
    with caplog.at_level(logging.ERROR, logger="engine.analysis.ta_evidence_check"):
        problems = verify_ta_findings_live(None, art)  # type: ignore[arg-type]
    assert len(problems) == 2
    assert all(p.startswith("PIPE-20 CATALOG-ERROR") for p in problems)
    assert not any("stale pivots" in p for p in problems)
    assert any(
        r.levelno == logging.ERROR and "PIPE-20 CATALOG-ERROR" in r.getMessage()
        for r in caplog.records
    )


def test_live_shell_no_bars_value_error_is_unverifiable(
    monkeypatch: pytest.MonkeyPatch, ev: Any
) -> None:
    art = _a2_with([_f(PENNANT_BREAKOUT, "6218.7500", ev), _f(PENNANT_INVALIDATION, "6140", ev)])

    def nobars(*a: Any, **k: Any) -> Any:
        raise ValueError("BBCA: no ohlcv rows on or before 2026-07-31")

    monkeypatch.setattr(mod, "compute_ta_evidence_for", nobars)
    problems = verify_ta_findings_live(None, art)  # type: ignore[arg-type]
    assert len(problems) == 2
    assert all(p.startswith("PIPE-20 UNVERIFIABLE") for p in problems)


def test_pure_verifier_reports_catalog_errors(ev: Any) -> None:
    art = _a2_with([_f(PENNANT_BREAKOUT, "6218.7500", ev), _f(PENNANT_INVALIDATION, "6140", ev)])
    problems = verify_ta_findings(art, {}, catalog_errors={ev.as_of: "boom"})
    assert problems
    assert all(p.startswith("PIPE-20 CATALOG-ERROR") and "boom" in p for p in problems)
    assert all(p.startswith("PIPE-20 UNVERIFIABLE") for p in verify_ta_findings(art, {}))


@pytest.mark.integration
def test_live_recompute_on_seeded_db(pg_conn: psycopg.Connection[Any]) -> None:
    _seed_bbca(pg_conn)
    store.write_ta_pivots(pg_conn, ticker="BBCA", as_of=AS_OF)
    live = full_catalog(compute_ta_evidence_for(pg_conn, ticker="BBCA", as_of=AS_OF))
    rows = list(live.rows.items())[:12]
    src = ta_source(live.ta_engine_ver)
    findings = [Finding(label=k, value=v, as_of=AS_OF, source=src) for k, v in rows]
    assert verify_ta_findings_live(pg_conn, _a2_with(findings)) == []

    k0, v0 = rows[0]
    tampered = [Finding(label=k0, value="9999999", as_of=AS_OF, source=src), *findings[1:]]
    problems = verify_ta_findings_live(pg_conn, _a2_with(tampered))
    assert len(problems) == 1 and problems[0].startswith("PIPE-20 MISMATCH")

    pg_conn.execute("TRUNCATE ta_pivots")
    problems = verify_ta_findings_live(pg_conn, _a2_with(findings))
    assert len(problems) == len(findings)
    assert all(p.startswith("PIPE-20 UNVERIFIABLE") for p in problems)
