"""Tests for scripts/measure_wan_write.py -- CLOUD-04. Pure functions run offline. Task 2 adds
an `@pytest.mark.integration` test covering the timing/CLI layer against a live Postgres."""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "measure_wan_write.py"
_spec = importlib.util.spec_from_file_location("measure_wan_write", SCRIPT)
assert _spec and _spec.loader
mw: Any = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = mw
_spec.loader.exec_module(mw)


# ---------------------------------------------------------------------------------------
# Task 1: local_baseline / batch_sizes / build_batch
# ---------------------------------------------------------------------------------------


def _row(date: str, status: str, duration_s: float, **overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "schema_version": 1,
        "date": date,
        "started_at": f"{date}T09:00:00+07:00",
        "finished_at": f"{date}T09:05:00+07:00",
        "duration_s": duration_s,
        "status": status,
        "skip_reason": "not a trading day" if status == "SKIPPED" else None,
        "tickers_covered": [],
        "quiet": False,
        "decisions": 0,
        "blocking_gap": False,
        "graded": 0,
        "token_usage": 0,
        "committed": False,
        "commit_sha": None,
        "errors": ["boom"] if status in ("PARTIAL", "FAILED") else [],
        "ack_at": None,
    }
    base.update(overrides)
    return base


def _write_run_log(path: Path, rows: list[dict[str, Any]]) -> None:
    lines = [json.dumps(row) for row in rows]
    content = "\n".join(lines) + "\n" if lines else ""
    path.write_text(content, encoding="utf-8", newline="\n")


def test_local_baseline_excludes_skipped(tmp_path: Path) -> None:
    path = tmp_path / "run_log.jsonl"
    _write_run_log(path, [
        _row("2026-09-01", "OK", 100.0),
        _row("2026-09-02", "SKIPPED", 0.1),
        _row("2026-09-03", "OK", 200.0),
    ])
    result = mw.local_baseline(path)
    assert result["runs_considered"] == 2
    assert result["median_duration_s"] == 150.0
    assert result["max_duration_s"] == 200.0
    assert result["latest_ok_date"] == "2026-09-03"


def test_local_baseline_empty_log(tmp_path: Path) -> None:
    path = tmp_path / "run_log.jsonl"
    result = mw.local_baseline(path)
    assert result == {
        "runs_considered": 0,
        "median_duration_s": None,
        "max_duration_s": None,
        "latest_ok_date": None,
    }


def test_batch_sizes_uses_floor() -> None:
    sizes = mw.batch_sizes({"ohlcv": 3, "indicators": 5000})
    assert sizes["ohlcv"] == mw.FLOOR["ohlcv"]  # 7 > 3, floor wins
    assert sizes["indicators"] == 5000  # 5000 > 1820, real count wins
    assert sizes["etl_run_log"] == mw.FLOOR["etl_run_log"]  # missing key -> floor


def test_build_batch_is_deterministic() -> None:
    sizes = {"ohlcv": 7, "flow": 7, "ticker_flags": 7, "indicators": 14, "etl_run_log": 2}
    assert mw.build_batch(sizes) == mw.build_batch(sizes)


def test_build_batch_synthetic_tagging() -> None:
    sizes = {"ohlcv": 3, "flow": 3, "ticker_flags": 3, "indicators": 3, "etl_run_log": 3}
    batch = mw.build_batch(sizes)
    for table in ("ohlcv", "flow", "ticker_flags", "indicators"):
        for row in batch[table]:
            assert row["ticker"].startswith(mw.SYNTHETIC_TICKER_PREFIX)
            assert row["ts"].year == mw.SYNTHETIC_YEAR
            assert row["source"] == mw.SYNTHETIC_SOURCE
    for row in batch["etl_run_log"]:
        assert row["source"] == mw.SYNTHETIC_SOURCE


def test_build_batch_flow_omits_generated_column() -> None:
    batch = mw.build_batch(
        {"ohlcv": 1, "flow": 3, "ticker_flags": 1, "indicators": 1, "etl_run_log": 1}
    )
    for row in batch["flow"]:
        assert "foreign_net" not in row


def test_build_batch_indicators_provenance_pair() -> None:
    batch = mw.build_batch(
        {"ohlcv": 1, "flow": 1, "ticker_flags": 1, "indicators": 5, "etl_run_log": 1}
    )
    for row in batch["indicators"]:
        assert row["adtv20_idr"] is not None
        assert row["adtv20_source"] == "MEDIAN_OF_IDX_REPORTED_VALUE"
