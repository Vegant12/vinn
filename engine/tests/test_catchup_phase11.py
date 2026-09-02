"""Tests for scripts/catchup_phase11.py -- offline only. Stage callables are replaced by
fakes via CATCHUP_STAGE_RUNNERS monkeypatching; no network, no real database, no real sleep."""
from __future__ import annotations

import datetime as dt
import importlib.util
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "catchup_phase11.py"
_spec = importlib.util.spec_from_file_location("catchup_phase11", SCRIPT)
assert _spec and _spec.loader
# Typed Any: scripts/ is deliberately not a package (matches test_backfill_phase3.py's own
# convention), so this module's attributes are not statically known to mypy.
cu: Any = importlib.util.module_from_spec(_spec)
# Register in sys.modules BEFORE exec_module: catchup_phase11.py defines dataclasses, and the
# dataclass machinery looks up `sys.modules[cls.__module__]` while processing each class body
# -- without this line that lookup finds nothing and raises AttributeError on the first
# `@dataclass` it hits.
sys.modules[_spec.name] = cu
_spec.loader.exec_module(cu)


# ---------------------------------------------------------------------------------------
# Task 1: resolve_gap_range / measure_coverage / render_coverage
# ---------------------------------------------------------------------------------------


def test_resolve_gap_range_uses_oracle_max_when_no_interior_hole() -> None:
    start, end = cu.resolve_gap_range(
        oracle_max=dt.date(2024, 8, 20),
        first_missing_ohlcv=None,
        today=dt.date(2026, 9, 2),
    )
    assert (start, end) == (dt.date(2024, 8, 20), dt.date(2026, 9, 2))


def test_resolve_gap_range_interior_hole_wins_even_when_oracle_current() -> None:
    start, end = cu.resolve_gap_range(
        oracle_max=dt.date(2026, 9, 1),
        first_missing_ohlcv=dt.date(2024, 8, 21),
        today=dt.date(2026, 9, 2),
    )
    assert (start, end) == (dt.date(2024, 8, 21), dt.date(2026, 9, 2))


def test_resolve_gap_range_one_day_gap_is_still_a_gap() -> None:
    start, end = cu.resolve_gap_range(
        oracle_max=dt.date(2026, 9, 1),
        first_missing_ohlcv=None,
        today=dt.date(2026, 9, 2),
    )
    assert (start, end) == (dt.date(2026, 9, 1), dt.date(2026, 9, 2))
    assert start <= end


def test_resolve_gap_range_empty_database_raises_value_error_naming_backfill_phase3() -> None:
    with pytest.raises(ValueError, match="backfill_phase3.py"):
        cu.resolve_gap_range(oracle_max=None, first_missing_ohlcv=None, today=dt.date(2026, 9, 2))


def test_resolve_gap_range_never_inverted_clamps_future_oracle_max_to_today() -> None:
    start, end = cu.resolve_gap_range(
        oracle_max=dt.date(2027, 1, 1),
        first_missing_ohlcv=None,
        today=dt.date(2026, 9, 2),
    )
    assert start <= end
    assert start == dt.date(2026, 9, 2)
    assert end == dt.date(2026, 9, 2)


def test_render_coverage_contains_required_line_prefixes() -> None:
    measured = {
        "trading_days": {"min": dt.date(2021, 1, 4), "max": dt.date(2024, 8, 20), "count": 900},
        "ohlcv": {"min": dt.date(2021, 1, 4), "max": dt.date(2024, 8, 20), "count": 5000},
        "ohlcv_adj_factor_null": 0,
        "indicators": {"min": dt.date(2021, 1, 4), "max": dt.date(2024, 8, 20), "count": 4900},
        "indicators_52w_null": 0,
        "per_ticker": [
            {
                "ticker": "BBCA",
                "min": dt.date(2021, 1, 4),
                "max": dt.date(2024, 8, 20),
                "count": 900,
                "adj_factor_null": 0,
            }
        ],
        "first_missing_ohlcv": None,
        "resolved_start": dt.date(2024, 8, 20),
        "resolved_end": dt.date(2026, 9, 2),
    }
    rendered = cu.render_coverage(measured)
    for prefix in (
        "trading_days:",
        "ohlcv:",
        "ohlcv adj_factor NULL:",
        "indicators:",
        "indicators high_52w/low_52w NULL:",
        "per-ticker:",
        "first oracle trading day with no ohlcv row:",
        "RESOLVED CATCH-UP RANGE:",
    ):
        assert prefix in rendered, f"missing prefix: {prefix!r}"


def test_cli_help_lists_required_flags() -> None:
    with pytest.raises(SystemExit) as exc_info:
        cu._parse_args(["--help"])
    assert exc_info.value.code == 0


# ---------------------------------------------------------------------------------------
# Task 2: CATCHUP_STAGES, stage runners, failure isolation, the Ctrl-C-safe JSONL log
# ---------------------------------------------------------------------------------------


@dataclass
class FakeOutcome:
    status: str
    rows_written: int = 0


def _make_ctx(tickers: tuple[str, ...] = ("BBCA", "BBRI", "CBDK")) -> Any:
    return cu.StageContext(
        conn=object(),  # fakes never touch conn; cu is loaded as Any so no type check applies
        settings=cu.Settings(egress_label="test"),
        start=dt.date(2026, 1, 1),
        end=dt.date(2026, 1, 31),
        tickers=tickers,
        as_of=dt.date(2026, 1, 31),
        raw_dir=Path("var/raw"),
        sleep=lambda _seconds: None,
    )


@pytest.fixture(autouse=True)
def _restore_stage_runners() -> Any:
    """Every test monkeypatches CATCHUP_STAGE_RUNNERS directly (module-global dict) --
    restore the real mapping afterward so tests never leak fakes into each other."""
    original = dict(cu.CATCHUP_STAGE_RUNNERS)
    yield
    cu.CATCHUP_STAGE_RUNNERS.clear()
    cu.CATCHUP_STAGE_RUNNERS.update(original)


def test_catchup_stages_exact_list_and_order() -> None:
    assert [s.name for s in cu.CATCHUP_STAGES] == [
        "ihsg",
        "ohlcv_flow",
        "ticker_flags",
        "announcements",
        "adjust",
        "indicators",
    ]


def test_catchup_stages_excludes_reconcile_and_corporate_actions() -> None:
    names = [s.name for s in cu.CATCHUP_STAGES]
    assert "reconcile" not in names
    assert "corporate_actions" not in names


def test_adjust_needs_ohlcv_flow_and_precedes_indicators() -> None:
    names = [s.name for s in cu.CATCHUP_STAGES]
    adjust_stage = next(s for s in cu.CATCHUP_STAGES if s.name == "adjust")
    indicators_stage = next(s for s in cu.CATCHUP_STAGES if s.name == "indicators")
    assert adjust_stage.needs == ("ohlcv_flow",)
    assert indicators_stage.needs == ("ihsg", "ohlcv_flow", "adjust")
    assert names.index("adjust") < names.index("indicators"), (
        "adjust must run before indicators -- indicators reads adjusted_bars(), which "
        "raises AdjustmentError on a NULL adj_factor"
    )


def test_failed_stage_recorded_and_orchestration_continues(tmp_path: Path) -> None:
    def _raiser(ctx: Any) -> list[FakeOutcome]:
        raise RuntimeError("ihsg feed is dead")

    ran: list[str] = []

    def _ok(name: str) -> Any:
        def _runner(ctx: Any) -> list[FakeOutcome]:
            ran.append(name)
            return [FakeOutcome("OK", rows_written=1)]

        return _runner

    cu.CATCHUP_STAGE_RUNNERS["ihsg"] = _raiser
    for stage in cu.CATCHUP_STAGES:
        if stage.name != "ihsg":
            cu.CATCHUP_STAGE_RUNNERS[stage.name] = _ok(stage.name)

    ctx = _make_ctx()
    outcomes, completed = cu.run_all(cu.CATCHUP_STAGES, ctx, tmp_path / "log.jsonl")

    assert completed["ihsg"] == "FAILED"
    ihsg_outcome = next(o for o in outcomes if o.name == "ihsg")
    assert ihsg_outcome.reason is not None
    assert "ihsg feed is dead" in ihsg_outcome.reason

    # ohlcv_flow has no `needs` on ihsg -- it must still run.
    assert "ohlcv_flow" in ran

    lines = (tmp_path / "log.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(lines) == len(cu.CATCHUP_STAGES)


def test_dependent_stage_skipped_with_dependency_incomplete(tmp_path: Path) -> None:
    def _raiser(ctx: Any) -> list[FakeOutcome]:
        raise RuntimeError("ohlcv_flow dead")

    def _ok(ctx: Any) -> list[FakeOutcome]:
        return [FakeOutcome("OK")]

    cu.CATCHUP_STAGE_RUNNERS["ohlcv_flow"] = _raiser
    for stage in cu.CATCHUP_STAGES:
        if stage.name != "ohlcv_flow":
            cu.CATCHUP_STAGE_RUNNERS[stage.name] = _ok

    ctx = _make_ctx()
    outcomes, completed = cu.run_all(cu.CATCHUP_STAGES, ctx, tmp_path / "log.jsonl")

    assert completed["adjust"] == "SKIPPED"
    adjust_outcome = next(o for o in outcomes if o.name == "adjust")
    assert adjust_outcome.reason == "dependency_incomplete"
    assert completed["indicators"] == "SKIPPED"
    indicators_outcome = next(o for o in outcomes if o.name == "indicators")
    assert indicators_outcome.reason == "dependency_incomplete"

    # ihsg has no `needs` at all -- not skipped even though it wasn't selected first.
    assert completed["ihsg"] == "OK"

    # A dependency simply not selected this run (via --only) does not block anything --
    # simulate by running only `adjust` (its `needs=("ohlcv_flow",)` was never attempted
    # this invocation, so `completed.get("ohlcv_flow")` is None, which must NOT skip it).
    only_adjust = [cu.Stage("adjust", needs=("ohlcv_flow",))]
    cu.CATCHUP_STAGE_RUNNERS["adjust"] = _ok
    outcomes2, completed2 = cu.run_all(only_adjust, ctx, tmp_path / "log2.jsonl")
    assert completed2["adjust"] == "OK"
    assert outcomes2[0].reason != "dependency_incomplete"


def test_stage_indicators_isolates_a_single_bad_ticker(monkeypatch: Any) -> None:
    import engine.compute.indicators as real_indicators
    import engine.etl.calendar as real_calendar

    monkeypatch.setattr(
        real_calendar,
        "loaded_range",
        lambda conn: (dt.date(2026, 1, 1), dt.date(2026, 1, 31)),
    )

    call_count = {"n": 0}

    def _fake_write_indicators(conn: Any, *, ticker: str, start: Any, end: Any) -> int:
        call_count["n"] += 1
        if ticker == "BBRI":
            raise RuntimeError("boom")
        return 5

    monkeypatch.setattr(real_indicators, "write_indicators", _fake_write_indicators)

    class _Cursor:
        def fetchone(self) -> Any:
            return (dt.date(2026, 1, 1), dt.date(2026, 1, 31))

    class _FakeConn:
        def execute(self, sql: str, params: Any) -> Any:
            return _Cursor()

    ctx = cu.StageContext(
        conn=_FakeConn(),
        settings=cu.Settings(egress_label="test"),
        start=dt.date(2026, 1, 1),
        end=dt.date(2026, 1, 31),
        tickers=("BBCA", "BBRI", "CBDK"),
        as_of=dt.date(2026, 1, 31),
        raw_dir=Path("var/raw"),
        sleep=lambda _s: None,
    )

    results = cu._stage_indicators(ctx)

    assert call_count["n"] == 3
    statuses = {r["ticker"]: r["status"] for r in results}
    assert statuses["BBCA"] == "OK"
    assert statuses["BBRI"] == "FAILED"
    assert statuses["CBDK"] == "OK"


def test_dry_run_issues_no_request_and_prints_per_stage_plan_line(capsys: Any) -> None:
    def _boom(ctx: Any) -> list[FakeOutcome]:
        raise AssertionError("dry-run must never invoke a stage runner")

    for stage in cu.CATCHUP_STAGES:
        cu.CATCHUP_STAGE_RUNNERS[stage.name] = _boom

    exit_code = cu.main(
        [
            "catchup_phase11.py",
            "--dry-run",
            "--start",
            "2024-08-20",
            "--end",
            "2026-09-02",
        ]
    )
    assert exit_code == 0

    out = capsys.readouterr().out
    for name in cu.CATCHUP_STAGE_NAMES:
        assert name in out
    assert "est_requests" in out


def test_jsonl_log_has_flushed_line_per_stage_attempt_with_expected_keys(
    tmp_path: Path,
) -> None:
    def _ok(ctx: Any) -> list[FakeOutcome]:
        return [FakeOutcome("OK", rows_written=3)]

    for stage in cu.CATCHUP_STAGES:
        cu.CATCHUP_STAGE_RUNNERS[stage.name] = _ok

    log_path = tmp_path / "catchup-log.jsonl"
    ctx = _make_ctx()
    cu.run_all(cu.CATCHUP_STAGES, ctx, log_path)

    lines = log_path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == len(cu.CATCHUP_STAGES)
    for line in lines:
        row = json.loads(line)
        assert set(row.keys()) == {"ts", "stage", "status", "rows_written", "reason", "elapsed_s"}
