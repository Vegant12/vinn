"""engine/tests/test_watchdog_logic.py -- OPS-04/OPS-05/OPS-06.

Tests for engine/checks/watchdog_logic.py: the pure `watchdog_decision()` core and the thin
`main()` CLI, including the fail-closed behaviour on a corrupt run log.
"""
from __future__ import annotations

import datetime as dt
from pathlib import Path

import pytest

from engine.checks import watchdog_logic
from engine.etl.announcements import JAKARTA_TZ
from engine.schema.run_log import RunLogRow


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


# --- watchdog_decision (pure) ---


def test_ok_day_is_silent() -> None:
    day = dt.date(2026, 8, 20)
    rows = (_row(20),)
    assert watchdog_logic.watchdog_decision(rows, today=day) == []


def test_skipped_holiday_is_silent() -> None:
    day = dt.date(2026, 8, 17)
    rows = (_row(17, status="SKIPPED", skip_reason="market holiday", errors=()),)
    assert watchdog_logic.watchdog_decision(rows, today=day) == []


def test_no_row_for_today_raises_one_problem() -> None:
    day = dt.date(2026, 8, 20)
    assert len(watchdog_logic.watchdog_decision((), today=day)) == 1


def test_partial_day_raises_one_problem() -> None:
    day = dt.date(2026, 8, 20)
    rows = (_row(20, status="PARTIAL", errors=("psycopg ModuleNotFoundError",)),)
    assert len(watchdog_logic.watchdog_decision(rows, today=day)) == 1


def test_failed_day_raises_one_problem() -> None:
    day = dt.date(2026, 8, 20)
    rows = (
        _row(
            20,
            status="FAILED",
            committed=False,
            commit_sha=None,
            errors=("pipeline crashed",),
        ),
    )
    assert len(watchdog_logic.watchdog_decision(rows, today=day)) == 1


def test_ok_day_with_blocking_gap_raises_one_problem() -> None:
    day = dt.date(2026, 8, 20)
    rows = (_row(20, blocking_gap=True),)
    assert len(watchdog_logic.watchdog_decision(rows, today=day)) == 1


def test_failed_day_with_blocking_gap_raises_two_problems() -> None:
    day = dt.date(2026, 8, 20)
    rows = (
        _row(
            20,
            status="FAILED",
            committed=False,
            commit_sha=None,
            errors=("pipeline crashed",),
            blocking_gap=True,
        ),
    )
    assert len(watchdog_logic.watchdog_decision(rows, today=day)) == 2


def test_degraded_only_day_is_silent() -> None:
    day = dt.date(2026, 8, 20)
    rows = (_row(20, status="OK", blocking_gap=False),)
    assert watchdog_logic.watchdog_decision(rows, today=day) == []


# --- today_wib ---


def test_today_wib_uses_jakarta_calendar_date() -> None:
    # 2026-08-20 23:30 UTC == 2026-08-21 06:30 WIB -- a naive UTC-date read would get this wrong.
    now = dt.datetime(2026, 8, 20, 23, 30, tzinfo=dt.UTC)
    assert watchdog_logic.today_wib(now) == dt.date(2026, 8, 21)


# --- main() ---


def _write_log(path: Path, rows: tuple[RunLogRow, ...]) -> None:
    content = "\n".join(r.model_dump_json() for r in rows) + "\n" if rows else ""
    path.write_text(content, encoding="utf-8")


def test_main_clean_day_returns_zero_and_prints_nothing_to_stderr(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    log_path = tmp_path / "run_log.jsonl"
    _write_log(log_path, (_row(20),))
    monkeypatch.setattr(watchdog_logic, "RUN_LOG_PATH", log_path)

    rc = watchdog_logic.main(["2026-08-20"])

    captured = capsys.readouterr()
    assert rc == 0
    assert captured.err == ""
    assert "landed cleanly" in captured.out


def test_main_uses_explicit_date_argument(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    log_path = tmp_path / "run_log.jsonl"
    _write_log(log_path, (_row(24),))
    monkeypatch.setattr(watchdog_logic, "RUN_LOG_PATH", log_path)

    rc = watchdog_logic.main(["2026-08-24"])

    assert rc == 0


def test_main_missing_run_fails_and_emits_annotation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    log_path = tmp_path / "run_log.jsonl"
    _write_log(log_path, (_row(19),))
    monkeypatch.setattr(watchdog_logic, "RUN_LOG_PATH", log_path)

    rc = watchdog_logic.main(["2026-08-20"])

    captured = capsys.readouterr()
    assert rc == 1
    assert "::error title=watchdog::" in captured.err


def test_unparseable_log_fails_closed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    log_path = tmp_path / "run_log.jsonl"
    log_path.write_text("{not json}\n", encoding="utf-8")
    monkeypatch.setattr(watchdog_logic, "RUN_LOG_PATH", log_path)

    rc = watchdog_logic.main(["2026-08-20"])

    captured = capsys.readouterr()
    assert rc == 1
    assert "::error title=watchdog::" in captured.err
    assert "fail closed" in captured.err


def test_malformed_cli_date_fails_closed_with_a_clear_message(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """IN-01: the module's own docstring documents `[YYYY-MM-DD]` as a supported manual
    invocation -- a bad value must fail closed with the same `::error title=watchdog::` style
    as every other failure mode here, not an unhandled ValueError traceback."""
    rc = watchdog_logic.main(["not-a-date"])

    captured = capsys.readouterr()
    assert rc == 1
    assert "::error title=watchdog::" in captured.err
    assert "not-a-date" in captured.err
