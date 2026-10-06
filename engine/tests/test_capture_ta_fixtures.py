"""Hermetic tests of scripts/capture_ta_fixtures.py (no DB, no network)."""

from __future__ import annotations

import datetime as dt
import importlib.util
import json
import sys
from contextlib import contextmanager
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "capture_ta_fixtures.py"
_spec = importlib.util.spec_from_file_location("capture_ta_fixtures", SCRIPT)
assert _spec and _spec.loader
cpf = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = cpf
_spec.loader.exec_module(cpf)

D = dt.date


def test_iso_label_uses_iso_year() -> None:
    assert cpf.iso_label(D(2024, 12, 30)) == "2025-W01"
    assert cpf.iso_label(D(2026, 1, 2)) == "2026-W01"


def test_resolve_window() -> None:
    latest = {"BBCA": D(2026, 7, 31), "BBRI": D(2026, 7, 30), "CBDK": D(2026, 7, 31)}
    start, end = cpf.resolve_window(latest_by_ticker=latest, oracle=(D(2021, 1, 4), D(2026, 8, 4)))
    assert end == D(2026, 7, 30)
    assert start == D(2021, 7, 30)


def test_resolve_window_clamps_to_oracle_and_feb29() -> None:
    latest = {"BBCA": D(2028, 2, 29)}
    start, end = cpf.resolve_window(latest_by_ticker=latest, oracle=(D(2024, 1, 2), D(2030, 1, 1)))
    assert (start, end) == (D(2024, 1, 2), D(2028, 2, 29))
    start, _ = cpf.resolve_window(latest_by_ticker=latest, oracle=(D(2000, 1, 1), D(2030, 1, 1)))
    assert start == D(2023, 2, 28)


def test_resolve_window_empty_raises() -> None:
    with pytest.raises(cpf.CaptureError):
        cpf.resolve_window(
            latest_by_ticker={"BBCA": D(2026, 1, 1)}, oracle=(D(2026, 1, 1), D(2026, 2, 1))
        )


def test_internal_gap_weeks() -> None:
    days = [
        D(2025, 12, 29), D(2025, 12, 30), D(2026, 1, 2),  # mid-week gap
        D(2025, 12, 22), D(2025, 12, 23), D(2025, 12, 24),  # Mon-Wed, not reported
        D(2026, 7, 27), D(2026, 7, 28), D(2026, 7, 29), D(2026, 7, 30), D(2026, 7, 31),
        D(2026, 6, 15), D(2026, 6, 17), D(2026, 6, 18), D(2026, 6, 19),
    ]  # fmt: skip
    got = cpf.internal_gap_weeks(days)
    assert [label for label, _ in got] == ["2026-W01", "2026-W25"]
    assert dict(got)["2026-W01"] == [D(2025, 12, 29), D(2025, 12, 30), D(2026, 1, 2)]


def test_candidate_report() -> None:
    days = [D(2025, 5, 26), D(2025, 5, 28), D(2025, 5, 29)]
    lines = cpf.candidate_report(days)
    assert lines[0] == "2024-W52: outside exported window"
    assert lines[1] == "2025-W22: traded 2025-05-26, 2025-05-28, 2025-05-29 -- internal gap: yes"
    assert cpf.candidate_report([D(2025, 5, 26), D(2025, 5, 27)])[1].endswith("internal gap: no")


def _row(adj: Decimal | None = Decimal("0.2")) -> Any:
    return (
        D(2021, 8, 2), Decimal("7400.0000"), Decimal("7450"), Decimal("7350"),
        Decimal("7425"), 123, 456, adj,
    )  # fmt: skip


def test_build_payload_contract() -> None:
    p = cpf.build_payload(
        ticker="BBCA",
        rows=[_row()],
        trading_days=[D(2021, 8, 2)],
        window=(D(2021, 7, 30), D(2026, 7, 31)),
        captured_at=dt.datetime(2026, 10, 6, tzinfo=dt.UTC),
    )
    assert p["columns"] == list(cpf.COLUMNS)
    assert p["rows"][0] == ["2021-08-02", "7400.0000", "7450", "7350", "7425", 123, 456, "0.2"]
    assert p["window"] == {"start": "2021-07-30", "end": "2026-07-31"}
    assert p["trading_days"] == ["2021-08-02"]


def test_build_payload_null_adj_refused() -> None:
    with pytest.raises(cpf.CaptureError, match="CBDK.*2021-08-02"):
        cpf.build_payload(
            ticker="CBDK",
            rows=[_row(None)],
            trading_days=[],
            window=(D(2021, 7, 30), D(2026, 7, 31)),
            captured_at=dt.datetime(2026, 10, 6, tzinfo=dt.UTC),
        )


def test_render_compact_and_write_capped(tmp_path: Path) -> None:
    text = cpf.render({"a": [1, 2]})
    assert text == '{"a":[1,2]}\n'
    target = tmp_path / "sub" / "x.json"
    with pytest.raises(cpf.CaptureError):
        cpf.write_capped(target, text, max_bytes=5)
    assert not target.exists()
    assert cpf.write_capped(target, text, max_bytes=50) == len(text)
    assert target.exists()


# ---------------------------------------------------------------------------
# DB path with fakes
# ---------------------------------------------------------------------------


class _Cur:
    def __init__(self, rows: list[Any]) -> None:
        self._rows = rows

    def fetchone(self) -> Any:
        return self._rows[0] if self._rows else None

    def fetchall(self) -> list[Any]:
        return self._rows


class _FakeConn:
    def __init__(self, null_adj_for: str | None = None) -> None:
        self.queries: list[tuple[str, dict[str, Any]]] = []
        self.null_adj_for = null_adj_for

    def execute(self, query: str, params: dict[str, Any]) -> _Cur:
        self.queries.append((query, params))
        if "max(ts)" in query:
            return _Cur([(D(2026, 7, 31),)])
        assert "FROM ohlcv WHERE ticker" in query
        adj = None if params["ticker"] == self.null_adj_for else 0.2
        return _Cur([(D(2026, 7, 30), 100, 110, 90, 105, 10, 1000, adj)])


@pytest.fixture(autouse=True)
def _patch_calendar(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cpf.calendar, "loaded_range", lambda conn: (D(2021, 1, 4), D(2026, 8, 4)))
    monkeypatch.setattr(
        cpf.calendar, "trading_days_between", lambda conn, s, e: [D(2026, 7, 29), D(2026, 7, 30)]
    )


def test_fetch_rows_bound_params() -> None:
    conn = _FakeConn()
    rows = cpf.fetch_rows(conn, ticker="BBCA", start=D(2021, 1, 1), end=D(2026, 1, 1))  # type: ignore[arg-type]
    query, params = conn.queries[0]
    assert "%(ticker)s" in query and "BBCA" not in query
    assert params["ticker"] == "BBCA"
    assert rows[0][7] == Decimal("0.2")


def test_capture_writes_three_files(tmp_path: Path) -> None:
    now = dt.datetime(2026, 10, 6, tzinfo=dt.UTC)
    written = cpf.capture(
        _FakeConn(),  # type: ignore[arg-type]
        tickers=cpf.DEFAULT_TICKERS, out_dir=tmp_path, now=now, report_only=False,
    )  # fmt: skip
    assert set(written) == {"BBCA", "BBRI", "CBDK"}
    data = json.loads((tmp_path / "bbca_5y.json").read_text())
    assert data["columns"] == list(cpf.COLUMNS)
    assert data["ticker"] == "BBCA"


def test_capture_null_adj_leaves_no_files(tmp_path: Path) -> None:
    with pytest.raises(cpf.CaptureError):
        cpf.capture(
            _FakeConn(null_adj_for="CBDK"),  # type: ignore[arg-type]
            tickers=cpf.DEFAULT_TICKERS, out_dir=tmp_path,
            now=dt.datetime(2026, 10, 6, tzinfo=dt.UTC), report_only=False,
        )  # fmt: skip
    assert list(tmp_path.glob("*_5y.json")) == []


def test_report_only_writes_nothing(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    out = cpf.capture(
        _FakeConn(),  # type: ignore[arg-type]
        tickers=cpf.DEFAULT_TICKERS, out_dir=tmp_path,
        now=dt.datetime(2026, 10, 6, tzinfo=dt.UTC), report_only=True,
    )  # fmt: skip
    assert out == {}
    assert list(tmp_path.iterdir()) == []
    assert "2024-W52: outside exported window" in capsys.readouterr().out


def test_main_error_and_dsn_never_printed(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    @contextmanager
    def fake_connect(dsn: str | None = None) -> Any:
        yield _FakeConn(null_adj_for="BBRI")

    monkeypatch.setattr(cpf.db, "connect", fake_connect)
    secret = "postgresql://user:s3cretpw@host/db"
    rc = cpf.main(["prog", "--dsn", secret, "--out-dir", str(tmp_path)])
    cap = capsys.readouterr()
    assert rc == 1
    assert "ERROR:" in cap.err
    assert "s3cretpw" not in cap.out + cap.err
    assert cpf.main(["prog", "--report-only", "--dsn", "x"]) == 0
