"""engine/tests/test_run_log_store.py -- OPS-02/OPS-03/DELIV-04.

Tests for engine/ledger/run_log_store.py: read_run_log's format discipline, upsert_run_row's
one-row-per-date idempotency, and write_ack's ack-only mutation guard.
"""
from __future__ import annotations

import datetime as dt
from pathlib import Path

import pytest

from engine.etl.announcements import JAKARTA_TZ
from engine.ledger.run_log_store import RunLogFormatError, read_run_log, upsert_run_row, write_ack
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


# --- read_run_log format discipline ---


def test_read_run_log_missing_file_returns_empty_tuple(tmp_path: Path) -> None:
    assert read_run_log(tmp_path / "missing.jsonl") == ()


def test_read_run_log_no_trailing_newline_raises(tmp_path: Path) -> None:
    path = tmp_path / "bad.jsonl"
    path.write_text(_row(20).model_dump_json(), encoding="utf-8")
    with pytest.raises(RunLogFormatError):
        read_run_log(path)


def test_read_run_log_blank_interior_line_raises(tmp_path: Path) -> None:
    path = tmp_path / "bad.jsonl"
    content = _row(20).model_dump_json() + "\n\n" + _row(21).model_dump_json() + "\n"
    path.write_text(content, encoding="utf-8")
    with pytest.raises(RunLogFormatError, match="line 2"):
        read_run_log(path)


def test_read_run_log_invalid_json_raises(tmp_path: Path) -> None:
    path = tmp_path / "bad.jsonl"
    path.write_text("{not json}\n", encoding="utf-8")
    with pytest.raises(RunLogFormatError, match="line 1"):
        read_run_log(path)


def test_read_run_log_schema_violation_raises(tmp_path: Path) -> None:
    path = tmp_path / "bad.jsonl"
    path.write_text('{"schema_version": 1}\n', encoding="utf-8")
    with pytest.raises(RunLogFormatError, match="line 1"):
        read_run_log(path)


# --- upsert_run_row ---


def test_upsert_appends_to_empty_file(tmp_path: Path) -> None:
    path = tmp_path / "run_log.jsonl"
    outcome = upsert_run_row(path, _row(20))
    assert outcome == "appended"
    assert read_run_log(path) == (_row(20),)


def test_upsert_twice_same_date_leaves_one_row(tmp_path: Path) -> None:
    path = tmp_path / "run_log.jsonl"
    upsert_run_row(path, _row(20))
    outcome = upsert_run_row(path, _row(20, decisions=5))
    assert outcome == "replaced"
    rows = read_run_log(path)
    assert len(rows) == 1
    assert rows[0].decisions == 5


def test_upsert_preserves_existing_ack_at_when_incoming_is_none(tmp_path: Path) -> None:
    path = tmp_path / "run_log.jsonl"
    ack_time = _dt(20, 18, 0)
    upsert_run_row(path, _row(20, ack_at=ack_time))
    upsert_run_row(path, _row(20, decisions=9))
    rows = read_run_log(path)
    assert rows[0].ack_at == ack_time
    assert rows[0].decisions == 9


def test_upsert_preserves_existing_commit_sha_when_rerun_made_no_commit(tmp_path: Path) -> None:
    """OPS-03 (plan 12-03 D-01): a rerun whose brief was byte-identical makes no new commit and
    reports committed=False/commit_sha=None. That must not null out the day's real brief-commit
    sha -- the same reasoning as the ack_at carry-forward above."""
    path = tmp_path / "run_log.jsonl"
    upsert_run_row(path, _row(20))                                   # committed=True, "a"*40
    upsert_run_row(path, _row(20, committed=False, commit_sha=None))
    rows = read_run_log(path)
    assert len(rows) == 1
    assert rows[0].committed is True
    assert rows[0].commit_sha == "a" * 40


def test_upsert_lets_a_real_new_commit_sha_overwrite(tmp_path: Path) -> None:
    path = tmp_path / "run_log.jsonl"
    upsert_run_row(path, _row(20))
    upsert_run_row(path, _row(20, commit_sha="b" * 40))
    assert read_run_log(path)[0].commit_sha == "b" * 40


def test_upsert_has_nothing_to_carry_forward_on_a_first_run(tmp_path: Path) -> None:
    path = tmp_path / "run_log.jsonl"
    upsert_run_row(path, _row(20, committed=False, commit_sha=None))
    rows = read_run_log(path)
    assert rows[0].committed is False
    assert rows[0].commit_sha is None


def test_upsert_does_not_carry_commit_forward_onto_a_failed_rerun(tmp_path: Path) -> None:
    """OPS-03 gap-closure (12-VERIFICATION.md truth #8, plan 12-04 D-02). The committed/commit_sha
    carry-forward added by 12-03 is a NO-OP-RERUN rule. A rerun whose own status is FAILED made no
    commit because it FAILED, not because nothing changed -- inheriting the previous invocation's
    committed=True/commit_sha would persist a combination run_status() can never produce ("errors
    and not committed -> FAILED"; committed with errors is PARTIAL), and _persist_run_log commits
    that row to git history because its status differs from HEAD's. reports/status.md and OPS-04's
    watchdog would then read a valid committed brief off a day whose own status says FAILED."""
    path = tmp_path / "run_log.jsonl"
    upsert_run_row(path, _row(20, status="PARTIAL", errors=("grading: boom",)))
    upsert_run_row(
        path,
        _row(
            20,
            status="FAILED",
            committed=False,
            commit_sha=None,
            errors=("ledger-write: 2026-08-20 could not acquire the journal lock",),
        ),
    )

    rows = read_run_log(path)
    assert len(rows) == 1
    assert rows[0].status == "FAILED"
    assert rows[0].committed is False
    assert rows[0].commit_sha is None


def test_upsert_still_carries_commit_forward_onto_a_partial_rerun(tmp_path: Path) -> None:
    """The gate above must be narrow: PARTIAL (and OK, covered by
    test_upsert_preserves_existing_commit_sha_when_rerun_made_no_commit) are combinations
    run_status() DOES produce alongside committed=True, so 12-03's carry-forward still applies."""
    path = tmp_path / "run_log.jsonl"
    upsert_run_row(path, _row(20))                                   # OK, committed=True, "a"*40
    upsert_run_row(
        path,
        _row(20, status="PARTIAL", committed=False, commit_sha=None, errors=("risk: boom",)),
    )

    rows = read_run_log(path)
    assert len(rows) == 1
    assert rows[0].status == "PARTIAL"
    assert rows[0].committed is True
    assert rows[0].commit_sha == "a" * 40


def test_upsert_keeps_rows_sorted_ascending_by_date(tmp_path: Path) -> None:
    path = tmp_path / "run_log.jsonl"
    upsert_run_row(path, _row(22))
    upsert_run_row(path, _row(20))
    upsert_run_row(path, _row(21))
    rows = read_run_log(path)
    assert [r.date for r in rows] == [
        dt.date(2026, 8, 20), dt.date(2026, 8, 21), dt.date(2026, 8, 22),
    ]


def test_upsert_round_trips_lf_and_trailing_newline(tmp_path: Path) -> None:
    path = tmp_path / "run_log.jsonl"
    upsert_run_row(path, _row(20))
    raw = path.read_bytes()
    assert b"\r" not in raw
    assert raw.endswith(b"\n") and not raw.endswith(b"\n\n")
    assert read_run_log(path) == (_row(20),)


# --- write_ack ---


def test_write_ack_stamps_ack_at(tmp_path: Path) -> None:
    path = tmp_path / "run_log.jsonl"
    upsert_run_row(path, _row(20))
    ack_time = _dt(20, 18, 0)
    changed = write_ack(path, {dt.date(2026, 8, 20): {"ack_at": ack_time}})
    assert changed == 1
    rows = read_run_log(path)
    assert rows[0].ack_at == ack_time


def test_write_ack_rejects_non_ack_key(tmp_path: Path) -> None:
    path = tmp_path / "run_log.jsonl"
    upsert_run_row(path, _row(20))
    before = path.read_bytes()
    with pytest.raises(ValueError, match="only"):
        write_ack(path, {dt.date(2026, 8, 20): {"decisions": 99}})
    assert path.read_bytes() == before


def test_write_ack_missing_date_raises_keyerror(tmp_path: Path) -> None:
    path = tmp_path / "run_log.jsonl"
    upsert_run_row(path, _row(20))
    before = path.read_bytes()
    with pytest.raises(KeyError):
        write_ack(path, {dt.date(2026, 8, 21): {"ack_at": _dt(21, 18, 0)}})
    assert path.read_bytes() == before


def test_write_ack_already_acknowledged_raises(tmp_path: Path) -> None:
    path = tmp_path / "run_log.jsonl"
    upsert_run_row(path, _row(20, ack_at=_dt(20, 18, 0)))
    before = path.read_bytes()
    with pytest.raises(ValueError, match="already acknowledged"):
        write_ack(path, {dt.date(2026, 8, 20): {"ack_at": _dt(20, 19, 0)}})
    assert path.read_bytes() == before


def test_run_log_timing_and_business_fields_partition_the_schema() -> None:
    """OPS-03 (plan 12-03 D-01): the two constants must be an exact, disjoint partition of
    RunLogRow's fields, and the business set must be derived by exclusion -- so a field added to
    RunLogRow later lands in the compared set automatically and causes a commit rather than being
    silently suppressed."""
    from engine.schema.run_log import (
        RUN_LOG_BUSINESS_FIELDS,
        RUN_LOG_COLUMNS,
        RUN_LOG_TIMING_FIELDS,
    )

    assert RUN_LOG_TIMING_FIELDS == ("started_at", "finished_at", "duration_s")
    assert set(RUN_LOG_TIMING_FIELDS) | set(RUN_LOG_BUSINESS_FIELDS) == set(RUN_LOG_COLUMNS)
    assert set(RUN_LOG_TIMING_FIELDS) & set(RUN_LOG_BUSINESS_FIELDS) == set()
