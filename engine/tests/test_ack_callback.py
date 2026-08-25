"""engine/tests/test_ack_callback.py -- DELIV-04.

Mutation-guard and commit-wrapper unit tests for scripts/ack_callback.py: `acknowledge`'s
ack_at-only patch (Task 1), plus `main`'s `--list`/`--at` recovery affordances (Task 2).
"""
from __future__ import annotations

import datetime as dt
import importlib.util
import subprocess
from pathlib import Path

import pytest

from engine.etl.announcements import JAKARTA_TZ
from engine.schema.run_log import RunLogRow
from engine.tests.conftest import git as scratch_git

# scripts/ is intentionally not a package (no __init__.py) -- load the module by file
# location, matching engine/tests/test_record_override.py's loader.
SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "ack_callback.py"
_spec = importlib.util.spec_from_file_location("ack_callback", SCRIPT)
assert _spec and _spec.loader
ackc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ackc)


def _dt(day: int, hour: int, minute: int = 0) -> dt.datetime:
    return dt.datetime(2026, 8, day, hour, minute, tzinfo=JAKARTA_TZ)


def _row(day: int, **overrides: object) -> RunLogRow:
    payload: dict[str, object] = {
        "schema_version": 1,
        "date": dt.date(2026, 8, day),
        "started_at": _dt(day, 17, 0),
        "finished_at": _dt(day, 17, 15),
        "duration_s": 900.0,
        "status": "OK",
        "skip_reason": None,
        "tickers_covered": ("BBCA",),
        "quiet": False,
        "decisions": 1,
        "blocking_gap": False,
        "graded": 0,
        "token_usage": 0,
        "committed": True,
        "commit_sha": "a" * 40,
        "errors": (),
        "ack_at": None,
    }
    payload.update(overrides)
    return RunLogRow.model_validate(payload)


def _seed(path: Path, *rows: RunLogRow) -> None:
    content = "\n".join(r.model_dump_json() for r in rows) + "\n" if rows else ""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8", newline="\n")


# ==========================================================================================
# Task 1 -- acknowledge()
# ==========================================================================================


# --- 1. acknowledge stamps ack_at and leaves everything else identical ---


def test_acknowledge_stamps_ack_at(tmp_path: Path) -> None:
    path = tmp_path / "run_log.jsonl"
    _seed(path, _row(20), _row(21))
    ack_at = _dt(20, 18, 0)

    changed = ackc.acknowledge(path, day=dt.date(2026, 8, 20), ack_at=ack_at)

    assert changed == 1
    from engine.ledger.run_log_store import read_run_log

    rows = read_run_log(path)
    assert rows[0].ack_at == ack_at
    assert rows[0].model_dump(exclude={"ack_at"}) == _row(20).model_dump(exclude={"ack_at"})
    assert rows[1] == _row(21)


# --- 2. acknowledge for a missing date raises KeyError, file untouched ---


def test_acknowledge_missing_date_raises_keyerror(tmp_path: Path) -> None:
    path = tmp_path / "run_log.jsonl"
    _seed(path, _row(20))
    before = path.read_bytes()

    with pytest.raises(KeyError):
        ackc.acknowledge(path, day=dt.date(2026, 8, 21), ack_at=_dt(21, 18, 0))

    assert path.read_bytes() == before


# --- 3. acknowledge on an already-acked row raises "already acknowledged", file untouched ---


def test_acknowledge_already_acked_raises(tmp_path: Path) -> None:
    path = tmp_path / "run_log.jsonl"
    _seed(path, _row(20, ack_at=_dt(20, 18, 0)))
    before = path.read_bytes()

    with pytest.raises(ValueError, match="already acknowledged"):
        ackc.acknowledge(path, day=dt.date(2026, 8, 20), ack_at=_dt(20, 19, 0))

    assert path.read_bytes() == before


# --- 4. acknowledge with ack_at earlier than finished_at raises, file untouched ---


def test_acknowledge_ack_at_before_finished_at_raises(tmp_path: Path) -> None:
    path = tmp_path / "run_log.jsonl"
    _seed(path, _row(20))
    before = path.read_bytes()

    with pytest.raises(ValueError):
        ackc.acknowledge(path, day=dt.date(2026, 8, 20), ack_at=_dt(20, 16, 0))

    assert path.read_bytes() == before


# --- 5. acknowledge with a naive ack_at raises, file untouched ---


def test_acknowledge_naive_ack_at_raises(tmp_path: Path) -> None:
    path = tmp_path / "run_log.jsonl"
    _seed(path, _row(20))
    before = path.read_bytes()

    with pytest.raises(ValueError):
        ackc.acknowledge(path, day=dt.date(2026, 8, 20), ack_at=dt.datetime(2026, 8, 20, 18, 0))

    assert path.read_bytes() == before


# ==========================================================================================
# Task 1 -- main() CLI
# ==========================================================================================


def _prepare_repo(scratch_repo: Path, *rows: RunLogRow) -> Path:
    store = scratch_repo / "ledger" / "run_log.jsonl"
    _seed(store, *rows)
    scratch_git(scratch_repo, "add", "-A")
    scratch_git(scratch_repo, "commit", "-qm", "seed run log")
    return store


# --- 6. main --date stamps the row and creates exactly one ack commit ---


def test_main_stamps_and_commits(scratch_repo: Path) -> None:
    _prepare_repo(scratch_repo, _row(24, started_at=_dt(24, 17, 0), finished_at=_dt(24, 17, 15)))
    fixed_now = _dt(24, 18, 2)

    result = ackc.main(
        ["--date", "2026-08-24", "--repo-root", str(scratch_repo)], now=lambda: fixed_now
    )

    assert result == 0
    subject = scratch_git(scratch_repo, "log", "-1", "--pretty=%s").strip()
    assert subject.startswith("ack(DELIV-04): 2026-08-24")
    status = scratch_git(scratch_repo, "status", "--porcelain")
    assert status.strip() == ""


# --- 7. main with an invalid date returns 2, makes no commit ---


def test_main_invalid_date_returns_2(scratch_repo: Path) -> None:
    _prepare_repo(scratch_repo, _row(24))
    before_sha = scratch_git(scratch_repo, "rev-parse", "HEAD").strip()

    result = ackc.main(["--date", "not-a-date", "--repo-root", str(scratch_repo)])

    assert result == 2
    assert scratch_git(scratch_repo, "rev-parse", "HEAD").strip() == before_sha


# --- 8. main for a missing row returns 1, names the date, makes no commit ---


def test_main_missing_row_returns_1(scratch_repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _prepare_repo(scratch_repo, _row(20))
    before_sha = scratch_git(scratch_repo, "rev-parse", "HEAD").strip()

    result = ackc.main(["--date", "2026-08-24", "--repo-root", str(scratch_repo)])

    assert result == 1
    err = capsys.readouterr().err
    assert "2026-08-24" in err
    assert scratch_git(scratch_repo, "rev-parse", "HEAD").strip() == before_sha


# --- 9. main --no-commit stamps but makes no commit ---


def test_main_no_commit_stamps_without_committing(scratch_repo: Path) -> None:
    store = _prepare_repo(
        scratch_repo, _row(24, started_at=_dt(24, 17, 0), finished_at=_dt(24, 17, 15))
    )
    before_sha = scratch_git(scratch_repo, "rev-parse", "HEAD").strip()

    result = ackc.main(
        ["--date", "2026-08-24", "--repo-root", str(scratch_repo), "--no-commit"],
        now=lambda: _dt(24, 18, 2),
    )

    assert result == 0
    assert scratch_git(scratch_repo, "rev-parse", "HEAD").strip() == before_sha
    status = scratch_git(scratch_repo, "status", "--porcelain")
    assert "run_log.jsonl" in status
    from engine.ledger.run_log_store import read_run_log

    assert read_run_log(store)[0].ack_at is not None


# --- 10. a real ack produces exactly a one-line git diff ---


def test_main_ack_diff_is_one_line(scratch_repo: Path) -> None:
    _prepare_repo(scratch_repo, _row(24, started_at=_dt(24, 17, 0), finished_at=_dt(24, 17, 15)))

    result = ackc.main(
        ["--date", "2026-08-24", "--repo-root", str(scratch_repo)], now=lambda: _dt(24, 18, 2)
    )

    assert result == 0
    numstat = scratch_git(scratch_repo, "diff", "HEAD~1", "--numstat").strip()
    assert numstat == "1\t1\tledger/run_log.jsonl"


# ==========================================================================================
# Task 2 -- --list / --at
# ==========================================================================================


# --- 11. --list prints only the last 10 rows, most recent last, no write ---


def test_main_list_shows_last_10_rows_no_write(
    scratch_repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    rows = [
        _row(d, started_at=_dt(d, 17, 0), finished_at=_dt(d, 17, 15))
        for d in range(1, 13)
    ]
    store = _prepare_repo(scratch_repo, *rows)
    before = store.read_bytes()

    result = ackc.main(["--list", "--repo-root", str(scratch_repo)])

    assert result == 0
    out = capsys.readouterr().out.strip().splitlines()
    assert len(out) == 10
    assert "2026-08-03" in out[0]
    assert "2026-08-12" in out[-1]
    assert store.read_bytes() == before


# --- 12. --list and --date together returns 2 ---


def test_main_list_and_date_together_returns_2(scratch_repo: Path) -> None:
    _prepare_repo(scratch_repo, _row(20))

    result = ackc.main(["--list", "--date", "2026-08-20", "--repo-root", str(scratch_repo)])

    assert result == 2


# --- 13. neither --list nor --date returns 2 ---


def test_main_neither_list_nor_date_returns_2(scratch_repo: Path) -> None:
    _prepare_repo(scratch_repo, _row(20))

    result = ackc.main(["--repo-root", str(scratch_repo)])

    assert result == 2


# --- 14. --at with a naive timestamp returns 2, makes no write ---


def test_main_at_naive_returns_2_no_write(scratch_repo: Path) -> None:
    store = _prepare_repo(
        scratch_repo, _row(24, started_at=_dt(24, 17, 0), finished_at=_dt(24, 17, 15))
    )
    before = store.read_bytes()

    result = ackc.main(
        ["--date", "2026-08-24", "--at", "2026-08-24T18:02:00", "--repo-root", str(scratch_repo)]
    )

    assert result == 2
    assert store.read_bytes() == before


# --- 15. --at with an aware timestamp stamps exactly that value ---


def test_main_at_aware_stamps_exact_value(scratch_repo: Path) -> None:
    store = _prepare_repo(
        scratch_repo, _row(24, started_at=_dt(24, 17, 0), finished_at=_dt(24, 17, 15))
    )

    result = ackc.main(
        [
            "--date", "2026-08-24",
            "--at", "2026-08-24T18:02:00+07:00",
            "--repo-root", str(scratch_repo),
        ]
    )

    assert result == 0
    from engine.ledger.run_log_store import read_run_log

    rows = read_run_log(store)
    expected = dt.datetime(2026, 8, 24, 18, 2, tzinfo=dt.timezone(dt.timedelta(hours=7)))
    assert rows[0].ack_at == expected


# ==========================================================================================
# CR-01/WR-03 -- push to the remote, and commit-failure rollback (07-REVIEW.md)
# ==========================================================================================


def test_main_pushes_the_ack_commit_to_remote(scratch_repo: Path, scratch_remote: Path) -> None:
    """CR-01: an ack commit that never reaches the remote is invisible to anything reading
    origin's ledger/run_log.jsonl -- as operationally silent as no acknowledgment at all."""
    scratch_git(scratch_repo, "remote", "add", "origin", str(scratch_remote))
    _prepare_repo(scratch_repo, _row(24, started_at=_dt(24, 17, 0), finished_at=_dt(24, 17, 15)))
    scratch_git(scratch_repo, "push", "origin", "main")

    result = ackc.main(
        ["--date", "2026-08-24", "--repo-root", str(scratch_repo)], now=lambda: _dt(24, 18, 2)
    )

    assert result == 0
    assert scratch_git(scratch_remote, "log", "--format=%H", "main") == scratch_git(
        scratch_repo, "log", "--format=%H"
    )


def test_main_push_failure_is_non_fatal(
    scratch_repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A push failure must not undo a successful local acknowledgment -- the commit is real and
    correct locally; only the remote is stale until the next successful push."""
    _prepare_repo(scratch_repo, _row(24, started_at=_dt(24, 17, 0), finished_at=_dt(24, 17, 15)))

    def _boom(repo_root: Path, *, branch: str = "main") -> None:
        raise subprocess.CalledProcessError(1, ["git", "push"])

    monkeypatch.setattr(ackc, "_push", _boom)

    result = ackc.main(
        ["--date", "2026-08-24", "--repo-root", str(scratch_repo)], now=lambda: _dt(24, 18, 2)
    )

    assert result == 0
    err = capsys.readouterr().err
    assert "push failed" in err
    subject = scratch_git(scratch_repo, "log", "-1", "--pretty=%s").strip()
    assert subject.startswith("ack(DELIV-04): 2026-08-24")


def test_main_commit_failure_rolls_back_the_stamp(
    scratch_repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """WR-03: acknowledge() mutates the file on disk before commit_ack runs. If the commit then
    fails, the mutation must be rolled back -- otherwise write_ack's own already-acknowledged
    guard permanently refuses every future retry against a stamp that never reached git."""
    store = _prepare_repo(
        scratch_repo, _row(24, started_at=_dt(24, 17, 0), finished_at=_dt(24, 17, 15))
    )
    before_sha = scratch_git(scratch_repo, "rev-parse", "HEAD").strip()

    real_commit_ack = ackc.commit_ack

    def _boom(*, repo_root: Path, store: Path, day: dt.date, ack_at: dt.datetime) -> str:
        raise subprocess.CalledProcessError(1, ["git", "commit"])

    monkeypatch.setattr(ackc, "commit_ack", _boom)

    result = ackc.main(
        ["--date", "2026-08-24", "--repo-root", str(scratch_repo)], now=lambda: _dt(24, 18, 2)
    )

    assert result == 1
    assert "rolled back" in capsys.readouterr().err
    assert scratch_git(scratch_repo, "rev-parse", "HEAD").strip() == before_sha
    from engine.ledger.run_log_store import read_run_log

    assert read_run_log(store)[0].ack_at is None

    # A retry must now succeed cleanly -- proving the rollback actually unstuck it, not just
    # that the working tree looks clean. Restore the real commit_ack first (the boom above was
    # a targeted failure injection, not a permanent condition).
    monkeypatch.setattr(ackc, "commit_ack", real_commit_ack)
    retry = ackc.main(
        ["--date", "2026-08-24", "--repo-root", str(scratch_repo)], now=lambda: _dt(24, 18, 5)
    )
    assert retry == 0
    assert read_run_log(store)[0].ack_at is not None


# ==========================================================================================
# Static shape checks
# ==========================================================================================


def test_script_never_calls_input() -> None:
    source = SCRIPT.read_text(encoding="utf-8")
    assert "input(" not in source
