"""Tests for scripts/measure_wan_write.py -- CLOUD-04. Pure functions run offline; one test
(`test_run_batch_against_local_postgres`) is `@pytest.mark.integration` and needs a live
Postgres (`docker compose up -d postgres`, `--run-integration`). No test ever touches Neon --
this harness's cold/warm modes are exercised manually against a real Neon project, not in CI."""
from __future__ import annotations

import datetime as dt
import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

import pytest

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


def test_table_counts_from_sources_maps_ohlcv_flow_to_both_tables() -> None:
    # ohlcv_flow writes into TWO physical tables -- its count must reach both (WR-01).
    table_counts = mw._table_counts_from_sources({"ohlcv_flow": 5000, "ticker_flags": 9})
    assert table_counts["ohlcv"] == 5000
    assert table_counts["flow"] == 5000
    assert table_counts["ticker_flags"] == 9
    # indicators/etl_run_log have no etl_run_log source of their own -- absent from the result.
    assert "indicators" not in table_counts
    assert "etl_run_log" not in table_counts


def test_db_baseline_shaped_input_beats_floor_through_batch_sizes() -> None:
    # Regression for WR-01: db_baseline() keys by etl_run_log.source ("ohlcv_flow",
    # "ticker_flags", ...), never by physical table name. Feeding that source-keyed shape
    # straight into batch_sizes() (the pre-fix bug) would miss every key and floor-size
    # everything; routing it through _table_counts_from_sources() first must let a real
    # production count that exceeds FLOOR win.
    source_counts = {"ohlcv_flow": 5000, "ticker_flags": 9}
    sizes = mw.batch_sizes(mw._table_counts_from_sources(source_counts))
    assert sizes["ohlcv"] == 5000  # 5000 > FLOOR["ohlcv"] (7) -- real count wins
    assert sizes["flow"] == 5000
    assert sizes["ticker_flags"] == 9  # 9 > FLOOR["ticker_flags"] (7) -- real count wins
    assert sizes["indicators"] == mw.FLOOR["indicators"]  # no source -> floor
    assert sizes["etl_run_log"] == mw.FLOOR["etl_run_log"]  # no source -> floor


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


# ---------------------------------------------------------------------------------------
# Task 2: verdict / cold-idle gate / run_batch against a live Postgres
# ---------------------------------------------------------------------------------------


def test_verdict_warm_threshold() -> None:
    assert mw.verdict({"phase": "warm", "total_elapsed_s": mw.WARM_BUDGET_SECONDS - 1.0}) == "PASS"
    assert mw.verdict({"phase": "warm", "total_elapsed_s": mw.WARM_BUDGET_SECONDS}) == "PASS"
    assert mw.verdict({"phase": "warm", "total_elapsed_s": mw.WARM_BUDGET_SECONDS + 1.0}) == "FAIL"


def test_verdict_cold_threshold() -> None:
    base = {"phase": "cold", "total_elapsed_s": 10.0}
    just_under = mw.COLD_BUDGET_SECONDS - 10.0 - 1.0
    at_threshold = mw.COLD_BUDGET_SECONDS - 10.0
    just_over = mw.COLD_BUDGET_SECONDS - 10.0 + 1.0
    assert mw.verdict({**base, "connect_elapsed_s": just_under}) == "PASS"
    assert mw.verdict({**base, "connect_elapsed_s": at_threshold}) == "PASS"
    assert mw.verdict({**base, "connect_elapsed_s": just_over}) == "FAIL"


def test_verdict_local_is_baseline_not_a_gate() -> None:
    assert mw.verdict({"phase": "local", "total_elapsed_s": 999.0}) == "BASELINE"


def test_cold_requires_idle(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    log_path = tmp_path / "log.jsonl"
    recent_ts = (dt.datetime.now(dt.UTC) - dt.timedelta(seconds=10)).isoformat()
    log_path.write_text(
        json.dumps({"ts": recent_ts, "event": "table_write", "phase": "warm"}) + "\n",
        encoding="utf-8",
    )

    def _must_not_be_called(*args: Any, **kwargs: Any) -> str:
        raise AssertionError("resolve_target_dsn must not run when the idle check fails")

    monkeypatch.setattr(mw, "resolve_target_dsn", _must_not_be_called)

    exit_code = mw.main(["measure_wan_write.py", "--cold", "--log", str(log_path)])

    assert exit_code == 1
    captured = capsys.readouterr()
    assert "idle" in captured.out
    assert "autosuspend" in captured.out


@pytest.mark.integration
def test_run_batch_against_local_postgres(pg_conn: Any, tmp_path: Path) -> None:
    sizes = {"ohlcv": 7, "flow": 7, "ticker_flags": 7, "indicators": 14, "etl_run_log": 2}
    batch = mw.build_batch(sizes)
    log_path = tmp_path / "log.jsonl"

    result = mw.run_batch(pg_conn, batch, log_path, phase="local")
    assert result["total_rows"] == 37

    mw.cleanup(pg_conn)
    with pg_conn.cursor() as cur:
        cur.execute("SELECT count(*) FROM ohlcv WHERE ticker LIKE 'ZZWAN%'")
        assert cur.fetchone()[0] == 0
