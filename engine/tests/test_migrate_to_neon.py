"""Tests for scripts/migrate_to_neon.py -- CLOUD-05.

Offline tests cover the pure reconciliation logic (diff_counts, format_report), the DSN
resolvers' fail-loud behaviour, and -- via a monkeypatched subprocess.run -- the guarantee that
the Neon password never reaches a process argument list. One @pytest.mark.integration test
proves row_counts against a real, disposable Postgres; it skips cleanly without
--run-integration.
"""
from __future__ import annotations

import importlib.util
import os
import sys
from pathlib import Path
from typing import Any

import pytest

from engine.config import Settings

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "migrate_to_neon.py"
_spec = importlib.util.spec_from_file_location("migrate_to_neon", SCRIPT)
assert _spec and _spec.loader
# Typed Any: scripts/ is deliberately not a package (matches test_backfill_phase3.py's own
# convention), so this module's attributes are not statically known to mypy.
migrate_to_neon: Any = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = migrate_to_neon
_spec.loader.exec_module(migrate_to_neon)


_NEON_DSN = "postgresql://neon_user:s3cr3t-pw@ep-x.us-west-2.aws.neon.tech/idx?sslmode=require"


def test_diff_counts_matching_returns_empty() -> None:
    assert migrate_to_neon.diff_counts({"ohlcv": 10}, {"ohlcv": 10}) == []


def test_diff_counts_mismatched_value() -> None:
    assert migrate_to_neon.diff_counts({"ohlcv": 10}, {"ohlcv": 9}) == [("ohlcv", 10, 9)]


def test_diff_counts_missing_on_neon() -> None:
    result = migrate_to_neon.diff_counts({"ohlcv": 10, "flow": 3}, {"ohlcv": 10})
    assert result == [("flow", 3, None)]


def test_diff_counts_extra_on_neon() -> None:
    result = migrate_to_neon.diff_counts({"ohlcv": 10}, {"ohlcv": 10, "extra": 1})
    assert result == [("extra", None, 1)]


def test_conninfo_to_pg_env() -> None:
    env = migrate_to_neon.conninfo_to_pg_env(
        "postgresql://u:p%40ss@h.neon.tech:5432/idx?sslmode=require"
    )
    assert env["PGPASSWORD"] == "p@ss"
    assert "PGHOST" in env
    assert "PGPORT" in env
    assert "PGUSER" in env
    assert "PGDATABASE" in env
    assert "PGSSLMODE" in env


def test_password_never_reaches_argv(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    captured: list[list[str]] = []

    def _fake_run(args: list[str], **kwargs: object) -> object:  # type: ignore[no-untyped-def]
        captured.append(list(args))

        class _R:
            stdout = ""

        return _R()

    monkeypatch.setattr(migrate_to_neon.subprocess, "run", _fake_run)
    pg_env = migrate_to_neon.conninfo_to_pg_env(_NEON_DSN)
    migrate_to_neon.dump_local(tmp_path / "x.dump", pg_env=pg_env)
    migrate_to_neon.restore_neon(tmp_path / "x.dump", pg_env=pg_env)
    assert captured, "expected pg_dump/pg_restore to be invoked"
    for args in captured:
        for element in args:
            assert "s3cr3t-pw" not in element, f"password leaked into argv: {args}"


def test_resolve_neon_dsn_raises_when_unset() -> None:
    settings = Settings(egress_label="test", neon_dsn_unpooled=None)
    with pytest.raises(ValueError, match="IDX_NEON_DSN_UNPOOLED"):
        migrate_to_neon.resolve_neon_dsn(settings)


def test_resolve_neon_dsn_rejects_pooled_endpoint() -> None:
    pooled_dsn = "postgresql://u:p@ep-x-pooler.us-west-2.aws.neon.tech/idx?sslmode=require"
    settings = Settings(egress_label="test", neon_dsn_unpooled=pooled_dsn)
    with pytest.raises(ValueError, match="-pooler."):
        migrate_to_neon.resolve_neon_dsn(settings)


def test_format_report_shows_mismatch_when_counts_differ() -> None:
    report = migrate_to_neon.format_report({"ohlcv": 10}, {"ohlcv": 9})
    assert "MISMATCH" in report


def test_format_report_no_mismatch_when_counts_match() -> None:
    report = migrate_to_neon.format_report({"ohlcv": 10}, {"ohlcv": 10})
    assert "MISMATCH" not in report


@pytest.mark.integration
def test_row_counts_against_local_postgres(pg_conn) -> None:  # type: ignore[no-untyped-def]
    from engine.etl.db import upsert_many

    rows = [
        {
            "ticker": "BBCA",
            "ts": "2026-08-13",
            "open": 8000.0,
            "high": 8100.0,
            "low": 7950.0,
            "close": 8050.0,
            "volume": 1000,
            "value": 8_000_000,
            "source": "idx",
            "as_of": "2026-08-13",
        },
        {
            "ticker": "BBCA",
            "ts": "2026-08-14",
            "open": 8050.0,
            "high": 8150.0,
            "low": 8000.0,
            "close": 8100.0,
            "volume": 1200,
            "value": 9_000_000,
            "source": "idx",
            "as_of": "2026-08-14",
        },
    ]
    upsert_many(
        pg_conn,
        table="ohlcv",
        columns=list(rows[0].keys()),
        conflict_key=["ticker", "ts"],
        rows=rows,
    )
    counts = migrate_to_neon.row_counts(os.environ["IDX_POSTGRES_TEST_DSN"])
    assert counts["ohlcv"] == 2
