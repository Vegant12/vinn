"""Lesson schema: REFL-05, D-08, D-09, code-owned counts."""
from __future__ import annotations

from typing import Any

import pytest
from pydantic import ValidationError

from engine.schema.lesson import LessonAdapter

OV_ID = "11111111-1111-4111-8111-111111111111"


def _base(**overrides: Any) -> dict[str, Any]:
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
    return d


def _bad(match: str, **overrides: Any) -> None:
    with pytest.raises(ValidationError, match=match):
        LessonAdapter.validate_python(_base(**overrides))


HYP = "Edits are made without revisiting the pending decision first."


def test_valid_unpromoted() -> None:
    assert LessonAdapter.validate_python(_base()).instance_count == 2


def test_unpromoted_with_hypothesis() -> None:
    _bad("D-08", hypothesis=HYP)


def test_active_without_hypothesis() -> None:
    _bad("REFL-05", status="active")


def test_active_with_hypothesis_ok() -> None:
    assert LessonAdapter.validate_python(_base(status="active", hypothesis=HYP)).status == "active"


def test_superseded_needs_reason() -> None:
    _bad("D-09", status="superseded")


def test_superseded_ok() -> None:
    for hyp in (None, HYP):
        LessonAdapter.validate_python(
            _base(status="superseded", superseded_reason="replaced", hypothesis=hyp)
        )


def test_instance_count_mismatch() -> None:
    _bad("instance_count", instance_count=3)


def test_dates_mismatch() -> None:
    _bad("first_seen", first_seen="2026-08-01")


def test_duplicate_citation() -> None:
    c = _base()["citations"][0]
    _bad("duplicate", citations=[c, c])


@pytest.mark.parametrize("sha", ["a" * 39, "A" * 40])
def test_bad_sha(sha: str) -> None:
    c = _base()["citations"]
    c[0]["sha"] = sha
    _bad("sha", citations=c)


def test_artifact_date_path_mismatch() -> None:
    _bad(
        "differs",
        id="L-r3_thin_disconfirming_evidence-1",
        kind="r3_thin_disconfirming_evidence",
        instance_count=1,
        first_seen="2026-09-01",
        last_seen="2026-09-01",
        citations=[{"type": "artifact", "path": "analysis/BBCA/2026-09-02/r3.md",
                    "date": "2026-09-01"}],
    )


def test_artifact_ok() -> None:
    LessonAdapter.validate_python(_base(
        id="L-r3_thin_disconfirming_evidence-1",
        kind="r3_thin_disconfirming_evidence",
        instance_count=1, first_seen="2026-09-02", last_seen="2026-09-02",
        citations=[{"type": "artifact", "path": "analysis/BBCA/2026-09-02/r3.md",
                    "date": "2026-09-02"}],
    ))


def test_citation_type_must_match_kind() -> None:
    _bad("does not match kind", id="L-override_reason_short-1", kind="override_reason_short")


def test_override_kind_ok() -> None:
    LessonAdapter.validate_python(_base(
        id="L-override_reason_short-1", kind="override_reason_short",
        instance_count=1, first_seen="2026-09-02", last_seen="2026-09-02",
        citations=[{"type": "override", "id": OV_ID, "date": "2026-09-02"}],
    ))


def test_id_prefix() -> None:
    _bad("must start with", id="L-override_reason_short-1")


def test_extra_key() -> None:
    _bad("extra|Extra", bogus=1)


@pytest.mark.parametrize("obs", ["too short", "x" * 801])
def test_observation_length(obs: str) -> None:
    _bad("observation", observation=obs)
