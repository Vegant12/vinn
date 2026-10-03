"""engine/reflection/render.py -- REFL-07. Code-owned rendering of policy/lessons.md.

Pure text in / text out: no filesystem, no git. The banner is count-only (no calibration claims,
no percentages). YAML blocks go through ruamel round-trip config so diffs stay stable (never a
PyYAML dump).
"""
from __future__ import annotations

import datetime as dt
import io
import re
from collections.abc import Sequence
from dataclasses import dataclass

import ruamel.yaml
import ruamel.yaml.error
from pydantic import ValidationError

from engine.schema.lesson import Lesson, LessonAdapter

LESSONS_REL_PATH = "policy/lessons.md"
ENTRIES_HEADING = "## Entries"

_BANNER_RE = re.compile(r"^<!-- graded-predictions: (\d+) -->$", re.MULTILINE)
_EVIDENCE_RE = re.compile(r"^<!-- evidence-through: (\d{4}-\d{2}-\d{2}|none) -->$", re.MULTILINE)
_BLOCK_RE = re.compile(r"^```yaml\n(.*?)^```$", re.MULTILINE | re.DOTALL)
_STATUS_RANK = {"active": 0, "unpromoted": 1, "superseded": 2}

_RT = ruamel.yaml.YAML(typ="rt")
_RT.width = 4096
_RT.indent(mapping=2, sequence=4, offset=2)

_PREAMBLE = (
    "Written only by `scripts/run_reflection.py` through the idx-journal `write_lessons` tool;\n"
    "do not hand-edit. `active` entries met the occurrence floor in `policy/IPS.md` and are the\n"
    "only entries `get_lessons` hands to R3. `unpromoted` entries are observations below the\n"
    "floor and are never injected. `superseded` entries are retired and kept as history, never\n"
    "deleted (D-09)."
)


class LessonsFormatError(ValueError):
    """policy/lessons.md does not match the code-rendered shape."""


@dataclass(frozen=True)
class ParsedLessons:
    graded_predictions: int
    evidence_through: dt.date | None
    lessons: tuple[Lesson, ...]


def banner_sentence(graded_predictions: int) -> str:
    return (
        f"**Graded predictions in ledger/predictions.jsonl: {graded_predictions}.** Every entry "
        "below is a process-conformance record drawn from thesis diffs, the override log and "
        "stored R3 artifacts. No entry is a statement about investment outcomes."
    )


def _dump(lesson: Lesson) -> str:
    buf = io.StringIO()
    _RT.dump(lesson.model_dump(mode="json"), buf)
    return buf.getvalue()


def render_lessons(
    lessons: Sequence[Lesson], *, graded_predictions: int, evidence_through: dt.date | None
) -> bytes:
    ev_marker = evidence_through.isoformat() if evidence_through else "none"
    ev_text = evidence_through.isoformat() if evidence_through else "no evidence items found"
    head = (
        "# Lessons\n\n"
        f"<!-- graded-predictions: {graded_predictions} -->\n"
        f"{banner_sentence(graded_predictions)}\n\n"
        f"<!-- evidence-through: {ev_marker} -->\n"
        f"**Evidence through:** {ev_text}\n\n"
        f"{_PREAMBLE}\n\n"
        f"{ENTRIES_HEADING}\n\n"
    )
    ordered = sorted(lessons, key=lambda x: (_STATUS_RANK[x.status], x.id))
    if not ordered:
        body = "_No entries._\n"
    else:
        body = "\n".join(f"```yaml\n{_dump(x)}```\n" for x in ordered)
    return (head + body).encode("utf-8")


def banner_region(text: str) -> str:
    idx = text.find(f"\n{ENTRIES_HEADING}")
    return text if idx < 0 else text[:idx]


def parse_lessons(text: str) -> ParsedLessons:
    m = _BANNER_RE.search(text)
    if m is None:
        raise LessonsFormatError("graded-predictions banner line is missing")
    e = _EVIDENCE_RE.search(text)
    if e is None:
        raise LessonsFormatError("evidence-through line is missing")
    evidence = None if e.group(1) == "none" else dt.date.fromisoformat(e.group(1))
    safe = ruamel.yaml.YAML(typ="safe")
    lessons: list[Lesson] = []
    for i, block in enumerate(_BLOCK_RE.findall(text)):
        try:
            lessons.append(LessonAdapter.validate_python(safe.load(block)))
        except (ValidationError, ruamel.yaml.error.YAMLError) as exc:
            raise LessonsFormatError(f"lesson block {i}: {exc}") from exc
    return ParsedLessons(int(m.group(1)), evidence, tuple(lessons))
