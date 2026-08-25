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
import sys
from pathlib import Path

import pytest

from engine.brief.contracts import BriefInputs, MarketContext
from engine.brief.gaps import GapItem, GapReport
from engine.ledger.grading import GradingOutcome
from engine.ledger.run_log_store import RUN_LOG_PATH, read_run_log, write_ack
from engine.tests.conftest import git as scratch_git

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "daily_engine.py"
_spec = importlib.util.spec_from_file_location("daily_engine_idempotent", SCRIPT)
assert _spec and _spec.loader
de = importlib.util.module_from_spec(_spec)
sys.modules["daily_engine_idempotent"] = de
_spec.loader.exec_module(de)

DAY = dt.date(2026, 6, 15)


class _FakeTriggerOutcome:
    """Only `.results` (a mapping keyed by ticker) is read by run_date -- everything else about
    the real TriggerRunOutcome is irrelevant to the run-log step under test."""

    def __init__(self, tickers: tuple[str, ...]) -> None:
        self.results = {t: () for t in tickers}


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
        lambda conn, *, day, generated_at, grading, rule_results: _inputs(day),
    )
    monkeypatch.setattr(de, "render_brief", lambda inputs: "BRIEF\n")
    monkeypatch.setattr(de.store, "load_conviction_scale", lambda: None)
    monkeypatch.setattr(de, "compute_scorecard", lambda *, rows, scale: None)
    monkeypatch.setattr(de, "render_scorecard", lambda stats, *, generated_at: "SCORECARD\n")
    # 07-OPS-RECORD.md "Observed integrations": run_date calls the real notify_daily.main,
    # which shells out to the real `alerter` binary once it's actually installed (OPS-01's
    # checkpoint requires this). An unmocked action-day row here blocks the test suite on a
    # real desktop notification's Acknowledge button -- confirmed by hanging the full run.
    monkeypatch.setattr(de.notify_daily, "main", lambda argv: 0)


@pytest.fixture
def repo(scratch_repo: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    (scratch_repo / "ledger").mkdir()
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
        lambda conn, *, day, generated_at, grading, rule_results: _inputs(day, blocking=True),
    )

    de.run_date(object(), day=DAY, repo_root=repo)

    rows = read_run_log(repo / RUN_LOG_PATH)
    assert rows[0].blocking_gap is True


def test_blocking_gap_false_when_no_blocking_gaps(repo: Path, patched: None) -> None:
    de.run_date(object(), day=DAY, repo_root=repo)

    rows = read_run_log(repo / RUN_LOG_PATH)
    assert rows[0].blocking_gap is False
