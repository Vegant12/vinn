"""Tests for engine/etl/announcements.py -- DATA-14/DATA-16.

All offline, one test per <behavior> bullet.
"""
from __future__ import annotations

import datetime as dt

from engine.etl import announcements as ann
from engine.etl.announcements import announcement_id, to_announcement_rows


def _reply(
    *,
    title: str = "Laporan Keuangan",
    date: str = "2026-08-01T00:00:00",
    ticker: str = "BBCA",
    category: str = "Keterbukaan Informasi",
    attachments: list[dict[str, object]] | None = None,
    no_pengumuman: str = "001/BEI/2026",
) -> dict[str, object]:
    return {
        "NoPengumuman": no_pengumuman,
        "TglPengumuman": date,
        "JudulPengumuman": title,
        "JenisPengumuman": category,
        "Kode_Emiten": ticker,
        "attachments": attachments if attachments is not None else [
            {"FullSavePath": "/Portals/0/StaticData/x.pdf"}
        ],
    }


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
    del record["JudulPengumuman"]

    assert to_announcement_rows(record, as_of=dt.date(2026, 8, 13)) == []


def test_to_announcement_rows_missing_date_returns_empty_never_raises() -> None:
    record = _reply()
    record["TglPengumuman"] = "not-a-date"

    assert to_announcement_rows(record, as_of=dt.date(2026, 8, 13)) == []


def test_to_announcement_rows_missing_ticker_returns_empty() -> None:
    record = _reply()
    del record["Kode_Emiten"]

    assert to_announcement_rows(record, as_of=dt.date(2026, 8, 13)) == []
