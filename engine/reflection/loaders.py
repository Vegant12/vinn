"""engine/reflection/loaders.py -- policy loaders for Phase 18 (REFL-06, REFL-07, D-07, D-12).

Floor: policy/IPS.md frontmatter key `min_lesson_occurrences`. Banned terms: a tunable regex list
in policy/lessons_banned_terms.yml. Deliberately separate from `rating_vocabulary_hits`.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Annotated, Literal

import frontmatter
import ruamel.yaml
import ruamel.yaml.error
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from engine.schema.override import OverrideEntry, OverrideEntryAdapter

IPS_PATH = Path("policy/IPS.md")
BANNED_TERMS_PATH = Path("policy/lessons_banned_terms.yml")
OVERRIDES_PATH = Path("ledger/overrides.jsonl")
FLOOR_KEY = "min_lesson_occurrences"


class LessonPolicyError(ValueError):
    """A reflection policy input is missing or malformed."""


def parse_lesson_floor(text: str, *, source: str) -> int:
    try:
        meta = frontmatter.loads(text).metadata
    except Exception as exc:  # malformed YAML frontmatter
        raise LessonPolicyError(f"{source}: unreadable frontmatter: {exc}") from exc
    if FLOOR_KEY not in meta:
        raise LessonPolicyError(f"{source}: frontmatter key {FLOOR_KEY!r} is missing")
    val = meta[FLOOR_KEY]
    if isinstance(val, bool) or not isinstance(val, int) or val < 1:
        raise LessonPolicyError(f"{source}: {FLOOR_KEY} must be an integer >= 1, got {val!r}")
    return val


def load_lesson_floor(path: Path = IPS_PATH) -> int:
    return parse_lesson_floor(path.read_text(encoding="utf-8"), source=str(path))


class BannedTerm(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    term_class: Annotated[str, Field(pattern=r"^[a-z_]+$")]
    pattern: Annotated[str, Field(min_length=1)]

    @field_validator("pattern")
    @classmethod
    def _compiles(cls, v: str) -> str:
        try:
            re.compile(v, re.IGNORECASE)
        except re.error as exc:
            raise ValueError(f"pattern does not compile: {exc}") from exc
        return v


class BannedTermsPolicy(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal[1]
    terms: Annotated[tuple[BannedTerm, ...], Field(min_length=1)]


def parse_banned_terms(text: str, *, source: str) -> BannedTermsPolicy:
    try:
        raw = ruamel.yaml.YAML(typ="safe").load(text)
        return BannedTermsPolicy.model_validate(raw)
    except (ValidationError, ruamel.yaml.error.YAMLError) as exc:
        raise LessonPolicyError(f"{source}: invalid banned-terms policy: {exc}") from exc


def load_banned_terms(path: Path = BANNED_TERMS_PATH) -> BannedTermsPolicy:
    return parse_banned_terms(path.read_text(encoding="utf-8"), source=str(path))


def banned_term_hits(text: str, policy: BannedTermsPolicy) -> tuple[str, ...]:
    return tuple(
        sorted(
            {
                t.term_class
                for t in policy.terms
                if re.search(t.pattern, text, re.IGNORECASE)
            }
        )
    )


def parse_override_rows(text: str, *, source: str) -> tuple[OverrideEntry, ...]:
    rows: list[OverrideEntry] = []
    for lineno, line in enumerate(text.splitlines(), start=1):
        if not line.strip():
            continue
        try:
            rows.append(OverrideEntryAdapter.validate_python(json.loads(line)))
        except (ValueError, ValidationError) as exc:  # JSONDecodeError is a ValueError
            raise LessonPolicyError(f"{source}:{lineno}: {exc}") from exc
    return tuple(rows)
