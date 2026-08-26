"""engine/tests/test_artifact_io.py -- PIPE-18.

Covers the 10 behaviors in 09-03-PLAN.md Task 2: the exact `analysis/<ticker>/<date>/<agent>.md`
path convention, round-trip fidelity, the deterministic-render / one-line-diff discipline, and
that `parse_artifact` never silently swallows a hard-rule violation or a missing frontmatter
block.

Fixture helpers are duplicated locally rather than imported from test_analysis_artifact.py,
matching how engine/tests/ already keeps fixtures local to each test module.
"""
from __future__ import annotations

import datetime as dt
import difflib

import frontmatter
import pytest
from pydantic import ValidationError

from engine.analysis.artifact_io import artifact_rel_path, parse_artifact, render_artifact
from engine.journal.frontmatter_io import RuamelYAMLHandler
from engine.schema.analysis_artifact import AnalysisArtifact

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


# --- Test 1 -------------------------------------------------------------------


def test_artifact_rel_path() -> None:
    assert (
        artifact_rel_path(ticker="BBCA", date=dt.date(2026, 8, 25), agent_id="A2")
        == "analysis/BBCA/2026-08-25/a2.md"
    )


# --- Test 2 -------------------------------------------------------------------


def test_round_trip_a2() -> None:
    art = AnalysisArtifact(**_valid_a2())
    assert parse_artifact(render_artifact(art)) == art


# --- Test 3 -------------------------------------------------------------------


def test_round_trip_r3() -> None:
    art = AnalysisArtifact(**_valid_r3())
    assert parse_artifact(render_artifact(art)) == art


# --- Test 4 -------------------------------------------------------------------


def test_render_has_frontmatter_delimiters() -> None:
    rendered = render_artifact(AnalysisArtifact(**_valid_a2()))
    assert rendered.startswith("---\n")
    assert rendered.count("---") >= 2


# --- Test 5 -------------------------------------------------------------------


def test_render_body_has_blueprint_headings_a2() -> None:
    rendered = render_artifact(AnalysisArtifact(**_valid_a2()))
    assert "## Findings" in rendered
    assert "## Changes since last run" in rendered
    assert "## Data gaps" in rendered


def test_render_body_has_r3_only_headings() -> None:
    rendered = render_artifact(AnalysisArtifact(**_valid_r3()))
    assert "## Thesis status" in rendered
    assert "## Disconfirming evidence" in rendered
    assert "## Citations" in rendered


# --- Test 6 -------------------------------------------------------------------


def test_render_uses_lf_only() -> None:
    rendered = render_artifact(AnalysisArtifact(**_valid_a2()))
    assert "\r" not in rendered


# --- Test 7 -------------------------------------------------------------------


def test_render_is_deterministic() -> None:
    art = AnalysisArtifact(**_valid_a2())
    assert render_artifact(art) == render_artifact(art)


# --- Test 8 -------------------------------------------------------------------


def test_one_field_change_produces_small_diff() -> None:
    before = render_artifact(AnalysisArtifact(**_valid_a2()))
    after = render_artifact(AnalysisArtifact(**_valid_a2(sources=["postgres:ohlcv"])))
    diff_lines = [
        line
        for line in difflib.unified_diff(before.splitlines(), after.splitlines(), lineterm="")
        if (line.startswith("+") or line.startswith("-"))
        and not line.startswith("+++")
        and not line.startswith("---")
    ]
    assert len(diff_lines) <= 3, diff_lines


# --- Test 9 -------------------------------------------------------------------


def test_parse_artifact_hard_rule_violation_raises() -> None:
    art = AnalysisArtifact(**_valid_a2())
    rendered = render_artifact(art)
    # Simulate a hand-edited artifact on disk that violates PIPE-07 (empty data_gaps): parse
    # the frontmatter, mutate the metadata dict directly, re-dump with the same handler.
    handler = RuamelYAMLHandler()
    post = frontmatter.loads(rendered, handler=handler)
    post.metadata["data_gaps"] = []
    corrupted = frontmatter.dumps(post, handler=handler)
    with pytest.raises(ValidationError):
        parse_artifact(corrupted)


# --- Test 10 ------------------------------------------------------------------


def test_parse_artifact_no_frontmatter_raises_value_error() -> None:
    with pytest.raises(ValueError, match="no YAML frontmatter"):
        parse_artifact("# Just a markdown file\n\nNo frontmatter here.\n")
