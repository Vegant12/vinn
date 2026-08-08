"""engine/tests/test_event_log.py -- STATE-07: append-only event log, scoped to positions/."""
from __future__ import annotations

from pathlib import Path

import pytest

from engine.checks.event_log import event_rows, main
from engine.tests.conftest import git

POSITION_TEMPLATE = """---
ticker: BBCA
security_id: 4c9c9f4e-8b2a-4e11-9c7a-1f3a5d6e7b01
status: HOLDING
---

## Thesis
Placeholder thesis body.

## Event log
| Date | Type | Note | Report |
|---|---|---|---|
{rows}

## Data gaps
- none
"""

WATCHLIST_WITH_ILLEGAL_EVENT_LOG = """---
ticker: ASII
security_id: 7d1e2f3a-9b4c-4a5d-8e6f-2c1b3a4d5e60
status: WATCHLIST
---

## Thesis
Placeholder thesis body.

## Event log
| Date | Type | Note | Report |
|---|---|---|---|
{rows}
"""

ROW_A = "| 2026-07-01 | DELTA | first note | reports/daily/2026-07-01.md |"
ROW_B = "| 2026-07-15 | EARNINGS | second note | reports/earnings/BBCA-2026Q2.md |"
ROW_C = "| 2026-08-04 | DELTA | third note | reports/daily/2026-08-04.md |"


def _write_position(repo: Path, rows: list[str]) -> Path:
    p = repo / "positions" / "BBCA.md"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(POSITION_TEMPLATE.format(rows="\n".join(rows)), newline="\n")
    return p


def _write_watchlist(repo: Path, rows: list[str]) -> Path:
    p = repo / "watchlist" / "ASII.md"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(WATCHLIST_WITH_ILLEGAL_EVENT_LOG.format(rows="\n".join(rows)), newline="\n")
    return p


def _commit_all(repo: Path, message: str) -> str:
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", message)
    return git(repo, "rev-parse", "HEAD").strip()


def test_rejects_row_deletion(scratch_repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(scratch_repo)
    _write_position(scratch_repo, [ROW_C, ROW_B, ROW_A])
    base = _commit_all(scratch_repo, "base")
    _write_position(scratch_repo, [ROW_C, ROW_A])   # ROW_B deleted
    head = _commit_all(scratch_repo, "head")
    assert main(base, head) == 1


def test_rejects_row_mutation(scratch_repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(scratch_repo)
    _write_position(scratch_repo, [ROW_C, ROW_B, ROW_A])
    base = _commit_all(scratch_repo, "base")
    mutated = ROW_B.replace("second note", "revised note")
    _write_position(scratch_repo, [ROW_C, mutated, ROW_A])
    head = _commit_all(scratch_repo, "head")
    assert main(base, head) == 1


def test_rejects_reorder(scratch_repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(scratch_repo)
    _write_position(scratch_repo, [ROW_C, ROW_B, ROW_A])
    base = _commit_all(scratch_repo, "base")
    _write_position(scratch_repo, [ROW_B, ROW_C, ROW_A])   # swapped
    head = _commit_all(scratch_repo, "head")
    assert main(base, head) == 1


def test_accepts_append(scratch_repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(scratch_repo)
    _write_position(scratch_repo, [ROW_B, ROW_A])
    base = _commit_all(scratch_repo, "base")
    oldest = "| 2026-06-01 | DELTA | oldest | reports/daily/2026-06-01.md |"
    _write_position(scratch_repo, [ROW_B, ROW_A, oldest])
    head = _commit_all(scratch_repo, "head")
    assert main(base, head) == 0


def test_accepts_prepend(scratch_repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(scratch_repo)
    _write_position(scratch_repo, [ROW_B, ROW_A])
    base = _commit_all(scratch_repo, "base")
    _write_position(scratch_repo, [ROW_C, ROW_B, ROW_A])   # newest-first prepend
    head = _commit_all(scratch_repo, "head")
    assert main(base, head) == 0


def test_trailer_escape_hatch(scratch_repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(scratch_repo)
    _write_position(scratch_repo, [ROW_C, ROW_B, ROW_A])
    base = _commit_all(scratch_repo, "base")
    _write_position(scratch_repo, [ROW_C, ROW_A])   # ROW_B deleted
    git(scratch_repo, "add", "-A")
    git(
        scratch_repo, "commit", "-qm",
        "fix transcription typo\n\nAllow-event-log-rewrite: correcting a transcription typo",
    )
    head = git(scratch_repo, "rev-parse", "HEAD").strip()
    assert main(base, head) == 0


def test_new_file_is_not_a_violation(scratch_repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(scratch_repo)
    base = git(scratch_repo, "rev-parse", "HEAD").strip()
    _write_position(scratch_repo, [ROW_A])
    head = _commit_all(scratch_repo, "add new position file")
    assert main(base, head) == 0


def test_event_rows_ignores_header_and_separator() -> None:
    text = POSITION_TEMPLATE.format(rows=f"{ROW_A}\n{ROW_B}")
    rows = event_rows(text)
    assert all(not r.lower().startswith("| date") for r in rows)
    assert all(r.replace("|", "").replace("-", "").strip() != "" for r in rows)
    assert len(rows) == 2
    # inner-whitespace differences normalise to the same row string
    spaced = "|  2026-07-01  |  DELTA  | first note |  reports/daily/2026-07-01.md  |"
    assert event_rows(POSITION_TEMPLATE.format(rows=spaced)) == event_rows(
        POSITION_TEMPLATE.format(rows=ROW_A)
    )


def test_ignores_watchlist_files(scratch_repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """This check does not police watchlist/ -- D-27 gives watchlist files no event log.

    The rejection lives in engine/checks/validate_watchlist.py (plan 01-07,
    test_rejects_event_log_section); this check is deliberately scoped to positions/
    and the division of responsibility is intentional, not a gap.
    """
    monkeypatch.chdir(scratch_repo)
    _write_watchlist(scratch_repo, [ROW_C, ROW_B, ROW_A])
    base = _commit_all(scratch_repo, "base")
    _write_watchlist(scratch_repo, [ROW_C, ROW_A])   # illegally deletes a row
    head = _commit_all(scratch_repo, "head")
    assert main(base, head) == 0
