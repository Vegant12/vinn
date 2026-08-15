"""Tests for engine/etl/macro.py -- DATA-15/DATA-16. BI Kurs Transaksi USD/IDR (Task 1).

Offline, fixture-based, no network and no real Postgres -- FakeConn (combining run_log's
execute()-based access with db.upsert_many's cursor()-based access) mirrors the pattern
already established in test_etl_run_log.py/test_etl_db.py. Parsing tests run against the
real captured fixture from plan 03-03.

BI-Rate's paginated-pull tests (Task 2 of plan 03-10) are added to this same file next.
"""
from __future__ import annotations

import dataclasses
import datetime as dt
import inspect
from collections.abc import Mapping
from decimal import Decimal
from pathlib import Path
from typing import Any, cast

import psycopg
import pytest
from lxml import etree

from engine.etl import macro
from engine.etl.macro import (
    KURS_PATH,
    SERIES_USDIDR_BUY,
    SERIES_USDIDR_SELL,
    SOURCE_KURS,
    XML_PARSER,
    _bi_date,
    fetch_usdidr,
    parse_usdidr,
    run_usdidr,
    usdidr_rows,
)
from engine.ingest.httpx_fetch import BROWSER_UA, HttpxFetcher
from engine.ingest.result import StaleData, TextOk

FIXTURES_DIR = Path(__file__).parent / "fixtures"
USDIDR_FIXTURE = FIXTURES_DIR / "bi_usdidr_sample.xml"


# ---------------------------------------------------------------------------------------
# Shared offline doubles
# ---------------------------------------------------------------------------------------


class FakeCursor:
    def __init__(self) -> None:
        self.sql: str = ""
        self.params_seq: list[Mapping[str, object]] = []

    def __enter__(self) -> FakeCursor:
        return self

    def __exit__(self, *exc_info: object) -> None:
        return None

    def executemany(self, sql: str, params_seq: list[Mapping[str, object]]) -> None:
        self.sql = sql
        self.params_seq = list(params_seq)


class FakeCursorResult:
    def __init__(self, result: tuple[int] | None) -> None:
        self._result = result

    def fetchone(self) -> tuple[int] | None:
        return self._result


class FakeConn:
    """Combines run_log's execute()-based access with db.upsert_many's cursor()-based
    access -- run_usdidr (and, in Task 2, run_bi_rate) exercise both through the same
    connection object."""

    def __init__(self, *, already_done: bool = False) -> None:
        self.cursor_obj = FakeCursor()
        self.execute_calls: list[tuple[str, object]] = []
        self._already_done = already_done

    def cursor(self) -> FakeCursor:
        return self.cursor_obj

    def execute(self, sql: str, params: object = None) -> FakeCursorResult:
        self.execute_calls.append((sql, params))
        if "SELECT 1 FROM etl_run_log" in sql and self._already_done:
            return FakeCursorResult((1,))
        return FakeCursorResult(None)


def _fake_conn(*, already_done: bool = False) -> tuple[psycopg.Connection[Any], FakeConn]:
    conn = FakeConn(already_done=already_done)
    return cast("psycopg.Connection[Any]", conn), conn


@dataclasses.dataclass
class FakeResponse:
    status_code: int = 200
    headers: Mapping[str, str] = dataclasses.field(
        default_factory=lambda: {"content-type": "text/html; charset=utf-8"}
    )
    text: str = ""


@dataclasses.dataclass
class _Call:
    url: str
    headers: dict[str, str]


class FakeHttpxClient:
    """Stands in for httpx.Client -- mirrors test_httpx_fetch.py's FakeClient."""

    def __init__(self, responses: list[FakeResponse]) -> None:
        self.calls: list[_Call] = []
        self._responses = list(responses)

    def get(
        self, url: str, *, headers: dict[str, str] | None = None, timeout: int = 0
    ) -> FakeResponse:
        self.calls.append(_Call(url=url, headers=headers or {}))
        return self._responses.pop(0) if self._responses else FakeResponse()


class ScriptedTextFetcher:
    """Fetcher stub exercising only fetch_text -- fetch_usdidr's only usage (and, in Task 2,
    fetch_bi_rate_page's GET-only usage)."""

    def __init__(self, result: TextOk | StaleData) -> None:
        self._result = result
        self.calls: list[tuple[str, str]] = []

    def fetch_json(self, path: str, *, referer_page: str) -> Any:
        raise AssertionError("not used")

    def fetch_text(self, path: str, *, referer_page: str) -> TextOk | StaleData:
        self.calls.append((path, referer_page))
        return self._result


# =========================================================================================
# Task 1: USD/IDR
# =========================================================================================


def test_bi_date_is_unpadded_m_d_yyyy() -> None:
    assert _bi_date(dt.date(2026, 1, 4)) == "1/4/2026"
    assert _bi_date(dt.date(2021, 12, 31)) == "12/31/2021"


@pytest.mark.skipif(not USDIDR_FIXTURE.exists(), reason="Wave 0 fixture not captured")
def test_parse_usdidr_over_real_fixture_returns_nonempty_pairs() -> None:
    xml_text = USDIDR_FIXTURE.read_text(encoding="utf-8")
    pairs = parse_usdidr(xml_text)

    assert len(pairs) > 0
    row_date, buy, sell = pairs[0]
    assert isinstance(row_date, dt.date)
    assert isinstance(buy, Decimal)
    assert isinstance(sell, Decimal)


@pytest.mark.skipif(not USDIDR_FIXTURE.exists(), reason="Wave 0 fixture not captured")
def test_parse_usdidr_buy_and_sell_distinct_and_positive() -> None:
    xml_text = USDIDR_FIXTURE.read_text(encoding="utf-8")
    pairs = parse_usdidr(xml_text)

    assert any(buy < sell for _date, buy, sell in pairs)
    assert all(buy > 0 and sell > 0 for _date, buy, sell in pairs)


@pytest.mark.skipif(not USDIDR_FIXTURE.exists(), reason="Wave 0 fixture not captured")
def test_parse_usdidr_emits_only_measured_fields_no_mid() -> None:
    xml_text = USDIDR_FIXTURE.read_text(encoding="utf-8")
    pairs = parse_usdidr(xml_text)

    # Exactly (date, buy, sell) -- no fourth, derived field.
    assert all(len(row) == 3 for row in pairs)


def test_parse_usdidr_dates_parse_with_timezone_offset() -> None:
    xml_text = (
        '<?xml version="1.0" encoding="utf-8"?><DataSet xmlns="http://tempuri.org/">'
        '<diffgr:diffgram xmlns:diffgr="urn:schemas-microsoft-com:xml-diffgram-v1">'
        '<NewDataSet xmlns=""><Table>'
        "<beli_subkurslokal>16674.21</beli_subkurslokal>"
        "<jual_subkurslokal>16841.79</jual_subkurslokal>"
        "<tgl_subkurslokal>2026-02-27T00:00:00+07:00</tgl_subkurslokal>"
        "</Table></NewDataSet></diffgr:diffgram></DataSet>"
    )
    pairs = parse_usdidr(xml_text)
    assert pairs == [(dt.date(2026, 2, 27), Decimal("16674.21"), Decimal("16841.79"))]


def test_parse_usdidr_dates_parse_plain_date() -> None:
    xml_text = (
        '<?xml version="1.0" encoding="utf-8"?><DataSet xmlns="http://tempuri.org/">'
        '<diffgr:diffgram xmlns:diffgr="urn:schemas-microsoft-com:xml-diffgram-v1">'
        '<NewDataSet xmlns=""><Table>'
        "<beli_subkurslokal>16674.21</beli_subkurslokal>"
        "<jual_subkurslokal>16841.79</jual_subkurslokal>"
        "<tgl_subkurslokal>2026-02-27</tgl_subkurslokal>"
        "</Table></NewDataSet></diffgr:diffgram></DataSet>"
    )
    pairs = parse_usdidr(xml_text)
    assert pairs == [(dt.date(2026, 2, 27), Decimal("16674.21"), Decimal("16841.79"))]


def test_parse_usdidr_empty_string_returns_empty_list() -> None:
    assert parse_usdidr("") == []


def test_parse_usdidr_challenge_page_returns_empty_list() -> None:
    assert parse_usdidr("<html>Just a moment</html>") == []


def test_parse_usdidr_well_formed_zero_tables_returns_empty_list() -> None:
    xml_text = '<?xml version="1.0" encoding="utf-8"?><DataSet xmlns="http://tempuri.org/"/>'
    assert parse_usdidr(xml_text) == []


def test_xml_parser_disables_entity_resolution() -> None:
    xxe = b'<?xml version="1.0"?><!DOCTYPE foo [<!ENTITY xxe "pwned">]><DataSet>&xxe;</DataSet>'
    root = etree.fromstring(xxe, parser=XML_PARSER)
    # resolve_entities=False -- the entity reference is NOT expanded into root.text.
    assert root.text != "pwned"


def test_xml_parser_source_declares_security_flags() -> None:
    source = inspect.getsource(macro)
    assert "resolve_entities=False" in source
    assert "no_network=True" in source
    assert "huge_tree=False" in source


def test_usdidr_rows_emits_two_series_per_date() -> None:
    pairs = [(dt.date(2026, 2, 27), Decimal("16674.21"), Decimal("16841.79"))]
    rows = usdidr_rows(pairs, as_of=dt.date(2026, 2, 28))

    assert len(rows) == 2
    by_series = {row["series_id"]: row for row in rows}
    assert by_series[SERIES_USDIDR_BUY]["value"] == Decimal("16674.21")
    assert by_series[SERIES_USDIDR_SELL]["value"] == Decimal("16841.79")
    assert all(row["source"] == SOURCE_KURS for row in rows)
    assert all(row["as_of"] == dt.date(2026, 2, 28) for row in rows)
    assert all(row["ts"] == dt.date(2026, 2, 27) for row in rows)


def test_fetch_usdidr_url_has_mts_usd_and_unpadded_dates() -> None:
    client = FakeHttpxClient([FakeResponse(text="<x/>")])
    fetcher = HttpxFetcher(base_url="https://www.bi.go.id", client_factory=lambda: client)

    fetch_usdidr(fetcher, start=dt.date(2021, 1, 1), end=dt.date(2026, 8, 14))

    assert len(client.calls) == 1
    url = client.calls[0].url
    assert KURS_PATH in url
    assert "mts=USD" in url
    assert "startdate=1/1/2021" in url
    assert "enddate=8/14/2026" in url


def test_fetch_usdidr_request_carries_browser_ua() -> None:
    client = FakeHttpxClient([FakeResponse(text="<x/>")])
    fetcher = HttpxFetcher(base_url="https://www.bi.go.id", client_factory=lambda: client)

    fetch_usdidr(fetcher, start=dt.date(2021, 1, 1), end=dt.date(2026, 8, 14))

    assert client.calls[0].headers["User-Agent"] == BROWSER_UA


def test_run_usdidr_writes_rows_and_marks_ok() -> None:
    xml_text = (
        '<?xml version="1.0" encoding="utf-8"?><DataSet xmlns="http://tempuri.org/">'
        '<diffgr:diffgram xmlns:diffgr="urn:schemas-microsoft-com:xml-diffgram-v1">'
        '<NewDataSet xmlns=""><Table>'
        "<beli_subkurslokal>16674.21</beli_subkurslokal>"
        "<jual_subkurslokal>16841.79</jual_subkurslokal>"
        "<tgl_subkurslokal>2026-02-27</tgl_subkurslokal>"
        "</Table></NewDataSet></diffgr:diffgram></DataSet>"
    )
    conn, fake_conn = _fake_conn(already_done=False)
    fetcher = ScriptedTextFetcher(TextOk(text=xml_text))

    outcome = run_usdidr(
        conn,
        fetcher,
        start=dt.date(2021, 1, 1),
        end=dt.date(2026, 8, 14),
        as_of=dt.date(2026, 8, 14),
    )

    assert outcome.status == "OK"
    assert outcome.rows_written == 2
    assert fake_conn.cursor_obj.sql.startswith("INSERT INTO macro")
    assert len(fake_conn.cursor_obj.params_seq) == 2


def test_run_usdidr_skips_when_already_done() -> None:
    conn, _fake = _fake_conn(already_done=True)
    fetcher = ScriptedTextFetcher(TextOk(text="<x/>"))

    outcome = run_usdidr(
        conn,
        fetcher,
        start=dt.date(2021, 1, 1),
        end=dt.date(2026, 8, 14),
        as_of=dt.date(2026, 8, 14),
    )

    assert outcome.skipped is True
    assert outcome.rows_written == 0
    assert fetcher.calls == []


def test_run_usdidr_degrades_to_stale_on_fetch_failure() -> None:
    conn, _fake = _fake_conn(already_done=False)
    fetcher = ScriptedTextFetcher(StaleData(feed=KURS_PATH, reason="http_error", retriable=True))

    outcome = run_usdidr(
        conn,
        fetcher,
        start=dt.date(2021, 1, 1),
        end=dt.date(2026, 8, 14),
        as_of=dt.date(2026, 8, 14),
    )

    assert outcome.status == "STALE"
    assert outcome.rows_written == 0
