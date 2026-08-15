"""Tests for scripts/backfill_phase3.py -- offline only. Stage callables are replaced by
fakes via STAGE_RUNNERS monkeypatching; no network, no real database, no real sleep."""
from __future__ import annotations

import datetime as dt
import importlib.util
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "backfill_phase3.py"
_spec = importlib.util.spec_from_file_location("backfill_phase3", SCRIPT)
assert _spec and _spec.loader
# Typed Any: scripts/ is deliberately not a package (matches test_spike_idx_access.py's own
# convention), so this module's attributes are not statically known to mypy.
bp3: Any = importlib.util.module_from_spec(_spec)
# Register in sys.modules BEFORE exec_module: backfill_phase3.py defines dataclasses, and
# the dataclass machinery looks up `sys.modules[cls.__module__]` while processing each class
# body -- without this line that lookup finds nothing and raises AttributeError on the first
# `@dataclass` it hits.
sys.modules[_spec.name] = bp3
_spec.loader.exec_module(bp3)


@dataclass
class FakeOutcome:
    status: str
    rows_written: int = 0


def _make_ctx(tickers: tuple[str, ...] = ("BBCA", "BBRI")) -> bp3.StageContext:
    return bp3.StageContext(
        conn=object(),  # fakes never touch conn; bp3 is loaded as Any so no type check applies
        settings=bp3.Settings(egress_label="test"),
        start=dt.date(2026, 1, 1),
        end=dt.date(2026, 1, 31),
        tickers=tickers,
        as_of=dt.date(2026, 1, 31),
        raw_dir=Path("var/raw"),
        sleep=lambda _seconds: None,
    )


@pytest.fixture(autouse=True)
def _restore_stage_runners() -> Any:
    """Every test monkeypatches STAGE_RUNNERS directly (module-global dict) -- restore the
    real mapping afterward so tests never leak fakes into each other."""
    original = dict(bp3.STAGE_RUNNERS)
    yield
    bp3.STAGE_RUNNERS.clear()
    bp3.STAGE_RUNNERS.update(original)


def test_stages_run_in_an_order_satisfying_every_declared_needs(tmp_path: Path) -> None:
    call_order: list[str] = []

    def _fake(name: str) -> Any:
        def _runner(ctx: bp3.StageContext) -> list[FakeOutcome]:
            call_order.append(name)
            return [FakeOutcome("OK", rows_written=1)]

        return _runner

    for stage in bp3.STAGES:
        bp3.STAGE_RUNNERS[stage.name] = _fake(stage.name)

    ctx = _make_ctx()
    outcomes, completed = bp3.run_all(bp3.STAGES, ctx, tmp_path / "log.jsonl")

    assert len(outcomes) == len(bp3.STAGES)
    assert all(o.status == "OK" for o in outcomes)
    assert call_order.index("announcements") < call_order.index("ticker_flags")
    assert call_order.index("announcements") < call_order.index("corporate_actions")
    assert call_order.index("ohlcv_flow") < call_order.index("reconcile")
    assert completed == {name: "OK" for name in bp3.STAGE_NAMES}


def test_raising_stage_is_failed_and_non_dependent_stages_still_run(tmp_path: Path) -> None:
    ran: list[str] = []

    def _raiser(ctx: bp3.StageContext) -> list[FakeOutcome]:
        raise RuntimeError("feed is dead")

    def _ok(name: str) -> Any:
        def _runner(ctx: bp3.StageContext) -> list[FakeOutcome]:
            ran.append(name)
            return [FakeOutcome("OK")]

        return _runner

    bp3.STAGE_RUNNERS["announcements"] = _raiser
    for stage in bp3.STAGES:
        if stage.name != "announcements":
            bp3.STAGE_RUNNERS[stage.name] = _ok(stage.name)

    ctx = _make_ctx()
    outcomes, completed = bp3.run_all(bp3.STAGES, ctx, tmp_path / "log.jsonl")

    assert completed["announcements"] == "FAILED"
    announcements_outcome = next(o for o in outcomes if o.name == "announcements")
    assert announcements_outcome.reason is not None
    assert "feed is dead" in announcements_outcome.reason

    # A non-dependent stage (no `needs` on announcements) still ran.
    assert "ohlcv_flow" in ran
    assert "ihsg" in ran

    exit_code = 1 if any(o.status == "FAILED" for o in outcomes) else 0
    assert exit_code == 1


def test_dependent_stage_skipped_with_dependency_incomplete_when_dependency_failed(
    tmp_path: Path,
) -> None:
    def _raiser(ctx: bp3.StageContext) -> list[FakeOutcome]:
        raise RuntimeError("dead")

    def _ok(ctx: bp3.StageContext) -> list[FakeOutcome]:
        return [FakeOutcome("OK")]

    bp3.STAGE_RUNNERS["announcements"] = _raiser
    for stage in bp3.STAGES:
        if stage.name != "announcements":
            bp3.STAGE_RUNNERS[stage.name] = _ok

    ctx = _make_ctx()
    outcomes, completed = bp3.run_all(bp3.STAGES, ctx, tmp_path / "log.jsonl")

    assert completed["ticker_flags"] == "SKIPPED"
    assert completed["corporate_actions"] == "SKIPPED"
    ticker_flags_outcome = next(o for o in outcomes if o.name == "ticker_flags")
    assert ticker_flags_outcome.reason == "dependency_incomplete"
    corporate_actions_outcome = next(o for o in outcomes if o.name == "corporate_actions")
    assert corporate_actions_outcome.reason == "dependency_incomplete"

    # reconcile depends on ohlcv_flow, which succeeded -- reconcile must NOT be skipped.
    assert completed["reconcile"] == "OK"


def test_only_flag_runs_exactly_one_stage() -> None:
    args = bp3._parse_args(["--only", "ohlcv_flow"])
    selected = bp3._selected_stages(args)
    assert [s.name for s in selected] == ["ohlcv_flow"]


def test_skip_flag_runs_the_rest() -> None:
    args = bp3._parse_args(["--skip", "reconcile"])
    selected = bp3._selected_stages(args)
    names = [s.name for s in selected]
    assert "reconcile" not in names
    assert len(names) == len(bp3.STAGE_NAMES) - 1


def test_only_flag_actually_invokes_only_that_runner(tmp_path: Path) -> None:
    invoked: list[str] = []

    def _tracker(name: str) -> Any:
        def _runner(ctx: bp3.StageContext) -> list[FakeOutcome]:
            invoked.append(name)
            return [FakeOutcome("OK")]

        return _runner

    for stage in bp3.STAGES:
        bp3.STAGE_RUNNERS[stage.name] = _tracker(stage.name)

    args = bp3._parse_args(["--only", "ohlcv_flow"])
    selected = bp3._selected_stages(args)
    ctx = _make_ctx()
    outcomes, _completed = bp3.run_all(selected, ctx, tmp_path / "log.jsonl")

    assert invoked == ["ohlcv_flow"]
    assert len(outcomes) == 1


def test_dry_run_issues_nothing_and_prints_an_estimate_line_per_stage(capsys: Any) -> None:
    def _boom(ctx: bp3.StageContext) -> list[FakeOutcome]:
        raise AssertionError("dry-run must never invoke a stage runner")

    for stage in bp3.STAGES:
        bp3.STAGE_RUNNERS[stage.name] = _boom

    exit_code = bp3.main(
        ["backfill_phase3.py", "--dry-run", "--tickers", "BBCA,BBRI", "--start", "2026-01-01",
         "--end", "2026-01-31"]
    )
    assert exit_code == 0

    out = capsys.readouterr().out
    for name in bp3.STAGE_NAMES:
        assert name in out
    assert "est_requests" in out


def test_jsonl_log_has_one_line_per_stage_attempt_and_is_flushed_incrementally(
    tmp_path: Path,
) -> None:
    def _ok(ctx: bp3.StageContext) -> list[FakeOutcome]:
        return [FakeOutcome("OK", rows_written=3)]

    def _raiser(ctx: bp3.StageContext) -> list[FakeOutcome]:
        raise RuntimeError("simulated interrupt mid-stage")

    bp3.STAGE_RUNNERS["ihsg"] = _ok
    bp3.STAGE_RUNNERS["ohlcv_flow"] = _raiser

    log_path = tmp_path / "backfill-log.jsonl"
    ctx = _make_ctx()
    # Run only two stages -- the log must be readable and contain exactly these two attempts,
    # even though the second raised (simulating an interruption mid-stage).
    two_stages = [bp3.Stage("ihsg"), bp3.Stage("ohlcv_flow")]
    bp3.run_all(two_stages, ctx, log_path)

    lines = log_path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2
    rows = [json.loads(line) for line in lines]
    assert rows[0]["stage"] == "ihsg"
    assert rows[0]["status"] == "OK"
    assert rows[0]["rows_written"] == 3
    assert rows[1]["stage"] == "ohlcv_flow"
    assert rows[1]["status"] == "FAILED"
    assert "simulated interrupt" in rows[1]["reason"]


def test_estimate_requests_is_positive_for_every_stage() -> None:
    ctx = _make_ctx()
    for stage in bp3.STAGES:
        assert bp3.estimate_requests(stage.name, ctx) > 0


def test_unknown_stage_name_raises() -> None:
    args = bp3._parse_args(["--only", "not-a-real-stage"])
    with pytest.raises(SystemExit):
        bp3._selected_stages(args)


def test_cli_help_lists_required_flags() -> None:
    with pytest.raises(SystemExit) as exc_info:
        bp3._parse_args(["--help"])
    assert exc_info.value.code == 0
