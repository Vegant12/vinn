"""engine/tests/test_alert_gate.py -- D-07/D-08.

Tests for engine/checks/alert_gate.py::alert_reasons, the pure alert-worthiness gate.
"""
from __future__ import annotations

import datetime as dt

from engine.checks.alert_gate import alert_reasons
from engine.etl.announcements import JAKARTA_TZ
from engine.schema.run_log import RunLogRow

DAY = dt.date(2026, 8, 20)


def _dt(hour: int, minute: int = 0) -> dt.datetime:
    return dt.datetime(2026, 8, 20, hour, minute, tzinfo=JAKARTA_TZ)


def _row(**overrides: object) -> RunLogRow:
    payload: dict[str, object] = {
        "schema_version": 1,
        "date": DAY,
        "started_at": _dt(17, 0),
        "finished_at": _dt(17, 15),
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


def test_no_row_alerts_did_not_run() -> None:
    reasons = alert_reasons(None, day=DAY)
    assert len(reasons) == 1
    assert DAY.isoformat() in reasons[0]
    assert "did not run" in reasons[0]


def test_ok_row_no_blocking_gap_is_silent() -> None:
    assert alert_reasons(_row(status="OK", blocking_gap=False), day=DAY) == []


def test_skipped_row_is_silent() -> None:
    row = _row(status="SKIPPED", skip_reason="not a trading day")
    assert alert_reasons(row, day=DAY) == []


def test_partial_row_names_status_and_first_error() -> None:
    row = _row(status="PARTIAL", errors=("risk engine: timeout",))
    reasons = alert_reasons(row, day=DAY)
    assert len(reasons) == 1
    assert "PARTIAL" in reasons[0]
    assert "risk engine: timeout" in reasons[0]


def test_failed_row_names_status() -> None:
    row = _row(status="FAILED", committed=False, errors=("etl: 403",))
    reasons = alert_reasons(row, day=DAY)
    assert len(reasons) == 1
    assert "FAILED" in reasons[0]


def test_ok_row_with_blocking_gap_mentions_blocking() -> None:
    row = _row(status="OK", blocking_gap=True)
    reasons = alert_reasons(row, day=DAY)
    assert len(reasons) == 1
    assert "BLOCKING" in reasons[0]


def test_failed_and_blocking_gap_returns_two_reasons() -> None:
    row = _row(status="FAILED", committed=False, errors=("etl: 403",), blocking_gap=True)
    reasons = alert_reasons(row, day=DAY)
    assert len(reasons) == 2


def test_stale_row_for_another_date_alerts_did_not_run() -> None:
    row = _row(date=dt.date(2026, 8, 19), started_at=_dt(17, 0), finished_at=_dt(17, 15))
    reasons = alert_reasons(row, day=DAY)
    assert len(reasons) == 1
    assert "did not run" in reasons[0]


def test_degraded_only_day_does_not_alert() -> None:
    # A day whose only problems are STRUCTURAL/DEGRADED gaps produces blocking_gap=False.
    row = _row(status="OK", blocking_gap=False)
    assert alert_reasons(row, day=DAY) == []
