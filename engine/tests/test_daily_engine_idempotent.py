"""engine/tests/test_daily_engine_idempotent.py -- OPS-02/OPS-03/OPS-07: the run-log step of
scripts/daily_engine.py::run_date.

No live Postgres required -- every Postgres-touching call (`calendar.is_trading_day`,
`write_triggers`, `write_risk`, `grading.grade_matured`, `load_brief_inputs`,
`compute_scorecard`) is monkeypatched to a deterministic fake, and `conn` is a throwaway
sentinel object never touched by any of them. This deliberately does NOT re-test Phase 6's
brief-overwrite idempotency (engine/tests/test_daily_engine.py already covers that against a
live database) -- only the run-log/heartbeat step added in Phase 7.

Mirrors engine/tests/test_daily_engine.py's module-loading trick (scripts/ has no __init__.py).
"""
from __future__ import annotations

import datetime as dt
import importlib.util
import subprocess
import sys
from collections.abc import Generator
from pathlib import Path

import pytest

from engine.brief.contracts import BriefInputs, MarketContext
from engine.brief.gaps import GapItem, GapReport
from engine.config import get_settings
from engine.ledger.grading import GradingOutcome
from engine.ledger.run_log_store import RUN_LOG_PATH, read_run_log, upsert_run_row, write_ack
from engine.schema.run_log import RunLogRow, RunStatus
from engine.tests.conftest import git as scratch_git
from engine.tests.conftest import wire_origin

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "daily_engine.py"
_spec = importlib.util.spec_from_file_location("daily_engine_idempotent", SCRIPT)
assert _spec and _spec.loader
de = importlib.util.module_from_spec(_spec)
sys.modules["daily_engine_idempotent"] = de
_spec.loader.exec_module(de)

DAY = dt.date(2026, 6, 15)


@pytest.fixture(autouse=True)
def _stub_settings_env(monkeypatch: pytest.MonkeyPatch) -> Generator[None]:
    """Phase 8 / JRNL-02 retrofit: the commit step now calls journal_lock(repo_root), which
    falls back to get_settings().journal_lock_timeout_seconds when no explicit timeout is
    given. This repo has no committed .env (OPS-08/D-06), so the one REQUIRED Settings field
    needs stubbing here or every commit-path test fails on a pydantic ValidationError before it
    ever reaches git. Mirrors test_idx_journal_cas.py's identical fixture."""
    monkeypatch.setenv("IDX_EGRESS_LABEL", "test")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


class _FakeTriggerOutcome:
    """`.results` (a mapping keyed by ticker) and `.fired` (plan 09-12's D-03 LLM step reads
    this for its PIPE-01 empty-trigger-set gate) are the only two attributes `run_date` reads --
    everything else about the real TriggerRunOutcome is irrelevant to the run-log step under
    test. `.fired` is empty here deliberately: this file stubs every Postgres-touching call
    with a throwaway `object()` connection, so the LLM step must return at its first gate,
    before touching `conn` at all."""

    def __init__(self, tickers: tuple[str, ...]) -> None:
        self.results = {t: () for t in tickers}
        self.fired: tuple[object, ...] = ()


def _market(day: dt.date) -> MarketContext:
    return MarketContext(
        day=day, ihsg_close=None, ihsg_prev_close=None, usdidr=None, usdidr_as_of=None,
        foreign_net_idr=None, tracked_ticker_count=0,
    )


def _inputs(day: dt.date, *, blocking: bool = False) -> BriefInputs:
    items = (
        (GapItem(ticker="TEST", tier="BLOCKING", field="ohlcv.*", trigger_id=None,
                 reason="synthetic blocking gap"),)
        if blocking else ()
    )
    return BriefInputs(
        day=day, generated_at=dt.datetime.now(dt.UTC), market=_market(day),
        gaps=GapReport(items=items),
    )


@pytest.fixture
def patched(monkeypatch: pytest.MonkeyPatch) -> None:
    """Every Postgres-dependent call stubbed to a deterministic fake. Individual tests may
    override a specific entry with their own monkeypatch.setattr call afterward."""
    monkeypatch.setattr(de.calendar, "is_trading_day", lambda conn, day: True)
    monkeypatch.setattr(
        de, "write_triggers", lambda conn, *, day: _FakeTriggerOutcome(("BBCA", "TEST"))
    )
    monkeypatch.setattr(de, "write_risk", lambda conn, *, day: None)
    monkeypatch.setattr(
        de.grading, "grade_matured",
        lambda conn, rows, *, today: GradingOutcome(graded=(), skipped=()),
    )
    monkeypatch.setattr(
        de, "load_brief_inputs",
        lambda conn, *, day, generated_at, grading, rule_results, repo_root=None: _inputs(day),
    )
    monkeypatch.setattr(de, "render_brief", lambda inputs: "BRIEF\n")
    monkeypatch.setattr(de.store, "load_conviction_scale", lambda *a, **k: None)
    monkeypatch.setattr(de, "compute_scorecard", lambda *, rows, scale: None)
    monkeypatch.setattr(de, "render_scorecard", lambda stats, *, generated_at: "SCORECARD\n")
    # 07-OPS-RECORD.md "Observed integrations": run_date calls the real notify_daily.main,
    # which shells out to the real `alerter` binary once it's actually installed (OPS-01's
    # checkpoint requires this). An unmocked action-day row here blocks the test suite on a
    # real desktop notification's Acknowledge button -- confirmed by hanging the full run.
    monkeypatch.setattr(de.notify_daily, "main", lambda argv: 0)
    # CR-01: scratch_repo has no configured remote, so a real _push would always fail here --
    # not a bug, just irrelevant to what this file tests. test_push_reaches_remote below
    # exercises the real push against scratch_remote; this file is about the run-log step.
    monkeypatch.setattr(de, "_push", lambda repo_root: None)


@pytest.fixture
def repo(scratch_repo: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    (scratch_repo / "ledger").mkdir()
    wire_origin(scratch_repo)
    monkeypatch.chdir(scratch_repo)
    return scratch_repo


def test_ok_run_writes_one_run_log_row(repo: Path, patched: None) -> None:
    outcome = de.run_date(object(), day=DAY, repo_root=repo)

    assert outcome.committed is True
    rows = read_run_log(repo / RUN_LOG_PATH)
    assert len(rows) == 1
    row = rows[0]
    assert row.date == DAY
    assert row.status == "OK"
    assert row.token_usage == 0
    assert row.tickers_covered == ("BBCA", "TEST")


def test_rerun_same_date_leaves_one_row(repo: Path, patched: None) -> None:
    de.run_date(object(), day=DAY, repo_root=repo)
    first_started = read_run_log(repo / RUN_LOG_PATH)[0].started_at

    de.run_date(object(), day=DAY, repo_root=repo)
    second_rows = read_run_log(repo / RUN_LOG_PATH)

    assert len(second_rows) == 1
    assert second_rows[0].started_at != first_started


def test_rerun_preserves_existing_ack_at(repo: Path, patched: None) -> None:
    de.run_date(object(), day=DAY, repo_root=repo)
    ack_at = dt.datetime.now(dt.UTC) + dt.timedelta(hours=1)
    write_ack(repo / RUN_LOG_PATH, {DAY: {"ack_at": ack_at}})

    de.run_date(object(), day=DAY, repo_root=repo)
    rows = read_run_log(repo / RUN_LOG_PATH)

    assert len(rows) == 1
    assert rows[0].ack_at == ack_at


def test_non_trading_day_writes_skipped_row_and_commits(
    repo: Path, monkeypatch: pytest.MonkeyPatch, patched: None
) -> None:
    monkeypatch.setattr(de.calendar, "is_trading_day", lambda conn, day: False)

    outcome = de.run_date(object(), day=DAY, repo_root=repo)

    assert outcome.skipped is True
    rows = read_run_log(repo / RUN_LOG_PATH)
    assert len(rows) == 1
    assert rows[0].status == "SKIPPED"
    assert rows[0].skip_reason is not None
    log_subjects = scratch_git(repo, "log", "--format=%s")
    assert "ops(OPS-02):" in log_subjects


def test_step_error_with_committed_brief_yields_partial_status(
    repo: Path, monkeypatch: pytest.MonkeyPatch, patched: None
) -> None:
    def _boom(conn: object, *, day: dt.date) -> None:
        raise RuntimeError("synthetic risk failure")

    monkeypatch.setattr(de, "write_risk", _boom)

    outcome = de.run_date(object(), day=DAY, repo_root=repo)

    assert outcome.committed is True
    assert any("risk" in e for e in outcome.errors)
    rows = read_run_log(repo / RUN_LOG_PATH)
    assert rows[0].status == "PARTIAL"
    assert rows[0].errors


def test_dry_run_writes_no_run_log_row_or_status_and_makes_no_commit(
    repo: Path, patched: None
) -> None:
    before = scratch_git(repo, "log", "--format=%H")

    outcome = de.run_date(object(), day=DAY, repo_root=repo, dry_run=True)

    assert outcome.committed is False
    assert not (repo / RUN_LOG_PATH).exists()
    assert not (repo / "reports" / "status.md").exists()
    assert scratch_git(repo, "log", "--format=%H") == before


def test_run_log_write_failure_does_not_cost_the_brief(
    repo: Path, monkeypatch: pytest.MonkeyPatch, patched: None
) -> None:
    def _boom(path: Path, row: object) -> None:
        raise RuntimeError("synthetic run-log write failure")

    monkeypatch.setattr(de, "upsert_run_row", _boom)

    outcome = de.run_date(object(), day=DAY, repo_root=repo)

    assert outcome.committed is True
    assert any("run-log" in e for e in outcome.errors)
    brief_path = repo / "reports" / "daily" / f"{DAY.isoformat()}.md"
    assert brief_path.exists()


def test_blocking_gap_true_when_inputs_gaps_blocking_nonempty(
    repo: Path, monkeypatch: pytest.MonkeyPatch, patched: None
) -> None:
    monkeypatch.setattr(
        de, "load_brief_inputs",
        lambda conn, *, day, generated_at, grading, rule_results, repo_root=None: _inputs(
            day, blocking=True
        ),
    )

    de.run_date(object(), day=DAY, repo_root=repo)

    rows = read_run_log(repo / RUN_LOG_PATH)
    assert rows[0].blocking_gap is True


def test_blocking_gap_false_when_no_blocking_gaps(repo: Path, patched: None) -> None:
    de.run_date(object(), day=DAY, repo_root=repo)

    rows = read_run_log(repo / RUN_LOG_PATH)
    assert rows[0].blocking_gap is False


# ==========================================================================================
# CR-01 -- push to the remote (07-REVIEW.md). `patched` stubs `_push` to a no-op by default
# (scratch_repo has no remote); the test below restores the REAL implementation to prove the
# fix actually reaches a remote, not just that it's called.
# ==========================================================================================

_REAL_PUSH = de._push


def test_push_reaches_remote(
    repo: Path, monkeypatch: pytest.MonkeyPatch, patched: None
) -> None:
    """The OPS-04 watchdog reads ledger/run_log.jsonl from a REMOTE checkout
    (.github/workflows/daily-watchdog.yml's actions/checkout) -- if this run's commits never
    reach `origin`, a healthy local run and a Mac that never woke up look identical to it."""
    bare = Path(scratch_git(repo, "remote", "get-url", "origin").strip())
    monkeypatch.setattr(de, "_push", _REAL_PUSH)

    outcome = de.run_date(object(), day=DAY, repo_root=repo)

    assert outcome.committed is True
    assert not any("push" in e for e in outcome.errors)
    assert scratch_git(bare, "log", "--format=%H", "main") == scratch_git(
        repo, "log", "--format=%H"
    )


def test_push_failure_is_recorded_not_fatal(
    repo: Path, monkeypatch: pytest.MonkeyPatch, patched: None
) -> None:
    """A push failure must not cost the day its local brief/commits (the whole point of
    wrapping it in step()), but it must be visible -- silently swallowing it would recreate
    CR-01 in a different shape."""

    def _boom(repo_root: Path) -> None:
        raise RuntimeError("synthetic push failure")

    monkeypatch.setattr(de, "_push", _boom)

    outcome = de.run_date(object(), day=DAY, repo_root=repo)

    # committed stays True: the backend's own push succeeds against the real origin; only the
    # stubbed trailing _push raises.
    assert outcome.committed is True
    assert any("push" in e for e in outcome.errors)


def test_push_failure_surfaces_git_stderr_not_just_exit_code(
    repo: Path, monkeypatch: pytest.MonkeyPatch, patched: None
) -> None:
    """git-push-fails-under-launchd (2026-09-18): a `subprocess.CalledProcessError`'s
    `str()` is only "Command [...] returned non-zero exit status N" -- the actual git stderr
    (e.g. "remote: Repository not found.") that `subprocess.run(capture_output=True)` already
    captured must reach `outcome.errors`, or a real, self-explanatory failure reason is
    silently discarded in favor of a useless exit code (exactly what happened in production:
    daily_engine.err.log showed only the exit code for two straight nights)."""

    def _boom(repo_root: Path) -> None:
        raise subprocess.CalledProcessError(
            128, ["git", "push", "origin", "main"],
            stderr="remote: Repository not found.\n"
            "fatal: repository 'https://github.com/Vegant12/vinn.git/' not found\n",
        )

    monkeypatch.setattr(de, "_push", _boom)

    outcome = de.run_date(object(), day=DAY, repo_root=repo)

    assert outcome.committed is True
    assert any("Repository not found" in e for e in outcome.errors)


def test_push_attempted_on_skipped_day(
    repo: Path, monkeypatch: pytest.MonkeyPatch, patched: None
) -> None:
    """A SKIPPED (holiday) row must also reach the remote, or the watchdog cannot tell
    'holiday' from 'Mac never woke' -- both would otherwise show no row for the date."""
    monkeypatch.setattr(de.calendar, "is_trading_day", lambda conn, day: False)
    calls: list[Path] = []
    monkeypatch.setattr(de, "_push", lambda repo_root: calls.append(repo_root))

    de.run_date(object(), day=DAY, repo_root=repo)

    assert calls == [repo]


def test_skipped_day_push_failure_surfaces_git_stderr(
    repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
    patched: None,
) -> None:
    """Same defect, the OTHER call site: `_finish_without_brief`'s except block is what
    actually printed the production incident's exact (uninformative) log line --
    "failed to persist/push run-log row: Command [...] returned non-zero exit status 128" --
    to daily_engine.err.log for both 2026-09-17 night fires. This is the SKIPPED/holiday and
    calendar-abort path, distinct from the trading-day `step("push", ...)` path covered by
    test_push_failure_surfaces_git_stderr_not_just_exit_code above."""
    monkeypatch.setattr(de.calendar, "is_trading_day", lambda conn, day: False)

    def _boom(repo_root: Path) -> None:
        raise subprocess.CalledProcessError(
            128, ["git", "push", "origin", "main"],
            stderr="remote: Repository not found.\n"
            "fatal: repository 'https://github.com/Vegant12/vinn.git/' not found\n",
        )

    monkeypatch.setattr(de, "_push", _boom)

    de.run_date(object(), day=DAY, repo_root=repo)

    captured = capsys.readouterr()
    assert "Repository not found" in captured.err


# ==========================================================================================
# WR-02 -- suppress the blocking notification for anything other than the single-date path
# ==========================================================================================


def test_notify_fires_by_default(
    repo: Path, monkeypatch: pytest.MonkeyPatch, patched: None
) -> None:
    calls: list[list[str]] = []

    def _notify(argv: list[str]) -> int:
        calls.append(argv)
        return 0

    monkeypatch.setattr(de.notify_daily, "main", _notify)

    de.run_date(object(), day=DAY, repo_root=repo)

    assert len(calls) == 1


def test_notify_suppressed_when_notify_false(
    repo: Path, monkeypatch: pytest.MonkeyPatch, patched: None
) -> None:
    """A multi-date backfill sets notify=False (see scripts/daily_engine.py::main) so an
    action-day banner's blocking Acknowledge wait cannot stall the whole range."""
    calls: list[list[str]] = []

    def _notify(argv: list[str]) -> int:
        calls.append(argv)
        return 0

    monkeypatch.setattr(de.notify_daily, "main", _notify)

    de.run_date(object(), day=DAY, repo_root=repo, notify=False)

    assert calls == []


# ==========================================================================================
# IN-02 -- notify's non-zero return code must not vanish silently
# ==========================================================================================


def test_notify_nonzero_exit_recorded_in_errors(
    repo: Path, monkeypatch: pytest.MonkeyPatch, patched: None
) -> None:
    monkeypatch.setattr(de.notify_daily, "main", lambda argv: 1)

    outcome = de.run_date(object(), day=DAY, repo_root=repo)

    assert any("notify" in e for e in outcome.errors)


def test_notify_zero_exit_not_recorded_as_error(
    repo: Path, monkeypatch: pytest.MonkeyPatch, patched: None
) -> None:
    monkeypatch.setattr(de.notify_daily, "main", lambda argv: 0)

    outcome = de.run_date(object(), day=DAY, repo_root=repo)

    assert not any("notify" in e for e in outcome.errors)


# ==========================================================================================
# quick-260909-ubs -- the 22:00 WIB fallback fire's repeat-same-day guard.
#
# `_resolve_skip_if_complete` is a pure function, tested directly. `run_date`'s
# `skip_if_complete` parameter is tested against the `patched` harness above: an OK row must
# make the guarded re-run a total no-op (no commit, no notify, no ihsg touch, unchanged row);
# a SKIPPED/PARTIAL/FAILED row must still run in full -- that retry is the entire point of the
# fallback fire.
# ==========================================================================================

TODAY = dt.date(2026, 9, 9)
YESTERDAY = dt.date(2026, 9, 8)


def test_resolve_skip_if_complete_true_for_default_single_today() -> None:
    assert de._resolve_skip_if_complete(
        False, dates=[TODAY], dry_run=False, today=TODAY
    ) is True


def test_resolve_skip_if_complete_false_when_forced() -> None:
    assert de._resolve_skip_if_complete(
        True, dates=[TODAY], dry_run=False, today=TODAY
    ) is False


def test_resolve_skip_if_complete_false_on_dry_run() -> None:
    assert de._resolve_skip_if_complete(
        False, dates=[TODAY], dry_run=True, today=TODAY
    ) is False


def test_resolve_skip_if_complete_false_for_backfill_range() -> None:
    assert de._resolve_skip_if_complete(
        False, dates=[YESTERDAY, TODAY], dry_run=False, today=TODAY
    ) is False


def test_resolve_skip_if_complete_false_for_historical_single_date() -> None:
    assert de._resolve_skip_if_complete(
        False, dates=[YESTERDAY], dry_run=False, today=TODAY
    ) is False


def _seed_row(path: Path, *, day: dt.date, status: RunStatus) -> RunLogRow:
    """Seed a run_log.jsonl row directly, without going through `run_date`, for the
    SKIPPED/PARTIAL/FAILED re-run cases -- those only need a row of the right status already on
    disk, not a full prior run."""
    started = dt.datetime(2026, 9, 9, 20, 0, 0, tzinfo=dt.UTC)
    row = RunLogRow(
        schema_version=1,
        date=day,
        started_at=started,
        finished_at=started + dt.timedelta(seconds=5),
        duration_s=5.0,
        status=status,
        skip_reason="synthetic: market did not trade" if status == "SKIPPED" else None,
        errors=("synthetic error",) if status in ("PARTIAL", "FAILED") else (),
    )
    upsert_run_row(path, row)
    return row


def test_guarded_rerun_on_ok_day_makes_no_commit_and_leaves_row_unchanged(
    repo: Path, patched: None
) -> None:
    de.run_date(object(), day=DAY, repo_root=repo)
    first_row = read_run_log(repo / RUN_LOG_PATH)[0]
    commits_before = scratch_git(repo, "log", "--format=%H").splitlines()

    outcome = de.run_date(object(), day=DAY, repo_root=repo, skip_if_complete=True)

    assert outcome.skipped is True
    assert outcome.skip_reason is not None
    assert "already completed OK" in outcome.skip_reason
    assert outcome.committed is False
    rows_after = read_run_log(repo / RUN_LOG_PATH)
    assert len(rows_after) == 1
    assert rows_after[0] == first_row
    commits_after = scratch_git(repo, "log", "--format=%H").splitlines()
    assert commits_after == commits_before


def test_guarded_rerun_on_ok_day_does_not_notify(
    repo: Path, monkeypatch: pytest.MonkeyPatch, patched: None
) -> None:
    de.run_date(object(), day=DAY, repo_root=repo)

    calls: list[list[str]] = []

    def _notify(argv: list[str]) -> int:
        calls.append(argv)
        return 0

    monkeypatch.setattr(de.notify_daily, "main", _notify)

    de.run_date(object(), day=DAY, repo_root=repo, skip_if_complete=True)

    assert calls == []


def test_guarded_rerun_on_ok_day_never_reaches_ihsg(
    repo: Path, monkeypatch: pytest.MonkeyPatch, patched: None
) -> None:
    de.run_date(object(), day=DAY, repo_root=repo)

    calls: list[object] = []
    monkeypatch.setattr(de, "_data_step_ihsg", lambda ctx: calls.append(ctx))

    de.run_date(object(), day=DAY, repo_root=repo, skip_if_complete=True, ingest=True)

    assert calls == []


@pytest.mark.parametrize("status", ["SKIPPED", "PARTIAL", "FAILED"])
def test_guarded_rerun_on_non_ok_day_runs_in_full_and_notifies(
    repo: Path, monkeypatch: pytest.MonkeyPatch, patched: None, status: RunStatus
) -> None:
    _seed_row(repo / RUN_LOG_PATH, day=DAY, status=status)

    calls: list[list[str]] = []

    def _notify(argv: list[str]) -> int:
        calls.append(argv)
        return 0

    monkeypatch.setattr(de.notify_daily, "main", _notify)

    outcome = de.run_date(object(), day=DAY, repo_root=repo, skip_if_complete=True)

    assert outcome.skipped is False
    assert outcome.committed is True
    assert len(calls) == 1
    rows_after = read_run_log(repo / RUN_LOG_PATH)
    assert len(rows_after) == 1
    assert rows_after[0].status == "OK"


def test_skip_if_complete_defaults_to_false(repo: Path, patched: None) -> None:
    """`run_date`'s default matches today's behaviour exactly: a repeat same-day run with no
    explicit `skip_if_complete` still runs in full -- it is NOT short-circuited by the guard.
    (Phase 7's pre-existing `test_rerun_same_date_leaves_one_row` already covers the
    row-replacement contract; whether the second run's brief content happens to produce a new
    commit is a `git diff --cached --quiet` matter unrelated to this guard, which is why this
    test asserts `skipped is False` -- the guard's own no-op signature -- rather than
    `committed`.)"""
    de.run_date(object(), day=DAY, repo_root=repo)

    outcome = de.run_date(object(), day=DAY, repo_root=repo)

    assert outcome.skipped is False
    rows_after = read_run_log(repo / RUN_LOG_PATH)
    assert len(rows_after) == 1
