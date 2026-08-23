"""engine/tests/test_heartbeat.py -- OPS-07's pure heartbeat renderer."""
from __future__ import annotations

import datetime as dt

from engine.ops.heartbeat import RECENT_RUNS, render_status_markdown
from engine.schema.run_log import RunLogRow

JAKARTA_TZ = dt.timezone(dt.timedelta(hours=7))
GENERATED_AT = dt.datetime(2026, 8, 24, 18, 0, 0, tzinfo=JAKARTA_TZ)


def _row(
    *,
    date: dt.date,
    status: str = "OK",
    skip_reason: str | None = None,
    tickers_covered: tuple[str, ...] = ("BBCA", "BBRI", "CBDK"),
    errors: tuple[str, ...] = (),
    ack_at: dt.datetime | None = None,
    committed: bool = True,
    commit_sha: str | None = "a1b2c3d",
) -> RunLogRow:
    started_at = dt.datetime.combine(date, dt.time(17, 15, 2), tzinfo=JAKARTA_TZ)
    finished_at = started_at + dt.timedelta(seconds=39, microseconds=400_000)
    return RunLogRow(
        schema_version=1,
        date=date,
        started_at=started_at,
        finished_at=finished_at,
        duration_s=(finished_at - started_at).total_seconds(),
        status=status,  # type: ignore[arg-type]
        skip_reason=skip_reason,
        tickers_covered=tickers_covered,
        quiet=False,
        decisions=0,
        blocking_gap=False,
        graded=0,
        token_usage=0,
        committed=committed,
        commit_sha=commit_sha,
        errors=errors,
        ack_at=ack_at,
    )


def test_no_rows_recorded_and_does_not_raise() -> None:
    out = render_status_markdown((), generated_at=GENERATED_AT)
    assert "NO RUNS RECORDED" in out


def test_single_ok_row_shows_date_status_duration_tickers_and_unacknowledged() -> None:
    row = _row(date=dt.date(2026, 8, 24))
    out = render_status_markdown((row,), generated_at=GENERATED_AT)
    assert "2026-08-24" in out
    assert "OK" in out
    assert "39.4s" in out
    assert "BBCA, BBRI, CBDK (3)" in out
    assert "acknowledged:** —" in out


def test_failed_row_includes_every_error_verbatim() -> None:
    row = _row(
        date=dt.date(2026, 8, 24), status="FAILED", committed=False, commit_sha=None,
        errors=("triggers: boom", "risk: kaboom"),
    )
    out = render_status_markdown((row,), generated_at=GENERATED_AT)
    assert "triggers: boom" in out
    assert "risk: kaboom" in out


def test_ack_at_set_shows_that_timestamp() -> None:
    ack_at = dt.datetime(2026, 8, 24, 20, 0, 0, tzinfo=JAKARTA_TZ)
    row = _row(date=dt.date(2026, 8, 24), ack_at=ack_at)
    out = render_status_markdown((row,), generated_at=GENERATED_AT)
    assert ack_at.isoformat(timespec="seconds") in out


def test_recent_runs_table_caps_at_ten_most_recent_first() -> None:
    rows = tuple(
        _row(date=dt.date(2026, 8, 1) + dt.timedelta(days=i)) for i in range(25)
    )
    out = render_status_markdown(rows, generated_at=GENERATED_AT)
    table_lines = [
        line for line in out.splitlines()
        if line.startswith("| 2026-")
    ]
    assert len(table_lines) == RECENT_RUNS
    dates_in_order = [line.split("|")[1].strip() for line in table_lines]
    assert dates_in_order == sorted(dates_in_order, reverse=True)


def test_output_ends_with_exactly_one_trailing_newline_and_no_crlf() -> None:
    row = _row(date=dt.date(2026, 8, 24))
    out = render_status_markdown((row,), generated_at=GENERATED_AT)
    assert out.endswith("\n")
    assert not out.endswith("\n\n")
    assert "\r" not in out


def test_pure_function_same_args_same_output() -> None:
    row = _row(date=dt.date(2026, 8, 24))
    out1 = render_status_markdown((row,), generated_at=GENERATED_AT)
    out2 = render_status_markdown((row,), generated_at=GENERATED_AT)
    assert out1 == out2


def test_skip_reason_rendered() -> None:
    row = _row(
        date=dt.date(2026, 8, 24), status="SKIPPED", skip_reason="not a trading day",
        tickers_covered=(), committed=False, commit_sha=None,
    )
    out = render_status_markdown((row,), generated_at=GENERATED_AT)
    assert "**skipped:** not a trading day" in out
