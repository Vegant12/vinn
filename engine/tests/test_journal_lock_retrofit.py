"""engine/tests/test_journal_lock_retrofit.py -- JRNL-02 (plan 08-05, Task 1).

RESEARCH.md's assumption A3: idx-journal's advisory lock (engine/journal/cas.py::journal_lock)
must serialise EVERY writer of the working tree it protects, not only idx-journal itself.
Before this retrofit, `scripts/daily_engine.py` and `scripts/record_override.py` both stage and
commit to the same tree -- `daily_engine.py` stages `ledger/predictions.jsonl`, exactly the file
`commit_decision()` appends to -- while taking no lock at all.

Reuses test_daily_engine.py's `daily_repo` fixture (same scratch git repo + Postgres seed, same
zero-mock `run_date` call) rather than re-deriving it: the point of this file is to exercise the
identical commit path those tests already cover, just with the lock pre-held by another party.
"""
from __future__ import annotations

import datetime as dt
import importlib.util
import sys
import uuid
from pathlib import Path
from typing import Any

import psycopg
import pytest

from engine.etl.announcements import JAKARTA_TZ
from engine.journal.cas import JournalLockUnavailable, journal_lock
from engine.ledger.store import LEDGER_PATH, read_predictions
from engine.schema.override import OverrideEntryAdapter
from engine.tests.conftest import git as scratch_git
from engine.tests.conftest import wire_origin
from engine.tests.test_daily_engine import (  # noqa: F401 -- fixture reuse
    DAY,
    _prediction_row,
    daily_repo,
)

SCRIPT_DE = Path(__file__).resolve().parents[2] / "scripts" / "daily_engine.py"
_spec_de = importlib.util.spec_from_file_location("daily_engine_retrofit", SCRIPT_DE)
assert _spec_de and _spec_de.loader
de = importlib.util.module_from_spec(_spec_de)
sys.modules["daily_engine_retrofit"] = de
_spec_de.loader.exec_module(de)

SCRIPT_ROV = Path(__file__).resolve().parents[2] / "scripts" / "record_override.py"
_spec_rov = importlib.util.spec_from_file_location("record_override_retrofit", SCRIPT_ROV)
assert _spec_rov and _spec_rov.loader
rov = importlib.util.module_from_spec(_spec_rov)
sys.modules["record_override_retrofit"] = rov
_spec_rov.loader.exec_module(rov)


class _FastLockSettings:
    """Stand-in for engine.config.Settings -- only the two fields journal_lock touches."""

    journal_lock_timeout_seconds = 0.1
    journal_cas_max_attempts = 3


def _commit_count(repo: Path) -> int:
    return len(scratch_git(repo, "log", "--format=%H").splitlines())


def _override_entry() -> Any:
    return OverrideEntryAdapter.validate_python(
        {
            "schema_version": 1,
            "id": str(uuid.uuid4()),
            "ts": dt.date(2026, 8, 20),
            "category": "RISK_BLOCK",
            "subject": "BBRI",
            "check_id": "single_position",
            "trigger_id": None,
            "blocked_field": None,
            "engine_verdict": "BLOCK",
            "operator_decision": "PROCEED",
            "reason": "Sizing agreed with broker, exiting over 3 sessions",
            "recorded_at": dt.date(2026, 8, 21),
            "source": "MANUAL",
        }
    )


# --- 1. daily_engine's commit step surfaces a held lock as a recorded error, not a crash ---


@pytest.mark.integration
def test_daily_engine_commit_takes_the_lock(
    daily_repo: Path,  # noqa: F811 -- imported fixture, pytest parameter shadowing is expected
    pg_conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("engine.journal.cas.get_settings", lambda: _FastLockSettings())
    before = _commit_count(daily_repo)

    with journal_lock(daily_repo, timeout=5.0):
        outcome = de.run_date(pg_conn, day=DAY, repo_root=daily_repo)

    assert outcome.committed is False
    assert outcome.commit_sha is None
    assert any("commit" in e for e in outcome.errors)
    assert _commit_count(daily_repo) == before


# --- 2. same path with the lock free commits normally ---


@pytest.mark.integration
def test_daily_engine_commit_succeeds_when_lock_is_free(
    daily_repo: Path,  # noqa: F811 -- imported fixture, pytest parameter shadowing is expected
    pg_conn: psycopg.Connection[Any],
) -> None:
    before = _commit_count(daily_repo)

    outcome = de.run_date(pg_conn, day=DAY, repo_root=daily_repo)

    assert outcome.committed is True
    assert outcome.commit_sha is not None
    # Phase 7's OPS-02 run-log commit made run_date a TWO-commit operation, deliberately and
    # documentedly (see _persist_run_log's docstring: the row records the brief commit's sha,
    # a fact that does not exist until that commit is made). Plan 08-05 wrote `before + 1`
    # against a premise that was already stale. Corrected to the real contract and made
    # stronger: both commits must land, in this order, with these subjects.
    assert _commit_count(daily_repo) == before + 2
    subjects = scratch_git(daily_repo, "log", "--format=%s").splitlines()
    assert subjects[0].startswith("ops(OPS-02): ")
    assert subjects[1].startswith("brief(BRIEF-01): ")


# --- 3. record_override's commit_entry raises and makes no commit when the lock is held ---


def test_record_override_commit_takes_the_lock(
    scratch_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("engine.journal.cas.get_settings", lambda: _FastLockSettings())
    (scratch_repo / "ledger").mkdir()
    store = scratch_repo / "ledger" / "overrides.jsonl"
    store.write_text('{"seed": true}\n', encoding="utf-8", newline="\n")
    scratch_git(scratch_repo, "add", "ledger/overrides.jsonl")
    scratch_git(scratch_repo, "commit", "-qm", "seed overrides store")
    wire_origin(scratch_repo)

    entry = _override_entry()
    before = _commit_count(scratch_repo)

    with journal_lock(scratch_repo, timeout=5.0), pytest.raises(JournalLockUnavailable):
        rov.commit_entry(entry, repo_root=scratch_repo, store=store)

    assert _commit_count(scratch_repo) == before


# --- 4. daily_engine has no lock blocks; backend.py keeps network I/O outside its locks ---

BACKEND = Path(__file__).resolve().parents[2] / "engine" / "journal" / "backend.py"


def test_daily_engine_has_no_lock_blocks_and_backend_keeps_network_outside_lock() -> None:
    """Network I/O must never hold a lock an interactive commit_decision() is waiting on.
    Since Phase 15 daily_engine holds no lock itself; every locked block lives in backend.py."""
    assert "with journal_lock(" not in SCRIPT_DE.read_text(encoding="utf-8")

    lines = BACKEND.read_text(encoding="utf-8").splitlines()
    starts = [i for i, line in enumerate(lines) if "with journal_lock(" in line]
    assert len(starts) >= 3, "expected read_head, commit and rollback to lock"
    for start in starts:
        indent = len(lines[start]) - len(lines[start].lstrip())
        end = len(lines)
        for i in range(start + 1, len(lines)):
            if lines[i].strip() == "":
                continue
            if (len(lines[i]) - len(lines[i].lstrip())) <= indent:
                end = i
                break
        block = "\n".join(lines[start:end])
        for needle in ("_push(", "_fetch(", '"push"', '"fetch"'):
            assert needle not in block, f"{needle} is inside the lock block at line {start + 1}"


# --- 5. exactly one lock path is used -- neither script constructs its own FileLock ---


def test_all_three_writers_use_one_lock_path() -> None:
    de_source = SCRIPT_DE.read_text(encoding="utf-8")
    rov_source = SCRIPT_ROV.read_text(encoding="utf-8")
    backend_source = BACKEND.read_text(encoding="utf-8")

    assert "LocalCloneBackend" in de_source
    assert "journal_lock(" in backend_source
    assert "FileLock(" not in backend_source
    assert "LocalCloneBackend" in rov_source
    assert '"git", "commit"' not in rov_source
    assert "FileLock(" not in de_source
    assert "FileLock(" not in rov_source


# --- 6. _persist_run_log's OWN commit is locked, directly (not just through run_date) ---


@pytest.mark.integration
def test_run_log_commit_takes_the_lock(
    daily_repo: Path,  # noqa: F811 -- imported fixture, pytest parameter shadowing is expected
    pg_conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """JRNL-02 / 08-VERIFICATION.md gap: _persist_run_log() is daily_engine's SECOND
    git-committing path, and plan 08-05's retrofit missed it entirely. With the lock held
    externally, calling it directly must raise JournalLockUnavailable, make no commit, and still
    leave the run recorded on disk -- a refused commit must not cost the run its local record."""
    monkeypatch.setattr("engine.journal.cas.get_settings", lambda: _FastLockSettings())
    before = _commit_count(daily_repo)
    started = dt.datetime.now(tz=JAKARTA_TZ)

    row = de._build_run_log_row(
        day=DAY,
        started_at=started,
        finished_at=started,
        skipped=True,
        skip_reason="market holiday",
        tickers_covered=(),
        quiet=False,
        decisions=0,
        blocking_gap=False,
        graded=0,
        committed=False,
        commit_sha=None,
        errors=(),
    )

    with journal_lock(daily_repo, timeout=5.0), pytest.raises(JournalLockUnavailable):
        de._persist_run_log(repo_root=daily_repo, row=row, generated_at=started)

    assert _commit_count(daily_repo) == before
    assert (daily_repo / "ledger" / "run_log.jsonl").exists()


# --- 7. the exact gap 08-VERIFICATION.md reproduced: a concurrent writer's staged file survives ---


@pytest.mark.integration
def test_held_lock_cannot_sweep_another_writers_staged_file(
    daily_repo: Path,  # noqa: F811
    pg_conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """JRNL-02 / ROADMAP criterion 3, the exact failure 08-VERIFICATION.md reproduced.
    `git commit` with no pathspec commits the ENTIRE staged index. Simulate commit_decision():
    another writer holds the lock and has staged positions/<T>.md. daily_engine must not be able
    to reach `git commit` at all, so that file cannot land under an `ops(OPS-02)` subject."""
    monkeypatch.setattr("engine.journal.cas.get_settings", lambda: _FastLockSettings())
    before = _commit_count(daily_repo)

    # find the position file the daily_repo fixture wrote, edit and stage it as another writer would
    staged = sorted((daily_repo / "positions").glob("*.md"))[0]
    staged.write_text(staged.read_text(encoding="utf-8") + "\nconcurrent writer edit\n",
                      encoding="utf-8", newline="\n")
    rel_staged = str(staged.relative_to(daily_repo))
    scratch_git(daily_repo, "add", rel_staged)

    with journal_lock(daily_repo, timeout=5.0):
        outcome = de.run_date(pg_conn, day=DAY, repo_root=daily_repo)

    assert outcome.committed is False
    assert _commit_count(daily_repo) == before
    still_staged = scratch_git(daily_repo, "diff", "--cached", "--name-only").splitlines()
    assert rel_staged in still_staged, (
        "the concurrent writer's staged file was swept into a daily_engine commit"
    )


# --- 8. Phase 12 / JRNL-02: the GRADING write is the THIRD writer, and it must lock too ---


@pytest.mark.integration
def test_grading_write_takes_the_lock(
    daily_repo: Path,  # noqa: F811 -- imported fixture, pytest parameter shadowing is expected
    pg_conn: psycopg.Connection[Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """JRNL-02 / 12-RESEARCH.md Summary #1: `store.write_graded_fields()` is the third writer of
    ledger/predictions.jsonl (after commit_decision's append_prediction and _commit_brief's
    stage+commit) and plan 08-10's retrofit left it unlocked. It does its own read -> compute ->
    full-file-rewrite internally, so an unlocked run can overwrite a concurrent, already-committed
    append with a stale snapshot. With the lock held externally the write must be refused before
    it starts: no torn file, no partial rewrite, graded_at untouched, and the refusal recorded in
    outcome.errors by step() rather than crashing the run out of its brief."""
    monkeypatch.setattr("engine.journal.cas.get_settings", lambda: _FastLockSettings())

    # made_at MUST sit inside the daily_repo fixture's seeded window (_calendar_dates(DAY, 200)
    # = DAY-199 .. DAY) or grade_matured returns SkippedGrade and write_graded_fields is never
    # reached -- see 12-RESEARCH.md Summary #2 and grading.MAX_PRICE_LOOKBACK_DAYS = 10.
    row = _prediction_row(
        id_="22222222-2222-2222-2222-222222222222",
        made_at=DAY - dt.timedelta(days=180),
        matures_at=DAY,
    )
    ledger_path = daily_repo / LEDGER_PATH
    ledger_path.parent.mkdir(parents=True, exist_ok=True)
    ledger_path.write_text(row.model_dump_json() + "\n", encoding="utf-8", newline="\n")
    scratch_git(daily_repo, "add", str(LEDGER_PATH))
    scratch_git(daily_repo, "commit", "-qm", "seed one matured prediction")

    before_bytes = ledger_path.read_bytes()
    before_commits = _commit_count(daily_repo)

    with journal_lock(daily_repo, timeout=5.0):
        outcome = de.run_date(pg_conn, day=DAY, repo_root=daily_repo)

    assert any(e.startswith("ledger-write:") for e in outcome.errors), (
        f"the grading write did not go through step('ledger-write', ...) with the lock held: "
        f"{outcome.errors}"
    )
    assert any(
        "ledger grading write could not acquire the journal lock" in e for e in outcome.errors
    ), f"the refusal did not name the date and the step: {outcome.errors}"
    assert ledger_path.read_bytes() == before_bytes, (
        "the grading write mutated ledger/predictions.jsonl while another writer held the lock"
    )
    assert read_predictions(ledger_path)[0].graded_at is None
    assert _commit_count(daily_repo) == before_commits
