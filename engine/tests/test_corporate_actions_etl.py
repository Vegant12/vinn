"""Tests for engine/etl/corporate_actions.py -- D-06/D-07/D-08. All offline: no network,
no real sleeps, no real yfinance calls except where a fixture-backed narrative-text
resolution is exercised directly through the real `ca_ratio.resolve()` on a fixed string.
"""
from __future__ import annotations

import dataclasses
import datetime as dt
import json
from collections.abc import Mapping, Sequence
from decimal import Decimal
from pathlib import Path
from typing import Any, cast

import pandas as pd
import psycopg
import pytest

from engine.etl import corporate_actions as ca
from engine.etl.corporate_actions import (
    CA_COLUMNS,
    RETENTION_FLOOR,
    RunOutcome,
    backfill,
    cross_check,
    import_manual_ledger,
    main,
    rights_shaped_announcements,
    run_for_ticker,
    yfinance_actions,
)
from engine.ingest.idx_fetch import CurlCffiFetcher
from engine.schema.corporate_action import CorporateAction, CorporateActionAdapter

REPO_ROOT = Path(__file__).resolve().parents[2]

RESOLVABLE_RIGHTS_TEXT = (
    "Dalam rangka pelaksanaan HMETD, setiap 5 (lima) saham lama berhak atas "
    "1 (satu) saham baru."
)
AMBIGUOUS_FIXTURE = Path(__file__).resolve().parent / "fixtures" / "ca_ratio_ambiguous.txt"

# ---------------------------------------------------------------------------
# Fakes
# ---------------------------------------------------------------------------


class FakeCursorResult:
    def __init__(self, result: tuple[int] | None) -> None:
        self._result = result

    def fetchone(self) -> tuple[int] | None:
        return self._result


class FakeUpsertCursor:
    def __init__(self, sink: list[tuple[str, list[Mapping[str, object]]]]) -> None:
        self._sink = sink

    def __enter__(self) -> FakeUpsertCursor:
        return self

    def __exit__(self, *exc_info: object) -> None:
        return None

    def executemany(self, sql: str, params_seq: Sequence[Mapping[str, object]]) -> None:
        self._sink.append((sql, list(params_seq)))


class FakeSelectCursor:
    def __init__(self, rows: list[dict[str, object]]) -> None:
        self._rows = rows
        self.sql = ""
        self.params: object = None

    def __enter__(self) -> FakeSelectCursor:
        return self

    def __exit__(self, *exc_info: object) -> None:
        return None

    def execute(self, sql: str, params: object = None) -> FakeSelectCursor:
        self.sql = sql
        self.params = params
        return self

    def fetchall(self) -> list[dict[str, object]]:
        return self._rows


class FakeConn:
    def __init__(
        self,
        *,
        existing_ok_keys: set[tuple[str, str]] | None = None,
        announcement_rows: list[dict[str, object]] | None = None,
    ) -> None:
        self.execute_calls: list[tuple[str, object]] = []
        self.upsert_batches: list[tuple[str, list[Mapping[str, object]]]] = []
        self._existing_ok = existing_ok_keys or set()
        self._announcement_rows = announcement_rows or []

    def execute(self, sql: str, params: object = None) -> FakeCursorResult:
        self.execute_calls.append((sql, params))
        if "SELECT 1 FROM etl_run_log" in sql and isinstance(params, Mapping):
            key = (params["source"], params["run_key"])
            if key in self._existing_ok:
                return FakeCursorResult((1,))
        return FakeCursorResult(None)

    def cursor(self, row_factory: object = None) -> FakeUpsertCursor | FakeSelectCursor:
        if row_factory is not None:
            return FakeSelectCursor(self._announcement_rows)
        return FakeUpsertCursor(self.upsert_batches)


def _fake(
    *,
    existing_ok_keys: set[tuple[str, str]] | None = None,
    announcement_rows: list[dict[str, object]] | None = None,
) -> tuple[psycopg.Connection[Any], FakeConn]:
    conn = FakeConn(existing_ok_keys=existing_ok_keys, announcement_rows=announcement_rows)
    return cast("psycopg.Connection[Any]", conn), conn


@dataclasses.dataclass
class FakeCurlResponse:
    status_code: int = 200
    headers: Mapping[str, str] = dataclasses.field(default_factory=dict)
    text: str = ""
    content: bytes = b""


class FakeCurlSession:
    def __init__(self, responses: Sequence[FakeCurlResponse]) -> None:
        self.calls: list[str] = []
        self._responses = list(responses)

    def get(
        self, url: str, *, headers: dict[str, str] | None = None, timeout: int = 0
    ) -> FakeCurlResponse:
        self.calls.append(url)
        return self._responses.pop(0) if self._responses else FakeCurlResponse()


def _scripted_fetcher(responses: Sequence[FakeCurlResponse]) -> CurlCffiFetcher:
    session = FakeCurlSession(responses)
    return CurlCffiFetcher(session_factory=lambda: session)


def _announcement_row(
    *,
    ann_id: str = "ann-1",
    ticker: str = "BBRI",
    title: str = "Pengumuman HMETD",
    category: str | None = "Keterbukaan Informasi",
    published_at: dt.datetime = dt.datetime(2026, 3, 10, tzinfo=dt.UTC),
    attachments: list[str] | None = None,
) -> dict[str, object]:
    return {
        "id": ann_id,
        "ticker": ticker,
        "published_at": published_at,
        "title": title,
        "url": (attachments or ["/StaticData/x.pdf"])[0],
        "category": category,
        "attachments": attachments if attachments is not None else ["/StaticData/x.pdf"],
    }


def _empty_frame() -> pd.DataFrame:
    return pd.DataFrame(columns=["Dividends", "Stock Splits"])


def _actions_frame(rows: Mapping[str, Mapping[str, float]]) -> pd.DataFrame:
    index = pd.to_datetime(list(rows.keys()))
    dividends = [float(row.get("Dividends", 0.0)) for row in rows.values()]
    splits = [float(row.get("Stock Splits", 0.0)) for row in rows.values()]
    return pd.DataFrame({"Dividends": dividends, "Stock Splits": splits}, index=index)


NO_SLEEP = lambda seconds: None  # noqa: E731


@pytest.fixture(autouse=True)
def _no_real_sleep(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ca, "SLEEP", NO_SLEEP)


# ---------------------------------------------------------------------------
# Task 1: yfinance_actions / rights_shaped_announcements / cross_check
# ---------------------------------------------------------------------------


def test_yfinance_actions_split_5_becomes_split_1_to_5() -> None:
    frame = _actions_frame({"2026-03-01": {"Stock Splits": 5.0}})

    actions, needs_manual, notes = yfinance_actions(frame, ticker="BBCA", as_of=dt.date(2026, 3, 2))

    assert needs_manual == []
    assert notes == []
    assert len(actions) == 1
    action = actions[0]
    assert action.action_type == "SPLIT"
    assert action.ratio_old_shares == 1
    assert action.ratio_new_shares == 5
    assert action.ratio_confidence == "high"
    assert action.source == "YFINANCE"


def test_yfinance_actions_reverse_split_0_2_becomes_5_to_1() -> None:
    frame = _actions_frame({"2026-03-01": {"Stock Splits": 0.2}})

    actions, needs_manual, _notes = yfinance_actions(
        frame, ticker="BBCA", as_of=dt.date(2026, 3, 2)
    )

    assert needs_manual == []
    assert len(actions) == 1
    action = actions[0]
    assert action.action_type == "REVERSE_SPLIT"
    assert action.ratio_old_shares == 5
    assert action.ratio_new_shares == 1


def test_yfinance_actions_unclean_fractional_split_goes_to_needs_manual() -> None:
    frame = _actions_frame({"2026-03-01": {"Stock Splits": 1.23456789}})

    actions, needs_manual, _notes = yfinance_actions(
        frame, ticker="BBCA", as_of=dt.date(2026, 3, 2)
    )

    assert actions == []
    assert len(needs_manual) == 1
    assert needs_manual[0]["reason"] == "unresolvable_split_ratio"
    assert needs_manual[0]["factor"] == 1.23456789


def test_yfinance_actions_dividend_becomes_dividend_with_cash_amount() -> None:
    frame = _actions_frame({"2026-03-01": {"Dividends": 137.5}})

    actions, needs_manual, _notes = yfinance_actions(
        frame, ticker="BBCA", as_of=dt.date(2026, 3, 2)
    )

    assert needs_manual == []
    assert len(actions) == 1
    action = actions[0]
    assert action.action_type == "DIVIDEND"
    assert action.cash_amount == Decimal("137.5")
    assert action.ratio_old_shares is None
    assert action.ratio_new_shares is None


def test_yfinance_actions_empty_frame_returns_empty_frame_note() -> None:
    result = yfinance_actions(_empty_frame(), ticker="BBCA", as_of=dt.date(2026, 3, 2))

    assert result == ([], [], ["empty_frame"])


def test_rights_shaped_announcements_matches_case_insensitive_substring() -> None:
    rows = [
        _announcement_row(title="Pengumuman hmetd Perseroan"),
        _announcement_row(title="Laporan Keuangan Triwulanan"),
        _announcement_row(title="Rights Issue Notice"),
    ]

    matched = rights_shaped_announcements(rows)

    assert len(matched) == 2
    assert {row["title"] for row in matched} == {
        "Pengumuman hmetd Perseroan",
        "Rights Issue Notice",
    }


def test_rights_shaped_announcements_no_match_returns_empty() -> None:
    rows = [_announcement_row(title="Laporan Keuangan Triwulanan", category="Financial Report")]

    assert rights_shaped_announcements(rows) == []


def test_rights_shaped_announcements_excludes_pmthmetd_capital_raise_without_rights() -> None:
    """Regression: PMTHMETD ("Penambahan Modal TANPA Hak Memesan Efek Terlebih Dahulu") is a
    capital raise WITHOUT pre-emptive rights -- the opposite event from a rights issue -- but
    "hmetd" is a literal substring of "pmthmetd", so RIGHTS_MARKERS alone false-positives on
    it. Live-verified in scripts/capture_phase3_fixtures.py (609bf82); this mirrors that fix
    for engine/etl/corporate_actions.py, which never inherited it."""
    rows = [
        _announcement_row(title="Pelaksanaan PMTHMETD Perseroan"),
        _announcement_row(title="Penambahan Modal Tanpa HMETD"),
        _announcement_row(title="Rencana Tanpa Hak Memesan Efek Terlebih Dahulu"),
        _announcement_row(title="Pengumuman HMETD Perseroan"),
    ]

    matched = rights_shaped_announcements(rows)

    assert {row["title"] for row in matched} == {"Pengumuman HMETD Perseroan"}


def test_cross_check_unmatched_when_no_yf_action_nearby() -> None:
    ann_row = _announcement_row(published_at=dt.datetime(2026, 3, 10, tzinfo=dt.UTC))

    unmatched = cross_check([], [ann_row], window_days=30)

    assert unmatched == [ann_row]


def test_cross_check_matched_when_compatible_split_within_window() -> None:
    ann_row = _announcement_row(published_at=dt.datetime(2026, 3, 10, tzinfo=dt.UTC))
    split = CorporateActionAdapter.validate_python(
        {
            "schema_version": 1,
            "ticker": "BBRI",
            "action_type": "SPLIT",
            "ex_date": dt.date(2026, 3, 15),
            "ratio_old_shares": 1,
            "ratio_new_shares": 5,
            "ratio_confidence": "high",
            "evidence": "x",
            "source": "YFINANCE",
            "as_of": dt.date(2026, 3, 16),
        }
    )

    unmatched = cross_check([split], [ann_row], window_days=30)

    assert unmatched == []


def test_cross_check_dividend_does_not_cover_rights_issue() -> None:
    ann_row = _announcement_row(published_at=dt.datetime(2026, 3, 10, tzinfo=dt.UTC))
    dividend = CorporateActionAdapter.validate_python(
        {
            "schema_version": 1,
            "ticker": "BBRI",
            "action_type": "DIVIDEND",
            "ex_date": dt.date(2026, 3, 11),
            "cash_amount": Decimal("100"),
            "source": "YFINANCE",
            "as_of": dt.date(2026, 3, 16),
        }
    )

    unmatched = cross_check([dividend], [ann_row], window_days=30)

    assert unmatched == [ann_row]


# ---------------------------------------------------------------------------
# Task 2: run_for_ticker / backfill / main
# ---------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def _isolated_pending_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "pending_corporate_actions.jsonl"
    monkeypatch.setattr(ca, "PENDING_MANUAL_PATH", path)
    return path


def test_resolvable_rights_announcement_queues_pending_with_resolved_ratio(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Phase 4 / DATA-07: RIGHTS now requires `subscription_price`, which `ca_ratio.py` never
    extracts. Even a confidently-resolved ratio can no longer be auto-written -- it is queued
    for `scripts/manual_ca_entry.py` with the resolved ratio carried along as a hint."""
    monkeypatch.setattr(ca, "YF_FETCHER", lambda ticker, *, start, end: _empty_frame())
    monkeypatch.setattr(
        ca, "_download_attachment", lambda fetcher, url, **kwargs: tmp_path / "evidence.pdf"
    )
    monkeypatch.setattr(ca, "extract_pdf_text", lambda path: RESOLVABLE_RIGHTS_TEXT)

    ann_row = _announcement_row(published_at=dt.datetime(2026, 3, 10, tzinfo=dt.UTC))
    conn, fake = _fake(announcement_rows=[ann_row])

    outcome = run_for_ticker(
        conn,
        cast("Any", object()),
        ticker="BBRI",
        start=dt.date(2026, 3, 1),
        end=dt.date(2026, 3, 31),
        as_of=dt.date(2026, 4, 1),
        raw_dir=tmp_path,
    )

    assert outcome.announcement_actions_written == 0
    assert outcome.pending_manual_queued == 1
    assert fake.upsert_batches == []

    lines = ca.PENDING_MANUAL_PATH.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1
    entry = json.loads(lines[0])
    assert entry["kind"] == "rights_announcement"
    assert entry["resolved_ratio"]["old_shares"] == 5
    assert entry["resolved_ratio"]["new_shares"] == 1
    assert entry["resolved_ratio"]["confidence"] == "high"
    assert "subscription_price" in entry["reason"]


def test_unresolvable_rights_announcement_writes_zero_actions_and_queues_one_pending_line(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(ca, "YF_FETCHER", lambda ticker, *, start, end: _empty_frame())
    monkeypatch.setattr(
        ca, "_download_attachment", lambda fetcher, url, **kwargs: tmp_path / "evidence.pdf"
    )
    ambiguous_text = AMBIGUOUS_FIXTURE.read_text(encoding="utf-8")
    monkeypatch.setattr(ca, "extract_pdf_text", lambda path: ambiguous_text)

    ann_row = _announcement_row(published_at=dt.datetime(2026, 3, 10, tzinfo=dt.UTC))
    conn, fake = _fake(announcement_rows=[ann_row])

    outcome = run_for_ticker(
        conn,
        cast("Any", object()),
        ticker="BBRI",
        start=dt.date(2026, 3, 1),
        end=dt.date(2026, 3, 31),
        as_of=dt.date(2026, 4, 1),
        raw_dir=tmp_path,
    )

    assert outcome.announcement_actions_written == 0
    assert outcome.rows_written == 0
    assert fake.upsert_batches == []
    assert outcome.pending_manual_queued == 1

    pending_path = ca.PENDING_MANUAL_PATH
    lines = pending_path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1
    entry = json.loads(lines[0])
    assert entry["kind"] == "rights_announcement"
    assert len(entry["candidates"]) == 2  # the fixture's two disagreeing narrative matches


def test_rights_announcement_matched_by_yfinance_split_is_not_reprocessed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[str] = []
    monkeypatch.setattr(
        ca,
        "_download_attachment",
        lambda fetcher, url, **kwargs: calls.append(url) or None,  # type: ignore[func-returns-value]
    )
    frame = _actions_frame({"2026-03-12": {"Stock Splits": 5.0}})
    monkeypatch.setattr(ca, "YF_FETCHER", lambda ticker, *, start, end: frame)

    ann_row = _announcement_row(published_at=dt.datetime(2026, 3, 10, tzinfo=dt.UTC))
    conn, fake = _fake(announcement_rows=[ann_row])

    outcome = run_for_ticker(
        conn,
        cast("Any", object()),
        ticker="BBRI",
        start=dt.date(2026, 3, 1),
        end=dt.date(2026, 3, 31),
        as_of=dt.date(2026, 4, 1),
        raw_dir=tmp_path,
    )

    assert calls == []  # never touched -- the SPLIT within the window already covers it
    assert outcome.announcement_actions_written == 0
    assert outcome.pending_manual_queued == 0
    assert outcome.yf_actions_written == 1  # the SPLIT itself is still written


def test_window_before_retention_floor_records_pre_retention_partial_and_prints_feed_gap(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(ca, "YF_FETCHER", lambda ticker, *, start, end: _empty_frame())
    conn, _fake_conn = _fake(announcement_rows=[])

    outcome = run_for_ticker(
        conn,
        cast("Any", object()),
        ticker="BBRI",
        start=dt.date(2021, 8, 1),
        end=dt.date(2021, 12, 31),
        as_of=dt.date(2026, 4, 1),
        raw_dir=tmp_path,
    )

    assert outcome.status == "PARTIAL"
    assert outcome.detail is not None
    assert outcome.detail["pre_retention_window"] is True
    captured = capsys.readouterr()
    assert "FEED GAP: corporate actions for BBRI before 2023-07-01" in captured.out
    assert dt.date(2021, 8, 1) < RETENTION_FLOOR


def test_upserts_use_conflict_id(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    frame = _actions_frame({"2026-03-01": {"Stock Splits": 5.0}})
    monkeypatch.setattr(ca, "YF_FETCHER", lambda ticker, *, start, end: frame)
    conn, fake = _fake(announcement_rows=[])

    run_for_ticker(
        conn,
        cast("Any", object()),
        ticker="BBCA",
        start=dt.date(2026, 3, 1),
        end=dt.date(2026, 3, 31),
        as_of=dt.date(2026, 4, 1),
        raw_dir=tmp_path,
    )

    assert len(fake.upsert_batches) == 1
    sql, rows = fake.upsert_batches[0]
    assert "ON CONFLICT (id)" in sql
    assert len(rows) == 1
    assert set(rows[0].keys()) == set(CA_COLUMNS)


def test_needs_manual_split_factor_is_queued_not_written(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    frame = _actions_frame({"2026-03-01": {"Stock Splits": 1.23456789}})
    monkeypatch.setattr(ca, "YF_FETCHER", lambda ticker, *, start, end: frame)
    conn, fake = _fake(announcement_rows=[])

    outcome = run_for_ticker(
        conn,
        cast("Any", object()),
        ticker="BBCA",
        start=dt.date(2026, 3, 1),
        end=dt.date(2026, 3, 31),
        as_of=dt.date(2026, 4, 1),
        raw_dir=tmp_path,
    )

    assert fake.upsert_batches == []
    assert outcome.yf_actions_written == 0
    assert outcome.needs_manual_splits == 1
    assert outcome.pending_manual_queued == 1

    lines = ca.PENDING_MANUAL_PATH.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1
    entry = json.loads(lines[0])
    assert entry["kind"] == "split_factor"


def test_already_ok_run_key_performs_zero_yfinance_calls_and_zero_fetches(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    start = dt.date(2026, 3, 1)
    end = dt.date(2026, 3, 31)
    run_key = f"BBCA:{start.isoformat()}..{end.isoformat()}"
    conn, fake = _fake(existing_ok_keys={("corporate_actions", run_key)})

    yf_calls: list[str] = []
    monkeypatch.setattr(
        ca,
        "YF_FETCHER",
        lambda ticker, *, start, end: (yf_calls.append(ticker) or _empty_frame()),  # type: ignore[func-returns-value]
    )

    outcome = run_for_ticker(
        conn,
        cast("Any", object()),
        ticker="BBCA",
        start=start,
        end=end,
        as_of=dt.date(2026, 4, 1),
        raw_dir=tmp_path,
    )

    assert outcome.skipped is True
    assert yf_calls == []
    assert fake.upsert_batches == []


def test_no_pdf_written_outside_raw_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ca, "YF_FETCHER", lambda ticker, *, start, end: _empty_frame())
    ann_row = _announcement_row(published_at=dt.datetime(2026, 3, 10, tzinfo=dt.UTC))
    conn, _fake_conn = _fake(announcement_rows=[ann_row])
    fetcher = _scripted_fetcher(
        [FakeCurlResponse(status_code=200, headers={}, content=b"%PDF-1.4 not a real pdf")]
    )

    run_for_ticker(
        conn,
        fetcher,
        ticker="BBRI",
        start=dt.date(2026, 3, 1),
        end=dt.date(2026, 3, 31),
        as_of=dt.date(2026, 4, 1),
        raw_dir=tmp_path,
    )

    downloaded = list(tmp_path.glob("ca_*.pdf"))
    assert len(downloaded) == 1
    for guarded in (REPO_ROOT / "engine", REPO_ROOT / "scripts", REPO_ROOT / "ledger"):
        if guarded.exists():
            assert not list(guarded.rglob("*.pdf"))


def test_download_attachment_rejects_oversized_content_length(tmp_path: Path) -> None:
    fetcher = _scripted_fetcher(
        [
            FakeCurlResponse(
                status_code=200,
                headers={"content-length": str(ca.MAX_ATTACHMENT_BYTES + 1)},
                content=b"x",
            )
        ]
    )

    result = ca._download_attachment(fetcher, "/StaticData/x.pdf", raw_dir=tmp_path, ann_id="a1")

    assert result is None
    assert list(tmp_path.glob("*.pdf")) == []


def test_backfill_paces_between_tickers(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ca, "YF_FETCHER", lambda ticker, *, start, end: _empty_frame())
    pace_calls: list[float] = []
    conn, _fake_conn = _fake(announcement_rows=[])

    outcomes = backfill(
        conn,
        cast("Any", object()),
        tickers=["BBCA", "BBRI"],
        start=dt.date(2026, 3, 1),
        end=dt.date(2026, 3, 31),
        as_of=dt.date(2026, 4, 1),
        raw_dir=tmp_path,
        sleep=lambda seconds: pace_calls.append(seconds),
    )

    assert [o.ticker for o in outcomes] == ["BBCA", "BBRI"]
    assert len(pace_calls) == 1  # paced between the two tickers, not before the first


def test_main_help_exits_0(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc_info:
        main(["prog", "--help"])

    assert exc_info.value.code == 0


def test_run_outcome_is_dataclass_with_expected_fields() -> None:
    outcome = RunOutcome(ticker="BBCA", run_key="k", status="OK", rows_written=0)
    assert outcome.pending_manual_queued == 0
    assert outcome.needs_manual_splits == 0


def test_corporate_action_import_sanity() -> None:
    # Sanity: CorporateAction is importable and usable from this test module (guards against
    # an accidental circular import between corporate_actions.py and its schema).
    action = CorporateActionAdapter.validate_python(
        {
            "schema_version": 1,
            "ticker": "BBCA",
            "action_type": "DIVIDEND",
            "ex_date": dt.date(2026, 1, 1),
            "cash_amount": Decimal("10"),
            "source": "MANUAL",
            "as_of": dt.date(2026, 1, 2),
        }
    )
    assert isinstance(action, CorporateAction)


# ---------------------------------------------------------------------------
# Task 3 (04-03): import_manual_ledger -- git-authoritative JSONL -> Postgres
# ---------------------------------------------------------------------------

_LEDGER_LINES = (
    '{"schema_version":1,"ticker":"BBRI","action_type":"RIGHTS","ex_date":"2021-09-08",'
    '"cum_date":null,"record_date":null,"payment_date":null,"ratio_old_shares":5523,'
    '"ratio_new_shares":1271,"cash_amount":null,"subscription_price":"3400",'
    '"ratio_confidence":"manual","evidence":"BBRI test fixture row","source":"MANUAL",'
    '"as_of":"2026-08-17"}',
    '{"schema_version":1,"ticker":"PANI","action_type":"RIGHTS","ex_date":"2022-08-09",'
    '"cum_date":null,"record_date":null,"payment_date":null,"ratio_old_shares":1,'
    '"ratio_new_shares":32,"cash_amount":null,"subscription_price":"500",'
    '"ratio_confidence":"manual","evidence":"PANI test fixture row","source":"MANUAL",'
    '"as_of":"2026-08-17"}',
)


def _write_ledger(path: Path, lines: Sequence[str] = _LEDGER_LINES) -> Path:
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    return path


def test_import_manual_ledger_writes_no_ad_hoc_sql() -> None:
    import inspect

    source = inspect.getsource(import_manual_ledger)
    assert "INSERT INTO" not in source
    assert "UPDATE corporate_actions" not in source


def test_import_manual_ledger_missing_file_raises(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        import_manual_ledger(cast("Any", object()), path=tmp_path / "does_not_exist.jsonl")


def test_import_manual_ledger_malformed_line_names_line_number(tmp_path: Path) -> None:
    bad_line = (
        '{"schema_version":1,"ticker":"BBRI","action_type":"RIGHTS","ex_date":"2021-09-08",'
        '"cum_date":null,"record_date":null,"payment_date":null,"ratio_old_shares":5523,'
        '"ratio_new_shares":1271,"cash_amount":null,"ratio_confidence":"manual",'
        '"evidence":"missing subscription_price","source":"MANUAL","as_of":"2026-08-17"}'
    )
    path = _write_ledger(tmp_path / "ledger.jsonl", (_LEDGER_LINES[0], bad_line))

    with pytest.raises(ValueError, match=r"subscription_price") as exc_info:
        import_manual_ledger(cast("Any", object()), path=path)
    assert ":2:" in str(exc_info.value)


@pytest.mark.integration
def test_import_manual_ledger_writes_two_rows(pg_conn, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    path = _write_ledger(tmp_path / "ledger.jsonl")

    written = import_manual_ledger(pg_conn, path=path)

    assert written == 2
    with pg_conn.cursor(row_factory=psycopg.rows.dict_row) as cur:
        cur.execute("SELECT count(*) AS n FROM corporate_actions")
        assert cur.fetchone()["n"] == 2


@pytest.mark.integration
def test_import_manual_ledger_is_idempotent(pg_conn, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    path = _write_ledger(tmp_path / "ledger.jsonl")

    import_manual_ledger(pg_conn, path=path)
    second_written = import_manual_ledger(pg_conn, path=path)

    assert second_written == 2
    with pg_conn.cursor(row_factory=psycopg.rows.dict_row) as cur:
        cur.execute("SELECT count(*) AS n FROM corporate_actions")
        assert cur.fetchone()["n"] == 2


@pytest.mark.integration
def test_import_manual_ledger_rows_round_trip_source_and_confidence(  # type: ignore[no-untyped-def]
    pg_conn, tmp_path: Path
) -> None:
    path = _write_ledger(tmp_path / "ledger.jsonl")

    import_manual_ledger(pg_conn, path=path)

    with pg_conn.cursor(row_factory=psycopg.rows.dict_row) as cur:
        cur.execute(
            "SELECT ticker, source, ratio_confidence FROM corporate_actions ORDER BY ticker"
        )
        rows = cur.fetchall()
    assert [r["ticker"] for r in rows] == ["BBRI", "PANI"]
    for r in rows:
        assert r["source"] == "MANUAL"
        assert r["ratio_confidence"] == "manual"


@pytest.mark.integration
def test_import_manual_ledger_bbri_and_pani_subscription_price_and_ratio(  # type: ignore[no-untyped-def]
    pg_conn, tmp_path: Path
) -> None:
    path = _write_ledger(tmp_path / "ledger.jsonl")

    import_manual_ledger(pg_conn, path=path)

    with pg_conn.cursor(row_factory=psycopg.rows.dict_row) as cur:
        cur.execute(
            "SELECT ticker, ratio_old_shares, ratio_new_shares, subscription_price "
            "FROM corporate_actions ORDER BY ticker"
        )
        by_ticker = {r["ticker"]: r for r in cur.fetchall()}

    assert by_ticker["BBRI"]["ratio_old_shares"] == 5523
    assert by_ticker["BBRI"]["ratio_new_shares"] == 1271
    assert by_ticker["BBRI"]["subscription_price"] == Decimal("3400.0000")

    assert by_ticker["PANI"]["ratio_old_shares"] == 1
    assert by_ticker["PANI"]["ratio_new_shares"] == 32
    assert by_ticker["PANI"]["subscription_price"] == Decimal("500.0000")
