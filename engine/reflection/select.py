"""engine/reflection/select.py -- REFL-06, D-11. Floor checks and capped injection selection."""
from __future__ import annotations

from collections.abc import Sequence

from engine.schema.lesson import Lesson

MAX_INJECTED_LESSONS = 5
MAX_INJECTED_CHARS = 2000


def floor_violations(lessons: Sequence[Lesson], *, floor: int) -> list[str]:
    out: list[str] = []
    for lesson in lessons:
        if lesson.status == "active" and lesson.instance_count < floor:
            out.append(
                f"{lesson.id}: active with instance_count {lesson.instance_count} "
                f"below floor {floor} (REFL-06)"
            )
        elif lesson.status == "unpromoted" and lesson.instance_count >= floor:
            out.append(
                f"{lesson.id}: unpromoted with instance_count {lesson.instance_count} "
                f"at or above floor {floor}; must be promoted -- rerun scripts/run_reflection.py"
            )
    return out


def select_active(
    lessons: Sequence[Lesson],
    *,
    floor: int,
    max_count: int = MAX_INJECTED_LESSONS,
    max_chars: int = MAX_INJECTED_CHARS,
) -> tuple[tuple[Lesson, ...], int]:
    eligible = sorted(
        (x for x in lessons if x.status == "active" and x.instance_count >= floor),
        key=lambda x: (-x.last_seen.toordinal(), x.id),
    )
    chosen: list[Lesson] = []
    total = 0
    for lesson in eligible:
        if len(chosen) >= max_count:
            break
        size = len(lesson.observation) + len(lesson.hypothesis or "")
        if total + size > max_chars:
            continue
        chosen.append(lesson)
        total += size
    return tuple(chosen), len(eligible) - len(chosen)
