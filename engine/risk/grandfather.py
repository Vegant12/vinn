"""engine/risk/grandfather.py -- RISK-04, D-13. Loader and subject lookup for
`policy/grandfathered_breaches.yml`.

Per 05-RESEARCH.md Pitfall 5: `grandfather_for` is a STATIC SUBJECT LOOKUP against the three
named, dated exceptions -- not a proposed-trade simulation. Phase 5 has no "proposed trade"
input; it evaluates the current committed book read from `positions/*.md`.
"""
from __future__ import annotations

from pathlib import Path

from ruamel.yaml import YAML

from engine.schema.grandfathered import (
    GrandfatheredBreach,
    GrandfatheredFile,
    GrandfatheredFileAdapter,
    SubjectType,
)

DEFAULT_PATH = Path("policy/grandfathered_breaches.yml")


def load_grandfathered(path: Path | None = None) -> GrandfatheredFile:
    """Load and validate `policy/grandfathered_breaches.yml` (or an equivalent file)."""
    target = path if path is not None else DEFAULT_PATH
    yaml = YAML(typ="safe")
    with target.open("r", encoding="utf-8") as fh:
        raw = yaml.load(fh)
    return GrandfatheredFileAdapter.validate_python(raw)


def grandfather_for(
    file: GrandfatheredFile, *, subject_type: SubjectType, subject: str, observed_pct: float
) -> GrandfatheredBreach | None:
    """The grandfathered exception covering this breach, or None when the breach is NEW.

    RISK-04, per 05-RESEARCH.md Pitfall 5: this is a STATIC SUBJECT LOOKUP against the three
    named, dated exceptions -- not a proposed-trade simulation. Phase 5 has no "proposed trade"
    input; it evaluates the current committed book read from positions/*.md.

    Returns None (-> BLOCK) when no entry matches the subject, OR when the breach has deepened
    past `deepening_tolerance_pp` percentage points beyond the grandfathered weight -- at that
    point the exception no longer describes the position as it stood on `dated`, and IPS.md is
    explicit that grandfathering "is not a general license to exceed the caps."
    """
    for entry in file.breaches:
        if entry.subject_type != subject_type:
            continue
        if entry.subject_type == "position":
            matches = entry.subject == subject
        else:
            matches = entry.subject.strip().lower() == subject.strip().lower()
        if not matches:
            continue
        if observed_pct > entry.weight_pct + file.deepening_tolerance_pp:
            return None
        return entry
    return None
