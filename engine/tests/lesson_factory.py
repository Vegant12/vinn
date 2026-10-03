"""Shared valid-Lesson builder for the lessons tests."""
from __future__ import annotations

from typing import Any

from engine.schema.lesson import Lesson, LessonAdapter

HYP = "Edits are made without revisiting the pending decision first."


def make_lesson(**overrides: Any) -> Lesson:
    d: dict[str, Any] = {
        "schema_version": 1,
        "id": "L-pending_decision_unresolved-1",
        "kind": "pending_decision_unresolved",
        "status": "unpromoted",
        "observation": "Pending decision markers stayed unresolved across two thesis edits.",
        "hypothesis": None,
        "citations": [
            {"type": "thesis_diff", "sha": "a" * 40, "path": "positions/BBCA.md",
             "date": "2026-08-26"},
            {"type": "thesis_diff", "sha": "b" * 40, "path": "positions/BBCA.md",
             "date": "2026-09-10"},
        ],
        "instance_count": 2,
        "first_seen": "2026-08-26",
        "last_seen": "2026-09-10",
        "superseded_reason": None,
    }
    d.update(overrides)
    return LessonAdapter.validate_python(d)
