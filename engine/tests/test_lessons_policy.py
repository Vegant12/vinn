"""REFL-07 / D-05 / D-12 CI guard over the REAL policy/lessons.md.

A red banner test after the first graded prediction lands is intended: rerun
`uv run python scripts/run_reflection.py` to refresh the file (operator-confirmed A2).
A shallow clone with thesis_diff citations fails as unverifiable; it never passes.
"""
from __future__ import annotations

import datetime as dt
import subprocess
import uuid
from pathlib import Path

import pytest

from engine.journal.backend import LocalCloneBackend
from engine.ledger.store import LEDGER_PATH, graded_count, read_predictions
from engine.reflection.loaders import (
    BANNED_TERMS_PATH,
    IPS_PATH,
    OVERRIDES_PATH,
    banned_term_hits,
    load_banned_terms,
    load_lesson_floor,
    parse_override_rows,
)
from engine.reflection.render import banner_region, parse_lessons, render_lessons
from engine.reflection.select import floor_violations
from engine.reflection.validate import check_lessons_file, resolve_citation, text_violations
from engine.schema.lesson import Lesson, OverrideCitation, ThesisDiffCitation

REPO_ROOT = Path(__file__).resolve().parents[2]
LESSONS_PATH = REPO_ROOT / "policy" / "lessons.md"
RERUN = "rerun `uv run python scripts/run_reflection.py`"

POLICY = load_banned_terms(REPO_ROOT / BANNED_TERMS_PATH)

EXAMPLES: dict[str, str] = {
    "hit_rate": "the hit rate of these calls",
    "win_rate": "a high win rate",
    "success_rate": "the success rate was low",
    "accuracy": "improved accuracy",
    "percent_correct": "percent correct",
    "percent_word": "ten percent of cases",
    "bare_percentage": "up 12%",
    "probability": "high probability",
    "odds": "better odds",
    "likelihood": "likely to recur",
    "confidence_interval": "a wide confidence interval",
    "statistical": "statistically significant",
    "brier": "a brier score",
    "alpha": "generated alpha",
    "outperform": "will outperform",
    "edge": "a clear edge",
    "calibration": "poorly calibrated",
    "expected_value": "positive expected value",
    "track_record": "a strong track record",
    "call_quality": "a good call",
}


def _text() -> str:
    return LESSONS_PATH.read_text("utf-8")


def _lesson(
    *, status: str = "unpromoted", count: int = 1, hypothesis: str | None = None
) -> Lesson:
    date = dt.date(2026, 9, 1)
    cites = tuple(
        OverrideCitation(type="override", id=uuid.UUID(int=i + 1), date=date)
        for i in range(count)
    )
    return Lesson(
        schema_version=1,
        id="L-override_reason_short-1",
        kind="override_reason_short",
        status=status,  # type: ignore[arg-type]
        observation="Override reasons were recorded in a single short sentence.",
        hypothesis=hypothesis,
        citations=cites,
        instance_count=count,
        first_seen=date,
        last_seen=date,
    )


def test_lessons_file_parses() -> None:
    parse_lessons(_text())


def test_banner_matches_live_graded_count() -> None:
    banner = parse_lessons(_text()).graded_predictions
    live = graded_count(read_predictions(REPO_ROOT / LEDGER_PATH))
    assert banner == live, (
        f"policy/lessons.md banner says {banner} graded predictions but "
        f"ledger/predictions.jsonl has {live}; {RERUN} to refresh it (REFL-07)"
    )


def test_banner_free_of_banned_terms() -> None:
    assert banned_term_hits(banner_region(_text()), POLICY) == ()


def test_lesson_values_free_of_banned_and_rating_language() -> None:
    for lesson in parse_lessons(_text()).lessons:
        assert text_violations(lesson, banned=POLICY) == []


def test_lessons_respect_floor() -> None:
    floor = load_lesson_floor(REPO_ROOT / IPS_PATH)
    v = floor_violations(parse_lessons(_text()).lessons, floor=floor)
    assert v == [], f"{v}; {RERUN}"


def test_every_citation_resolves() -> None:
    lessons = parse_lessons(_text()).lessons
    if any(isinstance(c, ThesisDiffCitation) for x in lessons for c in x.citations):
        shallow = subprocess.run(
            ["git", "rev-parse", "--is-shallow-repository"],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
        ).stdout.strip()
        if shallow == "true":
            pytest.fail("citations unverifiable (shallow clone): fetch full history")
    backend = LocalCloneBackend(REPO_ROOT)
    head = backend.head()
    ov_path = REPO_ROOT / OVERRIDES_PATH
    overrides = parse_override_rows(
        ov_path.read_text("utf-8") if ov_path.exists() else "", source=str(OVERRIDES_PATH)
    )
    problems = check_lessons_file(
        lessons,
        floor=load_lesson_floor(REPO_ROOT / IPS_PATH),
        banned=POLICY,
        resolve=lambda c: resolve_citation(c, backend=backend, head=head, overrides=overrides),
    )
    assert problems == []


def test_every_term_class_has_an_example() -> None:
    missing = {t.term_class for t in POLICY.terms} - set(EXAMPLES)
    assert not missing, f"add an example for new term class(es) {sorted(missing)}"


@pytest.mark.parametrize("cls", sorted(EXAMPLES))
def test_each_term_class_fires(cls: str) -> None:
    assert cls in banned_term_hits(EXAMPLES[cls], POLICY)


def test_clean_fixture_passes() -> None:
    text = render_lessons(
        [_lesson()], graded_predictions=0, evidence_through=dt.date(2026, 9, 1)
    ).decode("utf-8")
    parsed = parse_lessons(text)
    assert banned_term_hits(banner_region(text), POLICY) == ()
    assert all(text_violations(x, banned=POLICY) == [] for x in parsed.lessons)


def test_stale_banner_fixture_is_detected() -> None:
    text = render_lessons([], graded_predictions=1, evidence_through=None).decode("utf-8")
    assert parse_lessons(text).graded_predictions != 0


def test_floor_violating_fixture_is_detected() -> None:
    bad = _lesson(status="active", count=1, hypothesis="Short reasons may hide weak process.")
    text = render_lessons([bad], graded_predictions=0, evidence_through=None).decode("utf-8")
    parsed = parse_lessons(text)
    assert floor_violations(parsed.lessons, floor=2) != []
