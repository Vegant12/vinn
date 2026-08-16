"""engine/tests/test_ownership_etl.py -- one test per <behavior> bullet in 03-09-PLAN.md,
plus the Task 2 offline scenario list.

Task 1 tests run against the REAL captured KSEI fixture where possible (skip-guarded, matching
engine/tests/test_remarks.py's convention). Task 2 tests use a real `HttpxFetcher` wired to a
`FakeClient` double (mirroring engine/tests/test_httpx_fetch.py) plus a `FakeOwnershipConn`
double that satisfies both engine.etl.run_log's `conn.execute(...)` calls and
engine.etl.db.upsert_many's `conn.cursor().executemany(...)` call -- so the whole
fetch -> parse -> upsert path is exercised with no network access and no live Postgres.
"""
from __future__ import annotations

import dataclasses
import datetime as dt
import io
import struct
import zipfile
from collections.abc import Mapping, Sequence
from decimal import Decimal
from pathlib import Path
from typing import Any, cast

import psycopg
import pytest

from engine.etl.ownership import (
    COL_FOREIGN_TOTAL,
    COL_LOCAL_TOTAL,
    ETL_SOURCE,
    EXPECTED_COLUMN_COUNT,
    KSEI_BASE_URL,
    KSEI_REFERER,
    MAX_MEMBER_BYTES,
    OwnershipRecord,
    ParseResult,
    _default_start_end,
    backfill,
    extract_single_txt,
    month_end_candidates,
    parse_balancepos,
    run_for_month,
)
from engine.ingest.httpx_fetch import HttpxFetcher

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "ksei_balancepos_sample.txt"


# ---------------------------------------------------------------------------
# Task 1: parse_balancepos / extract_single_txt
# ---------------------------------------------------------------------------


def test_default_start_end_spans_exactly_60_months_not_61() -> None:
    """Regression: subtracting 60 (not 59) before the divmod previously produced a 61-month
    window (today=2026-08-16 gave start=2021-08, end=2026-08 -- inclusive that's 61 months,
    one past the documented "60 months back through the current month"). Mirrors
    engine/etl/ihsg.py's already-correct `_shift_month(end, -(DEFAULT_BACKFILL_MONTHS - 1))`."""
    start, end = _default_start_end(dt.date(2026, 8, 16))

    assert end == "2026-08"
    assert start == "2021-09"
    start_year, start_month = (int(p) for p in start.split("-"))
    end_year, end_month = (int(p) for p in end.split("-"))
    month_count = (end_year - start_year) * 12 + (end_month - start_month) + 1
    assert month_count == 60


@pytest.mark.skipif(not FIXTURE.exists(), reason="real captured fixture not present")
def test_parses_real_fixture_into_one_record_per_data_line() -> None:
    text = FIXTURE.read_text(encoding="utf-8")
    result = parse_balancepos(text)

    data_lines = [
        line for line in text.splitlines()[1:] if line.strip()
    ]  # exclude header
    assert len(result.records) == len(data_lines)

    record = result.records[0]
    assert isinstance(record, OwnershipRecord)
    assert record.ticker
    assert isinstance(record.period, dt.date)
    assert isinstance(record.local_shares, int)
    assert isinstance(record.foreign_shares, int)
    assert isinstance(record.total_shares, int)
    assert len(record.breakdown) == 18


@pytest.mark.skipif(not FIXTURE.exists(), reason="real captured fixture not present")
def test_duplicate_total_columns_resolved_positionally() -> None:
    text = FIXTURE.read_text(encoding="utf-8")
    result = parse_balancepos(text)

    bbca = next(r for r in result.records if r.ticker == "BBCA")
    # Real BBCA row: column 14 (local Total) = 16303936654, column 24 (foreign Total) =
    # 36149754466 -- distinctly different, so a name-keyed (non-positional) parser that
    # collided the two identically-named "Total" columns would produce the wrong value here.
    assert bbca.local_shares == 16303936654
    assert bbca.foreign_shares == 36149754466
    assert bbca.local_shares != bbca.foreign_shares
    assert bbca.total_shares == bbca.local_shares + bbca.foreign_shares


def _make_row(
    *,
    date: str = "30-JUN-2026",
    code: str = "TEST",
    local_values: Sequence[str] = ("1", "1", "1", "1", "1", "1", "1", "1", "1"),
    local_total: str = "9",
    foreign_values: Sequence[str] = ("2", "2", "2", "2", "2", "2", "2", "2", "2"),
    foreign_total: str = "18",
) -> str:
    fields = [date, code, "EQUITY", "1", "100", *local_values, local_total, *foreign_values]
    fields.append(foreign_total)
    assert len(fields) == EXPECTED_COLUMN_COUNT
    return "|".join(fields)


def test_total_shares_is_sum_of_local_and_foreign() -> None:
    header = "Date|Code|Type|Sec. Num|Price|" + "x" * 5
    text = header + "\n" + _make_row()
    result = parse_balancepos(text)
    assert len(result.records) == 1
    record = result.records[0]
    assert record.total_shares == record.local_shares + record.foreign_shares
    assert record.total_mismatch is False


def test_mismatched_declared_total_is_flagged_never_silently_corrected() -> None:
    header = "Date|Code|Type|Sec. Num|Price|" + "x" * 5
    # Local category values sum to 9, but the declared local Total column says 500 --
    # a real-world inconsistency the parser must surface, not silently fix.
    bad_row = _make_row(local_total="500")
    text = header + "\n" + bad_row
    result = parse_balancepos(text)

    assert len(result.records) == 1
    record = result.records[0]
    assert record.total_mismatch is True
    # Never silently corrected: local_shares still reflects the file's OWN declared total.
    assert record.local_shares == 500


def test_local_and_foreign_pct_are_four_decimal_places() -> None:
    text = "Date|Code|Type|Sec. Num|Price|xxxxx\n" + _make_row()
    record = parse_balancepos(text).records[0]
    assert record.local_pct == Decimal("33.3333")
    assert record.foreign_pct == Decimal("66.6667")


def test_pct_is_none_not_zero_when_total_shares_is_zero() -> None:
    text = "Date|Code|Type|Sec. Num|Price|xxxxx\n" + _make_row(
        local_values=("0",) * 9,
        local_total="0",
        foreign_values=("0",) * 9,
        foreign_total="0",
    )
    record = parse_balancepos(text).records[0]
    assert record.local_pct is None
    assert record.foreign_pct is None
    assert record.total_shares == 0


def test_blank_line_repeated_header_and_wrong_column_count_are_skipped_not_raised() -> None:
    header = "Date|Code|Type|Sec. Num|Price|" + "x" * 5
    text = "\n".join(
        [
            header,
            "",  # blank line
            header,  # repeated header
            "30-JUN-2026|TOOFEW|EQUITY",  # wrong column count
            _make_row(code="GOOD"),
        ]
    )

    result = parse_balancepos(text)

    assert len(result.records) == 1
    assert result.records[0].ticker == "GOOD"
    reasons = [reason for _, reason in result.skipped]
    assert any(r == "header_line" for r in reasons)
    assert any(r == "blank_line" for r in reasons)
    assert any(r.startswith("wrong_column_count") for r in reasons)


def test_thousands_separators_and_whitespace_parse_correctly() -> None:
    header = "Date|Code|Type|Sec. Num|Price|" + "x" * 5
    row = _make_row(
        local_values=("1,000", " 2000 ", "3,000", "4000", "5000", "6000", "7000", "8000", "9000"),
        local_total=" 45,000 ",
        foreign_values=("1000",) * 9,
        foreign_total="9000",
    )
    result = parse_balancepos(header + "\n" + row)
    assert len(result.records) == 1
    assert result.records[0].local_shares == 45000


def test_parse_balancepos_empty_string_returns_no_records() -> None:
    result = parse_balancepos("")
    assert result == ParseResult(records=(), skipped=())


def _build_zip(members: Mapping[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for name, payload in members.items():
            zf.writestr(name, payload)
    return buf.getvalue()


@pytest.mark.skipif(not FIXTURE.exists(), reason="real captured fixture not present")
def test_extract_single_txt_returns_the_one_member_text() -> None:
    fixture_text = FIXTURE.read_text(encoding="utf-8")
    archive = _build_zip({"Balancepos20260630.txt": fixture_text.encode("utf-8")})
    extracted = extract_single_txt(archive)
    assert extracted == fixture_text


def test_extract_rejects_zip_slip() -> None:
    archive = _build_zip({"../escape.txt": b"data"})
    with pytest.raises(ValueError, match="unsafe path"):
        extract_single_txt(archive)


def _patch_central_directory_size(archive: bytes, member_name: str, fake_size: int) -> bytes:
    """Overwrite the uncompressed-size field in a zip's CENTRAL DIRECTORY record for
    `member_name`, without touching the local file header or the actual member bytes -- used
    to test extract_single_txt's zip-bomb guard, which must trust `ZipInfo.file_size` (read
    from the central directory) BEFORE any read/decompression, per its own docstring."""
    name_bytes = member_name.encode("utf-8")
    marker = b"PK\x01\x02"
    search_from = 0
    while True:
        idx = archive.index(marker, search_from)
        name_len = struct.unpack_from("<H", archive, idx + 28)[0]
        candidate_name = archive[idx + 46 : idx + 46 + name_len]
        if candidate_name == name_bytes:
            patched = bytearray(archive)
            struct.pack_into("<I", patched, idx + 24, fake_size)
            return bytes(patched)
        search_from = idx + 4


def test_extract_rejects_oversized_member() -> None:
    archive = _build_zip({"Balancepos20260630.txt": b"small payload"})
    # Declare an oversized uncompressed size in the central directory without actually
    # writing that much data -- the guard must check ZipInfo.file_size BEFORE any read.
    archive = _patch_central_directory_size(
        archive, "Balancepos20260630.txt", MAX_MEMBER_BYTES + 1
    )
    with pytest.raises(ValueError, match="oversized"):
        extract_single_txt(archive)


def test_extract_rejects_multi_member() -> None:
    archive = _build_zip(
        {"Balancepos20260630.txt": b"a", "Balancepos20260731.txt": b"b"}
    )
    with pytest.raises(ValueError) as exc_info:
        extract_single_txt(archive)
    message = str(exc_info.value)
    assert "Balancepos20260630.txt" in message
    assert "Balancepos20260731.txt" in message


def test_month_end_candidates_are_newest_first_calendar_probe() -> None:
    candidates = month_end_candidates(2026, 6)
    assert candidates[0] == dt.date(2026, 6, 30)
    assert candidates == [
        dt.date(2026, 6, 30),
        dt.date(2026, 6, 29),
        dt.date(2026, 6, 28),
        dt.date(2026, 6, 27),
        dt.date(2026, 6, 26),
    ]


def test_month_end_candidates_handles_december_year_rollover() -> None:
    candidates = month_end_candidates(2026, 12)
    assert candidates[0] == dt.date(2026, 12, 31)


def test_column_indices_point_at_the_two_total_columns() -> None:
    # Sanity-lock the fixed positional indices this module's parsing depends on -- a change
    # here without an accompanying header-shape review would silently corrupt every parse.
    assert COL_LOCAL_TOTAL == 14
    assert COL_FOREIGN_TOTAL == 24


# ---------------------------------------------------------------------------
# Task 2: run_for_month / backfill -- offline, fake fetcher + fake conn
# ---------------------------------------------------------------------------


@dataclasses.dataclass
class FakeResponse:
    status_code: int = 200
    headers: Mapping[str, str] = dataclasses.field(default_factory=dict)
    text: str = ""
    content: bytes = b""


@dataclasses.dataclass
class _Call:
    url: str


class FakeClient:
    def __init__(self, responses: list[FakeResponse]) -> None:
        self.calls: list[_Call] = []
        self._responses = list(responses)

    def get(
        self, url: str, *, headers: dict[str, str] | None = None, timeout: int = 0
    ) -> FakeResponse:
        self.calls.append(_Call(url=url))
        if self._responses:
            return self._responses.pop(0)
        return FakeResponse(status_code=404)


def _fetcher(responses: list[FakeResponse]) -> tuple[HttpxFetcher, FakeClient]:
    fake = FakeClient(responses)
    return HttpxFetcher(base_url=KSEI_BASE_URL, client_factory=lambda: fake), fake


class _FakeCursorResult:
    def __init__(self, result: tuple[int] | None) -> None:
        self._result = result

    def fetchone(self) -> tuple[int] | None:
        return self._result


class _FakeUpsertCursor:
    def __init__(self, sink: list[tuple[str, list[Mapping[str, object]]]]) -> None:
        self._sink = sink

    def __enter__(self) -> _FakeUpsertCursor:
        return self

    def __exit__(self, *exc_info: object) -> None:
        return None

    def executemany(self, sql: str, params_seq: Sequence[Mapping[str, object]]) -> None:
        self._sink.append((sql, list(params_seq)))


class FakeOwnershipConn:
    """Satisfies both run_log.py's `conn.execute(...).fetchone()` calls and
    db.upsert_many's `conn.cursor().executemany(...)` call, so `run_for_month` -- which uses
    both modules -- can be tested fully offline."""

    def __init__(self) -> None:
        self.run_log_rows: dict[tuple[str, str], dict[str, object]] = {}
        self.upserts: list[tuple[str, list[Mapping[str, object]]]] = []

    def execute(self, sql: str, params: Mapping[str, object] | None = None) -> _FakeCursorResult:
        params = params or {}
        if sql.startswith("SELECT 1 FROM etl_run_log"):
            key = (cast(str, params["source"]), cast(str, params["run_key"]))
            row = self.run_log_rows.get(key)
            found = row is not None and row.get("status") == "OK"
            return _FakeCursorResult((1,) if found else None)
        if sql.startswith("INSERT INTO etl_run_log"):
            key = (cast(str, params["source"]), cast(str, params["run_key"]))
            self.run_log_rows[key] = {"status": "FAILED"}
            return _FakeCursorResult(None)
        if sql.startswith("UPDATE etl_run_log"):
            key = (cast(str, params["source"]), cast(str, params["run_key"]))
            self.run_log_rows.setdefault(key, {})
            self.run_log_rows[key]["status"] = params["status"]
            self.run_log_rows[key]["rows_written"] = params["rows_written"]
            return _FakeCursorResult(None)
        raise AssertionError(f"unexpected SQL in FakeOwnershipConn: {sql}")

    def cursor(self) -> _FakeUpsertCursor:
        return _FakeUpsertCursor(self.upserts)


def _fake_conn() -> tuple[psycopg.Connection[Any], FakeOwnershipConn]:
    conn = FakeOwnershipConn()
    return cast("psycopg.Connection[Any]", conn), conn


AS_OF = dt.date(2026, 8, 14)
TICKERS = ["BBCA", "BBRI", "ZZZZ"]  # ZZZZ intentionally absent from the fixture


def _zip_bytes() -> bytes:
    text = FIXTURE.read_text(encoding="utf-8")
    return _build_zip({"Balancepos20260630.txt": text.encode("utf-8")})


@pytest.mark.skipif(not FIXTURE.exists(), reason="real captured fixture not present")
def test_successful_month_upserts_one_row_per_tracked_ticker_present(tmp_path: Path) -> None:
    conn, fake_conn = _fake_conn()
    fetcher, fake_client = _fetcher([FakeResponse(status_code=200, content=_zip_bytes())])

    outcome = run_for_month(
        conn, fetcher, 2026, 6, tickers=TICKERS, as_of=AS_OF, raw_dir=tmp_path
    )

    assert outcome.status == "PARTIAL"  # ZZZZ is missing from the file
    assert len(fake_conn.upserts) == 1
    sql, rows = fake_conn.upserts[0]
    assert "ownership" in sql
    assert "ON CONFLICT (ticker, period)" in sql
    tickers_written = {row["ticker"] for row in rows}
    assert tickers_written == {"BBCA", "BBRI"}


@pytest.mark.skipif(not FIXTURE.exists(), reason="real captured fixture not present")
def test_period_stored_as_resolved_month_end_date(tmp_path: Path) -> None:
    conn, fake_conn = _fake_conn()
    fetcher, _ = _fetcher([FakeResponse(status_code=200, content=_zip_bytes())])

    run_for_month(conn, fetcher, 2026, 6, tickers=TICKERS, as_of=AS_OF, raw_dir=tmp_path)

    _, rows = fake_conn.upserts[0]
    periods = {row["period"] for row in rows}
    assert periods == {dt.date(2026, 6, 30)}
    for period in periods:
        assert isinstance(period, dt.date)
        assert period.day != 1


@pytest.mark.skipif(not FIXTURE.exists(), reason="real captured fixture not present")
def test_404_on_month_end_then_success_on_month_end_minus_one(tmp_path: Path) -> None:
    conn, _ = _fake_conn()
    fetcher, fake_client = _fetcher(
        [FakeResponse(status_code=404), FakeResponse(status_code=200, content=_zip_bytes())]
    )

    outcome = run_for_month(
        conn, fetcher, 2026, 6, tickers=TICKERS, as_of=AS_OF, raw_dir=tmp_path
    )

    assert len(fake_client.calls) == 2
    assert outcome.status in ("OK", "PARTIAL")
    assert outcome.detail["tried"] == ["2026-06-30", "2026-06-29"]


def test_all_candidates_404_is_partial_no_file_for_month(tmp_path: Path) -> None:
    conn, fake_conn = _fake_conn()
    fetcher, fake_client = _fetcher([FakeResponse(status_code=404) for _ in range(5)])

    outcome = run_for_month(
        conn, fetcher, 2026, 6, tickers=TICKERS, as_of=AS_OF, raw_dir=tmp_path
    )

    assert outcome.status == "PARTIAL"
    assert outcome.detail["reason"] == "no_file_for_month"
    tried = cast("list[str]", outcome.detail["tried"])
    assert len(tried) == 5
    assert len(fake_conn.upserts) == 0


def test_non_404_staledata_stops_after_one_attempt(tmp_path: Path) -> None:
    conn, _ = _fake_conn()
    fetcher, fake_client = _fetcher([FakeResponse(status_code=500)])

    outcome = run_for_month(
        conn, fetcher, 2026, 6, tickers=TICKERS, as_of=AS_OF, raw_dir=tmp_path
    )

    assert outcome.status == "STALE"
    assert len(fake_client.calls) == 1


@pytest.mark.skipif(not FIXTURE.exists(), reason="real captured fixture not present")
def test_missing_tracked_ticker_recorded_not_written_as_zero(tmp_path: Path) -> None:
    conn, fake_conn = _fake_conn()
    fetcher, _ = _fetcher([FakeResponse(status_code=200, content=_zip_bytes())])

    outcome = run_for_month(
        conn, fetcher, 2026, 6, tickers=TICKERS, as_of=AS_OF, raw_dir=tmp_path
    )

    assert outcome.detail["missing_tickers"] == ["ZZZZ"]
    _, rows = fake_conn.upserts[0]
    assert "ZZZZ" not in {row["ticker"] for row in rows}


def test_run_for_month_on_already_ok_key_performs_zero_fetches(tmp_path: Path) -> None:
    conn, fake_conn = _fake_conn()
    fake_conn.run_log_rows[(ETL_SOURCE, "2026-06")] = {"status": "OK"}
    fetcher, fake_client = _fetcher([FakeResponse(status_code=200, content=b"unused")])

    outcome = run_for_month(
        conn, fetcher, 2026, 6, tickers=TICKERS, as_of=AS_OF, raw_dir=tmp_path
    )

    assert fake_client.calls == []
    assert outcome.status == "OK"
    assert outcome.detail == {"skipped": True}
    assert fake_conn.upserts == []


@pytest.mark.skipif(not FIXTURE.exists(), reason="real captured fixture not present")
def test_downloaded_archive_written_under_raw_dir_only(tmp_path: Path) -> None:
    conn, _ = _fake_conn()
    fetcher, _ = _fetcher([FakeResponse(status_code=200, content=_zip_bytes())])

    run_for_month(conn, fetcher, 2026, 6, tickers=TICKERS, as_of=AS_OF, raw_dir=tmp_path)

    archives = list(tmp_path.glob("*.zip"))
    assert len(archives) == 1
    assert archives[0].parent == tmp_path
    assert archives[0].is_relative_to(tmp_path)


@pytest.mark.skipif(not FIXTURE.exists(), reason="real captured fixture not present")
def test_backfill_walks_month_range_and_paces_between_requests(tmp_path: Path) -> None:
    conn, fake_conn = _fake_conn()
    fetcher, fake_client = _fetcher(
        [
            FakeResponse(status_code=200, content=_zip_bytes()),
            FakeResponse(status_code=200, content=_zip_bytes()),
        ]
    )
    sleeps: list[float] = []

    outcomes = backfill(
        conn,
        fetcher,
        start_year_month="2026-06",
        end_year_month="2026-07",
        tickers=TICKERS,
        as_of=AS_OF,
        raw_dir=tmp_path,
        sleep=sleeps.append,
    )

    assert [o.run_key for o in outcomes] == ["2026-06", "2026-07"]
    assert len(sleeps) == 2  # paced once per month, including the last
    assert len(fake_conn.upserts) == 2


def test_referer_page_is_the_ksei_index_page() -> None:
    assert KSEI_REFERER.startswith("/archive_download")
