"""engine/tests/test_miscalibration.py -- PIPE-16 / D-11 / D-12.

Offline-first: behaviors 1-11 (Task 1's escalation-rate aggregation and D-11 verdict) and the
heartbeat KPI-section behaviors (Task 2) build `TriggerRunRow`/`TriggerRow`/`RoutingFile`
fixtures in memory, no database. One `@pytest.mark.integration` test exercises
`load_escalation_stats` against a seeded Postgres (skipped without --run-integration). One
`scratch_repo`-based test proves `write_miscalibration_report` commits once and is a no-op on an
unchanged rerun -- mirrors engine/tests/test_idx_journal_writes.py's `_stub_settings_env`
fixture wherever journal_lock falls back to get_settings().
"""
from __future__ import annotations

import datetime as dt
from collections.abc import Generator
from pathlib import Path

import pytest

from engine.analysis.miscalibration import (
    ESCALATION_RATE_GATE,
    ESCALATION_RATE_KPI,
    ESCALATION_WINDOW_TRADING_DAYS,
    MIN_EVALUATED_DAYS_FOR_GATE,
    MISCALIBRATION_DIR,
    EscalationStats,
    compute_escalation_stats,
    load_escalation_stats,
    render_miscalibration_report,
    write_miscalibration_report,
)
from engine.config import get_settings
from engine.ops.heartbeat import render_status_markdown
from engine.schema.routing import RoutingFileAdapter
from engine.schema.run_log import RunLogRow
from engine.schema.trigger import (
    ALWAYS_ESCALATING,
    TRIGGER_CLASS,
    TriggerId,
    TriggerRow,
    TriggerRunRow,
)

ROUTING = RoutingFileAdapter.validate_python(
    {
        "schema_version": 1,
        "routes": {
            "Price": "A2", "Volume": "A2", "Level": "A2", "Technical": "A2",
            "Corporate": "A4", "Macro": "A5", "Liquidity": "no_analyst",
            "Risk": "no_analyst", "Hygiene": "no_analyst",
        },
    }
)

WINDOW_START = dt.date(2026, 6, 1)
WINDOW_END = dt.date(2026, 8, 24)

JAKARTA_TZ = dt.timezone(dt.timedelta(hours=7))
GENERATED_AT = dt.datetime(2026, 8, 25, 18, 0, 0, tzinfo=JAKARTA_TZ)


@pytest.fixture(autouse=True)
def _stub_settings_env(monkeypatch: pytest.MonkeyPatch) -> Generator[None]:
    """write_miscalibration_report's journal_lock falls back to get_settings() for the unset
    timeout this module doesn't override. Same stub as test_idx_journal_writes.py."""
    monkeypatch.setenv("IDX_EGRESS_LABEL", "test")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def _run_row(ts: dt.date) -> TriggerRunRow:
    return TriggerRunRow(
        ts=ts,
        tickers_evaluated=3,
        trigger_count=0,
        muted_count=0,
        unevaluable_count=0,
        ruleset_ver="test",
        as_of=ts,
    )


def _trigger_row(
    *,
    ticker: str = "BBCA",
    trigger_id: TriggerId = "T_MOVE",
    ts: dt.date = WINDOW_END,
    muted: bool = False,
) -> TriggerRow:
    return TriggerRow(
        ticker=ticker,
        ts=ts,
        trigger_id=trigger_id,
        trigger_class=TRIGGER_CLASS[trigger_id],
        always_escalates=trigger_id in ALWAYS_ESCALATING,
        muted=muted,
        evidence={},
        ruleset_ver="test",
        as_of=ts,
    )


def _run_rows_for(days: int, *, start: dt.date = WINDOW_START) -> tuple[TriggerRunRow, ...]:
    return tuple(_run_row(start + dt.timedelta(days=i)) for i in range(days))


# --- Task 1, behavior 1: constants -----------------------------------------------------------


def test_constants_are_the_declared_values() -> None:
    assert ESCALATION_RATE_KPI == 0.20
    assert ESCALATION_RATE_GATE == 0.30
    assert ESCALATION_WINDOW_TRADING_DAYS == 60
    assert MIN_EVALUATED_DAYS_FOR_GATE == 20


# --- Task 1, behaviors 2-6: EscalationStats verdicts ------------------------------------------


def test_60_evaluated_12_escalated_is_exactly_the_kpi_and_not_breached() -> None:
    run_rows = _run_rows_for(60)
    trigger_rows = tuple(
        _trigger_row(ts=WINDOW_START + dt.timedelta(days=i)) for i in range(12)
    )
    stats = compute_escalation_stats(
        run_rows=run_rows, trigger_rows=trigger_rows, routing=ROUTING,
        window_start=WINDOW_START, window_end=WINDOW_START + dt.timedelta(days=59),
    )
    assert stats.rate == pytest.approx(0.20)
    assert stats.kpi_breached is False
    assert stats.gate_breached is False


def test_60_evaluated_13_escalated_breaches_kpi_not_gate() -> None:
    run_rows = _run_rows_for(60)
    trigger_rows = tuple(
        _trigger_row(ts=WINDOW_START + dt.timedelta(days=i)) for i in range(13)
    )
    stats = compute_escalation_stats(
        run_rows=run_rows, trigger_rows=trigger_rows, routing=ROUTING,
        window_start=WINDOW_START, window_end=WINDOW_START + dt.timedelta(days=59),
    )
    assert stats.rate == pytest.approx(13 / 60)
    assert stats.kpi_breached is True
    assert stats.gate_breached is False


def test_60_evaluated_19_escalated_breaches_the_gate() -> None:
    run_rows = _run_rows_for(60)
    trigger_rows = tuple(
        _trigger_row(ts=WINDOW_START + dt.timedelta(days=i)) for i in range(19)
    )
    stats = compute_escalation_stats(
        run_rows=run_rows, trigger_rows=trigger_rows, routing=ROUTING,
        window_start=WINDOW_START, window_end=WINDOW_START + dt.timedelta(days=59),
    )
    assert stats.gate_breached is True


def test_thin_sample_guard_does_not_block_a_young_system() -> None:
    run_rows = _run_rows_for(10)
    trigger_rows = tuple(
        _trigger_row(ts=WINDOW_START + dt.timedelta(days=i)) for i in range(9)
    )
    stats = compute_escalation_stats(
        run_rows=run_rows, trigger_rows=trigger_rows, routing=ROUTING,
        window_start=WINDOW_START, window_end=WINDOW_START + dt.timedelta(days=9),
    )
    assert stats.rate == pytest.approx(0.9)
    assert stats.gate_breached is False
    assert stats.insufficient_sample is True


def test_zero_evaluated_days_does_not_raise() -> None:
    stats = compute_escalation_stats(
        run_rows=(), trigger_rows=(), routing=ROUTING,
        window_start=WINDOW_START, window_end=WINDOW_END,
    )
    assert stats.rate == 0.0
    assert stats.gate_breached is False
    assert stats.insufficient_sample is True


# --- Task 1, behaviors 7-8: routing filter + muted filter -------------------------------------


def test_hygiene_only_day_does_not_count_as_escalated_but_a_price_day_does() -> None:
    run_rows = _run_rows_for(30)
    stale_day = WINDOW_START
    move_day = WINDOW_START + dt.timedelta(days=1)
    trigger_rows = (
        _trigger_row(trigger_id="T_STALE", ts=stale_day),
        _trigger_row(trigger_id="T_MOVE", ts=move_day),
    )
    stats = compute_escalation_stats(
        run_rows=run_rows, trigger_rows=trigger_rows, routing=ROUTING,
        window_start=WINDOW_START, window_end=WINDOW_START + dt.timedelta(days=29),
    )
    assert stats.escalated_days == 1


def test_muted_triggers_never_count_toward_escalated_days() -> None:
    run_rows = _run_rows_for(5)
    trigger_rows = (_trigger_row(trigger_id="T_MOVE", ts=WINDOW_START, muted=True),)
    stats = compute_escalation_stats(
        run_rows=run_rows, trigger_rows=trigger_rows, routing=ROUTING,
        window_start=WINDOW_START, window_end=WINDOW_START + dt.timedelta(days=4),
    )
    assert stats.escalated_days == 0


# --- Task 1, behavior 9: deterministic ordering of buckets ------------------------------------


def test_by_ticker_and_by_class_sorted_descending_count_then_ascending_name() -> None:
    run_rows = _run_rows_for(10)
    trigger_rows = (
        _trigger_row(ticker="BBRI", trigger_id="T_MOVE", ts=WINDOW_START),
        _trigger_row(ticker="BBCA", trigger_id="T_MOVE", ts=WINDOW_START + dt.timedelta(days=1)),
        _trigger_row(ticker="BBCA", trigger_id="T_GAP", ts=WINDOW_START + dt.timedelta(days=2)),
        _trigger_row(ticker="CBDK", trigger_id="T_RSI", ts=WINDOW_START + dt.timedelta(days=3)),
    )
    stats = compute_escalation_stats(
        run_rows=run_rows, trigger_rows=trigger_rows, routing=ROUTING,
        window_start=WINDOW_START, window_end=WINDOW_START + dt.timedelta(days=9),
    )
    assert stats.by_ticker == (("BBCA", 2), ("BBRI", 1), ("CBDK", 1))
    assert stats.by_class[0] == ("Price", 3)  # T_MOVE + T_MOVE + T_GAP all class Price
    assert stats.by_class[1] == ("Technical", 1)  # T_RSI


# --- Task 1, behaviors 10-11: render_miscalibration_report ------------------------------------


def _stats(
    *, evaluated_days: int = 60, escalated_days: int = 19,
    by_ticker: tuple[tuple[str, int], ...] = (("BBCA", 12), ("BBRI", 7)),
    by_class: tuple[tuple[str, int], ...] = (("Price", 12), ("Corporate", 7)),
) -> EscalationStats:
    return EscalationStats(
        window_start=WINDOW_START,
        window_end=WINDOW_END,
        evaluated_days=evaluated_days,
        escalated_days=escalated_days,
        by_ticker=by_ticker,
        by_class=by_class,
    )


def test_render_contains_frontmatter_verdict_thresholds_tables_and_log_only_statement() -> None:
    stats = _stats()
    out = render_miscalibration_report(stats, generated_at=GENERATED_AT)
    assert out.startswith("---\n")
    assert "model_version: deterministic" in out
    assert "pipeline: miscalibration" in out
    assert "THRESHOLDS_MISCALIBRATED" in out
    assert f"{stats.rate:.1%}" in out
    assert "informational KPI" in out
    assert "automated gate" in out
    assert "20%" in out
    assert "30%" in out
    assert "| BBCA | 12 |" in out
    assert "| Price | 12 |" in out
    assert "log-only" in out
    assert "policy/muted_triggers.yml" in out


def test_render_is_deterministic_and_has_no_crlf() -> None:
    stats = _stats()
    out1 = render_miscalibration_report(stats, generated_at=GENERATED_AT)
    out2 = render_miscalibration_report(stats, generated_at=GENERATED_AT)
    assert out1 == out2
    assert "\r" not in out1
    assert out1.endswith("\n")
    assert not out1.endswith("\n\n")


def test_insufficient_sample_renders_the_literal_marker_not_a_verdict() -> None:
    stats = _stats(evaluated_days=10, escalated_days=9)
    out = render_miscalibration_report(stats, generated_at=GENERATED_AT)
    assert "INSUFFICIENT SAMPLE" in out


# --- write_miscalibration_report: commit-once, no-op-on-rerun ---------------------------------


def test_write_miscalibration_report_commits_once_and_is_a_noop_on_rerun(
    scratch_repo: Path,
) -> None:
    stats = _stats()
    committed1, sha1 = write_miscalibration_report(scratch_repo, stats, generated_at=GENERATED_AT)
    assert committed1 is True
    assert sha1 is not None

    report_path = scratch_repo / MISCALIBRATION_DIR / f"{stats.window_end:%Y-%m}.md"
    assert report_path.exists()

    import subprocess

    log_before = subprocess.run(
        ["git", "log", "--oneline"], cwd=scratch_repo, capture_output=True, text=True, check=True
    ).stdout
    commit_count_before = len(log_before.splitlines())

    committed2, sha2 = write_miscalibration_report(scratch_repo, stats, generated_at=GENERATED_AT)
    assert committed2 is False
    assert sha2 is None

    log_after = subprocess.run(
        ["git", "log", "--oneline"], cwd=scratch_repo, capture_output=True, text=True, check=True
    ).stdout
    assert len(log_after.splitlines()) == commit_count_before


@pytest.mark.integration
def test_load_escalation_stats_against_seeded_tables(pg_conn: object) -> None:  # type: ignore[no-untyped-def]
    import psycopg

    conn: psycopg.Connection = pg_conn  # type: ignore[assignment]
    today = dt.date(2026, 8, 24)
    conn.execute(
        "INSERT INTO trading_days (ts) SELECT generate_series(%(start)s::date, %(end)s::date, "
        "'1 day')",
        {"start": today - dt.timedelta(days=90), "end": today},
    )
    conn.execute(
        "INSERT INTO trigger_runs (ts, tickers_evaluated, trigger_count, muted_count, "
        "unevaluable_count, ruleset_ver, source, as_of) VALUES "
        "(%(ts)s, 3, 0, 0, 0, 'test', 'COMPUTED', %(ts)s)",
        {"ts": today},
    )
    conn.execute(
        "INSERT INTO triggers (ticker, ts, trigger_id, trigger_class, always_escalates, "
        "muted, evidence, ruleset_ver, source, as_of) VALUES "
        "('BBCA', %(ts)s, 'T_MOVE', 'Price', false, false, '{}'::jsonb, 'test', "
        "'COMPUTED', %(ts)s)",
        {"ts": today},
    )
    stats = load_escalation_stats(conn, day=today, routing=ROUTING)
    assert stats.evaluated_days >= 1
    assert stats.escalated_days >= 0


# --- Task 2: heartbeat KPI section -------------------------------------------------------------


def _run_log_row(date: dt.date) -> RunLogRow:
    started_at = dt.datetime.combine(date, dt.time(17, 15, 2), tzinfo=JAKARTA_TZ)
    finished_at = started_at + dt.timedelta(seconds=30)
    return RunLogRow(
        schema_version=1,
        date=date,
        started_at=started_at,
        finished_at=finished_at,
        duration_s=(finished_at - started_at).total_seconds(),
        status="OK",
        tickers_covered=("BBCA",),
        quiet=True,
        decisions=0,
        blocking_gap=False,
        graded=0,
        token_usage=0,
        committed=True,
        commit_sha="abc1234",
        errors=(),
    )


def test_render_status_markdown_without_escalation_arg_is_unchanged() -> None:
    row = _run_log_row(dt.date(2026, 8, 24))
    out = render_status_markdown((row,), generated_at=GENERATED_AT)
    assert "Escalation rate" not in out


def test_render_status_markdown_with_escalation_adds_kpi_section() -> None:
    row = _run_log_row(dt.date(2026, 8, 24))
    stats = _stats(evaluated_days=60, escalated_days=12)
    out = render_status_markdown((row,), generated_at=GENERATED_AT, escalation=stats)
    assert "## Escalation rate (KPI)" in out
    assert f"{stats.rate:.1%}" in out
    assert "20%" in out


def test_render_status_markdown_insufficient_sample_shows_marker_not_verdict() -> None:
    row = _run_log_row(dt.date(2026, 8, 24))
    stats = _stats(evaluated_days=10, escalated_days=9)
    out = render_status_markdown((row,), generated_at=GENERATED_AT, escalation=stats)
    assert "INSUFFICIENT SAMPLE" in out
    assert "10" in out


def test_render_status_markdown_gate_breached_names_the_gate_and_the_report_dir() -> None:
    row = _run_log_row(dt.date(2026, 8, 24))
    stats = _stats(evaluated_days=60, escalated_days=19)
    out = render_status_markdown((row,), generated_at=GENERATED_AT, escalation=stats)
    assert "30% automated gate" in out
    assert "reports/miscalibration/" in out


def test_render_status_markdown_escalation_none_renders_no_section() -> None:
    row = _run_log_row(dt.date(2026, 8, 24))
    out = render_status_markdown((row,), generated_at=GENERATED_AT, escalation=None)
    assert "## Escalation rate (KPI)" not in out
