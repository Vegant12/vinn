"""gather_evidence: git-sourced evidence at a pinned head (R-02)."""
from __future__ import annotations

import datetime as dt
import json
import re
from pathlib import Path

import pytest

from engine.reflection.evidence import EvidenceUnverifiable, gather_evidence
from engine.tests.conftest import git

REPO_ROOT = Path(__file__).resolve().parents[2]
POS = (REPO_ROOT / "engine/tests/fixtures/position_valid.md").read_text(encoding="utf-8")
R3 = (REPO_ROOT / "analysis/BBRI/2026-09-10/r3.md").read_text(encoding="utf-8")


def _commit(repo: Path, rel: str, text: str, msg: str) -> None:
    p = repo / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8", newline="\n")
    git(repo, "add", rel)
    git(repo, "commit", "-qm", msg)


def test_revisions_oldest_first(scratch_repo: Path) -> None:
    _commit(scratch_repo, "positions/BBCA.md", POS, "create")
    _commit(scratch_repo, "positions/BBCA.md", POS.replace("conviction: 3", "conviction: 4"), "e")
    b = gather_evidence(scratch_repo)
    assert len(b.revisions) == 2
    first, second = b.revisions
    assert first.before is None and first.after == POS
    assert second.before == first.after
    assert re.fullmatch(r"[0-9a-f]{40}", first.sha)
    assert isinstance(first.date, dt.date)
    assert first.ticker == "BBCA"
    assert b.head == git(scratch_repo, "rev-parse", "HEAD").strip()


def test_non_position_files_ignored(scratch_repo: Path) -> None:
    _commit(scratch_repo, "notes.md", "x", "n")
    _commit(scratch_repo, "positions/README.md", "x", "r")
    assert gather_evidence(scratch_repo).revisions == ()


def test_overrides_absent_and_empty(scratch_repo: Path) -> None:
    assert gather_evidence(scratch_repo).overrides == ()
    _commit(scratch_repo, "ledger/overrides.jsonl", "", "o")
    assert gather_evidence(scratch_repo).overrides == ()


def test_one_override_row(scratch_repo: Path) -> None:
    row = {
        "schema_version": 1, "id": "11111111-1111-4111-8111-111111111111",
        "ts": "2026-09-01", "category": "RISK_BLOCK", "subject": "BBCA",
        "check_id": "liquidity", "blocked_field": "size", "engine_verdict": "blocked",
        "operator_decision": "PROCEED", "reason": "short", "recorded_at": "2026-09-01",
        "source": "MANUAL",
    }
    _commit(scratch_repo, "ledger/overrides.jsonl", json.dumps(row) + "\n", "o")
    b = gather_evidence(scratch_repo)
    assert len(b.overrides) == 1
    assert b.evidence_through == dt.date(2026, 9, 1)


def test_r3_only(scratch_repo: Path) -> None:
    _commit(scratch_repo, "analysis/BBRI/2026-09-10/r3.md", R3, "r3")
    _commit(scratch_repo, "analysis/BBRI/2026-09-10/a4.md", "not parsed", "a4")
    b = gather_evidence(scratch_repo)
    assert len(b.r3_artifacts) == 1
    rec = b.r3_artifacts[0]
    assert rec.ticker == "BBRI" and rec.date == dt.date(2026, 9, 10)
    assert b.evidence_through == dt.date(2026, 9, 10)


def test_evidence_through_none_when_empty(scratch_repo: Path) -> None:
    assert gather_evidence(scratch_repo).evidence_through is None


def test_shallow_clone_refused(scratch_repo: Path, tmp_path: Path) -> None:
    _commit(scratch_repo, "positions/BBCA.md", POS, "a")
    _commit(scratch_repo, "positions/BBCA.md", POS + "\n", "b")
    dest = tmp_path / "shallow"
    git(tmp_path, "clone", "-q", "--depth", "1", f"file://{scratch_repo}", str(dest))
    with pytest.raises(EvidenceUnverifiable, match="shallow"):
        gather_evidence(dest)
