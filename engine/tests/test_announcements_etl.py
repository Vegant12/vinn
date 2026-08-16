"""Tests for engine/etl/announcements.py -- DATA-14/DATA-16.

All offline. FakeConn is a combined double: `.execute()` records run_log's plain-SQL calls
(and answers the `already_done` SELECT from a pre-seeded set of OK keys), `.cursor()` records
db.upsert_many's executemany batches. ScriptedFetcher plays back a scripted sequence of
FetchResult values -- no network access, no real sleeps (pace() is monkeypatched via SLEEP).
"""
from __future__ import annotations

import datetime as dt
from collections.abc import Mapping, Sequence
from typing import Any, cast

import psycopg
import pytest

from engine.etl import announcements as ann
from engine.etl import db as etl_db
from engine.etl.announcements import (
    ANNOUNCEMENT_PATH,
    ANNOUNCEMENT_REFERER,
    PAGE_SIZE,
    RETENTION_FLOOR,
    announcement_id,
    backfill,
    fetch_window,
    main,
    run_for_window,
    to_announcement_rows,
)
from engine.ingest.result import FetchResult, Ok, StaleData, TextFetchResult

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


class FakeConn:
    def __init__(self, *, existing_ok_keys: set[tuple[str, str]] | None = None) -> None:
        self.execute_calls: list[tuple[str, object]] = []
        self.upsert_batches: list[tuple[str, list[Mapping[str, object]]]] = []
        self._existing_ok = existing_ok_keys or set()

    def execute(self, sql: str, params: object = None) -> FakeCursorResult:
        self.execute_calls.append((sql, params))
        if "SELECT 1 FROM etl_run_log" in sql and isinstance(params, Mapping):
            key = (params["source"], params["run_key"])
            if key in self._existing_ok:
                return FakeCursorResult((1,))
        return FakeCursorResult(None)

    def cursor(self) -> FakeUpsertCursor:
        return FakeUpsertCursor(self.upsert_batches)


def _fake(
    existing_ok_keys: set[tuple[str, str]] | None = None,
) -> tuple[psycopg.Connection[Any], FakeConn]:
    conn = FakeConn(existing_ok_keys=existing_ok_keys)
    return cast("psycopg.Connection[Any]", conn), conn


class ScriptedFetcher:
    def __init__(self, results: list[FetchResult]) -> None:
        self._results = list(results)
        self.calls: list[tuple[str, str]] = []

    def fetch_json(self, path: str, *, referer_page: str) -> FetchResult:
        self.calls.append((path, referer_page))
        return self._results.pop(0)

    def fetch_text(self, path: str, *, referer_page: str) -> TextFetchResult:
        raise AssertionError("not used")


def _reply(
    *,
    title: str = "Laporan Keuangan",
    date: str = "2026-08-01T00:00:00",
    ticker: str = "BBCA",
    category: str = "Keterbukaan Informasi",
    attachments: list[dict[str, object]] | None = None,
    no_pengumuman: str = "001/BEI/2026",
) -> dict[str, object]:
    """Matches the real GetAnnouncement Reply shape (confirmed live 2026-08-16): everything
    except `attachments` nests under `pengumuman`."""
    return {
        "pengumuman": {
            "NoPengumuman": no_pengumuman,
            "TglPengumuman": date,
            "JudulPengumuman": title,
            "JenisPengumuman": category,
            "Kode_Emiten": ticker,
        },
        "attachments": attachments if attachments is not None else [
            {"FullSavePath": "/Portals/0/StaticData/x.pdf"}
        ],
    }


def _page(replies: list[dict[str, object]], *, result_count: int | None = None) -> Ok:
    count = result_count if result_count is not None else len(replies)
    return Ok(data={"ResultCount": count, "Replies": replies})


NO_PACE_SLEEP = lambda seconds: None  # noqa: E731


@pytest.fixture(autouse=True)
def _no_real_sleep(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ann, "SLEEP", NO_PACE_SLEEP)


# ---------------------------------------------------------------------------
# Task 1: announcement_id / to_announcement_rows
# ---------------------------------------------------------------------------


def test_announcement_id_stable_across_calls() -> None:
    first = announcement_id("https://x/y.pdf", "Title")
    second = announcement_id("https://x/y.pdf", "Title")
    assert first == second


def test_announcement_id_ignores_whitespace_variation_in_title() -> None:
    assert announcement_id("https://x/y.pdf", "Title") == announcement_id(
        "https://x/y.pdf", "  Title  "
    )
    assert announcement_id("https://x/y.pdf", "A  B") == announcement_id("https://x/y.pdf", "A B")


def test_announcement_id_differs_for_different_urls() -> None:
    assert announcement_id("https://x/a.pdf", "Title") != announcement_id(
        "https://x/b.pdf", "Title"
    )


def test_to_announcement_rows_maps_fields() -> None:
    record = _reply()

    rows = to_announcement_rows(record, as_of=dt.date(2026, 8, 13))

    assert len(rows) == 1
    row = rows[0]
    assert row["ticker"] == "BBCA"
    assert row["title"] == "Laporan Keuangan"
    assert row["category"] == "Keterbukaan Informasi"
    assert row["attachments"] == ["/StaticData/x.pdf"]
    assert row["url"] == "/StaticData/x.pdf"
    assert row["source"] == ann.SOURCE
    assert row["as_of"] == dt.date(2026, 8, 13)
    published_at = row["published_at"]
    assert isinstance(published_at, dt.datetime)
    assert published_at.tzinfo == dt.UTC


def test_to_announcement_rows_no_attachments_produces_empty_list_not_null() -> None:
    record = _reply(attachments=[])

    rows = to_announcement_rows(record, as_of=dt.date(2026, 8, 13))

    assert rows[0]["attachments"] == []
    assert rows[0]["attachments"] is not None


def test_to_announcement_rows_multi_ticker_produces_one_row_per_code_with_colliding_ids() -> None:
    record = _reply(ticker="BBCA, BBRI")

    rows = to_announcement_rows(record, as_of=dt.date(2026, 8, 13))

    assert {row["ticker"] for row in rows} == {"BBCA", "BBRI"}
    assert len({row["id"] for row in rows}) == 1  # ids collide by design


def test_to_announcement_rows_missing_title_returns_empty_never_raises() -> None:
    record = _reply()
    del cast("dict[str, object]", record["pengumuman"])["JudulPengumuman"]

    assert to_announcement_rows(record, as_of=dt.date(2026, 8, 13)) == []


def test_to_announcement_rows_missing_date_returns_empty_never_raises() -> None:
    record = _reply()
    cast("dict[str, object]", record["pengumuman"])["TglPengumuman"] = "not-a-date"

    assert to_announcement_rows(record, as_of=dt.date(2026, 8, 13)) == []


def test_to_announcement_rows_missing_ticker_returns_empty() -> None:
    record = _reply()
    del cast("dict[str, object]", record["pengumuman"])["Kode_Emiten"]

    assert to_announcement_rows(record, as_of=dt.date(2026, 8, 13)) == []


def test_to_announcement_rows_missing_pengumuman_returns_empty_never_raises() -> None:
    record: dict[str, object] = {"attachments": []}

    assert to_announcement_rows(record, as_of=dt.date(2026, 8, 13)) == []


# ---------------------------------------------------------------------------
# Task 2: fetch_window / run_for_window / backfill / main
# ---------------------------------------------------------------------------


def test_fetch_window_builds_correct_query() -> None:
    fetcher = ScriptedFetcher([Ok(data={})])

    fetch_window(
        fetcher,
        date_from=dt.date(2026, 7, 1),
        date_to=dt.date(2026, 8, 1),
        index_from=1,
    )

    assert len(fetcher.calls) == 1
    path, referer = fetcher.calls[0]
    assert path.startswith(ANNOUNCEMENT_PATH)
    assert "dateFrom=20260701" in path
    assert "dateTo=20260801" in path
    assert "indexFrom=1" in path
    assert f"pageSize={PAGE_SIZE}" in path
    assert referer == ANNOUNCEMENT_REFERER


def test_window_fully_below_floor_performs_zero_fetches_and_records_stale() -> None:
    conn, fake = _fake()
    fetcher = ScriptedFetcher([])

    outcome = run_for_window(
        conn,
        fetcher,
        date_from=dt.date(2021, 1, 1),
        date_to=dt.date(2021, 12, 31),
        tickers=["BBCA"],
        as_of=dt.date(2026, 8, 13),
    )

    assert fetcher.calls == []
    assert outcome.status == "STALE"
    assert outcome.detail is not None
    assert outcome.detail["reason"] == "below_retention_floor"
    assert fake.upsert_batches == []


def test_window_straddling_floor_fetches_only_retained_part() -> None:
    conn, _ = _fake()
    fetcher = ScriptedFetcher([_page([])])

    outcome = run_for_window(
        conn,
        fetcher,
        date_from=dt.date(2023, 1, 1),
        date_to=dt.date(2023, 8, 1),
        tickers=["BBCA"],
        as_of=dt.date(2026, 8, 13),
    )

    assert len(fetcher.calls) == 1
    path, _ = fetcher.calls[0]
    assert f"dateFrom={RETENTION_FLOOR:%Y%m%d}" in path
    assert outcome.detail is not None
    assert outcome.detail["partial_window"] is True
    assert outcome.detail["unretained_from"] == "2023-01-01"


def test_retained_window_zero_results_is_ok_not_stale() -> None:
    conn, _ = _fake()
    fetcher = ScriptedFetcher([_page([])])

    outcome = run_for_window(
        conn,
        fetcher,
        date_from=dt.date(2026, 7, 1),
        date_to=dt.date(2026, 8, 1),
        tickers=["BBCA"],
        as_of=dt.date(2026, 8, 13),
    )

    assert outcome.status == "OK"
    assert outcome.rows_written == 0


def test_paging_triggers_two_fetches_and_one_pace(monkeypatch: pytest.MonkeyPatch) -> None:
    pace_calls: list[float] = []
    monkeypatch.setattr(ann, "SLEEP", lambda seconds: pace_calls.append(seconds))

    page1 = _page([_reply(ticker="BBCA") for _ in range(PAGE_SIZE)], result_count=250)
    page2 = _page([_reply(ticker="BBCA") for _ in range(50)], result_count=250)
    conn, _ = _fake()
    fetcher = ScriptedFetcher([page1, page2])

    run_for_window(
        conn,
        fetcher,
        date_from=dt.date(2026, 7, 1),
        date_to=dt.date(2026, 8, 1),
        tickers=["BBCA"],
        as_of=dt.date(2026, 8, 13),
    )

    assert len(fetcher.calls) == 2
    assert len(pace_calls) == 1


def test_upserts_use_conflict_id_and_do_nothing() -> None:
    conn, fake = _fake()
    fetcher = ScriptedFetcher([_page([_reply(ticker="BBCA")])])

    run_for_window(
        conn,
        fetcher,
        date_from=dt.date(2026, 7, 1),
        date_to=dt.date(2026, 8, 1),
        tickers=["BBCA"],
        as_of=dt.date(2026, 8, 13),
    )

    assert len(fake.upsert_batches) == 1
    sql, rows = fake.upsert_batches[0]
    assert "ON CONFLICT (id) DO NOTHING" in sql
    assert len(rows) == 1


def test_duplicate_records_within_one_page_deduplicate_before_upsert() -> None:
    conn, fake = _fake()
    record = _reply(ticker="BBCA")
    fetcher = ScriptedFetcher([_page([record, dict(record)])])

    run_for_window(
        conn,
        fetcher,
        date_from=dt.date(2026, 7, 1),
        date_to=dt.date(2026, 8, 1),
        tickers=["BBCA"],
        as_of=dt.date(2026, 8, 13),
    )

    sql, rows = fake.upsert_batches[0]
    ids = {row["id"] for row in rows}
    assert len(rows) == 1
    assert len(ids) == 1


def test_ingesting_same_page_twice_does_not_increase_distinct_id_count() -> None:
    conn, fake = _fake()
    record = _reply(ticker="BBCA")

    for _ in range(2):
        fetcher = ScriptedFetcher([_page([record])])
        run_for_window(
            conn,
            fetcher,
            date_from=dt.date(2026, 7, 1),
            date_to=dt.date(2026, 8, 1),
            tickers=["BBCA"],
            as_of=dt.date(2026, 8, 13),
            force=True,
        )

    assert len(fake.upsert_batches) == 2
    ids_run1 = {row["id"] for row in fake.upsert_batches[0][1]}
    ids_run2 = {row["id"] for row in fake.upsert_batches[1][1]}
    assert ids_run1 == ids_run2
    assert len(ids_run1) == 1


def test_untracked_ticker_is_filtered_out_before_upsert() -> None:
    conn, fake = _fake()
    fetcher = ScriptedFetcher([_page([_reply(ticker="GOTO")])])

    run_for_window(
        conn,
        fetcher,
        date_from=dt.date(2026, 7, 1),
        date_to=dt.date(2026, 8, 1),
        tickers=["BBCA"],
        as_of=dt.date(2026, 8, 13),
    )

    assert fake.upsert_batches == []


def test_stale_data_mid_paging_stops_window_and_records_partial() -> None:
    conn, fake = _fake()
    page1 = _page(
        [_reply(ticker="BBCA", title=f"Title {i}") for i in range(PAGE_SIZE)], result_count=400
    )
    stale = StaleData(feed="x", reason="retries_exhausted", retriable=False)
    fetcher = ScriptedFetcher([page1, stale])

    outcome = run_for_window(
        conn,
        fetcher,
        date_from=dt.date(2026, 7, 1),
        date_to=dt.date(2026, 8, 1),
        tickers=["BBCA"],
        as_of=dt.date(2026, 8, 13),
    )

    assert outcome.status == "PARTIAL"
    assert outcome.detail is not None
    assert outcome.detail["pages_completed"] == 1
    assert outcome.rows_written == PAGE_SIZE
    assert len(fake.upsert_batches) == 1  # only the first (successful) page was written


def test_run_key_convention_and_skip_when_already_done() -> None:
    run_key = "2026-07-01..2026-08-01"
    conn, fake = _fake(existing_ok_keys={("announcements", run_key)})
    fetcher = ScriptedFetcher([])

    outcome = run_for_window(
        conn,
        fetcher,
        date_from=dt.date(2026, 7, 1),
        date_to=dt.date(2026, 8, 1),
        tickers=["BBCA"],
        as_of=dt.date(2026, 8, 13),
    )

    assert outcome.skipped is True
    assert fetcher.calls == []


def test_backfill_walks_range_newest_first() -> None:
    conn, _ = _fake()
    fetcher = ScriptedFetcher([_page([]), _page([])])

    outcomes = backfill(
        conn,
        fetcher,
        start=dt.date(2026, 7, 1),
        end=dt.date(2026, 8, 1),
        tickers=["BBCA"],
        as_of=dt.date(2026, 8, 13),
        window_days=30,
    )

    assert len(outcomes) == 2
    assert outcomes[0].run_key.endswith("2026-08-01")
    assert outcomes[0].run_key > outcomes[1].run_key


def test_main_prints_feed_gap_line_for_pre_retention_range(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    conn, _ = _fake()

    class _CM:
        def __enter__(self) -> Any:
            return conn

        def __exit__(self, *exc_info: object) -> None:
            return None

    monkeypatch.setattr(etl_db, "connect", lambda: _CM())
    monkeypatch.setattr(ann, "get_settings", lambda: object())
    monkeypatch.setattr(ann, "FETCHER_FACTORY", lambda settings: ScriptedFetcher([]))

    exit_code = main(
        ["prog", "--start", "2021-01-01", "--end", "2021-12-31", "--tickers", "BBCA"]
    )

    captured = capsys.readouterr()
    assert "FEED GAP: 2021-01-01..2021-12-31" in captured.out
    assert exit_code == 0


def test_main_help_lists_window_days(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc_info:
        main(["prog", "--help"])

    assert exc_info.value.code == 0
    captured = capsys.readouterr()
    assert "--window-days" in captured.out
