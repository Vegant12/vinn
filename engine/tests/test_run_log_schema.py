"""engine/tests/test_run_log_schema.py -- OPS-02/OPS-05.

Schema tests for engine/schema/run_log.py: RunLogRow validation and run_status() derivation.
"""
from __future__ import annotations

import datetime as dt
import json

import pytest
from pydantic import ValidationError

from engine.etl.announcements import JAKARTA_TZ
from engine.schema.run_log import RunLogRow, run_status

FIXED_DATE = dt.date(2026, 8, 20)


def _dt(hour: int, minute: int = 0) -> dt.datetime:
    return dt.datetime(2026, 8, 20, hour, minute, tzinfo=JAKARTA_TZ)


def _base(**overrides: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "schema_version": 1,
        "date": FIXED_DATE,
        "started_at": _dt(17, 0),
        "finished_at": _dt(17, 15),
        "duration_s": 900.0,
        "status": "OK",
        "skip_reason": None,
        "tickers_covered": ("BBCA", "BBRI"),
        "quiet": False,
        "decisions": 2,
        "blocking_gap": False,
        "graded": 0,
        "token_usage": 0,
        "committed": True,
        "commit_sha": "a" * 40,
        "errors": (),
        "ack_at": None,
    }
    payload.update(overrides)
    return payload


# --- round-trip ---


def test_ok_row_round_trips() -> None:
    row = RunLogRow.model_validate(_base())
    round_tripped = RunLogRow.model_validate(json.loads(row.model_dump_json()))
    assert round_tripped == row


# --- extra="forbid" ---


def test_unknown_key_rejected() -> None:
    with pytest.raises(ValidationError):
        RunLogRow.model_validate(_base(unexpected_field="nope"))


# --- PARTIAL/FAILED must name errors ---


def test_partial_without_errors_rejected() -> None:
    with pytest.raises(ValidationError):
        RunLogRow.model_validate(_base(status="PARTIAL", errors=()))


def test_failed_without_errors_rejected() -> None:
    with pytest.raises(ValidationError):
        RunLogRow.model_validate(_base(status="FAILED", errors=()))


# --- FAILED implies not committed ---


def test_failed_with_committed_true_rejected() -> None:
    """OPS-03 gap-closure (12-VERIFICATION.md truth #8, plan 12-04 D-03). run_status()'s own rule
    is "errors and not committed -> FAILED"; a committed run with errors is PARTIAL. FAILED plus
    committed=True is therefore unreachable honestly, and encoding that here stops any call site
    -- not just upsert_run_row -- from constructing one."""
    with pytest.raises(ValidationError):
        RunLogRow.model_validate(
            _base(status="FAILED", committed=True, commit_sha="a" * 40, errors=("boom",))
        )


def test_partial_with_committed_true_accepted() -> None:
    """The invariant above must not over-reach: PARTIAL is exactly what run_status() returns for a
    committed run that also recorded errors."""
    row = RunLogRow.model_validate(
        _base(status="PARTIAL", committed=True, commit_sha="a" * 40, errors=("boom",))
    )
    assert row.status == "PARTIAL"
    assert row.committed is True


# --- SKIPPED / skip_reason coherence ---


def test_skipped_without_skip_reason_rejected() -> None:
    with pytest.raises(ValidationError):
        RunLogRow.model_validate(_base(status="SKIPPED", skip_reason=None))


def test_ok_with_skip_reason_rejected() -> None:
    with pytest.raises(ValidationError):
        RunLogRow.model_validate(_base(status="OK", skip_reason="not a trading day"))


# --- timing coherence ---


def test_finished_before_started_rejected() -> None:
    with pytest.raises(ValidationError):
        RunLogRow.model_validate(
            _base(started_at=_dt(17, 15), finished_at=_dt(17, 0))
        )


def test_naive_started_at_rejected() -> None:
    with pytest.raises(ValidationError):
        RunLogRow.model_validate(_base(started_at=dt.datetime(2026, 8, 20, 17, 0)))


def test_naive_finished_at_rejected() -> None:
    with pytest.raises(ValidationError):
        RunLogRow.model_validate(_base(finished_at=dt.datetime(2026, 8, 20, 17, 15)))


def test_naive_ack_at_rejected() -> None:
    with pytest.raises(ValidationError):
        RunLogRow.model_validate(
            _base(ack_at=dt.datetime(2026, 8, 20, 18, 0))
        )


def test_ack_at_before_finished_at_rejected() -> None:
    with pytest.raises(ValidationError):
        RunLogRow.model_validate(_base(ack_at=_dt(17, 0)))


# --- token_usage bound ---


def test_negative_token_usage_rejected() -> None:
    with pytest.raises(ValidationError):
        RunLogRow.model_validate(_base(token_usage=-1))


def test_zero_token_usage_valid() -> None:
    row = RunLogRow.model_validate(_base(token_usage=0))
    assert row.token_usage == 0


# --- run_status() derivation ---


def test_skipped_status_derivation() -> None:
    assert run_status(skipped=True, committed=False, errors=()) == "SKIPPED"


def test_failed_status_derivation() -> None:
    assert run_status(skipped=False, committed=False, errors=("risk: boom",)) == "FAILED"


def test_partial_status_derivation() -> None:
    assert run_status(skipped=False, committed=True, errors=("risk: boom",)) == "PARTIAL"


def test_ok_status_derivation_committed() -> None:
    assert run_status(skipped=False, committed=True, errors=()) == "OK"


def test_ok_status_derivation_noop_rerun() -> None:
    assert run_status(skipped=False, committed=False, errors=()) == "OK"
