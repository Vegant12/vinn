"""Phase 25 plan 02: A2 TA discipline (PIPE-19/20/21/22) enforced by the artifact schema."""

from __future__ import annotations

import typing
from typing import Any

import pytest
from pydantic import ValidationError

import engine.ta.types as ta_types
from engine.schema.analysis_artifact import (
    A2_FINDINGS_MAX,
    A2_HEDGE_MAX,
    A2_NARRATIVE_MAX,
    A2_TA_FINDINGS_MAX,
    AnalysisArtifact,
    certainty_hits,
    hedge_hits,
    rating_vocabulary_hits,
)
from engine.ta.catalog import full_catalog, setup_rows
from engine.ta.evidence import compute_ta_evidence
from engine.ta.finding_grammar import TA_LABEL_RE, TA_SCALAR_VALUE_RE, is_ta_label, ta_source
from engine.ta.synth_rules import SCENARIO_TEMPLATES
from engine.tests.ta_fixtures import (
    deep_fixture_paths,
    load_deep_fixture,
    load_replay_bars,
    load_replay_trading_days,
)
from engine.tests.test_ta_evidence import AS_OF


def _finding(**o: object) -> dict[str, object]:
    base: dict[str, object] = {
        "label": "close",
        "value": "8,050",
        "as_of": "2026-08-25",
        "source": "postgres:ohlcv",
    }
    base.update(o)
    return base


def _ta(
    label: str, value: str, *, as_of: str = "2026-07-31", source: str = "computed:ta_engine@1.6.0"
) -> dict[str, object]:
    return _finding(label=label, value=value, as_of=as_of, source=source)


def _gap(**o: object) -> dict[str, object]:
    base: dict[str, object] = {"tier": "DEGRADED", "detail": "ownership feed stale"}
    base.update(o)
    return base


def _a2(**o: object) -> dict[str, Any]:
    base: dict[str, Any] = {
        "schema_version": 1,
        "ticker": "BBCA",
        "date": "2026-08-25",
        "agent_id": "A2",
        "data_confidence": 4,
        "data_asof": "2026-08-25",
        "sources": ["postgres:ohlcv"],
        "findings": [_finding()],
        "narrative": "Close printed 8,050, up from 7,900 last week.",
        "changes_since_last_run": "Price moved higher.",
        "data_gaps": [_gap()],
    }
    base.update(o)
    return base


def _build(**o: object) -> AnalysisArtifact:
    return AnalysisArtifact.model_validate(_a2(**o))


def _refused(match: str, **o: object) -> None:
    with pytest.raises(ValidationError, match=match):
        _build(**o)


# --- caps -------------------------------------------------------------------------------------


def test_narrative_cap() -> None:
    _build(narrative="x" * A2_NARRATIVE_MAX)
    with pytest.raises(ValidationError, match="PIPE-22") as ei:
        _build(narrative="x" * (A2_NARRATIVE_MAX + 1))
    assert "A2_NARRATIVE_MAX" in str(ei.value)


def test_findings_cap() -> None:
    def mk(n: int) -> list[dict[str, object]]:
        return [_finding(label=f"metric {i}") for i in range(n)]

    _build(findings=mk(A2_FINDINGS_MAX))
    _refused("PIPE-22", findings=mk(A2_FINDINGS_MAX + 1))


def test_ta_findings_cap() -> None:
    def mk(n: int) -> list[dict[str, object]]:
        return [_ta(f"TA daily metric{i}", "1") for i in range(n)]

    _build(findings=mk(A2_TA_FINDINGS_MAX))
    _refused("PIPE-22", findings=mk(A2_TA_FINDINGS_MAX + 1))


def test_hedge_cap() -> None:
    _build(narrative="Price may test the zone; it could hold; it might fail.")
    _refused(
        "PIPE-22", narrative="Price may test the zone; it could hold; it might fail; perhaps not."
    )
    assert hedge_hits("Close on 18 May was 8050.") == []


def test_hedges_counted_across_changes_since_last_run() -> None:
    _refused("PIPE-22", narrative="may could", changes_since_last_run="might perhaps")


def test_certainty_inflator_refused() -> None:
    _refused("PIPE-22", narrative="Price CLEARLY held.")
    _refused("PIPE-22", changes_since_last_run="strongly bid")
    _build(narrative="The ex-date will be 2026-06-17.")


def test_duplicate_label_refused() -> None:
    _refused("duplicated.*PIPE-20", findings=[_finding(), _finding()])


# --- TA finding shape -------------------------------------------------------------------------


def test_ta_shape_rules() -> None:
    _build(findings=[_ta("TA daily zone R1 price_low", "6340.4826")])
    _refused("PIPE-20", findings=[_ta("TA daily zone R1 price low and more x y", "1")])
    _refused("PIPE-20", findings=[_ta("TA daily zone R1 price_low", "8,050-8,200")])
    _refused("PIPE-20", findings=[_ta("TA daily zone R1 price_low", "rsi14=58.8")])
    _refused(
        "PIPE-20", findings=[_ta("TA daily zone R1 price_low", "1", source="postgres:ohlcv")]
    )
    _refused(
        "PIPE-20",
        findings=[_ta("TA daily close", "1"), _ta("TA daily atr14", "2", as_of="2026-07-30")],
    )
    _refused(
        "PIPE-20",
        findings=[
            _ta("TA daily close", "1"),
            _ta("TA daily atr14", "2", source="computed:ta_engine@1.5.0"),
        ],
    )


@pytest.mark.parametrize("agent", ["A4", "A5"])
def test_ta_findings_refused_for_a4_a5(agent: str) -> None:
    _refused("PIPE-19", agent_id=agent, findings=[_ta("TA daily close", "1")])


def test_r3_unaffected() -> None:
    AnalysisArtifact.model_validate(
        {
            **_a2(),
            "agent_id": "R3",
            "sources": ["analysis/BBCA/2026-08-25/a2.md"],
            "findings": [_finding(label="synthesis note", value="n/a")],
            "narrative": "x" * (A2_NARRATIVE_MAX + 10) + " clearly",
            "thesis_status": "INTACT",
            "disconfirming_evidence": "None found.",
            "citations": [{"agent_id": "A2", "label": "close", "value": "8,050"}],
        }
    )


# --- status inflation -------------------------------------------------------------------------

_PEN = "TA daily pattern double_bottom 2026-07-13 status"


def test_status_inflation() -> None:
    n = "A confirmed double bottom sits at 6,140."
    with pytest.raises(ValidationError, match="STATUS_INFLATION"):
        _build(narrative=n)
    with pytest.raises(ValidationError, match="PIPE-22"):
        _build(narrative=n, findings=[_ta(_PEN, "developing")])
    _build(narrative=n, findings=[_ta(_PEN, "confirmed")])


def test_inverse_hs_does_not_require_plain_hs() -> None:
    n = "The inverse head and shoulders is confirmed"
    ihs = "TA daily pattern inverse_head_and_shoulders 2026-07-13 status"
    hs = "TA daily pattern head_and_shoulders 2026-07-13 status"
    _refused("STATUS_INFLATION", narrative=n)
    _build(narrative=n, findings=[_ta(ihs, "confirmed")])
    _refused("STATUS_INFLATION", narrative=n, findings=[_ta(hs, "confirmed")])


def test_breakout_breakdown_status() -> None:
    bo = "TA daily breakout breakout 2026-07-17 status"
    bd = "TA daily breakout breakdown 2026-07-17 status"
    _refused("STATUS_INFLATION", narrative="a confirmed breakout above 6,218.75")
    _build(narrative="a confirmed breakout above 6,218.75", findings=[_ta(bo, "confirmed")])
    _refused("STATUS_INFLATION", narrative="a confirmed breakdown", findings=[_ta(bo, "confirmed")])
    _build(narrative="a confirmed breakdown", findings=[_ta(bd, "confirmed")])


def test_negated_confirmation_passes() -> None:
    _build(narrative="the pennant was not confirmed")
    _refused("STATUS_INFLATION", narrative="the pennant was confirmed")


# --- PIPE-21 drift guard ----------------------------------------------------------------------


def _clean(s: str) -> bool:
    return not rating_vocabulary_hits(s) and not hedge_hits(s) and not certainty_hits(s)


def test_drift_guard_bites() -> None:
    assert rating_vocabulary_hits("BUY")
    assert hedge_hits("might")
    assert certainty_hits("clearly")


def test_ta_literal_vocabulary_has_no_rating_hedge_or_certainty_terms() -> None:
    values = [
        v
        for obj in vars(ta_types).values()
        if typing.get_origin(obj) is typing.Literal
        for v in typing.get_args(obj)
        if isinstance(v, str)
    ]
    assert values
    for v in values:
        assert _clean(v), v
        assert _clean(v.replace("_", " ")), v


def test_scenario_templates_clean() -> None:
    for text in SCENARIO_TEMPLATES.values():
        assert _clean(text), text


def _cases() -> list[Any]:
    out: list[Any] = []
    for p in deep_fixture_paths():
        t, bars, days = load_deep_fixture(p)
        out.append(pytest.param((t, bars, days, days[-1]), id=p.stem))
    return out


@pytest.mark.parametrize("case", _cases())
def test_catalog_strings_clean_on_deep_fixtures(case: Any) -> None:
    t, bars, days, as_of = case
    ev = compute_ta_evidence(t, bars, days, as_of)
    for label, value in full_catalog(ev).rows.items():
        assert _clean(label), label
        assert _clean(value), (label, value)


# --- synthetic violations on real catalog rows -----------------------------------------------


@pytest.fixture(scope="module")
def bbca_ev() -> Any:
    return compute_ta_evidence("BBCA", load_replay_bars("BBCA"), load_replay_trading_days(), AS_OF)


@pytest.mark.parametrize(
    "bad",
    [
        {"findings": [_ta("TA daily close", "BUY")]},
        {"findings": [_ta("TA daily setup bullish_breakout target price", "1")]},
        {"narrative": "attractive entry at the S1 zone"},
        {"data_gaps": [_gap(detail="target price unavailable")]},
    ],
)
def test_pipe21_synthetic_refusals(bad: dict[str, Any]) -> None:
    _refused("PIPE-05", **bad)


_ROW_PICKS: dict[str, Any] = {
    "zone bound": lambda lbl: lbl.endswith("zone R1 price_low"),
    "pattern level": lambda lbl: " pattern " in lbl and lbl.endswith(" breakout up"),
    "swing price": lambda lbl: " swing " in lbl and lbl.endswith(" price"),
    "setup invalidation": lambda lbl: "invalidation_zone price_low" in lbl,
}
_VIOLATIONS: dict[str, Any] = {
    "narrative": lambda: {"narrative": "x" * (A2_NARRATIVE_MAX + 1)},
    "hedges": lambda: {"narrative": "may might could perhaps"},
    "inflator": lambda: {"narrative": "definitely holds"},
    "ta_count": lambda: {},  # filled below
}


@pytest.mark.parametrize("kind", list(_ROW_PICKS))
@pytest.mark.parametrize("violation", list(_VIOLATIONS))
def test_pipe22_synthetic_refusals_per_evidence_type(
    bbca_ev: Any, kind: str, violation: str
) -> None:
    rows = full_catalog(bbca_ev).rows
    label = next(lbl for lbl in rows if _ROW_PICKS[kind](lbl))
    src = ta_source(bbca_ev.ta_engine_ver)
    real = _ta(label, rows[label], as_of=str(bbca_ev.as_of), source=src)
    over: dict[str, Any] = _VIOLATIONS[violation]()
    if violation == "ta_count":
        extra = [
            _ta(f"TA daily filler{i}", "1", as_of=str(bbca_ev.as_of),
                source=ta_source(bbca_ev.ta_engine_ver))
            for i in range(A2_TA_FINDINGS_MAX)
        ]
        over = {"findings": [real, *extra]}
    else:
        over = {**over, "findings": [real]}
    _refused("PIPE-22", **over)


def test_maximal_conforming_a2_artifact_accepted(bbca_ev: Any) -> None:
    rows = setup_rows(bbca_ev, "daily")[:A2_TA_FINDINGS_MAX]
    assert len(rows) == A2_TA_FINDINGS_MAX
    findings = [
        _ta(r.label, r.value, as_of=str(bbca_ev.as_of), source=ta_source(bbca_ev.ta_engine_ver))
        for r in rows
    ]
    findings += [
        _finding(label=f"metric {i}") for i in range(A2_FINDINGS_MAX - A2_TA_FINDINGS_MAX)
    ]
    lead = "Price may test the zone; it could hold; it might fail. "
    assert len(hedge_hits(lead)) == A2_HEDGE_MAX
    narrative = lead + "Close was 8050. " * 200
    narrative = narrative[:A2_NARRATIVE_MAX]
    assert len(narrative) == A2_NARRATIVE_MAX
    art = _build(findings=findings, narrative=narrative)
    assert len(art.findings) == A2_FINDINGS_MAX


@pytest.mark.parametrize(
    ("label", "expected"),
    [
        ("TA daily close", True),
        (" TA daily close", True),
        ("ta daily close", True),
        ("Ta daily close", True),
        ("TA\tdaily close", True),
        ("\nTA daily close", True),
        ("TA  daily close", True),
        ("close", False),
        ("Tax rate", False),
        ("TAX daily close", False),
        ("data TA daily close", False),
        ("TA", False),
        ("", False),
    ],
)
def test_is_ta_label_normalises_whitespace_and_case(label: str, expected: bool) -> None:
    assert is_ta_label(label) is expected


def test_grammar_rejects_trailing_newline() -> None:
    assert TA_LABEL_RE.match("TA daily close\n") is None
    assert TA_LABEL_RE.match("TA daily close") is not None
    for bad in ("123\n", "2026-07-31\n", "bullish\n"):
        assert TA_SCALAR_VALUE_RE.match(bad) is None
    for good in ("6,218.75", "2026-07-31", "bullish"):
        assert TA_SCALAR_VALUE_RE.match(good) is not None


@pytest.mark.parametrize(
    "label",
    [" TA daily close", "ta daily close", "Ta daily close", "TA\tdaily close",
     "TA  daily close", "TA daily close "],
)
def test_near_miss_ta_labels_refused_for_a2(label: str) -> None:
    _refused("PIPE-20", findings=[_ta(label, "1")])


@pytest.mark.parametrize("agent", ["A4", "A5"])
@pytest.mark.parametrize("label", [" TA daily close", "ta daily close"])
def test_near_miss_ta_labels_refused_for_a4_a5(agent: str, label: str) -> None:
    _refused("PIPE-19", agent_id=agent, findings=[_ta(label, "1")])
