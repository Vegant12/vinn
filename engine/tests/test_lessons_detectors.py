"""D-06 conformance detectors."""
from __future__ import annotations

import datetime as dt
import re
import uuid
from pathlib import Path

from engine.analysis.artifact_io import parse_artifact
from engine.reflection.detectors import (
    detect_all,
    detect_override_reason_short,
    detect_pending_decision_unresolved,
    detect_r3_thin_disconfirming_evidence,
    detect_thesis_edit_without_invalidator_update,
)
from engine.reflection.evidence import EvidenceBundle, R3Record, ThesisRevision
from engine.schema.lesson import citation_key
from engine.schema.override import OverrideEntry
from mcp_servers.idx_journal.tools.writes import _append_event_row, _render_event_row

REPO_ROOT = Path(__file__).resolve().parents[2]
POS = (REPO_ROOT / "engine/tests/fixtures/position_valid.md").read_text(encoding="utf-8")
R3 = (REPO_ROOT / "analysis/BBRI/2026-09-10/r3.md").read_text(encoding="utf-8")
D = dt.date(2026, 9, 1)


def _bundle(
    revs: tuple[ThesisRevision, ...] = (),
    overrides: tuple[OverrideEntry, ...] = (),
    r3: tuple[R3Record, ...] = (),
) -> EvidenceBundle:
    return EvidenceBundle(head="a" * 40, revisions=revs, overrides=overrides, r3_artifacts=r3)


def _rev(n: int, before: str | None, after: str | None, ticker: str = "BBCA",
         day: int = 1) -> ThesisRevision:
    return ThesisRevision(
        sha=f"{n:040x}", path=f"positions/{ticker}.md", ticker=ticker,
        date=dt.date(2026, 9, day), subject="s", before=before, after=after,
    )


def _event(text: str, kind: str, day: int = 2) -> str:
    return _append_event_row(text, _render_event_row(dt.date(2026, 9, day), kind, "note", None))


def _override(reason: str) -> OverrideEntry:
    return OverrideEntry.model_validate({
        "schema_version": 1, "id": str(uuid.uuid4()), "ts": "2026-09-01",
        "category": "RISK_BLOCK", "subject": "BBCA", "check_id": "liquidity",
        "blocked_field": "size", "engine_verdict": "blocked", "operator_decision": "PROCEED",
        "reason": reason, "recorded_at": "2026-09-01", "source": "MANUAL",
    })


def _r3(status: str, text: str) -> R3Record:
    art = parse_artifact(R3).model_copy(
        update={"thesis_status": status, "disconfirming_evidence": text}
    )
    return R3Record(path="analysis/BBRI/2026-09-10/r3.md", ticker="BBRI",
                    date=dt.date(2026, 9, 10), artifact=art)


def test_empty_bundle() -> None:
    assert detect_all(_bundle()) == ()


def test_thesis_edit_conviction_only() -> None:
    after = POS.replace("conviction: 3", "conviction: 4")
    c = detect_thesis_edit_without_invalidator_update(_bundle((_rev(1, POS, after),)))
    assert c is not None and len(c.instances) == 1
    assert c.instances[0].citation.type == "thesis_diff"


def test_thesis_edit_with_invalidator_change() -> None:
    after = POS.replace("conviction: 3", "conviction: 4")
    after = re.sub(r"(invalidators:\n)", r"\1  - brand new invalidator\n", after, count=1)
    assert after != POS
    assert detect_thesis_edit_without_invalidator_update(_bundle((_rev(1, POS, after),))) is None


def test_thesis_edit_creation_and_event_only() -> None:
    assert detect_thesis_edit_without_invalidator_update(_bundle((_rev(1, None, POS),))) is None
    ev = _rev(2, POS, _event(POS, "REVIEW"))
    assert detect_thesis_edit_without_invalidator_update(_bundle((ev,))) is None


def test_override_reason_boundary() -> None:
    short, ok = _override("x" * 39), _override("x" * 40)
    c = detect_override_reason_short(_bundle(overrides=(short, ok)))
    assert c is not None and len(c.instances) == 1
    assert c.instances[0].citation.type == "override"
    assert detect_override_reason_short(_bundle(overrides=(ok,))) is None


def test_r3_thin_boundaries() -> None:
    c = detect_r3_thin_disconfirming_evidence(_bundle(r3=(_r3("WEAKENED", "y" * 199),)))
    assert c is not None and c.instances[0].citation.type == "artifact"
    assert detect_r3_thin_disconfirming_evidence(_bundle(r3=(_r3("INTACT", "y"),))) is None
    assert detect_r3_thin_disconfirming_evidence(
        _bundle(r3=(_r3("WEAKENED", "y" * 200),))
    ) is None


def test_pending_resolved_by_decision() -> None:
    r1 = _rev(1, POS, _event(POS, "PENDING_DECISION"), day=2)
    r2 = _rev(2, r1.after, _event(r1.after or "", "DECISION", 3), day=3)
    assert detect_pending_decision_unresolved(_bundle((r1, r2))) is None


def test_pending_unresolved_and_review_does_not_resolve() -> None:
    r1 = _rev(1, POS, _event(POS, "PENDING_DECISION"), day=2)
    r2 = _rev(2, r1.after, _event(r1.after or "", "REVIEW", 3), day=3)
    c = detect_pending_decision_unresolved(_bundle((r1, r2)))
    assert c is not None and len(c.instances) == 1
    assert citation_key(c.instances[0].citation) == f"thesis_diff:{r1.sha}:{r1.path}"


def test_instances_sorted_and_distinct() -> None:
    a = _rev(2, POS, _event(POS, "PENDING_DECISION"), ticker="BBRI", day=5)
    b = _rev(1, POS, _event(POS, "PENDING_DECISION"), ticker="BBCA", day=2)
    c = detect_pending_decision_unresolved(_bundle((a, b)))
    assert c is not None
    keys = [(i.citation.date, citation_key(i.citation)) for i in c.instances]
    assert keys == sorted(keys) and len(set(keys)) == 2
