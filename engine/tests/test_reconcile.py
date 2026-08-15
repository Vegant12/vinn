"""Tests for engine/etl/reconcile.py -- DATA-18.

All offline. `FakeConn` answers both etl_run_log SQL (skip/gate) and the `ohlcv` SELECT
`idx_closes` issues, in memory. `YF_FETCHER` is monkeypatched to a scripted double satisfying
only `.empty`/`.index`/`["Close"]` -- no network, no real Postgres, no real sleep.
"""
from __future__ import annotations

import datetime as dt
import inspect
from decimal import Decimal
from typing import Any

import pytest

from engine.etl import db as etl_db
from engine.etl import reconcile

# ---------------------------------------------------------------------------
# Task 1: divergence_pct, compare, report_lines
# ---------------------------------------------------------------------------


def test_divergence_pct_signed_and_quantized() -> None:
    result = reconcile.divergence_pct(Decimal("8050"), Decimal("8075"))
    assert result == Decimal("0.310559")


def test_divergence_pct_negative_when_alt_below_idx() -> None:
    result = reconcile.divergence_pct(Decimal("8050"), Decimal("8025"))
    assert result is not None
    assert result < 0


def test_divergence_pct_zero_idx_close_returns_none() -> None:
    assert reconcile.divergence_pct(Decimal(0), Decimal("100")) is None


def test_divergence_pct_none_inputs_return_none() -> None:
    assert reconcile.divergence_pct(None, Decimal("100")) is None
    assert reconcile.divergence_pct(Decimal("100"), None) is None


def test_divergence_pct_never_uses_float() -> None:
    """Source-inspection guard: no float() call anywhere in the module."""
    source = inspect.getsource(reconcile)
    assert "float(" not in source


def test_module_never_uses_adj_close_except_in_explanatory_comments() -> None:
    """`Adj Close` may appear in the module only inside prose explaining why it is excluded --
    never as a live dict/column key. Every mention must sit near the word 'never'."""
    source = inspect.getsource(reconcile)
    assert "Adj Close" in source  # the exclusion is documented, not silently absent
    for line_number, line in enumerate(source.splitlines()):
        if "Adj Close" in line:
            window = "\n".join(
                source.splitlines()[max(0, line_number - 3) : line_number + 1]
            ).lower()
            assert "never" in window, f"undocumented Adj Close mention: {line!r}"


def test_compare_populates_divergence_for_dates_in_both_sources() -> None:
    idx_rows = {dt.date(2026, 8, 4): Decimal("8050")}
    alt_rows = {dt.date(2026, 8, 4): Decimal("8075")}

    rows = reconcile.compare(idx_rows, alt_rows, ticker="BBCA")

    assert len(rows) == 1
    row = rows[0]
    assert row.gap is None
    assert row.idx_close == Decimal("8050")
    assert row.alt_close == Decimal("8075")
    assert row.divergence_pct == Decimal("0.310559")


def test_compare_date_only_in_idx_is_alt_missing() -> None:
    idx_rows = {dt.date(2026, 8, 4): Decimal("8050")}
    alt_rows: dict[dt.date, Decimal] = {}

    rows = reconcile.compare(idx_rows, alt_rows, ticker="BBCA")

    assert len(rows) == 1
    row = rows[0]
    assert row.gap == "alt_missing"
    assert row.alt_close is None
    assert row.divergence_pct is None
    assert row.idx_close == Decimal("8050")


def test_compare_date_only_in_alt_is_idx_missing() -> None:
    idx_rows: dict[dt.date, Decimal] = {}
    alt_rows = {dt.date(2026, 8, 4): Decimal("8075")}

    rows = reconcile.compare(idx_rows, alt_rows, ticker="BBCA")

    assert len(rows) == 1
    row = rows[0]
    assert row.gap == "idx_missing"
    assert row.idx_close is None
    assert row.divergence_pct is None
    assert row.alt_close == Decimal("8075")


def test_compare_is_sorted_by_date() -> None:
    idx_rows = {
        dt.date(2026, 8, 5): Decimal("100"),
        dt.date(2026, 8, 3): Decimal("100"),
        dt.date(2026, 8, 4): Decimal("100"),
    }
    alt_rows = dict(idx_rows)

    rows = reconcile.compare(idx_rows, alt_rows, ticker="BBCA")

    assert [row.ts for row in rows] == [
        dt.date(2026, 8, 3),
        dt.date(2026, 8, 4),
        dt.date(2026, 8, 5),
    ]


def test_report_lines_empty_when_everything_agrees() -> None:
    rows = [
        reconcile.ComparisonRow(
            ticker="BBCA",
            ts=dt.date(2026, 8, 4),
            idx_close=Decimal("8050"),
            alt_close=Decimal("8055"),
            divergence_pct=Decimal("0.062112"),
            gap=None,
        )
    ]

    assert reconcile.report_lines(rows, threshold=Decimal("0.5")) == []


def test_report_lines_includes_breach_with_ticker_date_closes_and_percentage() -> None:
    rows = [
        reconcile.ComparisonRow(
            ticker="BBCA",
            ts=dt.date(2026, 8, 4),
            idx_close=Decimal("8000"),
            alt_close=Decimal("8100"),
            divergence_pct=Decimal("1.25"),
            gap=None,
        )
    ]

    lines = reconcile.report_lines(rows, threshold=Decimal("0.5"))

    assert len(lines) == 1
    assert "BBCA" in lines[0]
    assert "2026-08-04" in lines[0]
    assert "8000" in lines[0]
    assert "8100" in lines[0]
    assert "1.25" in lines[0]


def test_report_lines_includes_gap_even_under_threshold() -> None:
    rows = [
        reconcile.ComparisonRow(
            ticker="BBCA",
            ts=dt.date(2026, 8, 4),
            idx_close=Decimal("8000"),
            alt_close=None,
            divergence_pct=None,
            gap="alt_missing",
        )
    ]

    lines = reconcile.report_lines(rows, threshold=Decimal("0.5"))

    assert len(lines) == 1
    assert "alt_missing" in lines[0]


def test_report_lines_sorted_by_absolute_divergence_descending() -> None:
    rows = [
        reconcile.ComparisonRow(
            ticker="BBCA",
            ts=dt.date(2026, 8, 3),
            idx_close=Decimal("100"),
            alt_close=Decimal("100.6"),
            divergence_pct=Decimal("0.6"),
            gap=None,
        ),
        reconcile.ComparisonRow(
            ticker="BBCA",
            ts=dt.date(2026, 8, 4),
            idx_close=Decimal("100"),
            alt_close=Decimal("98"),
            divergence_pct=Decimal("-2.0"),
            gap=None,
        ),
    ]

    lines = reconcile.report_lines(rows, threshold=Decimal("0.5"))

    assert len(lines) == 2
    assert "2026-08-04" in lines[0]  # |-2.0| > |0.6|, breach ranked first among breaches
    assert "2026-08-03" in lines[1]


def test_report_lines_suppresses_sub_threshold_breach() -> None:
    rows = [
        reconcile.ComparisonRow(
            ticker="BBCA",
            ts=dt.date(2026, 8, 4),
            idx_close=Decimal("100"),
            alt_close=Decimal("100.2"),
            divergence_pct=Decimal("0.2"),
            gap=None,
        )
    ]

    assert reconcile.report_lines(rows, threshold=Decimal("0.5")) == []


# ---------------------------------------------------------------------------
# Task 2: idx_closes / alt_closes / run_for_window / backfill / CLI
# ---------------------------------------------------------------------------


class _FakeResult:
    def __init__(
        self,
        rows: list[tuple[Any, ...]] | None = None,
        one: tuple[Any, ...] | None = None,
    ) -> None:
        self._rows = rows or []
        self._one = one

    def fetchone(self) -> tuple[Any, ...] | None:
        return self._one

    def fetchall(self) -> list[tuple[Any, ...]]:
        return self._rows


class FakeConn:
    """Combined etl_run_log + `ohlcv`-SELECT double. No real Postgres involved. `ohlcv_rows`
    is `dict[ticker, dict[date, close]]`, answering `idx_closes`'s parameterized SELECT."""

    def __init__(self, ohlcv_rows: dict[str, dict[dt.date, Decimal]] | None = None) -> None:
        self.log: dict[tuple[str, str], str] = {}
        self.ohlcv_rows = ohlcv_rows or {}

    def execute(
        self, sql: str, params: dict[str, object] | None = None
    ) -> _FakeResult:
        params = params or {}
        if sql.startswith("SELECT 1 FROM etl_run_log"):
            key = (str(params["source"]), str(params["run_key"]))
            return _FakeResult(one=(1,) if self.log.get(key) == "OK" else None)
        if sql.startswith("INSERT INTO etl_run_log"):
            key = (str(params["source"]), str(params["run_key"]))
            self.log[key] = "FAILED"
            return _FakeResult()
        if sql.startswith("UPDATE etl_run_log"):
            key = (str(params["source"]), str(params["run_key"]))
            self.log[key] = str(params["status"])
            return _FakeResult()
        if sql.startswith("SELECT ts, close FROM ohlcv"):
            ticker = str(params["ticker"])
            start = params["start"]
            end = params["end"]
            assert isinstance(start, dt.date)
            assert isinstance(end, dt.date)
            ticker_rows = self.ohlcv_rows.get(ticker, {})
            rows = [(ts, close) for ts, close in ticker_rows.items() if start <= ts <= end]
            return _FakeResult(rows=rows)
        raise AssertionError(f"unexpected SQL: {sql}")


class _FakeFrame:
    """Minimal stand-in for the pandas DataFrame yfinance returns, satisfying only what
    `alt_closes` touches: `.empty`, `.index`, `["Close"]`."""

    def __init__(self, data: dict[dt.date, float]) -> None:
        self._data = data

    @property
    def empty(self) -> bool:
        return not self._data

    @property
    def index(self) -> list[dt.date]:
        return list(self._data.keys())

    def __getitem__(self, key: str) -> list[float]:
        assert key == "Close"
        return list(self._data.values())


def _recording_upsert(
    calls: list[tuple[str, tuple[str, ...], list[dict[str, object]]]],
) -> object:
    def _fake(
        conn: object,
        *,
        table: str,
        columns: list[str],
        conflict_key: tuple[str, ...],
        update_columns: list[str] | None = None,
        rows: list[dict[str, object]],
    ) -> int:
        calls.append((table, conflict_key, list(rows)))
        return len(rows)

    return _fake


def test_idx_closes_selects_only_the_requested_ticker_and_window() -> None:
    conn = FakeConn(
        ohlcv_rows={
            "BBCA": {
                dt.date(2026, 8, 3): Decimal("8000"),
                dt.date(2026, 8, 4): Decimal("8050"),
                dt.date(2026, 8, 10): Decimal("8100"),  # outside window
            },
            "BBRI": {dt.date(2026, 8, 4): Decimal("2880")},  # different ticker
        }
    )

    result = reconcile.idx_closes(
        conn,  # type: ignore[arg-type]
        ticker="BBCA",
        start=dt.date(2026, 8, 3),
        end=dt.date(2026, 8, 5),
    )

    assert result == {
        dt.date(2026, 8, 3): Decimal("8000"),
        dt.date(2026, 8, 4): Decimal("8050"),
    }


def test_alt_closes_maps_close_by_date(monkeypatch: pytest.MonkeyPatch) -> None:
    frame = _FakeFrame({dt.date(2026, 8, 4): 8075.0})
    monkeypatch.setattr(reconcile, "YF_FETCHER", lambda ticker, *, start, end: frame)

    result = reconcile.alt_closes("BBCA", start=dt.date(2026, 8, 1), end=dt.date(2026, 8, 5))

    assert result == {dt.date(2026, 8, 4): Decimal("8075.0")}


def test_alt_closes_empty_frame_returns_empty_dict(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        reconcile, "YF_FETCHER", lambda ticker, *, start, end: _FakeFrame({})
    )

    result = reconcile.alt_closes("BBCA", start=dt.date(2026, 8, 1), end=dt.date(2026, 8, 5))

    assert result == {}


def test_default_yf_fetcher_uses_auto_adjust_false_and_jk_suffix(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[dict[str, object]] = []

    class _FakeTicker:
        def __init__(self, symbol: str) -> None:
            calls.append({"symbol": symbol})

        def history(self, **kwargs: object) -> _FakeFrame:
            calls.append(kwargs)
            return _FakeFrame({})

    class _FakeYfModule:
        Ticker = _FakeTicker

    monkeypatch.setitem(__import__("sys").modules, "yfinance", _FakeYfModule())

    reconcile._default_yf_fetcher("BBCA", start=dt.date(2026, 8, 1), end=dt.date(2026, 8, 5))

    assert calls[0]["symbol"] == "BBCA.JK"
    assert calls[1]["auto_adjust"] is False


def test_run_for_window_skips_when_already_done_and_fetches_nothing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    conn = FakeConn()
    run_key = "BBCA:2026-08-01..2026-08-05"
    conn.log[(reconcile.ETL_SOURCE, run_key)] = "OK"

    def _boom(*args: object, **kwargs: object) -> object:
        raise AssertionError("yfinance must not be called for a skipped window")

    monkeypatch.setattr(reconcile, "YF_FETCHER", _boom)

    outcome = reconcile.run_for_window(
        conn,  # type: ignore[arg-type]
        ticker="BBCA",
        start=dt.date(2026, 8, 1),
        end=dt.date(2026, 8, 5),
    )

    assert outcome.status == "SKIPPED"
    assert outcome.compared == 0


def test_run_for_window_clean_window_upserts_and_returns_ok(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    conn = FakeConn(
        ohlcv_rows={"BBCA": {dt.date(2026, 8, 4): Decimal("8050")}}
    )
    calls: list[tuple[str, tuple[str, ...], list[dict[str, object]]]] = []
    monkeypatch.setattr(etl_db, "upsert_many", _recording_upsert(calls))
    monkeypatch.setattr(
        reconcile,
        "YF_FETCHER",
        lambda ticker, *, start, end: _FakeFrame({dt.date(2026, 8, 4): 8052.0}),
    )

    outcome = reconcile.run_for_window(
        conn,  # type: ignore[arg-type]
        ticker="BBCA",
        start=dt.date(2026, 8, 1),
        end=dt.date(2026, 8, 5),
    )

    assert outcome.status == "OK"
    assert outcome.lines == ()
    assert len(calls) == 1
    table, conflict_key, rows = calls[0]
    assert table == "price_reconciliation"
    assert conflict_key == ("ticker", "ts", "alt_source")
    assert rows[0]["ticker"] == "BBCA"
    assert rows[0]["alt_source"] == "YFINANCE"
    assert conn.log[(reconcile.ETL_SOURCE, "BBCA:2026-08-01..2026-08-05")] == "OK"


def test_run_for_window_breach_returns_partial_and_stores_numeric_divergence(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    conn = FakeConn(
        ohlcv_rows={"BBCA": {dt.date(2026, 8, 4): Decimal("8000")}}
    )
    calls: list[tuple[str, tuple[str, ...], list[dict[str, object]]]] = []
    monkeypatch.setattr(etl_db, "upsert_many", _recording_upsert(calls))
    monkeypatch.setattr(
        reconcile,
        "YF_FETCHER",
        lambda ticker, *, start, end: _FakeFrame({dt.date(2026, 8, 4): 8100.0}),  # ~1.25%
    )

    outcome = reconcile.run_for_window(
        conn,  # type: ignore[arg-type]
        ticker="BBCA",
        start=dt.date(2026, 8, 1),
        end=dt.date(2026, 8, 5),
    )

    assert outcome.status == "PARTIAL"
    assert outcome.breaches == 1
    assert len(outcome.lines) == 1
    _, _, rows = calls[0]
    assert rows[0]["divergence_pct"] == Decimal("1.25")


def test_run_for_window_empty_alt_frame_returns_stale_with_no_upserts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    conn = FakeConn(
        ohlcv_rows={"BBCA": {dt.date(2026, 8, 4): Decimal("8000")}}
    )
    calls: list[tuple[str, tuple[str, ...], list[dict[str, object]]]] = []
    monkeypatch.setattr(etl_db, "upsert_many", _recording_upsert(calls))
    monkeypatch.setattr(reconcile, "YF_FETCHER", lambda ticker, *, start, end: _FakeFrame({}))

    outcome = reconcile.run_for_window(
        conn,  # type: ignore[arg-type]
        ticker="BBCA",
        start=dt.date(2026, 8, 1),
        end=dt.date(2026, 8, 5),
    )

    assert outcome.status == "STALE"
    assert calls == []
    assert conn.log[(reconcile.ETL_SOURCE, "BBCA:2026-08-01..2026-08-05")] == "STALE"


def test_run_for_window_ohlcv_only_date_is_a_gap_not_agreement(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    conn = FakeConn(
        ohlcv_rows={
            "BBCA": {
                dt.date(2026, 8, 4): Decimal("8000"),
                dt.date(2026, 8, 5): Decimal("8010"),
            }
        }
    )
    calls: list[tuple[str, tuple[str, ...], list[dict[str, object]]]] = []
    monkeypatch.setattr(etl_db, "upsert_many", _recording_upsert(calls))
    # yfinance only has 08-04 -- 08-05 is present in ohlcv but not in the alt frame.
    monkeypatch.setattr(
        reconcile,
        "YF_FETCHER",
        lambda ticker, *, start, end: _FakeFrame({dt.date(2026, 8, 4): 8002.0}),
    )

    outcome = reconcile.run_for_window(
        conn,  # type: ignore[arg-type]
        ticker="BBCA",
        start=dt.date(2026, 8, 1),
        end=dt.date(2026, 8, 5),
    )

    assert outcome.status == "PARTIAL"
    assert outcome.gaps == 1
    _, _, rows = calls[0]
    gap_rows = [row for row in rows if row["ts"] == dt.date(2026, 8, 5)]
    assert gap_rows[0]["alt_close"] is None
    assert gap_rows[0]["divergence_pct"] is None


def test_run_for_window_yfinance_only_date_is_idx_missing_and_reported(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    conn = FakeConn(ohlcv_rows={"BBCA": {}})
    calls: list[tuple[str, tuple[str, ...], list[dict[str, object]]]] = []
    monkeypatch.setattr(etl_db, "upsert_many", _recording_upsert(calls))
    monkeypatch.setattr(
        reconcile,
        "YF_FETCHER",
        lambda ticker, *, start, end: _FakeFrame({dt.date(2026, 8, 4): 8000.0}),
    )

    outcome = reconcile.run_for_window(
        conn,  # type: ignore[arg-type]
        ticker="BBCA",
        start=dt.date(2026, 8, 1),
        end=dt.date(2026, 8, 5),
        threshold=Decimal("999"),  # far above any possible breach
    )

    assert outcome.status == "PARTIAL"
    assert outcome.gaps == 1
    assert len(outcome.lines) == 1
    assert "idx_missing" in outcome.lines[0]


def test_run_for_window_threshold_suppresses_report_line_but_stores_number(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    conn = FakeConn(ohlcv_rows={"BBCA": {dt.date(2026, 8, 4): Decimal("8000")}})
    calls: list[tuple[str, tuple[str, ...], list[dict[str, object]]]] = []
    monkeypatch.setattr(etl_db, "upsert_many", _recording_upsert(calls))
    monkeypatch.setattr(
        reconcile,
        "YF_FETCHER",
        lambda ticker, *, start, end: _FakeFrame({dt.date(2026, 8, 4): 8080.0}),  # 1%
    )

    outcome = reconcile.run_for_window(
        conn,  # type: ignore[arg-type]
        ticker="BBCA",
        start=dt.date(2026, 8, 1),
        end=dt.date(2026, 8, 5),
        threshold=Decimal("2.0"),
    )

    assert outcome.lines == ()
    _, _, rows = calls[0]
    assert rows[0]["divergence_pct"] == Decimal("1")


def test_backfill_paces_between_fetched_tickers_only(monkeypatch: pytest.MonkeyPatch) -> None:
    conn = FakeConn(
        ohlcv_rows={
            "AAAA": {dt.date(2026, 8, 4): Decimal("100")},
            "BBBB": {dt.date(2026, 8, 4): Decimal("100")},
            "CCCC": {dt.date(2026, 8, 4): Decimal("100")},
        }
    )
    # BBBB is already OK -- run_for_window will SKIP it, no yfinance call, no pace.
    conn.log[(reconcile.ETL_SOURCE, "BBBB:2026-08-01..2026-08-05")] = "OK"
    calls: list[tuple[str, tuple[str, ...], list[dict[str, object]]]] = []
    monkeypatch.setattr(etl_db, "upsert_many", _recording_upsert(calls))
    monkeypatch.setattr(
        reconcile,
        "YF_FETCHER",
        lambda ticker, *, start, end: _FakeFrame({dt.date(2026, 8, 4): 100.0}),
    )
    sleep_calls: list[float] = []

    outcomes = reconcile.backfill(
        conn,  # type: ignore[arg-type]
        tickers=["AAAA", "BBBB", "CCCC"],
        start=dt.date(2026, 8, 1),
        end=dt.date(2026, 8, 5),
        sleep=sleep_calls.append,
    )

    assert [outcome.status for outcome in outcomes] == ["OK", "SKIPPED", "OK"]
    # Paced once: after AAAA (fetched, not last). Not after BBBB (skipped, no fetch) and not
    # after CCCC (fetched but last -- nothing further to pace before).
    assert len(sleep_calls) == 1


def test_main_help_lists_expected_flags(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc_info:
        reconcile.main(["reconcile.py", "--help"])

    assert exc_info.value.code == 0
    out = capsys.readouterr().out
    for flag in ("--tickers", "--start", "--end", "--threshold", "--force"):
        assert flag in out
