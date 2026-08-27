"""engine/tests/test_financials_etl.py -- 03-11-PLAN.md Tasks 2 (financial_items.py)
and 3 (financials.py). Task 2's tests are the load-bearing ones: they convert the
D-09 mapping from a plausible list into one verified against the real captured BBCA
(bank, inline_html) and CBDK (property, classic_instance) filings.
"""
from __future__ import annotations

import dataclasses
import datetime as dt
import io
import json
import zipfile
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, cast

import psycopg
import pytest
from psycopg.types.json import Jsonb

from engine.etl import financials
from engine.etl.financial_items import (
    BANK_ITEMS,
    COMMON_ITEMS,
    GENERAL_ITEMS,
    KNOWN_GAPS,
    FinancialItem,
    items_for_ticker,
    statement_of,
)
from engine.etl.financials import (
    RunOutcome,
    backfill,
    period_label,
    pick_xbrl_attachment,
    run_for_filing,
)
from engine.ingest.idx_fetch import CurlCffiFetcher
from engine.ingest.xbrl import extract_facts

FIXTURES = Path(__file__).resolve().parent / "fixtures"
BBCA_FIXTURE = FIXTURES / "bbca_inline_xbrl_statement.html"
CBDK_FIXTURE = FIXTURES / "cbdk_instance.xbrl"
BBRI_BS_FIXTURE = FIXTURES / "bbri_inline_xbrl_bs.html"
BBRI_IS_FIXTURE = FIXTURES / "bbri_inline_xbrl_is.html"

bbca_only = pytest.mark.skipif(
    not BBCA_FIXTURE.exists(), reason="real captured BBCA fixture not present"
)
cbdk_only = pytest.mark.skipif(
    not CBDK_FIXTURE.exists(), reason="real captured CBDK fixture not present"
)
bbri_only = pytest.mark.skipif(
    not (BBRI_BS_FIXTURE.exists() and BBRI_IS_FIXTURE.exists()),
    reason="real captured BBRI fixture pair not present",
)


def _bbca_tag_inventory() -> set[str]:
    result = extract_facts({"4220000.html": BBCA_FIXTURE.read_bytes()})
    return {fact.name for fact in result.facts if fact.name is not None}


def _cbdk_tag_inventory() -> set[str]:
    result = extract_facts({"instance.xbrl": CBDK_FIXTURE.read_bytes()})
    return {fact.name for fact in result.facts if fact.name is not None}


def _bbri_tag_inventory() -> set[str]:
    """BBRI's filer splits BS and IS across separate inline-XBRL members, unlike BBCA's
    single 4220000.html -- extract_facts takes the whole member mapping, so both are passed."""
    result = extract_facts(
        {
            "4220000.html": BBRI_BS_FIXTURE.read_bytes(),
            "4312000.html": BBRI_IS_FIXTURE.read_bytes(),
        }
    )
    return {fact.name for fact in result.facts if fact.name is not None}


# ---------------------------------------------------------------------------
# Task 2: items_for_ticker / statement_of / KNOWN_GAPS -- financial_items.py
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("ticker", ["BBCA", "BBRI"])
def test_items_for_ticker_banks_return_common_plus_bank_items(ticker: str) -> None:
    assert items_for_ticker(ticker) == frozenset(COMMON_ITEMS) | frozenset(BANK_ITEMS)


def test_items_for_ticker_cbdk_returns_common_plus_general_items() -> None:
    result = items_for_ticker("CBDK")
    assert result == frozenset(COMMON_ITEMS) | frozenset(GENERAL_ITEMS)


def test_items_for_ticker_cbdk_excludes_bank_only_interest_items() -> None:
    result = items_for_ticker("CBDK")
    item_keys = {item.item_key for item in result}
    assert "interest_income" not in item_keys
    assert "interest_expense" not in item_keys
    assert "npl_gross_ratio" not in item_keys


def test_items_for_ticker_is_case_and_whitespace_insensitive() -> None:
    assert items_for_ticker(" bbca ") == items_for_ticker("BBCA")


@bbca_only
def test_every_mapped_bank_item_name_exists_in_real_bbca_fixture() -> None:
    inventory = _bbca_tag_inventory()
    mapped_names = {item.xbrl_name for item in (*COMMON_ITEMS, *BANK_ITEMS)}
    missing = mapped_names - inventory
    assert not missing, f"mapped @name(s) absent from the real BBCA filing: {missing}"


@cbdk_only
def test_every_mapped_general_item_name_exists_in_real_cbdk_fixture() -> None:
    inventory = _cbdk_tag_inventory()
    mapped_names = {item.xbrl_name for item in (*COMMON_ITEMS, *GENERAL_ITEMS)}
    missing = mapped_names - inventory
    assert not missing, f"mapped @name(s) absent from the real CBDK filing: {missing}"


# 999.1. BANK_ITEMS entries BBCA files and BBRI does not. Every one is explained in
# engine/etl/financial_items.py's comments and/or KNOWN_GAPS. This tuple exists so that a
# NEW, UNDOCUMENTED divergence fails a test instead of silently producing a null ratio.
BBCA_ONLY_BANK_XBRL_NAMES: frozenset[str] = frozenset(
    {
        "idx-cor:CurrentAccounts",
        "idx-cor:SavingsDeposits",
        "idx-cor:TimeDeposits",
        "idx-cor:NonPerformingFinancingGross",
        "idx-cor:NonPerformingFinancingNet",
        "idx-cor:ProvisionDuringTheYearofAllowanceforImpairmentLossesonLoans",
    }
)


@bbri_only
def test_every_ratio_input_bank_item_exists_in_real_bbri_fixture() -> None:
    inventory = _bbri_tag_inventory()
    mapped = {item.xbrl_name for item in (*COMMON_ITEMS, *BANK_ITEMS)}
    missing = (mapped - BBCA_ONLY_BANK_XBRL_NAMES) - inventory
    assert not missing, (
        "mapped @name(s) absent from the real BBRI filing and not on the documented "
        f"BBCA-only list: {sorted(missing)}"
    )


@bbri_only
def test_bbri_divergences_are_exactly_the_documented_set() -> None:
    inventory = _bbri_tag_inventory()
    mapped = {item.xbrl_name for item in (*COMMON_ITEMS, *BANK_ITEMS)}
    actual_absent = mapped - inventory
    assert actual_absent == BBCA_ONLY_BANK_XBRL_NAMES, (
        "the BBCA/BBRI taxonomy divergence changed. Newly absent from BBRI: "
        f"{sorted(actual_absent - BBCA_ONLY_BANK_XBRL_NAMES)}; no longer absent: "
        f"{sorted(BBCA_ONLY_BANK_XBRL_NAMES - actual_absent)}. Update the constant AND the "
        "explanation in engine/etl/financial_items.py -- do not just widen the constant."
    )


def test_statement_of_returns_one_of_the_four_statement_types() -> None:
    for item in (*COMMON_ITEMS, *BANK_ITEMS, *GENERAL_ITEMS):
        assert statement_of(item) in ("IS", "BS", "CF", "RATIO")


def test_known_gaps_still_names_cbdk_marketing_sales() -> None:
    # D-03: still out of scope in 999.1 -- pre-sales is not an XBRL fact at all and needs a
    # manual-entry mechanism, not a compute step. Seeded as its own backlog item by 999.1-07.
    assert "cbdk_marketing_sales" in KNOWN_GAPS
    assert "pre-sales" in KNOWN_GAPS["cbdk_marketing_sales"].lower()


def test_known_gaps_no_longer_promises_a_phase_4_computation() -> None:
    # 999.1 computes all four. Leaving the old deferred-to-Phase-4 entries behind would make
    # this module lie about work that has now shipped -- documentation drift as a bug.
    for resolved in (
        "cbdk_net_gearing",
        "net_interest_margin",
        "current_savings_account_ratio",
        "credit_cost",
    ):
        assert resolved not in KNOWN_GAPS, (
            f"{resolved} is computed by engine/compute/ratios.py as of 999.1; its KNOWN_GAPS "
            "entry must be removed, not left promising a Phase 4 computation that never happened"
        )
    for reason in KNOWN_GAPS.values():
        assert isinstance(reason, str) and reason
        assert "Phase 4" not in reason


def test_known_gaps_records_the_bbri_npl_divergence() -> None:
    assert "bbri_npl_ratios" in KNOWN_GAPS
    assert "BBRI" in KNOWN_GAPS["bbri_npl_ratios"]


def test_module_docstring_records_the_bbri_verification() -> None:
    # 999.1-RESEARCH.md Pitfall 3: the module's own discipline claims empirical verification.
    # Until 999.1 that claim covered BBCA only. This asserts the docstring says so.
    import engine.etl.financial_items as module

    assert module.__doc__ is not None
    assert "BBRI" in module.__doc__


def test_no_mapped_item_maps_a_computed_ratio_to_a_tag() -> None:
    mapped_keys = {item.item_key for item in (*COMMON_ITEMS, *BANK_ITEMS, *GENERAL_ITEMS)}
    assert "net_interest_margin" not in mapped_keys
    assert "current_savings_account_ratio" not in mapped_keys
    assert "credit_cost" not in mapped_keys


def test_financial_item_is_frozen_and_hashable() -> None:
    item = COMMON_ITEMS[0]
    assert isinstance(item, FinancialItem)
    hash(item)  # frozen dataclasses must be hashable -- required for the frozenset ops above


# ---------------------------------------------------------------------------
# 999.1-01: context selection -- the current reporting period, never the prior one
# ---------------------------------------------------------------------------

_both_fixtures = pytest.mark.skipif(
    not (BBCA_FIXTURE.exists() and CBDK_FIXTURE.exists()),
    reason="real captured BBCA/CBDK fixtures not present",
)


def _payload_entries(
    fixture: Path, member: str, ticker: str, periode: str, tmp_path: Path
) -> dict[str, dict[str, object]]:
    archive = _build_zip({member: fixture.read_bytes()})
    index = _index_payload("inlineXBRL.zip", "/Portals/0/StaticData/x/inlineXBRL.zip")
    fetcher = _scripted_fetcher(
        [_FakeCurlResponse(), _json_response(index), _FakeCurlResponse(content=archive)]
    )
    conn, fake = _fake_conn()
    run_for_filing(
        conn, fetcher, ticker=ticker, year=2025, periode=periode, as_of=AS_OF, raw_dir=tmp_path
    )
    merged: dict[str, dict[str, object]] = {}
    for row in fake.cursor_obj.params_seq:
        merged.update(_jsonb_obj(row["payload"]))
    return merged


@bbca_only
def test_payload_selects_current_period_context(tmp_path: Path) -> None:
    entries = _payload_entries(BBCA_FIXTURE, "4220000.html", "BBCA", "audit", tmp_path)
    entry = entries["interest_income"]
    assert entry["value"] == "98912652000000"
    assert entry["context_ref"] == "CurrentYearDuration"


@bbca_only
def test_payload_carries_prior_period_from_the_same_filing(tmp_path: Path) -> None:
    entries = _payload_entries(BBCA_FIXTURE, "4220000.html", "BBCA", "audit", tmp_path)
    entry = entries["interest_income"]
    assert entry["prior_value"] == "94796454000000"
    assert entry["prior_context_ref"] == "PriorYearDuration"


@bbca_only
def test_payload_selects_current_instant_for_balance_sheet_items(tmp_path: Path) -> None:
    entries = _payload_entries(BBCA_FIXTURE, "4220000.html", "BBCA", "audit", tmp_path)
    entry = entries["current_accounts"]
    assert entry["value"] == "431010515000000"
    assert entry["context_ref"] == "CurrentYearInstant"


@_both_fixtures
def test_no_payload_entry_uses_a_dimensional_context(tmp_path: Path) -> None:
    entries: dict[str, dict[str, object]] = {}
    entries.update(_payload_entries(BBCA_FIXTURE, "4220000.html", "BBCA", "audit", tmp_path))
    entries.update(_payload_entries(CBDK_FIXTURE, "instance.xbrl", "CBDK", "tw3", tmp_path))
    assert entries
    for entry in entries.values():
        assert "_" not in cast("str", entry["context_ref"] or "")
        assert "_" not in cast("str", entry["prior_context_ref"] or "")


@cbdk_only
def test_cbdk_revenue_is_the_consolidated_current_year_value(tmp_path: Path) -> None:
    entries = _payload_entries(CBDK_FIXTURE, "instance.xbrl", "CBDK", "tw3", tmp_path)
    entry = entries["revenue"]
    assert entry["value"] == "2298139383000"
    assert entry["context_ref"] == "CurrentYearDuration"


@bbca_only
def test_reextract_from_cache_makes_zero_network_requests(tmp_path: Path) -> None:
    (tmp_path / "BBCA_2025_audit.zip").write_bytes(
        _build_zip({"4220000.html": BBCA_FIXTURE.read_bytes()})
    )
    conn, fake = _fake_conn()
    outcome = financials.reextract_from_cache(
        conn, ticker="BBCA", year=2025, periode="audit", as_of=AS_OF, raw_dir=tmp_path
    )
    assert outcome.status == "OK"
    assert outcome.rows_written > 0
    assert "ON CONFLICT (ticker, period, statement)" in fake.cursor_obj.sql


def test_reextract_from_cache_missing_archive_is_partial_not_a_crash(tmp_path: Path) -> None:
    conn, fake = _fake_conn()
    outcome = financials.reextract_from_cache(
        conn, ticker="BBCA", year=2025, periode="audit", as_of=AS_OF, raw_dir=tmp_path
    )
    assert outcome.status == "PARTIAL"
    assert outcome.reason == "no_cached_archive"
    assert outcome.rows_written == 0
    assert fake.cursor_obj.sql == ""


# ---------------------------------------------------------------------------
# Task 3: financials.py -- filing discovery, download, extraction, upsert
# ---------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def _no_real_sleep(monkeypatch: pytest.MonkeyPatch) -> None:
    # pace() is called between the index fetch and the archive download, and again
    # between filings in backfill() -- monkeypatch the seam so tests run instantly.
    monkeypatch.setattr(financials, "SLEEP", lambda seconds: None)


@dataclasses.dataclass
class _FakeCurlResponse:
    status_code: int = 200
    headers: Mapping[str, str] = dataclasses.field(default_factory=dict)
    text: str = ""
    content: bytes = b""


class _FakeCurlSession:
    def __init__(self, responses: Sequence[_FakeCurlResponse]) -> None:
        self.calls: list[str] = []
        self._responses = list(responses)

    def get(
        self, url: str, *, headers: dict[str, str] | None = None, timeout: int = 0
    ) -> _FakeCurlResponse:
        self.calls.append(url)
        return self._responses.pop(0) if self._responses else _FakeCurlResponse()


class _FakeFetchOne:
    def __init__(self, result: tuple[int] | None) -> None:
        self._result = result

    def fetchone(self) -> tuple[int] | None:
        return self._result


class _FakeCursor:
    def __init__(self) -> None:
        self.sql = ""
        self.params_seq: list[Mapping[str, object]] = []

    def __enter__(self) -> _FakeCursor:
        return self

    def __exit__(self, *exc_info: object) -> None:
        return None

    def executemany(self, sql: str, params_seq: Sequence[Mapping[str, object]]) -> None:
        self.sql = sql
        self.params_seq = list(params_seq)


class _FakeFinancialsConn:
    """Supports both run_log's conn.execute(...) (already_done/start_run/finish_run)
    and db.upsert_many's conn.cursor() -- the two access patterns run_for_filing
    exercises in a single pipeline."""

    def __init__(self, *, already_done: bool = False) -> None:
        self.cursor_obj = _FakeCursor()
        self.execute_calls: list[tuple[str, object]] = []
        self._already_done = already_done

    def cursor(self) -> _FakeCursor:
        return self.cursor_obj

    def execute(self, sql: str, params: object = None) -> _FakeFetchOne:
        self.execute_calls.append((sql, params))
        if "SELECT 1 FROM etl_run_log" in sql:
            return _FakeFetchOne((1,) if self._already_done else None)
        return _FakeFetchOne(None)


def _fake_conn(
    *, already_done: bool = False
) -> tuple[psycopg.Connection[Any], _FakeFinancialsConn]:
    conn = _FakeFinancialsConn(already_done=already_done)
    return cast("psycopg.Connection[Any]", conn), conn


def _index_payload(file_name: str, file_path: str) -> dict[str, object]:
    return {"Results": [{"Attachments": [{"File_Name": file_name, "File_Path": file_path}]}]}


def _build_zip(members: Mapping[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as archive:
        for name, data in members.items():
            archive.writestr(name, data)
    return buf.getvalue()


def _json_response(payload: object) -> _FakeCurlResponse:
    return _FakeCurlResponse(
        status_code=200,
        headers={"content-type": "application/json"},
        text=json.dumps(payload),
    )


def _scripted_fetcher(responses: Sequence[_FakeCurlResponse]) -> CurlCffiFetcher:
    session = _FakeCurlSession(responses)
    return CurlCffiFetcher(session_factory=lambda: session)


def _jsonb_obj(value: object) -> Any:
    assert isinstance(value, Jsonb)
    return value.obj


AS_OF = dt.date(2026, 8, 15)


def test_pick_xbrl_attachment_finds_inline_html_and_strips_portals_prefix() -> None:
    payload = _index_payload("inlineXBRL.zip", "/Portals/0/StaticData/x/inlineXBRL.zip")
    assert pick_xbrl_attachment(payload) == "/StaticData/x/inlineXBRL.zip"


def test_pick_xbrl_attachment_finds_instance_zip() -> None:
    payload = _index_payload("instance.zip", "/Portals/0/StaticData/y/instance.zip")
    assert pick_xbrl_attachment(payload) == "/StaticData/y/instance.zip"


def test_pick_xbrl_attachment_none_when_no_xbrl_or_instance_zip_present() -> None:
    payload = _index_payload("annual_report.pdf", "/Portals/0/StaticData/z/annual_report.pdf")
    assert pick_xbrl_attachment(payload) is None


@pytest.mark.parametrize(
    "periode,expected",
    [("audit", "2025FY"), ("tw1", "2025Q1"), ("tw2", "2025Q2"), ("tw3", "2025Q3")],
)
def test_period_label_maps_all_four_periode_values(periode: str, expected: str) -> None:
    assert period_label(2025, periode) == expected


def test_period_label_unknown_periode_raises() -> None:
    with pytest.raises(ValueError):
        period_label(2025, "bogus")


@bbca_only
def test_bbca_shaped_filing_produces_rows_with_inline_html_format_and_nonempty_payload(
    tmp_path: Path,
) -> None:
    archive = _build_zip({"4220000.html": BBCA_FIXTURE.read_bytes()})
    index = _index_payload("inlineXBRL.zip", "/Portals/0/StaticData/bbca/inlineXBRL.zip")
    fetcher = _scripted_fetcher(
        [
            _FakeCurlResponse(),  # warm-up
            _json_response(index),  # filing index
            _FakeCurlResponse(content=archive),  # archive download
        ]
    )
    conn, fake = _fake_conn()

    outcome = run_for_filing(
        conn,
        fetcher,
        ticker="BBCA",
        year=2025,
        periode="audit",
        as_of=AS_OF,
        raw_dir=tmp_path,
    )

    assert outcome.status == "OK"
    assert outcome.rows_written > 0
    assert fake.cursor_obj.sql != ""
    for row in fake.cursor_obj.params_seq:
        assert row["xbrl_format"] == "inline_html"
        assert _jsonb_obj(row["payload"])  # non-empty mapping


@cbdk_only
def test_cbdk_shaped_filing_produces_rows_with_classic_instance_format(tmp_path: Path) -> None:
    archive = _build_zip({"instance.xbrl": CBDK_FIXTURE.read_bytes()})
    index = _index_payload("instance.zip", "/Portals/0/StaticData/cbdk/instance.zip")
    fetcher = _scripted_fetcher(
        [
            _FakeCurlResponse(),
            _json_response(index),
            _FakeCurlResponse(content=archive),
        ]
    )
    conn, fake = _fake_conn()

    outcome = run_for_filing(
        conn,
        fetcher,
        ticker="CBDK",
        year=2025,
        periode="tw3",
        as_of=AS_OF,
        raw_dir=tmp_path,
    )

    assert outcome.status == "OK"
    assert outcome.rows_written > 0
    for row in fake.cursor_obj.params_seq:
        assert row["xbrl_format"] == "classic_instance"


@bbca_only
def test_unmapped_tags_nonempty_and_distinct_for_a_real_filing(tmp_path: Path) -> None:
    archive = _build_zip({"4220000.html": BBCA_FIXTURE.read_bytes()})
    index = _index_payload("inlineXBRL.zip", "/Portals/0/StaticData/bbca/inlineXBRL.zip")
    fetcher = _scripted_fetcher(
        [_FakeCurlResponse(), _json_response(index), _FakeCurlResponse(content=archive)]
    )
    conn, fake = _fake_conn()

    outcome = run_for_filing(
        conn, fetcher, ticker="BBCA", year=2025, periode="audit", as_of=AS_OF, raw_dir=tmp_path
    )

    assert outcome.status == "OK"
    row = fake.cursor_obj.params_seq[0]
    unmapped = _jsonb_obj(row["unmapped_tags"])
    assert isinstance(unmapped, list)
    assert len(unmapped) > 0
    assert len(unmapped) == len(set(unmapped))


@bbca_only
def test_payload_values_are_json_strings_not_floats(tmp_path: Path) -> None:
    archive = _build_zip({"4220000.html": BBCA_FIXTURE.read_bytes()})
    index = _index_payload("inlineXBRL.zip", "/Portals/0/StaticData/bbca/inlineXBRL.zip")
    fetcher = _scripted_fetcher(
        [_FakeCurlResponse(), _json_response(index), _FakeCurlResponse(content=archive)]
    )
    conn, fake = _fake_conn()

    run_for_filing(
        conn, fetcher, ticker="BBCA", year=2025, periode="audit", as_of=AS_OF, raw_dir=tmp_path
    )

    saw_a_value = False
    for row in fake.cursor_obj.params_seq:
        for entry in _jsonb_obj(row["payload"]).values():
            if entry["value"] is not None:
                assert isinstance(entry["value"], str)
                saw_a_value = True
    assert saw_a_value


def test_no_xbrl_attachment_yields_partial_with_zero_upserts(tmp_path: Path) -> None:
    index = _index_payload("annual_report.pdf", "/Portals/0/StaticData/bbca/annual_report.pdf")
    fetcher = _scripted_fetcher([_FakeCurlResponse(), _json_response(index)])
    conn, fake = _fake_conn()

    outcome = run_for_filing(
        conn, fetcher, ticker="BBCA", year=2025, periode="audit", as_of=AS_OF, raw_dir=tmp_path
    )

    assert outcome.status == "PARTIAL"
    assert outcome.reason == "no_xbrl_attachment"
    assert fake.cursor_obj.sql == ""


def test_zero_mapped_items_yields_partial_with_no_items_matched(tmp_path: Path) -> None:
    # A well-formed inline-XBRL member carrying only tags that are NOT in the D-09
    # mapping -- every expected statement for this ticker ends up empty.
    unrelated_html = (
        b'<?xml version="1.0"?><html xmlns:ix="http://www.xbrl.org/2008/inlineXBRL">'
        b'<body><ix:nonFraction name="idx-cor:SomeUnmappedTag" contextRef="c1" '
        b'unitRef="IDR" scale="6">1</ix:nonFraction></body></html>'
    )
    archive = _build_zip({"1000000.html": unrelated_html})
    index = _index_payload("inlineXBRL.zip", "/Portals/0/StaticData/cbdk/inlineXBRL.zip")
    fetcher = _scripted_fetcher(
        [_FakeCurlResponse(), _json_response(index), _FakeCurlResponse(content=archive)]
    )
    conn, fake = _fake_conn()

    outcome = run_for_filing(
        conn, fetcher, ticker="CBDK", year=2025, periode="tw3", as_of=AS_OF, raw_dir=tmp_path
    )

    assert outcome.status == "PARTIAL"
    assert outcome.reason is not None
    assert outcome.reason.startswith("no_items_matched:")
    assert fake.cursor_obj.sql == ""


def test_oversized_archive_yields_stale_no_extraction_attempted(tmp_path: Path) -> None:
    index = _index_payload("inlineXBRL.zip", "/Portals/0/StaticData/bbca/inlineXBRL.zip")
    oversized = _FakeCurlResponse(
        headers={"content-length": str(financials.MAX_ARCHIVE_BYTES + 1)},
        content=b"irrelevant-small-body",
    )
    fetcher = _scripted_fetcher([_FakeCurlResponse(), _json_response(index), oversized])
    conn, fake = _fake_conn()

    outcome = run_for_filing(
        conn, fetcher, ticker="BBCA", year=2025, periode="audit", as_of=AS_OF, raw_dir=tmp_path
    )

    assert outcome.status == "STALE"
    assert fake.cursor_obj.sql == ""
    assert list(tmp_path.iterdir()) == []  # nothing cached -- refused before any write


@bbca_only
def test_upsert_uses_ticker_period_statement_conflict_key(tmp_path: Path) -> None:
    archive = _build_zip({"4220000.html": BBCA_FIXTURE.read_bytes()})
    index = _index_payload("inlineXBRL.zip", "/Portals/0/StaticData/bbca/inlineXBRL.zip")
    fetcher = _scripted_fetcher(
        [_FakeCurlResponse(), _json_response(index), _FakeCurlResponse(content=archive)]
    )
    conn, fake = _fake_conn()

    run_for_filing(
        conn, fetcher, ticker="BBCA", year=2025, periode="audit", as_of=AS_OF, raw_dir=tmp_path
    )

    assert "ON CONFLICT (ticker, period, statement)" in fake.cursor_obj.sql


def test_already_ok_run_key_performs_zero_fetches(tmp_path: Path) -> None:
    fetcher = _scripted_fetcher([])  # any call here is a bug -- the gate must short-circuit
    conn, fake = _fake_conn(already_done=True)

    outcome = run_for_filing(
        conn, fetcher, ticker="BBCA", year=2025, periode="audit", as_of=AS_OF, raw_dir=tmp_path
    )

    assert outcome.status == "OK"
    assert outcome.reason == "skipped"
    session = cast("_FakeCurlSession", fetcher._session)
    assert session.calls == []
    assert fake.cursor_obj.sql == ""


@bbca_only
def test_backfill_walks_the_full_cross_product(tmp_path: Path) -> None:
    archive = _build_zip({"4220000.html": BBCA_FIXTURE.read_bytes()})
    index = _index_payload("inlineXBRL.zip", "/Portals/0/StaticData/bbca/inlineXBRL.zip")
    # Two tickers x one year x one periode -- 2 filings, 3 fake responses each.
    fetcher = _scripted_fetcher(
        [
            _FakeCurlResponse(),
            _json_response(index),
            _FakeCurlResponse(content=archive),
            _FakeCurlResponse(),
            _json_response(index),
            _FakeCurlResponse(content=archive),
        ]
    )
    conn, _fake = _fake_conn()

    outcomes = backfill(
        conn,
        fetcher,
        tickers=["BBCA", "BBRI"],
        years=[2025],
        periodes=["audit"],
        as_of=AS_OF,
        raw_dir=tmp_path,
    )

    assert len(outcomes) == 2
    assert all(isinstance(o, RunOutcome) for o in outcomes)
    assert {o.ticker for o in outcomes} == {"BBCA", "BBRI"}
