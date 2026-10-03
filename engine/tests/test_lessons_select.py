"""floor_violations and select_active (REFL-06, D-11)."""
from __future__ import annotations

from typing import Any

from engine.reflection.select import floor_violations, select_active
from engine.schema.lesson import Lesson
from engine.tests.lesson_factory import HYP, make_lesson


def _cits(n: int, month: int = 8) -> dict[str, Any]:
    cits = [
        {"type": "thesis_diff", "sha": f"{i:x}" * 40, "path": "positions/BBCA.md",
         "date": f"2026-{month:02d}-{i + 1:02d}"}
        for i in range(n)
    ]
    return {
        "citations": cits, "instance_count": n,
        "first_seen": cits[0]["date"], "last_seen": cits[-1]["date"],
    }


def _active(n: int, i: int, month: int = 8, **kw: Any) -> Lesson:
    kw.setdefault("hypothesis", HYP)
    return make_lesson(id=f"L-pending_decision_unresolved-{i}", status="active",
                       **_cits(n, month), **kw)


def test_active_below_floor() -> None:
    out = floor_violations([_active(2, 1)], floor=3)
    assert len(out) == 1 and "L-pending_decision_unresolved-1" in out[0]


def test_unpromoted_at_floor() -> None:
    out = floor_violations([make_lesson(**_cits(3))], floor=3)
    assert len(out) == 1 and "must be promoted" in out[0]


def test_superseded_ignored_and_clean() -> None:
    sup = make_lesson(status="superseded", superseded_reason="retired", **_cits(1))
    assert floor_violations([sup, _active(3, 2)], floor=3) == []


def test_only_active_floor_met() -> None:
    unpromoted = make_lesson(id="L-pending_decision_unresolved-3", **_cits(3))
    ls = [_active(2, 1), _active(3, 2), unpromoted]
    sel, omitted = select_active(ls, floor=3)
    assert [x.id for x in sel] == ["L-pending_decision_unresolved-2"] and omitted == 0


def test_order_last_seen_desc_then_id() -> None:
    ls = [_active(3, 1, month=7), _active(3, 2, month=9), _active(3, 3, month=9)]
    sel, _ = select_active(ls, floor=3)
    assert [x.id[-1] for x in sel] == ["2", "3", "1"]


def test_count_cap() -> None:
    ls = [_active(3, i) for i in range(1, 8)]
    sel, omitted = select_active(ls, floor=3)
    assert len(sel) == 5 and omitted == 2


def test_char_cap_skips_and_continues() -> None:
    big = "x" * 700
    ls = [
        _active(3, 1, month=9, observation=big, hypothesis=big),  # 1400 chars
        _active(3, 2, month=8, observation=big, hypothesis=big),  # would reach 2800: skipped
        _active(3, 3, month=7),  # small: fits
    ]
    sel, omitted = select_active(ls, floor=3)
    assert [x.id[-1] for x in sel] == ["1", "3"] and omitted == 1
