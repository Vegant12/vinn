"""engine/tests/test_split_brain.py -- Phase 15 / JRNL-09 evidence (ROADMAP criteria 3 and 4).

Real git, real bare origin, real OS processes. Every outcome is re-derived from the bare repo's
history, never from a worker's return value. A control test shows the pre-Phase-15 raw
commit+push shape diverges in the same scenario, so the tests below are sensitive to the bug.
"""
from __future__ import annotations

import datetime as dt
import json
import multiprocessing
import queue
import subprocess
from collections.abc import Generator
from pathlib import Path
from uuid import UUID

import pytest

from engine.config import get_settings
from engine.journal.backend import FileChange, LocalCloneBackend
from engine.ledger.store import LEDGER_PATH, parse_predictions, render_graded_fields
from engine.tests import _split_brain_workers as workers
from engine.tests.conftest import git, second_clone, wire_origin
from engine.tests.test_daily_engine import _prediction_row
from engine.tests.test_daily_engine_idempotent import (  # noqa: F401
    DAY,
    de,
    patched,
    repo,
)

ID_A = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"
ID_B = "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb"
LEDGER = LEDGER_PATH.as_posix()


def _patch(outcome_px: float) -> dict[str, object]:
    return {
        "graded_at": "2026-12-19",
        "outcome_px": outcome_px,
        "raw_return": 0.1,
        "bench_return": 0.05,
        "alpha": 0.05,
        "hit": True,
    }


@pytest.fixture(autouse=True)
def _stub_settings_env(monkeypatch: pytest.MonkeyPatch) -> Generator[None]:
    monkeypatch.setenv("IDX_EGRESS_LABEL", "test")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
def shared_ledger(scratch_repo: Path) -> tuple[Path, Path]:
    made, matures = dt.date(2026, 1, 5), dt.date(2026, 6, 5)
    rows = [
        _prediction_row(id_=ID_A, made_at=made, matures_at=matures),
        _prediction_row(id_=ID_B, made_at=made, matures_at=matures),
    ]
    path = scratch_repo / LEDGER
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "".join(r.model_dump_json() + "\n" for r in rows), encoding="utf-8", newline="\n"
    )
    git(scratch_repo, "add", "-A")
    git(scratch_repo, "commit", "-qm", "seed two matured predictions")
    bare = wire_origin(scratch_repo)
    return scratch_repo, bare


def _race(
    jobs: list[tuple[Path, str, dict[str, object]]], *, retry: bool
) -> list[dict[str, str | None]]:
    ctx = multiprocessing.get_context("spawn")
    barrier = ctx.Barrier(len(jobs))
    out = ctx.Queue()
    procs = [
        ctx.Process(
            target=workers.grade_one_row,
            args=(str(clone), row_id, patch, barrier, out),
            kwargs={"retry": retry},
        )
        for clone, row_id, patch in jobs
    ]
    for p in procs:
        p.start()
    for p in procs:
        p.join(timeout=60)
    for p in procs:
        assert p.exitcode == 0, f"worker exit {p.exitcode}"
    results: list[dict[str, str | None]] = []
    for _ in procs:
        try:
            results.append(out.get(timeout=5))
        except queue.Empty:  # pragma: no cover
            pytest.fail("worker produced no result")
    return results


def _is_ancestor(repo_: Path, a: str, b: str) -> int:
    return subprocess.run(
        ["git", "merge-base", "--is-ancestor", a, b], cwd=repo_, capture_output=True
    ).returncode


@pytest.mark.parametrize("round_", range(3))
def test_same_clone_two_process_race_serializes(
    shared_ledger: tuple[Path, Path], round_: int
) -> None:
    clone, bare = shared_ledger
    results = _race(
        [(clone, ID_A, _patch(1100.0)), (clone, ID_B, _patch(1200.0))], retry=True
    )
    assert sorted(str(r["first"]) for r in results) == ["CASConflict", "ok"], results
    assert all(r["final"] == "ok" for r in results), results

    assert git(bare, "rev-list", "--merges", "main").strip() == ""
    subjects = git(bare, "log", "--format=%s", "main").splitlines()
    assert subjects.count("ledger(test): grade aaaaaaaa") == 1
    assert subjects.count("ledger(test): grade bbbbbbbb") == 1
    rows = parse_predictions(git(bare, "show", f"main:{LEDGER}"), source="bare:main")
    assert len(rows) == 2
    assert all(r.graded_at is not None for r in rows)
    assert git(clone, "rev-parse", "HEAD").strip() == git(bare, "rev-parse", "main").strip()


def test_mac_vs_remote_writer_race_never_diverges(
    shared_ledger: tuple[Path, Path], tmp_path: Path
) -> None:
    mac, bare = shared_ledger
    remote = second_clone(bare, tmp_path / "remote-writer")
    results = _race(
        [(mac, ID_A, _patch(1100.0)), (remote, ID_B, _patch(1200.0))], retry=False
    )
    firsts = [str(r["first"]) for r in results]
    assert firsts.count("ok") == 1, results
    (loser_first,) = [f for f in firsts if f != "ok"]
    assert loser_first in {"CASConflict", "PushRolledBack"}, results

    loser_id = next(str(r["row"]) for r in results if r["first"] != "ok")
    loser_clone = mac if loser_id == ID_A else remote
    git(loser_clone, "fetch", "-q", "origin", "main")
    assert _is_ancestor(loser_clone, "HEAD", "origin/main") == 0
    assert git(loser_clone, "status", "--porcelain", "--untracked-files=no").strip() == ""
    assert git(bare, "rev-list", "--merges", "main").strip() == ""
    subjects = git(bare, "log", "--format=%s", "main").splitlines()
    assert sum(s.startswith("ledger(test): grade") for s in subjects) == 1

    # The loser's next run: re-read, re-render, commit -- lands on top.
    b = LocalCloneBackend(loser_clone)
    head, _ = b.read_head(LEDGER)
    base = b.read_file(LEDGER, at=head)
    assert base is not None
    text, _ = render_graded_fields(
        base.decode("utf-8"),
        {UUID(loser_id): {**_patch(1300.0), "graded_at": dt.date(2026, 12, 19)}},
        source="retry",
    )
    b.commit(
        [FileChange(LEDGER, text.encode("utf-8"))],
        expected_head=head,
        message=f"ledger(test): grade {loser_id[:8]}",
        restore_on_rollback=True,
    )
    rows = parse_predictions(git(bare, "show", f"main:{LEDGER}"), source="bare:main")
    assert len(rows) == 2 and all(r.graded_at is not None for r in rows)
    assert git(bare, "rev-list", "--merges", "main").strip() == ""


def test_control_old_raw_commit_shape_diverges(
    shared_ledger: tuple[Path, Path], tmp_path: Path
) -> None:
    """The pre-Phase-15 shape (raw add/commit/push, no fetch or CAS) as a baseline. This is the
    bug JRNL-09 closes; if this control ever stops diverging, the tests above no longer prove
    anything."""
    mac, bare = shared_ledger
    remote = second_clone(bare, tmp_path / "remote-writer")
    (remote / LEDGER).write_text(
        (remote / LEDGER).read_text(encoding="utf-8") + "\n", encoding="utf-8", newline="\n"
    )
    git(remote, "commit", "-qam", "remote change")
    git(remote, "push", "-q", "origin", "main")

    (mac / LEDGER).write_text(
        (mac / LEDGER).read_text(encoding="utf-8") + "\n\n", encoding="utf-8", newline="\n"
    )
    git(mac, "add", LEDGER)
    git(mac, "commit", "-qm", "raw mac change")
    push = subprocess.run(
        ["git", "push", "origin", "main"], cwd=mac, capture_output=True, text=True
    )
    assert push.returncode != 0

    git(mac, "fetch", "-q", "origin", "main")
    assert git(mac, "rev-list", "--count", "origin/main..HEAD").strip() == "1"
    assert _is_ancestor(mac, "HEAD", "origin/main") == 1
    assert _is_ancestor(mac, "origin/main", "HEAD") == 1


# ---------------------------------------------------------------------------
# run_date end to end (ROADMAP criteria 3 and 4)
# ---------------------------------------------------------------------------


def _bare_of(repo_: Path) -> Path:
    return Path(git(repo_, "remote", "get-url", "origin").strip())


def _install_reject_hook(bare: Path) -> Path:
    hook = bare / "hooks" / "pre-receive"
    hook.write_text('#!/bin/sh\necho "rejected by test hook" >&2\nexit 1\n', encoding="utf-8")
    hook.chmod(0o755)
    return hook


def test_push_rejected_run_commits_nothing_that_stands(repo: Path, patched: None) -> None:  # noqa: F811
    bare = _bare_of(repo)
    _install_reject_hook(bare)
    before = git(repo, "rev-parse", "HEAD").strip()

    outcome = de.run_date(object(), day=DAY, repo_root=repo)

    assert outcome.committed is False
    assert outcome.commit_sha is None
    assert any(
        e.startswith("commit:") and "rolled back" in e and "rejected by test hook" in e
        for e in outcome.errors
    ), outcome.errors
    assert any(e.startswith("run-log:") and "rolled back" in e for e in outcome.errors), (
        outcome.errors
    )
    assert git(repo, "rev-parse", "HEAD").strip() == before
    assert git(bare, "rev-parse", "main").strip() == before
    assert (repo / "reports" / "daily" / "2026-06-15.md").exists()
    assert (repo / "ledger" / "run_log.jsonl").exists()


def test_next_run_after_rollback_lands_exactly_once(repo: Path, patched: None) -> None:  # noqa: F811
    bare = _bare_of(repo)
    hook = _install_reject_hook(bare)
    de.run_date(object(), day=DAY, repo_root=repo)
    hook.unlink()

    outcome = de.run_date(object(), day=DAY, repo_root=repo)

    assert outcome.committed is True
    subjects = git(bare, "log", "--format=%s", "main").splitlines()
    assert sum(s.startswith("brief(BRIEF-01): 2026-06-15") for s in subjects) == 1
    assert sum(s.startswith("ops(OPS-02): 2026-06-15") for s in subjects) == 1
    assert git(repo, "rev-parse", "HEAD").strip() == git(bare, "rev-parse", "main").strip()

    rows = [
        json.loads(line)
        for line in git(bare, "show", "main:ledger/run_log.jsonl").splitlines()
        if line.strip()
    ]
    row = next(r for r in rows if r["date"] == DAY.isoformat())
    assert row["committed"] is True
    assert git(bare, "cat-file", "-t", row["commit_sha"]).strip() == "commit"


def test_run_fast_forwards_over_remote_writer(
    repo: Path, patched: None, tmp_path: Path  # noqa: F811
) -> None:
    bare = _bare_of(repo)
    writer = second_clone(bare, tmp_path / "cloud-writer")
    (writer / "positions").mkdir()
    (writer / "positions" / "ZZZZ.md").write_text("remote writer\n", encoding="utf-8")
    git(writer, "add", "-A")
    git(writer, "commit", "-qm", "remote writer position")
    git(writer, "push", "-q", "origin", "main")
    remote_sha = git(writer, "rev-parse", "HEAD").strip()

    outcome = de.run_date(object(), day=DAY, repo_root=repo)

    assert outcome.committed is True
    assert _is_ancestor(bare, remote_sha, "main") == 0
    assert git(bare, "rev-list", "--merges", "main").strip() == ""
    assert (repo / "positions" / "ZZZZ.md").exists()


def test_diverged_clone_refuses_and_reports(
    repo: Path, patched: None, tmp_path: Path  # noqa: F811
) -> None:
    bare = _bare_of(repo)
    writer = second_clone(bare, tmp_path / "cloud-writer")
    git(writer, "commit", "--allow-empty", "-qm", "remote-only")
    git(writer, "push", "-q", "origin", "main")
    tip = git(bare, "rev-parse", "main").strip()
    git(repo, "commit", "--allow-empty", "-qm", "local-only")

    outcome = de.run_date(object(), day=DAY, repo_root=repo)

    assert outcome.committed is False
    assert any(e.startswith("commit:") and "diverged" in e for e in outcome.errors), (
        outcome.errors
    )
    assert git(bare, "rev-parse", "main").strip() == tip
    assert "brief(BRIEF-01)" not in git(repo, "log", "--format=%s")
