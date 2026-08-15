"""engine/etl/financial_items.py -- D-09's ~15-20 core line-item mapping, split by
sector because the idx-cor-2020-01-01 taxonomy is genuinely sector-differentiated
within the same namespace (03-RESEARCH.md Pitfall 3).

Every `xbrl_name` below was selected empirically: `engine.ingest.xbrl.extract_facts`
was run over the real captured BBCA (bank, inline_html) and CBDK (property, classic_
instance) fixtures and each candidate tag was matched against the actual @name
inventory those filings carry -- never guessed. `KNOWN_GAPS` records the handful of
D-09 candidates that do NOT exist as a filed XBRL fact for either sector, with a
one-line reason, rather than mapping them to a plausible-looking tag that would
silently return nothing.

Sector taxonomy difference confirmed live: banks (BBCA/BBRI) file `idx-cor:Cash`;
CBDK (a general/property issuer) files `idx-cor:CashAndCashEquivalents`. Both cover
the same underlying concept, so both live under the SAME item_key
("cash_and_equivalents") but in the sector-specific tuple (BANK_ITEMS / GENERAL_ITEMS)
rather than COMMON_ITEMS -- COMMON_ITEMS is reserved for items whose @name is
literally identical across both real filings (Assets/Liabilities/Equity/ProfitLoss).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

Statement = Literal["IS", "BS", "CF", "RATIO"]  # matches infra/schema.sql's CHECK

# Banks file interest income/expense, deposit and NPL-ratio facts that a property
# issuer's taxonomy simply does not carry (03-RESEARCH.md Pitfall 3). Every other
# tracked ticker gets GENERAL_ITEMS. D-01's tracked universe beyond these three
# (PANI/PTRO/AMMN/RAJA) is not yet sector-classified against a real filing -- adding
# one here without verifying its own real tag inventory would repeat the mistake this
# module exists to avoid, so they are deliberately left to default to GENERAL_ITEMS
# until a plan captures and inspects their filings too.
BANK_TICKERS: frozenset[str] = frozenset({"BBCA", "BBRI"})


@dataclass(frozen=True)
class FinancialItem:
    item_key: str  # stable internal name Phase 4 reads, independent of sector/@name
    xbrl_name: str  # the real 'idx-cor:...'/'idx-dei:...' @name, verified against a
    # real filing's tag inventory (see the module-level tests)
    statement: Statement
    unit: Literal["IDR", "ratio"]


COMMON_ITEMS: tuple[FinancialItem, ...] = (
    FinancialItem("total_assets", "idx-cor:Assets", "BS", "IDR"),
    FinancialItem("total_liabilities", "idx-cor:Liabilities", "BS", "IDR"),
    FinancialItem("total_equity", "idx-cor:Equity", "BS", "IDR"),
    FinancialItem("net_income", "idx-cor:ProfitLoss", "IS", "IDR"),
)

BANK_ITEMS: tuple[FinancialItem, ...] = (
    FinancialItem("cash_and_equivalents", "idx-cor:Cash", "BS", "IDR"),
    FinancialItem("interest_income", "idx-cor:InterestIncome", "IS", "IDR"),
    FinancialItem("interest_expense", "idx-cor:InterestExpenses", "IS", "IDR"),
    FinancialItem("current_accounts", "idx-cor:CurrentAccounts", "BS", "IDR"),
    FinancialItem("savings_deposits", "idx-cor:SavingsDeposits", "BS", "IDR"),
    FinancialItem("time_deposits", "idx-cor:TimeDeposits", "BS", "IDR"),
    # Verified present: BBCA's real filing carries a real ratio value (0.01706) here,
    # not a placeholder -- Islamic-finance terminology ("Financing" not "Loans") is
    # used generically for conventional banks too, confirmed live.
    FinancialItem("npl_gross_ratio", "idx-cor:NonPerformingFinancingGross", "RATIO", "ratio"),
    FinancialItem("npl_net_ratio", "idx-cor:NonPerformingFinancingNet", "RATIO", "ratio"),
)

GENERAL_ITEMS: tuple[FinancialItem, ...] = (
    FinancialItem("cash_and_equivalents", "idx-cor:CashAndCashEquivalents", "BS", "IDR"),
    FinancialItem("revenue", "idx-cor:SalesAndRevenue", "IS", "IDR"),
    FinancialItem("gross_profit", "idx-cor:GrossProfit", "IS", "IDR"),
    FinancialItem("real_estate_assets", "idx-cor:RealEstateAssets", "BS", "IDR"),
    FinancialItem("land", "idx-cor:Land", "BS", "IDR"),
    FinancialItem(
        "land_under_development", "idx-cor:LandUnderDevelopmentInventory", "BS", "IDR"
    ),
)

# D-09 candidates with NO real filed XBRL fact -- named explicitly rather than mapped
# to a plausible-looking tag that would silently return nothing (03-RESEARCH.md
# Pitfall 3). No entry here maps a ratio that must be COMPUTED to a tag -- see the
# margin/deposit-mix/credit-cost entries below -- the mapping above stores raw filed
# components only; Phase 4's indicator layer computes the ratios from those.
KNOWN_GAPS: dict[str, str] = {
    "cbdk_marketing_sales": (
        "Property pre-sales / marketing sales is not an idx-cor tag "
        "(0 matches across 539 real tags in CBDK's own filing). Sourced from company "
        "presentations/press releases, not the financial-statement XBRL. Data gap for "
        "CBDK's pre-sales-growth invalidator."
    ),
    "cbdk_net_gearing": (
        "Net gearing is not an idx-cor tag; computable downstream from "
        "interest-bearing debt and cash, which ARE tagged. Phase 4 computation, not a "
        "Phase 3 fact."
    ),
    "net_interest_margin": (
        "Net interest margin is not filed as an XBRL fact. Compute in Phase 4 from "
        "InterestIncome / InterestExpenses and average earning assets."
    ),
    "current_savings_account_ratio": (
        "CASA ratio is not filed as an XBRL fact. Compute in Phase 4 from "
        "CurrentAccounts + SavingsDeposits over total deposits."
    ),
    "credit_cost": (
        "Credit cost is not filed as an XBRL fact. Compute in Phase 4 from impairment "
        "provisions over average loans."
    ),
}


def items_for_ticker(ticker: str) -> frozenset[FinancialItem]:
    """COMMON_ITEMS plus the sector-specific set -- BANK_ITEMS for BBCA/BBRI,
    GENERAL_ITEMS for every other tracked ticker (currently CBDK)."""
    normalized = ticker.strip().upper()
    sector_items = BANK_ITEMS if normalized in BANK_TICKERS else GENERAL_ITEMS
    return frozenset(COMMON_ITEMS) | frozenset(sector_items)


def statement_of(item: FinancialItem) -> Statement:
    return item.statement
