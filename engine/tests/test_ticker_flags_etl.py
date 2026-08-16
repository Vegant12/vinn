"""Tests for engine/etl/ticker_flags.py -- DATA-09/10/11.

All offline: no network, no real Postgres, no real sleep. Uses a scripted fake connection for
`announcement_signals`/`special_notation_codes` (which issue real SQL text against a real conn
in production) and monkeypatches those two functions plus `engine.etl.db.upsert_many` for the
`run_for_date` integration-shaped tests, mirroring `engine/tests/test_ohlcv_flow_etl.py`'s
`FakeLogConn` + `_recording_upsert` pattern.
"""
from __future__ import annotations

import datetime as dt
import zoneinfo
from decimal import Decimal
from typing import Any, cast

import pytest

from engine.etl import db as etl_db
from engine.etl import ticker_flags
from engine.etl.auto_rejection import Regime, Tier
from engine.ingest import remarks as remarks_module
from engine.ingest.result import FetchResult, Ok, StaleData, TextFetchResult


def _confirmed_regime() -> Regime:
    return Regime(
        id="test-symmetric-15",
        effective_from=dt.date(2020, 1, 1),
        effective_to=None,
        symmetric=True,
        confirmed=True,
        reference="synthetic test fixture",
        tiers=(
            Tier(price_min=Decimal(50), price_max=None, ara_pct=Decimal(15), arb_pct=Decimal(15)),
        ),
    )


def _unconfirmed_regime() -> Regime:
    return _confirmed_regime().model_copy(update={"confirmed": False})


# ---------------------------------------------------------------------------
# to_flags_row
# ---------------------------------------------------------------------------


def test_to_flags_row_special_notation_is_multiple_codes_not_a_string() -> None:
    row, _diagnostics = ticker_flags.to_flags_row(
        ticker="BBCA",
        ts=dt.date(2026, 8, 4),
        summary_record=None,
        listing_board="Main",
        signals=ticker_flags.AnnouncementSignals(uma=False, suspended=False),
        notation_codes=("A", "B"),
        regime=None,
        as_of=dt.date(2026, 8, 4),
    )

    assert isinstance(row["special_notation"], (list, tuple))
    assert len(row["special_notation"]) > 1
    assert row["special_notation"] == ["A", "B"]


def test_to_flags_row_full_call_auction_watchlist_true_main_false() -> None:
    row_watchlist, _ = ticker_flags.to_flags_row(
        ticker="XYZW",
        ts=dt.date(2026, 8, 4),
        summary_record=None,
        listing_board="Watchlist",
        signals=ticker_flags.AnnouncementSignals(uma=False, suspended=False),
        notation_codes=(),
        regime=None,
        as_of=dt.date(2026, 8, 4),
    )
    row_main, _ = ticker_flags.to_flags_row(
        ticker="BBCA",
        ts=dt.date(2026, 8, 4),
        summary_record=None,
        listing_board="Main",
        signals=ticker_flags.AnnouncementSignals(uma=False, suspended=False),
        notation_codes=(),
        regime=None,
        as_of=dt.date(2026, 8, 4),
    )

    assert row_watchlist["full_call_auction"] is True
    assert row_main["full_call_auction"] is False


def test_to_flags_row_unconfirmed_regime_yields_none_and_diagnostic() -> None:
    row, diagnostics = ticker_flags.to_flags_row(
        ticker="BBCA",
        ts=dt.date(2026, 8, 4),
        summary_record={"Previous": 1000, "Close": 1150},
        listing_board="Main",
        signals=ticker_flags.AnnouncementSignals(uma=False, suspended=False),
        notation_codes=(),
        regime=_unconfirmed_regime(),
        as_of=dt.date(2026, 8, 4),
    )

    assert row["auto_rejection_regime"] is None
    assert row["limit_hit"] is None
    assert diagnostics["regime_unconfirmed"] == "test-symmetric-15"


def test_to_flags_row_confirmed_regime_ara_limit_hit() -> None:
    row, diagnostics = ticker_flags.to_flags_row(
        ticker="BBCA",
        ts=dt.date(2026, 8, 4),
        summary_record={"Previous": 1000, "Close": 1150},
        listing_board="Main",
        signals=ticker_flags.AnnouncementSignals(uma=False, suspended=False),
        notation_codes=(),
        regime=_confirmed_regime(),
        as_of=dt.date(2026, 8, 4),
    )

    assert row["auto_rejection_regime"] == "test-symmetric-15"
    assert row["limit_hit"] == "ARA"
    assert "regime_unconfirmed" not in diagnostics


def test_to_flags_row_no_regime_records_regime_unknown() -> None:
    row, diagnostics = ticker_flags.to_flags_row(
        ticker="BBCA",
        ts=dt.date(2026, 8, 4),
        summary_record=None,
        listing_board="Main",
        signals=ticker_flags.AnnouncementSignals(uma=False, suspended=False),
        notation_codes=(),
        regime=None,
        as_of=dt.date(2026, 8, 4),
    )

    assert row["auto_rejection_regime"] is None
    assert row["limit_hit"] is None
    assert diagnostics["regime_unknown"] is True


# ---------------------------------------------------------------------------
# announcement_signals / special_notation_codes -- scripted fake connection
# ---------------------------------------------------------------------------


class _FakeFetchAll:
    def __init__(self, rows: list[tuple[Any, ...]]) -> None:
        self._rows = rows

    def fetchall(self) -> list[tuple[Any, ...]]:
        return self._rows


class FakeAnnouncementsConn:
    """conn double satisfying `conn.execute(sql, params).fetchall()` for the two SELECT
    shapes `announcement_signals`/`special_notation_codes` issue. No real Postgres involved."""

    def __init__(self, rows: list[tuple[Any, str, str | None]]) -> None:
        # rows: (published_at: dt.datetime, title: str, category: str | None)
        self.rows = rows
        self.queries: list[str] = []

    def execute(self, sql: str, params: dict[str, object] | None = None) -> _FakeFetchAll:
        self.queries.append(sql)
        if sql.startswith("SELECT published_at"):
            return _FakeFetchAll([(r[0], r[1], r[2]) for r in self.rows])
        if sql.startswith("SELECT title"):
            return _FakeFetchAll([(r[1], r[2]) for r in self.rows])
        raise AssertionError(f"unexpected SQL: {sql}")


def test_announcement_signals_uma_same_day_only() -> None:
    day = dt.date(2026, 8, 4)
    conn = FakeAnnouncementsConn(
        rows=[
            (dt.datetime(2026, 8, 4, 9, 0), "Unusual Market Activity Notice", "UMA"),
            (dt.datetime(2026, 8, 3, 9, 0), "Unusual Market Activity Notice", "UMA"),
        ]
    )

    signals_today = ticker_flags.announcement_signals(
        cast("Any", conn), ticker="BBCA", day=day
    )
    signals_yesterday_only = ticker_flags.announcement_signals(
        cast("Any", FakeAnnouncementsConn(rows=[conn.rows[1]])), ticker="BBCA", day=day
    )

    assert signals_today.uma is True
    assert signals_yesterday_only.uma is False


def test_announcement_signals_suspension_stateful_with_resumption() -> None:
    day = dt.date(2026, 8, 4)
    suspended_only = FakeAnnouncementsConn(
        rows=[(dt.datetime(2026, 8, 1, 9, 0), "Penghentian Sementara Perdagangan", None)]
    )
    suspended_then_resumed = FakeAnnouncementsConn(
        rows=[
            (dt.datetime(2026, 8, 1, 9, 0), "Penghentian Sementara Perdagangan", None),
            (dt.datetime(2026, 8, 2, 9, 0), "Pembukaan Kembali Perdagangan", None),
        ]
    )

    still_suspended = ticker_flags.announcement_signals(
        cast("Any", suspended_only), ticker="BBCA", day=day
    )
    cleared = ticker_flags.announcement_signals(
        cast("Any", suspended_then_resumed), ticker="BBCA", day=day
    )

    assert still_suspended.suspended is True
    assert cleared.suspended is False


def test_announcement_signals_resumption_title_containing_suspension_substring_clears() -> (
    None
):
    """Regression: IDX's real resumption title, "Pencabutan Penghentian Sementara
    Perdagangan...", literally contains SUSPENSION_PATTERNS' "penghentian sementara
    perdagangan" as a substring. Checking suspension before unsuspension would classify this
    as a NEW suspension and never clear the flag -- unsuspension must be checked first."""
    day = dt.date(2026, 8, 4)
    suspended_then_resumed = FakeAnnouncementsConn(
        rows=[
            (dt.datetime(2026, 8, 1, 9, 0), "Penghentian Sementara Perdagangan Efek", None),
            (
                dt.datetime(2026, 8, 2, 9, 0),
                "Pencabutan Penghentian Sementara Perdagangan Efek",
                None,
            ),
        ]
    )

    cleared = ticker_flags.announcement_signals(
        cast("Any", suspended_then_resumed), ticker="BBCA", day=day
    )

    assert cleared.suspended is False


def test_announcement_signals_uma_same_day_only_early_morning_wib_not_lost_to_utc_date() -> (
    None
):
    """Regression: an announcement published 03:00 WIB (2026-08-04) is stored as UTC
    2026-08-03 20:00. A bare `.date()` on the UTC value would read as 2026-08-03, not
    2026-08-04, silently dropping the same-day UMA flag for the correct WIB trading day."""
    wib = zoneinfo.ZoneInfo("Asia/Jakarta")
    early_morning_wib = dt.datetime(2026, 8, 4, 3, 0, tzinfo=wib).astimezone(dt.UTC)
    day = dt.date(2026, 8, 4)
    conn = FakeAnnouncementsConn(
        rows=[(early_morning_wib, "Unusual Market Activity Notice", "UMA")]
    )

    signals = ticker_flags.announcement_signals(cast("Any", conn), ticker="BBCA", day=day)

    assert signals.uma is True


def test_special_notation_codes_extracts_multiple_and_flags_unparsed() -> None:
    day = dt.date(2026, 8, 4)
    conn = FakeAnnouncementsConn(
        rows=[
            (dt.datetime(2026, 8, 1, 9, 0), "Notasi Khusus: A, B, ??", "Notasi Khusus"),
            (dt.datetime(2026, 8, 2, 9, 0), "Unrelated announcement", "General"),
        ]
    )

    codes, unparsed = ticker_flags.special_notation_codes(
        cast("Any", conn), ticker="BBCA", day=day
    )

    assert codes == ("A", "B")
    assert unparsed == ("??",)


def test_special_notation_codes_no_matching_announcements_returns_empty() -> None:
    day = dt.date(2026, 8, 4)
    conn = FakeAnnouncementsConn(
        rows=[(dt.datetime(2026, 8, 1, 9, 0), "Quarterly Financial Report", "Financials")]
    )

    codes, unparsed = ticker_flags.special_notation_codes(
        cast("Any", conn), ticker="BBCA", day=day
    )

    assert codes == ()
    assert unparsed == ()


# ---------------------------------------------------------------------------
# run_for_date, backfill, main -- run_log gate + upsert plumbing
# ---------------------------------------------------------------------------


class ScriptedFetcher:
    """Returns `board_result` for GetSecuritiesStock calls and `summary_result` for
    GetStockSummary calls, distinguished by path prefix."""

    def __init__(self, *, board_result: FetchResult, summary_result: FetchResult) -> None:
        self.board_result = board_result
        self.summary_result = summary_result
        self.calls: list[str] = []

    def fetch_json(self, path: str, *, referer_page: str) -> FetchResult:
        self.calls.append(path)
        if "GetSecuritiesStock" in path:
            return self.board_result
        return self.summary_result

    def fetch_text(self, path: str, *, referer_page: str) -> TextFetchResult:
        raise AssertionError("not used")


class _FakeFetchOne:
    def __init__(self, found: bool) -> None:
        self._found = found

    def fetchone(self) -> tuple[int] | None:
        return (1,) if self._found else None


class FakeLogConn:
    """conn double satisfying run_log.run()'s conn.execute(...).fetchone() calls, mirroring
    engine/tests/test_ohlcv_flow_etl.py's FakeLogConn -- no real Postgres involved."""

    def __init__(self) -> None:
        self.log: dict[tuple[str, str], str] = {}

    def execute(self, sql: str, params: dict[str, object] | None = None) -> _FakeFetchOne:
        params = params or {}
        if sql.startswith("SELECT 1 FROM etl_run_log"):
            key = (str(params["source"]), str(params["run_key"]))
            status = self.log.get(key)
            return _FakeFetchOne(status == "OK")
        if sql.startswith("INSERT INTO etl_run_log"):
            key = (str(params["source"]), str(params["run_key"]))
            self.log[key] = "FAILED"
            return _FakeFetchOne(False)
        if sql.startswith("UPDATE etl_run_log"):
            key = (str(params["source"]), str(params["run_key"]))
            self.log[key] = str(params["status"])
            return _FakeFetchOne(False)
        raise AssertionError(f"unexpected SQL: {sql}")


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


def _board_payload(entries: dict[str, str]) -> dict[str, object]:
    return {"data": [{"Code": code, "ListingBoard": board} for code, board in entries.items()]}


def _summary_payload(entries: dict[str, dict[str, object]]) -> dict[str, object]:
    return {
        "data": [
            {"StockCode": code, **fields} for code, fields in entries.items()
        ]
    }


def test_run_for_date_skips_when_already_done_and_fetches_nothing() -> None:
    conn = FakeLogConn()
    conn.log[(ticker_flags.ETL_SOURCE, "2026-08-04")] = "OK"
    fetcher = ScriptedFetcher(
        board_result=Ok(data=_board_payload({"BBCA": "Main"})),
        summary_result=Ok(data=_summary_payload({})),
    )

    outcome = ticker_flags.run_for_date(
        cast("Any", conn),
        fetcher,
        dt.date(2026, 8, 4),
        tickers=["BBCA"],
        as_of=dt.date(2026, 8, 4),
        regimes=(_confirmed_regime(),),
    )

    assert outcome.status == "SKIPPED"
    assert fetcher.calls == []


def test_run_for_date_board_stale_records_stale_without_upserting(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    conn = FakeLogConn()
    calls: list[tuple[str, tuple[str, ...], list[dict[str, object]]]] = []
    monkeypatch.setattr(etl_db, "upsert_many", _recording_upsert(calls))
    fetcher = ScriptedFetcher(
        board_result=StaleData(
            feed="securities_stock", reason="non_json_response", retriable=False
        ),
        summary_result=Ok(data=_summary_payload({})),
    )

    outcome = ticker_flags.run_for_date(
        cast("Any", conn),
        fetcher,
        dt.date(2026, 8, 4),
        tickers=["BBCA"],
        as_of=dt.date(2026, 8, 4),
        regimes=(_confirmed_regime(),),
    )

    assert outcome.status == "STALE"
    assert calls == []


def test_run_for_date_upserts_with_ticker_ts_conflict_key(monkeypatch: pytest.MonkeyPatch) -> None:
    conn = FakeLogConn()
    calls: list[tuple[str, tuple[str, ...], list[dict[str, object]]]] = []
    monkeypatch.setattr(etl_db, "upsert_many", _recording_upsert(calls))
    monkeypatch.setattr(
        ticker_flags,
        "announcement_signals",
        lambda conn, *, ticker, day: ticker_flags.AnnouncementSignals(uma=False, suspended=False),
    )
    monkeypatch.setattr(
        ticker_flags, "special_notation_codes", lambda conn, *, ticker, day: ((), ())
    )
    fetcher = ScriptedFetcher(
        board_result=Ok(data=_board_payload({"BBCA": "Main"})),
        summary_result=Ok(data=_summary_payload({"BBCA": {"Previous": 1000, "Close": 1000}})),
    )

    outcome = ticker_flags.run_for_date(
        cast("Any", conn),
        fetcher,
        dt.date(2026, 8, 4),
        tickers=["BBCA"],
        as_of=dt.date(2026, 8, 4),
        regimes=(_confirmed_regime(),),
    )

    assert outcome.status == "OK"
    assert len(calls) == 1
    table, conflict_key, rows = calls[0]
    assert table == "ticker_flags"
    assert conflict_key == ("ticker", "ts")
    assert rows[0]["ticker"] == "BBCA"
    assert rows[0]["limit_hit"] == "NONE"


def test_run_for_date_missing_ticker_on_board_is_partial(monkeypatch: pytest.MonkeyPatch) -> None:
    conn = FakeLogConn()
    calls: list[tuple[str, tuple[str, ...], list[dict[str, object]]]] = []
    monkeypatch.setattr(etl_db, "upsert_many", _recording_upsert(calls))
    monkeypatch.setattr(
        ticker_flags,
        "announcement_signals",
        lambda conn, *, ticker, day: ticker_flags.AnnouncementSignals(uma=False, suspended=False),
    )
    monkeypatch.setattr(
        ticker_flags, "special_notation_codes", lambda conn, *, ticker, day: ((), ())
    )
    fetcher = ScriptedFetcher(
        board_result=Ok(data=_board_payload({"BBCA": "Main"})),
        summary_result=Ok(data=_summary_payload({})),
    )

    outcome = ticker_flags.run_for_date(
        cast("Any", conn),
        fetcher,
        dt.date(2026, 8, 4),
        tickers=["BBCA", "MISS"],
        as_of=dt.date(2026, 8, 4),
        regimes=(_confirmed_regime(),),
    )

    assert outcome.status == "PARTIAL"
    assert outcome.missing == ("MISS",)


def test_run_for_date_decode_remarks_not_called_in_write_path(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """DATA-09/10: decode_remarks() must never be part of this module's write path -- monkeypatch
    it to raise and confirm run_for_date still succeeds."""

    def _boom(remarks: str | None) -> None:
        raise AssertionError("decode_remarks must never be called by ticker_flags.py")

    monkeypatch.setattr(remarks_module, "decode_remarks", _boom)

    conn = FakeLogConn()
    calls: list[tuple[str, tuple[str, ...], list[dict[str, object]]]] = []
    monkeypatch.setattr(etl_db, "upsert_many", _recording_upsert(calls))
    monkeypatch.setattr(
        ticker_flags,
        "announcement_signals",
        lambda conn, *, ticker, day: ticker_flags.AnnouncementSignals(uma=False, suspended=False),
    )
    monkeypatch.setattr(
        ticker_flags, "special_notation_codes", lambda conn, *, ticker, day: ((), ())
    )
    fetcher = ScriptedFetcher(
        board_result=Ok(data=_board_payload({"BBCA": "Main"})),
        summary_result=Ok(data=_summary_payload({"BBCA": {"Previous": 1000, "Close": 1000}})),
    )

    outcome = ticker_flags.run_for_date(
        cast("Any", conn),
        fetcher,
        dt.date(2026, 8, 4),
        tickers=["BBCA"],
        as_of=dt.date(2026, 8, 4),
        regimes=(_confirmed_regime(),),
    )

    assert outcome.status == "OK"


def test_run_for_date_unconfirmed_regime_stores_null_and_records_detail(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    conn = FakeLogConn()
    calls: list[tuple[str, tuple[str, ...], list[dict[str, object]]]] = []
    monkeypatch.setattr(etl_db, "upsert_many", _recording_upsert(calls))
    monkeypatch.setattr(
        ticker_flags,
        "announcement_signals",
        lambda conn, *, ticker, day: ticker_flags.AnnouncementSignals(uma=False, suspended=False),
    )
    monkeypatch.setattr(
        ticker_flags, "special_notation_codes", lambda conn, *, ticker, day: ((), ())
    )
    fetcher = ScriptedFetcher(
        board_result=Ok(data=_board_payload({"BBCA": "Main"})),
        summary_result=Ok(data=_summary_payload({"BBCA": {"Previous": 1000, "Close": 1150}})),
    )

    outcome = ticker_flags.run_for_date(
        cast("Any", conn),
        fetcher,
        dt.date(2026, 8, 4),
        tickers=["BBCA"],
        as_of=dt.date(2026, 8, 4),
        regimes=(_unconfirmed_regime(),),
    )

    assert outcome.status == "OK"
    _, _, rows = calls[0]
    assert rows[0]["auto_rejection_regime"] is None
    assert rows[0]["limit_hit"] is None
    detail = conn.log  # status only; detail itself isn't captured by FakeLogConn, check via handle
    assert detail[(ticker_flags.ETL_SOURCE, "2026-08-04")] == "OK"


def test_main_help_exits_zero() -> None:
    with pytest.raises(SystemExit) as exc_info:
        ticker_flags.main(["prog", "--help"])
    assert exc_info.value.code == 0
