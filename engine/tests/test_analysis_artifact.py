"""engine/tests/test_analysis_artifact.py -- PIPE-05/06/07/08/10/11.

Covers the 13 behaviors in 09-03-PLAN.md Task 1: the two blueprint 8.2 HARD RULEs as
unconstructible-model tests, plus the false-positive guard proving `foreign_buy`/`ForeignBuy`/
"buy volume" never trip the rating-vocabulary gate.
"""
from __future__ import annotations

import datetime as dt
from typing import get_args

import pytest
from pydantic import ValidationError

from engine.brief.gaps import GapTier
from engine.schema.analysis_artifact import (
    AnalysisArtifact,
    Citation,
    Finding,
    GapNote,
    rating_vocabulary_hits,
)

_DATE = dt.date(2026, 8, 25)


def _finding(**overrides: object) -> dict[str, object]:
    base: dict[str, object] = {
        "label": "rsi14",
        "value": "62.3",
        "as_of": _DATE,
        "source": "postgres:indicators",
    }
    base.update(overrides)
    return base


def _gap(**overrides: object) -> dict[str, object]:
    base: dict[str, object] = {"tier": "DEGRADED", "detail": "ownership feed stale"}
    base.update(overrides)
    return base


def _valid_a2(**overrides: object) -> dict[str, object]:
    base: dict[str, object] = {
        "schema_version": 1,
        "ticker": "BBCA",
        "date": _DATE,
        "agent_id": "A2",
        "data_confidence": 4,
        "data_asof": _DATE,
        "sources": ["postgres:indicators"],
        "findings": [_finding()],
        "narrative": "RSI14 sits at 62.3, up from 58 last week.",
        "changes_since_last_run": "RSI crossed above 60.",
        "data_gaps": [_gap()],
    }
    base.update(overrides)
    return base


def _valid_r3(**overrides: object) -> dict[str, object]:
    base: dict[str, object] = {
        "schema_version": 1,
        "ticker": "BBCA",
        "date": _DATE,
        "agent_id": "R3",
        "data_confidence": 4,
        "data_asof": _DATE,
        "sources": ["analysis/BBCA/2026-08-25/a2.md"],
        "findings": [_finding()],
        "narrative": "Technical momentum strengthened since last review.",
        "changes_since_last_run": "Momentum improved.",
        "data_gaps": [_gap()],
        "thesis_status": "STRENGTHENED",
        "disconfirming_evidence": "No disconfirming evidence found this cycle.",
        "citations": [{"agent_id": "A2", "label": "rsi14", "value": "62.3"}],
    }
    base.update(overrides)
    return base


# --- Test 1 -----------------------------------------------------------------


def test_rejects_rating_vocabulary() -> None:
    with pytest.raises(ValidationError) as exc:
        AnalysisArtifact(**_valid_a2(narrative="the stock looks undervalued"))
    msg = str(exc.value)
    assert "HARD RULE 1" in msg
    assert "PIPE-05" in msg
    assert "undervalued" in msg


# --- Test 2 -------------------------------------------------------------------


def test_rejects_rating_token_buy() -> None:
    with pytest.raises(ValidationError):
        AnalysisArtifact(**_valid_a2(narrative="rating: BUY"))


# --- Test 3: false-positive guard --------------------------------------------


def test_foreign_buy_does_not_trip_gate() -> None:
    artifact = AnalysisArtifact(
        **_valid_a2(
            findings=[_finding(label="foreign_buy_idr", value="1200000000")],
            narrative="foreign buy value rose and ForeignBuy is up sharply this week.",
        )
    )
    assert artifact.agent_id == "A2"


# --- Test 4: structured fields also gated ------------------------------------


def test_rating_vocabulary_in_finding_label_raises() -> None:
    with pytest.raises(ValidationError):
        AnalysisArtifact(**_valid_a2(findings=[_finding(label="target price estimate")]))


def test_rating_vocabulary_in_finding_value_raises() -> None:
    with pytest.raises(ValidationError):
        AnalysisArtifact(**_valid_a2(findings=[_finding(value="looks undervalued")]))


# --- Test 5 -------------------------------------------------------------------


def test_rejects_empty_data_gaps() -> None:
    with pytest.raises(ValidationError):
        AnalysisArtifact(**_valid_a2(data_gaps=[]))
    with pytest.raises(ValidationError):
        AnalysisArtifact(**_valid_r3(data_gaps=[]))


# --- Test 6 -------------------------------------------------------------------


def test_requires_data_asof() -> None:
    payload = _valid_a2()
    del payload["data_asof"]
    with pytest.raises(ValidationError):
        AnalysisArtifact(**payload)


def test_finding_requires_as_of() -> None:
    bad_finding = _finding()
    del bad_finding["as_of"]
    with pytest.raises(ValidationError):
        Finding(**bad_finding)


# --- Test 7 -------------------------------------------------------------------


def test_r3_requires_disconfirming_evidence() -> None:
    with pytest.raises(ValidationError):
        AnalysisArtifact(**_valid_r3(disconfirming_evidence=None))
    with pytest.raises(ValidationError):
        AnalysisArtifact(**_valid_r3(disconfirming_evidence="   "))


# --- Test 8 -------------------------------------------------------------------


def test_r3_requires_thesis_status() -> None:
    with pytest.raises(ValidationError):
        AnalysisArtifact(**_valid_r3(thesis_status=None))


def test_a2_may_not_set_thesis_status() -> None:
    with pytest.raises(ValidationError):
        AnalysisArtifact(**_valid_a2(thesis_status="INTACT"))


# --- Test 9 -------------------------------------------------------------------


def test_r3_requires_citations() -> None:
    with pytest.raises(ValidationError):
        AnalysisArtifact(**_valid_r3(citations=[]))


def test_a2_may_not_carry_citations() -> None:
    with pytest.raises(ValidationError):
        AnalysisArtifact(
            **_valid_a2(citations=[{"agent_id": "A2", "label": "rsi14", "value": "62.3"}])
        )


# --- Test 10 ------------------------------------------------------------------


def test_r3_not_gated_on_valuation_phrases_in_narrative() -> None:
    artifact = AnalysisArtifact(
        **_valid_r3(narrative="The thesis's stated fair value and target price are unchanged.")
    )
    assert artifact.agent_id == "R3"


def test_r3_still_forbidden_from_rating_literal() -> None:
    with pytest.raises(ValidationError):
        AnalysisArtifact(**_valid_r3(narrative="proposed status leans toward STRONG_BUY"))


# --- Test 11 ------------------------------------------------------------------


def test_citation_numeric_label_requires_numeric_value() -> None:
    with pytest.raises(ValidationError):
        Citation(agent_id="A2", label="rsi14", value="elevated")


def test_citation_numeric_label_with_numeric_value_ok() -> None:
    citation = Citation(agent_id="A2", label="rsi14", value="62.3")
    assert citation.value == "62.3"


# --- Test 12 ------------------------------------------------------------------


def test_extra_top_level_key_raises() -> None:
    with pytest.raises(ValidationError):
        AnalysisArtifact(**_valid_a2(unexpected_field="nope"))


# --- Test 13 ------------------------------------------------------------------


def test_gap_note_tier_restricted_to_gap_tier_literal() -> None:
    for tier in get_args(GapTier):
        GapNote(tier=tier, detail="ok")
    with pytest.raises(ValidationError):
        GapNote(tier="NOT_A_TIER", detail="ok")


# --- rating_vocabulary_hits helper --------------------------------------------


def test_rating_vocabulary_hits_helper() -> None:
    assert rating_vocabulary_hits("foreign buy value rose and ForeignBuy is up") == ()
    assert "undervalued" in [h.lower() for h in rating_vocabulary_hits("looks undervalued")]
    assert rating_vocabulary_hits("rating: BUY")
