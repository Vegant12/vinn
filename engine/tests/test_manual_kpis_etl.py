"""DATA-19: ledger/manual_kpis.jsonl -> manual_kpis cache loader."""
from __future__ import annotations

import datetime as dt
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from engine.etl import db, manual_kpis
from engine.schema.manual_kpi import ManualKpiAdapter


def _entry(**over: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "schema_version": 1,
        "ticker": "ZZZZ",
        "kpi_key": "marketing_sales",
        "period": "2026Q2",
        "basis": "discrete_quarter",
        "value": "1000000",
        "unit": "IDR",
        "disclosed_on": "2026-07-15",
        "source_title": "Synthetic disclosure",
        "source_url": "https://example.invalid/doc.pdf",
        "source": "MANUAL",
        "entered_at": "2026-07-20T01:00:00+00:00",
        "entered_reason": "synthetic test entry",
    }
    base.update(over)
    return base


def _line(**over: Any) -> str:
    return ManualKpiAdapter.validate_python(_entry(**over)).model_dump_json()


def _write(path: Path, *lines: str) -> Path:
    path.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
    return path


def test_absent_and_empty_ledger_load_zero_rows(tmp_path: Path) -> None:
    assert manual_kpis.rows_from_ledger(tmp_path / "missing.jsonl") == []
    assert manual_kpis.rows_from_ledger(_write(tmp_path / "empty.jsonl")) == []


def test_blank_lines_skipped(tmp_path: Path) -> None:
    p = _write(tmp_path / "l.jsonl", "", _line(), "   ")
    assert len(manual_kpis.rows_from_ledger(p)) == 1


def test_bad_line_names_path_and_line(tmp_path: Path) -> None:
    p = _write(tmp_path / "l.jsonl", _line(), '{"nope": 1}')
    with pytest.raises(ValueError) as exc:
        manual_kpis.rows_from_ledger(p)
    assert str(exc.value).startswith(f"{p}:2:")


@pytest.mark.parametrize("reverse", [False, True])
def test_latest_entered_at_wins(tmp_path: Path, reverse: bool) -> None:
    old = _line(value="1", entered_at="2026-07-20T01:00:00+00:00")
    new = _line(value="2", entered_at="2026-07-21T01:00:00+00:00")
    lines = (new, old) if reverse else (old, new)
    rows = manual_kpis.rows_from_ledger(_write(tmp_path / "l.jsonl", *lines))
    assert len(rows) == 1
    assert rows[0]["value"] == Decimal("2")


def test_row_shape(tmp_path: Path) -> None:
    rows = manual_kpis.rows_from_ledger(_write(tmp_path / "l.jsonl", _line()))
    row = rows[0]
    assert set(row) == set(manual_kpis.MANUAL_KPI_COLUMNS)
    assert row["as_of"] == dt.date(2026, 7, 15) == row["disclosed_on"]
    assert isinstance(row["value"], Decimal)


def test_import_empty_does_not_upsert(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(*a: Any, **k: Any) -> int:
        raise AssertionError("upsert_many must not be called")

    monkeypatch.setattr(db, "upsert_many", boom)
    assert manual_kpis.import_manual_kpis(None, path=tmp_path / "x.jsonl") == 0  # type: ignore[arg-type]


def test_import_calls_upsert_once(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[dict[str, Any]] = []

    def fake(conn: Any, **kw: Any) -> int:
        calls.append(kw)
        return len(kw["rows"])

    monkeypatch.setattr(db, "upsert_many", fake)
    p = _write(tmp_path / "l.jsonl", _line(), _line(period="2026Q3"))
    assert manual_kpis.import_manual_kpis(None, path=p) == 2  # type: ignore[arg-type]
    assert len(calls) == 1
    assert calls[0]["table"] == "manual_kpis"
    assert calls[0]["conflict_key"] == ("ticker", "kpi_key", "period")
    assert calls[0]["columns"] == list(manual_kpis.MANUAL_KPI_COLUMNS)
    assert len(calls[0]["rows"]) == 2


def test_cli_dry_run(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    p = _write(tmp_path / "l.jsonl", _line(), _line(period="2026Q3"))
    assert manual_kpis.main(["prog", "--path", str(p), "--dry-run"]) == 0
    assert "manual kpis: 2 row(s) parsed (dry run)" in capsys.readouterr().out


def test_committed_ledger_validates() -> None:
    root = Path(__file__).resolve().parents[2]
    manual_kpis.rows_from_ledger(root / "ledger" / "manual_kpis.jsonl")


@pytest.mark.integration
def test_import_idempotent(pg_conn: Any, tmp_path: Path) -> None:
    p = _write(tmp_path / "l.jsonl", _line())
    manual_kpis.import_manual_kpis(pg_conn, path=p)
    manual_kpis.import_manual_kpis(pg_conn, path=p)
    assert pg_conn.execute("SELECT count(*) FROM manual_kpis").fetchone()[0] == 1


@pytest.mark.integration
def test_correction_updates_in_place(pg_conn: Any, tmp_path: Path) -> None:
    p = _write(tmp_path / "l.jsonl", _line(value="1"))
    manual_kpis.import_manual_kpis(pg_conn, path=p)
    _write(p, _line(value="1"), _line(value="5", entered_at="2026-07-22T01:00:00+00:00"))
    manual_kpis.import_manual_kpis(pg_conn, path=p)
    rows = pg_conn.execute("SELECT value FROM manual_kpis").fetchall()
    assert len(rows) == 1
    assert rows[0][0] == Decimal("5")
