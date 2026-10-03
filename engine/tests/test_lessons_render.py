"""render/parse of policy/lessons.md (REFL-07)."""
from __future__ import annotations

import datetime as dt
from pathlib import Path

import pytest

from engine.reflection.loaders import BANNED_TERMS_PATH, banned_term_hits, load_banned_terms
from engine.reflection.render import (
    LessonsFormatError,
    banner_region,
    banner_sentence,
    parse_lessons,
    render_lessons,
)
from engine.schema.analysis_artifact import rating_vocabulary_hits
from engine.tests.lesson_factory import HYP, make_lesson

REPO_ROOT = Path(__file__).resolve().parents[2]
D = dt.date(2026, 9, 10)


def _set() -> list:  # type: ignore[type-arg]
    return [
        make_lesson(id="L-pending_decision_unresolved-2", status="active", hypothesis=HYP),
        make_lesson(id="L-pending_decision_unresolved-1", status="unpromoted"),
        make_lesson(
            id="L-pending_decision_unresolved-3",
            status="superseded",
            superseded_reason="Replaced by a narrower entry.",
        ),
    ]


def test_empty_render() -> None:
    text = render_lessons([], graded_predictions=0, evidence_through=None).decode()
    assert "<!-- graded-predictions: 0 -->" in text
    assert "<!-- evidence-through: none -->" in text
    assert "## Entries" in text and "_No entries._" in text
    assert text.endswith("\n") and not text.endswith("\n\n")


def test_round_trip_is_byte_identical() -> None:
    first = render_lessons(_set(), graded_predictions=4, evidence_through=D)
    parsed = parse_lessons(first.decode())
    assert {x.id for x in parsed.lessons} == {x.id for x in _set()}
    assert parsed.graded_predictions == 4 and parsed.evidence_through == D
    again = render_lessons(
        parsed.lessons, graded_predictions=parsed.graded_predictions,
        evidence_through=parsed.evidence_through,
    )
    assert again == first
    assert set(parsed.lessons) == set(_set())


def test_order_is_status_then_id_regardless_of_input() -> None:
    a = render_lessons(_set(), graded_predictions=0, evidence_through=D)
    b = render_lessons(list(reversed(_set())), graded_predictions=0, evidence_through=D)
    assert a == b
    ids = [x.id for x in parse_lessons(a.decode()).lessons]
    assert ids == [
        "L-pending_decision_unresolved-2",
        "L-pending_decision_unresolved-1",
        "L-pending_decision_unresolved-3",
    ]


def test_missing_banner() -> None:
    with pytest.raises(LessonsFormatError, match="banner"):
        parse_lessons("# Lessons\n<!-- evidence-through: none -->\n")


def test_missing_evidence() -> None:
    with pytest.raises(LessonsFormatError, match="evidence"):
        parse_lessons("<!-- graded-predictions: 0 -->\n")


def test_bad_block_names_index() -> None:
    text = render_lessons(_set()[:1], graded_predictions=0, evidence_through=D).decode()
    text += "\n```yaml\nid: nope\n```\n"
    with pytest.raises(LessonsFormatError, match="lesson block 1"):
        parse_lessons(text)


def test_banner_sentence_is_clean() -> None:
    policy = load_banned_terms(REPO_ROOT / BANNED_TERMS_PATH)
    s = banner_sentence(0)
    assert banned_term_hits(s, policy) == ()
    assert rating_vocabulary_hits(s) == ()


def test_banner_region_excludes_entries() -> None:
    text = render_lessons(_set(), graded_predictions=1, evidence_through=D).decode()
    region = banner_region(text)
    assert "graded-predictions" in region and "```yaml" not in region
