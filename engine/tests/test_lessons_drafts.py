"""build_drafts: floor-derived status, supersede-never-delete."""
from __future__ import annotations

import datetime as dt

import pytest

from engine.reflection.detectors import Candidate, Instance
from engine.reflection.drafts import build_drafts
from engine.schema.lesson import ThesisDiffCitation
from engine.tests.lesson_factory import HYP, make_lesson

KIND = "pending_decision_unresolved"
THROUGH = dt.date(2026, 9, 10)


def _cand(n: int, kind: str = KIND) -> Candidate:
    insts = tuple(
        Instance(
            ThesisDiffCitation(
                type="thesis_diff", sha=f"{i + 1:040x}", path="positions/BBCA.md",
                date=dt.date(2026, 8, 1) + dt.timedelta(days=i),
            ),
            "s", None,
        )
        for i in range(n)
    )
    return Candidate(kind=kind, instances=insts)  # type: ignore[arg-type]


def test_new_below_floor() -> None:
    plan = build_drafts([_cand(2)], [], floor=3, evidence_through=THROUGH)
    (d,) = plan.drafts
    assert d.id == f"L-{KIND}-1" and d.status == "unpromoted"
    assert d.needs_observation and not d.needs_hypothesis
    assert plan.needs_prose()
    with pytest.raises(ValueError):
        plan.complete_lessons()


def test_promotion_at_floor() -> None:
    old = make_lesson()
    plan = build_drafts([_cand(3)], [old], floor=3, evidence_through=THROUGH)
    (d,) = plan.drafts
    assert d.id == old.id and d.status == "active"
    assert d.observation == old.observation and not d.needs_observation
    assert d.needs_hypothesis
    lesson = d.to_lesson(hypothesis=HYP)
    assert lesson.status == "active" and lesson.instance_count == 3


def test_active_falls_below_floor() -> None:
    old = make_lesson(status="active", hypothesis=HYP)
    plan = build_drafts([_cand(2)], [old], floor=3, evidence_through=THROUGH)
    (d,) = plan.drafts
    (ret,) = plan.retained
    assert ret.id == old.id and ret.status == "superseded"
    assert ret.superseded_reason == "instance count fell below the occurrence floor"
    assert d.id == f"L-{KIND}-2" and d.status == "unpromoted"
    assert d.observation == old.observation and not d.needs_prose
    assert len(plan.complete_lessons()) == 2


def test_kind_without_candidate_superseded() -> None:
    old = make_lesson()
    plan = build_drafts([], [old], floor=3, evidence_through=THROUGH)
    assert plan.drafts == ()
    (ret,) = plan.retained
    assert ret.status == "superseded"
    assert (ret.superseded_reason or "").startswith("no instances remain in the evidence")
    assert not plan.needs_prose()


def test_existing_superseded_carried_unchanged() -> None:
    sup = make_lesson(id=f"L-{KIND}-1", status="superseded", superseded_reason="old")
    plan = build_drafts([_cand(2)], [sup], floor=3, evidence_through=THROUGH)
    assert plan.retained == (sup,)
    assert plan.drafts[0].id == f"L-{KIND}-2"


def test_empty_everything() -> None:
    plan = build_drafts([], [], floor=3, evidence_through=None)
    assert plan.drafts == () and plan.retained == () and plan.complete_lessons() == ()
