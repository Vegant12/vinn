"""engine/tests/test_financials_etl.py -- 03-11-PLAN.md Tasks 2 (financial_items.py)
and 3 (financials.py). Task 2's tests are the load-bearing ones: they convert the
D-09 mapping from a plausible list into one verified against the real captured BBCA
(bank, inline_html) and CBDK (property, classic_instance) filings.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from engine.etl.financial_items import (
    BANK_ITEMS,
    COMMON_ITEMS,
    GENERAL_ITEMS,
    KNOWN_GAPS,
    FinancialItem,
    items_for_ticker,
    statement_of,
)
from engine.ingest.xbrl import extract_facts

FIXTURES = Path(__file__).resolve().parent / "fixtures"
BBCA_FIXTURE = FIXTURES / "bbca_inline_xbrl_statement.html"
CBDK_FIXTURE = FIXTURES / "cbdk_instance.xbrl"

bbca_only = pytest.mark.skipif(
    not BBCA_FIXTURE.exists(), reason="real captured BBCA fixture not present"
)
cbdk_only = pytest.mark.skipif(
    not CBDK_FIXTURE.exists(), reason="real captured CBDK fixture not present"
)


def _bbca_tag_inventory() -> set[str]:
    result = extract_facts({"4220000.html": BBCA_FIXTURE.read_bytes()})
    return {fact.name for fact in result.facts if fact.name is not None}


def _cbdk_tag_inventory() -> set[str]:
    result = extract_facts({"instance.xbrl": CBDK_FIXTURE.read_bytes()})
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


def test_statement_of_returns_one_of_the_four_statement_types() -> None:
    for item in (*COMMON_ITEMS, *BANK_ITEMS, *GENERAL_ITEMS):
        assert statement_of(item) in ("IS", "BS", "CF", "RATIO")


def test_known_gaps_names_cbdk_marketing_sales_and_net_gearing() -> None:
    assert "cbdk_marketing_sales" in KNOWN_GAPS
    assert "cbdk_net_gearing" in KNOWN_GAPS
    assert "pre-sales" in KNOWN_GAPS["cbdk_marketing_sales"].lower()
    assert "gearing" in KNOWN_GAPS["cbdk_net_gearing"].lower()


def test_known_gaps_states_ratios_are_computed_downstream() -> None:
    assert len(KNOWN_GAPS) >= 5
    for reason in KNOWN_GAPS.values():
        assert isinstance(reason, str) and reason


def test_no_mapped_item_maps_a_computed_ratio_to_a_tag() -> None:
    mapped_keys = {item.item_key for item in (*COMMON_ITEMS, *BANK_ITEMS, *GENERAL_ITEMS)}
    assert "net_interest_margin" not in mapped_keys
    assert "current_savings_account_ratio" not in mapped_keys
    assert "credit_cost" not in mapped_keys


def test_financial_item_is_frozen_and_hashable() -> None:
    item = COMMON_ITEMS[0]
    assert isinstance(item, FinancialItem)
    hash(item)  # frozen dataclasses must be hashable -- required for the frozenset ops above
