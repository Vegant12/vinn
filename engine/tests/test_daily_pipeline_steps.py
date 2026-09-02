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

import datetime as dt
import importlib.util
import sys
from collections.abc import Generator
from pathlib import Path
from typing import Any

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
