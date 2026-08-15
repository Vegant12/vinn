"""Tests for engine/etl/macro.py -- DATA-15/DATA-16. BI-Rate + BI Kurs Transaksi USD/IDR.

Offline, fixture-based, no network and no real Postgres -- FakeConn (combining run_log's
execute()-based access with db.upsert_many's cursor()-based access) mirrors the pattern
already established in test_etl_run_log.py/test_etl_db.py. Parsing tests run against the
real captured fixtures from plan 03-03; pagination-walk tests use small synthetic HTML pages
scripted through the FORM_POSTER_FACTORY/pace_httpx seams, since a real multi-page BI-Rate
capture was out of scope for Wave 0 (only page 1 was captured).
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
    BI_RATE_PATH,
    KURS_PATH,
    MAX_PAGES,
    SERIES_BI_RATE,
    SERIES_USDIDR_BUY,
    SERIES_USDIDR_SELL,
    SOURCE_KURS,
    SOURCE_RATE,
    XML_PARSER,
    _bi_date,
    fetch_bi_rate_page,
    fetch_usdidr,
    main,
    next_event_target,
    parse_bi_rate_table,
    parse_usdidr,
    postback_fields,
    run_bi_rate,
    run_usdidr,
    usdidr_rows,
)
from engine.ingest.httpx_fetch import BROWSER_UA, HttpxFetcher
from engine.ingest.result import StaleData, TextOk

FIXTURES_DIR = Path(__file__).parent / "fixtures"
USDIDR_FIXTURE = FIXTURES_DIR / "bi_usdidr_sample.xml"
BI_RATE_FIXTURE = FIXTURES_DIR / "bi_rate_page.html"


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
    """Fetcher stub exercising only fetch_text -- fetch_usdidr's usage and
    fetch_bi_rate_page's GET-only usage."""

    def __init__(self, result: TextOk | StaleData) -> None:
        self._result = result
        self.calls: list[tuple[str, str]] = []

    def fetch_json(self, path: str, *, referer_page: str) -> Any:
        raise AssertionError("not used")

    def fetch_text(self, path: str, *, referer_page: str) -> TextOk | StaleData:
        self.calls.append((path, referer_page))
        return self._result


class ScriptedPoster:
    """Mirrors ScriptedTextFetcher for the FormPoster seam -- FORM_POSTER_FACTORY is
    monkeypatched to return one of these per walk test."""

    def __init__(self, responses: list[FakeResponse]) -> None:
        self._responses = list(responses)
        self.calls: list[dict[str, str]] = []
        self.raise_on_call: int | None = None

    def post(
        self,
        url: str,
        *,
        headers: dict[str, str] | None = None,
        data: Mapping[str, str],
        timeout: int = 0,
    ) -> FakeResponse:
        call_index = len(self.calls)
        self.calls.append(dict(data))
        if self.raise_on_call is not None and call_index == self.raise_on_call:
            raise TimeoutError("boom")
        return self._responses.pop(0) if self._responses else FakeResponse()


def _synthetic_bi_rate_page(
    *,
    generation: int,
    next_target: str | None,
    rows: list[tuple[str, str]],
) -> str:
    """A minimal ASP.NET-shaped BI-Rate page: hidden VIEWSTATE fields, a results table with
    the same `table-striped` class the real page uses, and a pagination span with an active
    marker plus (optionally) one `__doPostBack` next-page link."""
    row_html = "".join(
        f"<tr><td>{date_text}</td><td>{rate_text} %</td><td><a>Lihat</a></td></tr>"
        for date_text, rate_text in rows
    )
    next_link = ""
    if next_target:
        next_link = (
            '<a class="pagination-list" '
            f"href=\"javascript:__doPostBack('{next_target}','')\">next</a>"
        )
    return f"""<html><body>
<input type="hidden" name="__VIEWSTATE" id="__VIEWSTATE" value="VS{generation}" />
<input type="hidden" name="__VIEWSTATEGENERATOR" id="__VIEWSTATEGENERATOR"
       value="GEN{generation}" />
<input type="hidden" name="__EVENTVALIDATION" id="__EVENTVALIDATION" value="EV{generation}" />
<table class="table table-striped table-no-bordered table-lg">
<tbody>{row_html}</tbody>
</table>
<span class="pagination">
<span class="page-link--custom active">{generation}</span>
{next_link}
</span>
</body></html>"""


@pytest.fixture(autouse=True)
def _no_real_pacing(monkeypatch: pytest.MonkeyPatch) -> None:
    """Every walk test runs many synthetic pages -- never sleep for real between them."""
    monkeypatch.setattr(macro, "pace_httpx", lambda **kwargs: 0.0)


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


# =========================================================================================
# Task 2: BI-Rate
# =========================================================================================


@pytest.mark.skipif(not BI_RATE_FIXTURE.exists(), reason="Wave 0 fixture not captured")
def test_postback_fields_over_real_fixture() -> None:
    html = BI_RATE_FIXTURE.read_text(encoding="utf-8")
    fields = postback_fields(html)

    assert fields["__VIEWSTATE"]
    assert fields["__VIEWSTATEGENERATOR"]
    assert fields["__EVENTVALIDATION"]


@pytest.mark.skipif(not BI_RATE_FIXTURE.exists(), reason="Wave 0 fixture not captured")
def test_next_event_target_over_real_fixture_scrapes_page_two_control() -> None:
    html = BI_RATE_FIXTURE.read_text(encoding="utf-8")
    target = next_event_target(html)

    assert target is not None
    assert "DataPagerBI7DRR" in target
    assert target.endswith("ctl01")


def test_next_event_target_returns_none_with_no_pager_link() -> None:
    html = _synthetic_bi_rate_page(generation=1, next_target=None, rows=[])
    assert next_event_target(html) is None


def test_next_event_target_returns_none_when_target_already_seen() -> None:
    html = _synthetic_bi_rate_page(generation=1, next_target="ctl01", rows=[])
    assert next_event_target(html, seen={"ctl01"}) is None


@pytest.mark.skipif(not BI_RATE_FIXTURE.exists(), reason="Wave 0 fixture not captured")
def test_parse_bi_rate_table_over_real_fixture_returns_rows_in_plausible_range() -> None:
    html = BI_RATE_FIXTURE.read_text(encoding="utf-8")
    rows = parse_bi_rate_table(html)

    assert len(rows) > 0
    for row_date, rate in rows:
        assert isinstance(row_date, dt.date)
        assert Decimal("0") <= rate <= Decimal("25")


def test_parse_bi_rate_table_empty_input_returns_empty_list() -> None:
    assert parse_bi_rate_table("") == []


def test_parse_bi_rate_table_no_results_table_returns_empty_list() -> None:
    assert parse_bi_rate_table("<html><body>no data here</body></html>") == []


def test_parse_bi_rate_table_challenge_page_returns_empty_list() -> None:
    assert parse_bi_rate_table("<html>Just a moment</html>") == []


def test_regexes_use_only_bounded_quantifiers() -> None:
    # T-03-43: no unbounded-width wildcard anywhere in this module's regex literals.
    source = inspect.getsource(macro)
    assert ".*" not in source


# --- pagination walk -----------------------------------------------------------------


def test_walk_first_request_get_then_posts_carry_previous_viewstate(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    page1 = _synthetic_bi_rate_page(
        generation=1, next_target=None, rows=[("22 Juli 2026", "5.75")]
    )
    fetcher = ScriptedTextFetcher(TextOk(text=page1))
    poster = ScriptedPoster([])
    monkeypatch.setattr(macro, "FORM_POSTER_FACTORY", lambda: poster)
    conn, fake_conn = _fake_conn(already_done=False)

    outcome = run_bi_rate(conn, fetcher, as_of=dt.date(2026, 8, 14))

    assert fetcher.calls == [(BI_RATE_PATH, "")]
    assert poster.calls == []  # single page, no next link -> no POST at all
    assert outcome.status == "OK"
    assert outcome.rows_written == 1
    assert fake_conn.cursor_obj.params_seq[0]["series_id"] == SERIES_BI_RATE
    assert fake_conn.cursor_obj.params_seq[0]["source"] == SOURCE_RATE


def test_walk_event_target_scraped_from_previous_page(monkeypatch: pytest.MonkeyPatch) -> None:
    page1 = _synthetic_bi_rate_page(
        generation=1, next_target="ctl01", rows=[("22 Juli 2026", "5.75")]
    )
    page2 = _synthetic_bi_rate_page(
        generation=2, next_target=None, rows=[("18 Juni 2026", "5.75")]
    )
    fetcher = ScriptedTextFetcher(TextOk(text=page1))
    poster = ScriptedPoster([FakeResponse(text=page2)])
    monkeypatch.setattr(macro, "FORM_POSTER_FACTORY", lambda: poster)
    conn, fake_conn = _fake_conn(already_done=False)

    outcome = run_bi_rate(conn, fetcher, as_of=dt.date(2026, 8, 14))

    assert len(poster.calls) == 1
    posted_form = poster.calls[0]
    assert posted_form["__VIEWSTATE"] == "VS1"
    assert posted_form["__VIEWSTATEGENERATOR"] == "GEN1"
    assert posted_form["__EVENTVALIDATION"] == "EV1"
    assert posted_form["__EVENTTARGET"] == "ctl01"
    assert posted_form["__EVENTARGUMENT"] == ""
    assert outcome.status == "OK"
    assert outcome.rows_written == 2
    assert len(fake_conn.cursor_obj.params_seq) == 2


def test_walk_stops_when_next_event_target_none(monkeypatch: pytest.MonkeyPatch) -> None:
    page1 = _synthetic_bi_rate_page(
        generation=1, next_target=None, rows=[("22 Juli 2026", "5.75")]
    )
    fetcher = ScriptedTextFetcher(TextOk(text=page1))
    poster = ScriptedPoster([])
    monkeypatch.setattr(macro, "FORM_POSTER_FACTORY", lambda: poster)
    conn, _fake = _fake_conn(already_done=False)

    outcome = run_bi_rate(conn, fetcher, as_of=dt.date(2026, 8, 14))

    assert poster.calls == []
    assert outcome.status == "OK"
    assert outcome.detail is not None
    assert outcome.detail["pages_completed"] == 1
    assert "page_cap_reached" not in outcome.detail


def test_walk_stops_at_max_pages_and_records_page_cap_reached(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    page1 = _synthetic_bi_rate_page(
        generation=1, next_target="ctl01", rows=[("22 Juli 2026", "5.75")]
    )
    page2 = _synthetic_bi_rate_page(
        generation=2, next_target="ctl02", rows=[("18 Juni 2026", "5.75")]
    )
    fetcher = ScriptedTextFetcher(TextOk(text=page1))
    poster = ScriptedPoster([FakeResponse(text=page2), FakeResponse(text=page1)])
    monkeypatch.setattr(macro, "FORM_POSTER_FACTORY", lambda: poster)
    conn, _fake = _fake_conn(already_done=False)

    outcome = run_bi_rate(conn, fetcher, as_of=dt.date(2026, 8, 14), max_pages=2)

    assert len(poster.calls) == 1  # only walked page1 -> page2, capped before a 3rd fetch
    assert outcome.status == "PARTIAL"
    assert outcome.detail is not None
    assert outcome.detail["page_cap_reached"] is True
    assert outcome.detail["pages_completed"] == 2


def test_walk_stale_mid_walk_records_partial_and_upserts_first_page(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    page1 = _synthetic_bi_rate_page(
        generation=1, next_target="ctl01", rows=[("22 Juli 2026", "5.75")]
    )
    fetcher = ScriptedTextFetcher(TextOk(text=page1))
    poster = ScriptedPoster([])
    poster.raise_on_call = 0
    monkeypatch.setattr(macro, "FORM_POSTER_FACTORY", lambda: poster)
    conn, fake_conn = _fake_conn(already_done=False)

    outcome = run_bi_rate(conn, fetcher, as_of=dt.date(2026, 8, 14))

    assert outcome.status == "PARTIAL"
    assert outcome.rows_written == 1
    assert outcome.detail is not None
    assert outcome.detail["reason"]
    assert len(fake_conn.cursor_obj.params_seq) == 1


def test_walk_duplicate_rows_across_pages_collapse_to_one(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    page1 = _synthetic_bi_rate_page(
        generation=1, next_target="ctl01", rows=[("22 Juli 2026", "5.75")]
    )
    page2 = _synthetic_bi_rate_page(
        generation=2, next_target=None, rows=[("22 Juli 2026", "5.75")]
    )
    fetcher = ScriptedTextFetcher(TextOk(text=page1))
    poster = ScriptedPoster([FakeResponse(text=page2)])
    monkeypatch.setattr(macro, "FORM_POSTER_FACTORY", lambda: poster)
    conn, fake_conn = _fake_conn(already_done=False)

    outcome = run_bi_rate(conn, fetcher, as_of=dt.date(2026, 8, 14))

    assert outcome.status == "OK"
    assert outcome.rows_written == 1
    assert len(fake_conn.cursor_obj.params_seq) == 1


def test_run_bi_rate_skips_when_already_done() -> None:
    conn, _fake = _fake_conn(already_done=True)
    fetcher = ScriptedTextFetcher(TextOk(text="<html></html>"))

    outcome = run_bi_rate(conn, fetcher, as_of=dt.date(2026, 8, 14))

    assert outcome.skipped is True
    assert outcome.rows_written == 0
    assert fetcher.calls == []


def test_fetch_bi_rate_page_get_on_first_call() -> None:
    fetcher = ScriptedTextFetcher(TextOk(text="<html></html>"))
    result = fetch_bi_rate_page(fetcher, form=None)

    assert isinstance(result, TextOk)
    assert fetcher.calls == [(BI_RATE_PATH, "")]


def test_fetch_bi_rate_page_posts_form_on_subsequent_calls(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    poster = ScriptedPoster([FakeResponse(text="<html>page2</html>")])
    monkeypatch.setattr(macro, "FORM_POSTER_FACTORY", lambda: poster)
    fetcher = ScriptedTextFetcher(TextOk(text="unused"))

    result = fetch_bi_rate_page(
        fetcher, form={"__VIEWSTATE": "VS1", "__EVENTTARGET": "ctl01", "__EVENTARGUMENT": ""}
    )

    assert isinstance(result, TextOk)
    assert result.text == "<html>page2</html>"
    assert poster.calls[0]["__VIEWSTATE"] == "VS1"


def test_fetch_bi_rate_page_post_exception_degrades_to_stale(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    poster = ScriptedPoster([])
    poster.raise_on_call = 0
    monkeypatch.setattr(macro, "FORM_POSTER_FACTORY", lambda: poster)
    fetcher = ScriptedTextFetcher(TextOk(text="unused"))

    result = fetch_bi_rate_page(fetcher, form={"__EVENTTARGET": "ctl01"})

    assert isinstance(result, StaleData)
    assert result.retriable is True


# =========================================================================================
# CLI
# =========================================================================================


def test_main_help_exits_zero_and_lists_flags(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc_info:
        main(["--help"])

    assert exc_info.value.code == 0
    out = capsys.readouterr().out
    assert "--usdidr" in out
    assert "--bi-rate" in out
    assert "--all" in out


def test_main_requires_at_least_one_action(capsys: pytest.CaptureFixture[str]) -> None:
    exit_code = main([])
    assert exit_code == 2


def test_max_pages_constant_matches_module_default() -> None:
    assert MAX_PAGES >= 6  # 03-RESEARCH.md Assumption A5: ~6 pages expected over 5 years
