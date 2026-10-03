"""Loaders for the Phase 18 floor, banned terms and override rows."""
from __future__ import annotations

from pathlib import Path

import pytest

from engine.reflection.loaders import (
    LessonPolicyError,
    banned_term_hits,
    load_banned_terms,
    load_lesson_floor,
    parse_banned_terms,
    parse_lesson_floor,
    parse_override_rows,
)

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_floor_parses() -> None:
    assert parse_lesson_floor("---\nmin_lesson_occurrences: 3\n---\n# IPS", source="t") == 3


@pytest.mark.parametrize(
    "text",
    [
        "---\nother: 1\n---\n# IPS",
        '---\nmin_lesson_occurrences: "3"\n---\n# IPS',
        "---\nmin_lesson_occurrences: true\n---\n# IPS",
        "---\nmin_lesson_occurrences: 0\n---\n# IPS",
        "# IPS only",
    ],
)
def test_floor_rejects(text: str) -> None:
    with pytest.raises(LessonPolicyError, match="min_lesson_occurrences"):
        parse_lesson_floor(text, source="t")


def test_real_floor() -> None:
    assert load_lesson_floor(REPO_ROOT / "policy/IPS.md") == 3


def test_banned_terms_reject_bad() -> None:
    with pytest.raises(LessonPolicyError):
        parse_banned_terms(
            "schema_version: 1\nterms:\n  - term_class: x\n    pattern: '('\n", source="t"
        )
    with pytest.raises(LessonPolicyError):
        parse_banned_terms("schema_version: 1\nterms: []\n", source="t")


def test_banned_hits() -> None:
    pol = load_banned_terms(REPO_ROOT / "policy/lessons_banned_terms.yml")
    assert len(pol.terms) == 20
    assert "hit_rate" in banned_term_hits("the hit rate was high", pol)
    assert banned_term_hits("thesis edited without invalidator update", pol) == ()
    assert "bare_percentage" in banned_term_hits("up 12%", pol)


def test_override_rows() -> None:
    assert parse_override_rows("", source="s") == ()
    with pytest.raises(LessonPolicyError, match=r"s:2"):
        parse_override_rows("\nnot json\n", source="s")
