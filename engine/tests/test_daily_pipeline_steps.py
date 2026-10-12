"""engine/tests/test_daily_pipeline_steps.py -- Phase 11 / OPS-01, D-04.

Unit proof (no database, no network) of:
  - `_resolve_ingest`'s auto-default and its `--ingest`/`--no-ingest` overrides (Task 1)
  - the pre-gate `ihsg` top-up and the resilient trading-day gate: a `CalendarRangeError`
    under `ingest=True` must never escape `run_date` uncaught (Task 1)
  - the post-gate `DATA_STEPS` chain's exact order, ingest-resolution and per-ticker failure
    isolation (Task 2)

scripts/ is intentionally not a package (no __init__.py) -- load the module by file location,
matching engine/tests/test_daily_engine.py's loader.
"""
from __future__ import annotations

import contextlib
import datetime as dt
import importlib.util
import inspect
import sys
from collections.abc import Generator
from pathlib import Path
from typing import Any, cast

import pytest

from engine.config import get_settings

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "daily_engine.py"
_spec = importlib.util.spec_from_file_location("daily_engine_pipeline_steps", SCRIPT)
assert _spec and _spec.loader
de = importlib.util.module_from_spec(_spec)
# Registered in sys.modules BEFORE exec_module: the module defines a `@dataclass`, and
# dataclasses.fields() looks up `sys.modules[cls.__module__]` while evaluating string
# annotations -- an unregistered module makes that lookup return None and crash.
sys.modules["daily_engine_pipeline_steps"] = de
_spec.loader.exec_module(de)

TODAY = dt.date(2026, 6, 15)
DAY = dt.date(2026, 6, 15)


@pytest.fixture(autouse=True)
def _stub_settings_env(monkeypatch: pytest.MonkeyPatch) -> Generator[None]:
    """Mirrors engine/tests/test_daily_engine.py's identical fixture: this repo has no
    committed .env (OPS-08/D-06), so the one REQUIRED Settings field needs stubbing here,
    because `_data_step_context` calls `load_settings()`."""
    monkeypatch.setenv("IDX_EGRESS_LABEL", "test")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


# ---------------------------------------------------------------------------
# Task 1: _resolve_ingest
# ---------------------------------------------------------------------------


def test_resolve_ingest_defaults_true_for_single_date_today() -> None:
    assert de._resolve_ingest(None, dates=[TODAY], dry_run=False, today=TODAY) is True


def test_resolve_ingest_false_for_dry_run() -> None:
    assert de._resolve_ingest(None, dates=[TODAY], dry_run=True, today=TODAY) is False


def test_resolve_ingest_false_for_historical_single_date() -> None:
    assert (
        de._resolve_ingest(
            None, dates=[TODAY - dt.timedelta(days=1)], dry_run=False, today=TODAY
        )
        is False
    )


def test_resolve_ingest_false_for_multi_date_backfill() -> None:
    assert (
        de._resolve_ingest(
            None,
            dates=[TODAY, TODAY - dt.timedelta(days=1)],
            dry_run=False,
            today=TODAY,
        )
        is False
    )


def test_resolve_ingest_explicit_true_overrides() -> None:
    assert (
        de._resolve_ingest(
            True, dates=[TODAY - dt.timedelta(days=30)], dry_run=False, today=TODAY
        )
        is True
    )


def test_resolve_ingest_explicit_false_overrides() -> None:
    assert de._resolve_ingest(False, dates=[TODAY], dry_run=False, today=TODAY) is False


# ---------------------------------------------------------------------------
# Task 1: the resilient trading-day gate under ingest=True
# ---------------------------------------------------------------------------


class _StatusOutcome:
    def __init__(self, status: str) -> None:
        self.status = status


def _patch_common(monkeypatch: pytest.MonkeyPatch, *, ihsg_status: str) -> dict[str, Any]:
    """Patch every seam run_date touches on the ingest/gate path so nothing hits a real
    database, filesystem or network. Returns a dict of recorders the test can assert on."""
    calls: dict[str, Any] = {
        "persist_run_log": [],
        "push": [],
        "notify": [],
    }

    monkeypatch.setattr(de, "_data_step_context", lambda conn, *, day: object())
    monkeypatch.setattr(de, "_data_step_ihsg", lambda ctx: _StatusOutcome(ihsg_status))

    def _raise_range_error(conn: Any, day: Any) -> bool:
        raise de.calendar.CalendarRangeError(f"{day} is outside the loaded range")

    monkeypatch.setattr(de.calendar, "is_trading_day", _raise_range_error)

    def _fake_persist_run_log(
        *, repo_root: Any, row: Any, generated_at: Any, **kwargs: Any
    ) -> None:
        calls["persist_run_log"].append(row)

    monkeypatch.setattr(de, "_persist_run_log", _fake_persist_run_log)
    monkeypatch.setattr(de, "_push", lambda repo_root: calls["push"].append(repo_root))
    monkeypatch.setattr(
        de.notify_daily, "main", lambda argv: calls["notify"].append(argv) or 0
    )
    return calls


def test_calendar_range_error_with_stale_oracle_is_failed_not_raised(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = _patch_common(monkeypatch, ihsg_status="STALE")

    outcome = de.run_date(object(), day=DAY, ingest=True)

    assert outcome.skipped is False
    assert any(e.startswith("calendar: ") for e in outcome.errors)
    assert len(calls["persist_run_log"]) == 1
    assert calls["persist_run_log"][0].status == "FAILED"
    assert len(calls["push"]) == 1
    assert len(calls["notify"]) == 1


def test_calendar_range_error_with_refreshed_oracle_is_skipped_not_failed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = _patch_common(monkeypatch, ihsg_status="OK")

    outcome = de.run_date(object(), day=DAY, ingest=True)

    assert outcome.skipped is True
    assert calls["persist_run_log"][0].status == "SKIPPED"
    assert len(calls["notify"]) == 0
    assert len(calls["persist_run_log"][0].errors) > 0


def test_calendar_range_error_without_ingest_propagates(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def _raise_range_error(conn: Any, day: Any) -> bool:
        raise de.calendar.CalendarRangeError(f"{day} is outside the loaded range")

    monkeypatch.setattr(de.calendar, "is_trading_day", _raise_range_error)

    with pytest.raises(de.calendar.CalendarRangeError):
        de.run_date(object(), day=DAY, ingest=False)


# ---------------------------------------------------------------------------
# Task 2: DATA_STEPS order and per-runner argument wiring
# ---------------------------------------------------------------------------


def test_data_steps_exact_order() -> None:
    assert [name for name, _ in de.DATA_STEPS] == [
        "ohlcv_flow",
        "ticker_flags",
        "announcements",
        "reconcile",
        "adjust",
        "indicators",
        "ta_pivots",
    ]


def test_ihsg_not_in_data_steps() -> None:
    assert "ihsg" not in [name for name, _ in de.DATA_STEPS]


def test_adjust_precedes_indicators() -> None:
    names = [name for name, _ in de.DATA_STEPS]
    assert names.index("adjust") < names.index("indicators"), (
        "adjust must run before indicators: adjust.adjusted_bars() raises AdjustmentError "
        "on a NULL adj_factor row that ohlcv_flow just inserted"
    )


def test_ta_pivots_after_indicators() -> None:
    names = [name for name, _ in de.DATA_STEPS]
    assert names.index("indicators") < names.index("ta_pivots")
    assert names.index("adjust") < names.index("ta_pivots")


def _ctx(**overrides: Any) -> Any:
    base: dict[str, Any] = {
        "conn": object(),
        "settings": object(),
        "day": DAY,
        "tickers": ("AAAA", "BBBB", "CCCC"),
        "as_of": DAY,
    }
    base.update(overrides)
    return de.DataStepContext(**base)


def test_data_step_ohlcv_flow_passes_expected_args(monkeypatch: pytest.MonkeyPatch) -> None:
    recorded: dict[str, Any] = {}

    def _fake_run_for_date(
        conn: Any, fetcher: Any, day: Any, *, tickers: Any, as_of: Any
    ) -> Any:
        recorded["day"] = day
        recorded["tickers"] = tickers
        recorded["as_of"] = as_of
        return object()

    monkeypatch.setattr(de.ohlcv_flow, "run_for_date", _fake_run_for_date)
    monkeypatch.setattr(de.ohlcv_flow, "FETCHER_FACTORY", lambda settings: object())

    ctx = _ctx()
    de._data_step_ohlcv_flow(ctx)

    assert recorded["day"] == ctx.day
    assert recorded["tickers"] == ctx.tickers
    assert recorded["as_of"] == ctx.as_of


def test_data_step_announcements_lookback_window(monkeypatch: pytest.MonkeyPatch) -> None:
    recorded: dict[str, Any] = {}

    def _fake_run_for_window(
        conn: Any, fetcher: Any, *, date_from: Any, date_to: Any, tickers: Any, as_of: Any
    ) -> Any:
        recorded["date_from"] = date_from
        recorded["date_to"] = date_to
        return object()

    monkeypatch.setattr(de.announcements, "run_for_window", _fake_run_for_window)
    monkeypatch.setattr(de.announcements, "FETCHER_FACTORY", lambda settings: object())

    ctx = _ctx()
    de._data_step_announcements(ctx)

    assert recorded["date_from"] == ctx.day - dt.timedelta(days=1)
    assert recorded["date_to"] == ctx.day


def test_data_step_reconcile_window(monkeypatch: pytest.MonkeyPatch) -> None:
    recorded: dict[str, Any] = {}

    def _fake_backfill(conn: Any, *, tickers: Any, start: Any, end: Any) -> Any:
        recorded["start"] = start
        recorded["end"] = end
        return []

    monkeypatch.setattr(de.reconcile, "backfill", _fake_backfill)

    ctx = _ctx()
    de._data_step_reconcile(ctx)

    assert recorded["start"] == ctx.day - dt.timedelta(days=30)
    assert recorded["end"] == ctx.day


class _FakeRunHandle:
    def __init__(self, *, source: str, run_key: str) -> None:
        self.source = source
        self.run_key = run_key
        self.skipped = False
        self.rows_written = 0
        self.status = "OK"
        self.detail: dict[str, object] | None = None


def _fake_run_log_run(handles: list[_FakeRunHandle]) -> Any:
    @contextlib.contextmanager
    def _run(conn: Any, *, source: str, run_key: str, skip_if_done: bool = True) -> Any:
        handle = _FakeRunHandle(source=source, run_key=run_key)
        handles.append(handle)
        yield handle

    return _run


def test_data_step_adjust_isolates_per_ticker_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    handles: list[_FakeRunHandle] = []
    monkeypatch.setattr(de.run_log, "run", _fake_run_log_run(handles))

    calls: list[str] = []

    def _fake_write_adj_factors(conn: Any, *, ticker: str) -> int:
        calls.append(ticker)
        if ticker == "BBBB":
            raise de.adjust.AdjustmentError(f"NULL adj_factor for {ticker}")
        return 1

    monkeypatch.setattr(de.adjust, "write_adj_factors", _fake_write_adj_factors)

    ctx = _ctx()
    de._data_step_adjust(ctx)  # must not raise

    assert calls == ["AAAA", "BBBB", "CCCC"]  # first and third still attempted
    assert len(handles) == 1
    assert handles[0].status == "PARTIAL"
    assert handles[0].detail is not None
    assert "BBBB" in handles[0].detail["failed"][0]


def test_data_step_indicators_isolates_per_ticker_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    handles: list[_FakeRunHandle] = []
    monkeypatch.setattr(de.run_log, "run", _fake_run_log_run(handles))

    calls: list[str] = []

    def _fake_write_indicators(
        conn: Any, *, ticker: str, start: Any, end: Any, as_of: Any
    ) -> int:
        calls.append(ticker)
        if ticker == "AAAA":
            raise ValueError(f"boom for {ticker}")
        return 1

    monkeypatch.setattr(de.indicators, "write_indicators", _fake_write_indicators)

    ctx = _ctx()
    de._data_step_indicators(ctx)  # must not raise

    assert calls == ["AAAA", "BBBB", "CCCC"]
    assert len(handles) == 1
    assert handles[0].status == "PARTIAL"
    assert handles[0].detail is not None
    assert "AAAA" in handles[0].detail["failed"][0]


def test_data_step_ta_pivots_isolates_per_ticker_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    handles: list[_FakeRunHandle] = []
    monkeypatch.setattr(de.run_log, "run", _fake_run_log_run(handles))

    calls: list[str] = []

    def _fake_write_ta_pivots(conn: Any, *, ticker: str, as_of: Any) -> dict[str, int]:
        calls.append(ticker)
        if ticker == "BBBB":
            raise ValueError(f"boom for {ticker}")
        return {"daily": 2, "weekly": 1, "monthly": 0}

    monkeypatch.setattr(de.ta_store, "write_ta_pivots", _fake_write_ta_pivots)

    ctx = _ctx()
    result = de._data_step_ta_pivots(ctx)  # must not raise

    assert calls == ["AAAA", "BBBB", "CCCC"]
    assert len(handles) == 1
    assert handles[0].source == de.TA_PIVOTS_SOURCE == "ta_pivots"
    assert handles[0].run_key == ctx.day.isoformat()
    assert handles[0].status == "PARTIAL"
    assert handles[0].detail is not None
    assert "BBBB" in cast(list[str], handles[0].detail["failed"])[0]
    assert isinstance(result, dict)
    assert result["rows_written"] == 6
    assert result["source"] == "ta_pivots"
    assert len(result["failed"]) == 1


def test_data_step_adjust_propagates_dead_run_log(monkeypatch: pytest.MonkeyPatch) -> None:
    @contextlib.contextmanager
    def _raising_run(
        conn: Any, *, source: str, run_key: str, skip_if_done: bool = True
    ) -> Any:
        raise ConnectionError("database is unreachable")
        yield  # pragma: no cover -- unreachable, keeps this a generator function

    monkeypatch.setattr(de.run_log, "run", _raising_run)

    ctx = _ctx()
    with pytest.raises(ConnectionError):
        de._data_step_adjust(ctx)


def test_ta_pivots_refreshed_before_llm_dispatch() -> None:
    """Phase 25 / D-25-11 (RESEARCH Open Question 2).

    A2's get_technical_setup raises StalePivotsError -> data=None unless ta_pivots is current for
    the run date. The scheduled run refreshes it: DATA_STEPS ends with ta_pivots and run_date
    executes DATA_STEPS before the llm-analysis step. NOT covered (flagged, not fixed): when
    ingest is off (--no-ingest, --dry-run, historical or multi-date runs) pivots are not
    refreshed and A2 records a DEGRADED gap.
    """
    assert de.DATA_STEPS[-1][0] == "ta_pivots"
    src = inspect.getsource(de.run_date)
    assert src.index("in DATA_STEPS") < src.index("_llm_analysis_step(")
