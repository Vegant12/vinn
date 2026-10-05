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

Phase 999.1 extended this module with the raw components four ratios consume (NIM's
earning-asset basket, CASA's deposit components, credit cost's impairment charge, net
gearing's interest-bearing debt basket) and, in doing so, closed the verification hole
this docstring's own discipline had left open: until 999.1 there was NO BBRI fixture in
engine/tests/fixtures/, so every BANK_ITEMS entry was verified against BBCA and merely
ASSUMED for BBRI. That assumption was wrong in four places -- BBRI files none of
idx-cor:CurrentAccounts, SavingsDeposits, TimeDeposits, NonPerformingFinancingGross/Net,
and does not file ProvisionDuringTheYearofAllowanceforImpairmentLossesonLoans either.
BANK_ITEMS is now verified against both banks' real filings, and the divergences are
recorded in KNOWN_GAPS and in the comments on the affected entries rather than hidden.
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
    # --- 999.1 / NIM denominator. "Average earning assets" is NOT a single filed tag
    # (999.1-RESEARCH.md Pitfall 1, confirmed: no idx-cor:EarningAssets exists in either
    # bank's filing). It is a basket the ratio registry sums. Each component below is a
    # separately filed balance-sheet line the taxonomy tracks in its own right.
    FinancialItem("loans_third_parties", "idx-cor:LoansThirdParties", "BS", "IDR"),
    FinancialItem("loans_related_parties", "idx-cor:LoansRelatedParties", "BS", "IDR"),
    FinancialItem(
        "placements_third_parties",
        "idx-cor:PlacementsWithBankIndonesiaAndOtherBanksThirdParties",
        "BS",
        "IDR",
    ),
    FinancialItem(
        "placements_related_parties",
        "idx-cor:PlacementsWithBankIndonesiaAndOtherBanksRelatedParties",
        "BS",
        "IDR",
    ),
    FinancialItem(
        "marketable_securities_third_parties",
        "idx-cor:MarketableSecuritiesThirdParties",
        "BS",
        "IDR",
    ),
    FinancialItem(
        "marketable_securities_related_parties",
        "idx-cor:MarketableSecuritiesRelatedParties",
        "BS",
        "IDR",
    ),
    FinancialItem(
        "current_accounts_with_bi", "idx-cor:CurrentAccountsWithBankIndonesia", "BS", "IDR"
    ),
    FinancialItem(
        "current_accounts_with_banks_third_parties",
        "idx-cor:CurrentAccountsWithOtherBanksThirdParties",
        "BS",
        "IDR",
    ),
    FinancialItem(
        "current_accounts_with_banks_related_parties",
        "idx-cor:CurrentAccountsWithOtherBanksRelatedParties",
        "BS",
        "IDR",
    ),
    # BBCA files these two with real values (201.8trn and 207.7trn at FY2025); BBRI files both
    # nil, carrying the same economics inside marketable_securities_related_parties instead.
    # A nil-filed component contributes 0 to the basket -- see engine/compute/ratios.py.
    FinancialItem("government_bonds", "idx-cor:GovernmentBonds", "BS", "IDR"),
    FinancialItem("other_financial_assets", "idx-cor:OtherFinancialAssets", "BS", "IDR"),
    # --- 999.1 / CASA numerator and denominator. The COMPONENT pairs, not the aggregates
    # already mapped above as current_accounts/savings_deposits/time_deposits: BBRI files
    # NONE of those three aggregates, only these six components (measured 2026-08-27 against
    # var/raw/BBRI_2025_audit.zip). The aggregates stay mapped because BBCA does file them
    # and they are a useful cross-check, but the CASA registry entry uses the components,
    # because only the components are portable across both banks in BANK_TICKERS.
    FinancialItem(
        "current_accounts_third_parties", "idx-cor:CurrentAccountsThirdParties", "BS", "IDR"
    ),
    FinancialItem(
        "current_accounts_related_parties", "idx-cor:CurrentAccountsRelatedParties", "BS", "IDR"
    ),
    FinancialItem("savings_third_parties", "idx-cor:SavingsThirdParties", "BS", "IDR"),
    FinancialItem("savings_related_parties", "idx-cor:SavingsRelatedParties", "BS", "IDR"),
    FinancialItem("time_deposits_third_parties", "idx-cor:TimeDepositsThirdParties", "BS", "IDR"),
    FinancialItem(
        "time_deposits_related_parties", "idx-cor:TimeDepositsRelatedParties", "BS", "IDR"
    ),
    # --- 999.1 / credit-cost numerator. BOTH are typed "IS", deliberately: 999.1-01's
    # context selection resolves an IS item against CurrentYearDuration, which is what makes
    # these the period PROVISIONING CHARGE rather than the cumulative balance-sheet
    # allowance stock (999.1-RESEARCH.md Pitfall 2). The same @name can appear in an instant
    # context on the balance sheet; the statement field is what keeps us on the flow.
    # Two entries, not one, because the two banks file different tags: BBCA files
    # ProvisionDuringTheYear... and does not file AllowancesForImpairmentLosses... with a
    # duration value; BBRI is the exact inverse. The registry resolves them with an any_of
    # group, so neither bank silently loses credit cost.
    FinancialItem(
        "loan_impairment_charge",
        "idx-cor:ProvisionDuringTheYearofAllowanceforImpairmentLossesonLoans",
        "IS",
        "IDR",
    ),
    FinancialItem(
        "earning_asset_impairment_charge",
        "idx-cor:AllowancesForImpairmentLossesOnEarningsAssets",
        "IS",
        "IDR",
    ),
)

GENERAL_ITEMS: tuple[FinancialItem, ...] = (
    FinancialItem("cash_and_equivalents", "idx-cor:CashAndCashEquivalents", "BS", "IDR"),
    FinancialItem("revenue", "idx-cor:SalesAndRevenue", "IS", "IDR"),
    FinancialItem("gross_profit", "idx-cor:GrossProfit", "IS", "IDR"),
    FinancialItem("real_estate_assets", "idx-cor:RealEstateAssets", "BS", "IDR"),
    FinancialItem("land", "idx-cor:Land", "BS", "IDR"),
    FinancialItem("land_under_development", "idx-cor:LandUnderDevelopmentInventory", "BS", "IDR"),
    # --- 999.1 / net-gearing numerator: the interest-bearing debt basket. There is no single
    # aggregate debt tag. idx-cor:TotalBankLoanGross LOOKS like one and is NOT: it occurs 180
    # times in CBDK's filing, entirely in dimensional per-lender/per-currency note-schedule
    # contexts (e.g. CurrentYearInstant_2691000a_BankCentralAsiaTbkMember_IDRMember) with no
    # undimensioned fact, so 999.1-01's context selection would resolve it to null. This
    # refutes 999.1-RESEARCH.md Assumption A4; measured 2026-08-27.
    #
    # Deliberately EXCLUDED per standard net-gearing convention: TradePayables, TaxesPayable,
    # DividendsPayable, ProjectPayables, RetentionPayables -- non-interest-bearing operating
    # liabilities. Finance-lease liabilities ARE included (both entries below), an explicit
    # choice the operator signs off in plan 999.1-04; IFRS 16 makes it genuinely debatable.
    FinancialItem("short_term_bank_loans", "idx-cor:ShortTermBankLoans", "BS", "IDR"),
    FinancialItem("short_term_non_bank_loans", "idx-cor:ShortTermNonBankLoans", "BS", "IDR"),
    FinancialItem(
        "current_maturities_bank_loans", "idx-cor:CurrentMaturitiesOfBankLoans", "BS", "IDR"
    ),
    FinancialItem("long_term_bank_loans", "idx-cor:LongTermBankLoans", "BS", "IDR"),
    FinancialItem(
        "current_maturities_bonds", "idx-cor:CurrentMaturitiesOfBondsPayable", "BS", "IDR"
    ),
    FinancialItem("long_term_bonds", "idx-cor:LongTermBondsPayable", "BS", "IDR"),
    FinancialItem(
        "current_maturities_notes", "idx-cor:CurrentMaturitiesOfNotesPayable", "BS", "IDR"
    ),
    FinancialItem("long_term_notes", "idx-cor:LongTermNotesPayable", "BS", "IDR"),
    FinancialItem(
        "current_maturities_medium_term_notes",
        "idx-cor:CurrentMaturitiesOfMediumTermNotes",
        "BS",
        "IDR",
    ),
    FinancialItem("long_term_medium_term_notes", "idx-cor:LongTermMediumTermNotes", "BS", "IDR"),
    FinancialItem(
        "current_maturities_finance_lease",
        "idx-cor:CurrentMaturitiesOfFinanceLeaseLiabilities",
        "BS",
        "IDR",
    ),
    FinancialItem(
        "long_term_finance_lease", "idx-cor:LongTermFinanceLeaseLiabilities", "BS", "IDR"
    ),
)

# D-09 candidates with NO real filed XBRL fact -- named explicitly rather than mapped
# to a plausible-looking tag that would silently return nothing (03-RESEARCH.md
# Pitfall 3). No entry here maps a ratio that must be COMPUTED to a tag -- the mapping
# above stores raw filed components only; engine/compute/ratios.py (Phase 999.1)
# computes the ratios from those.
KNOWN_GAPS: dict[str, str] = {
    "cbdk_marketing_sales": (
        "Property pre-sales / marketing sales is not an idx-cor tag "
        "(0 matches across 539 real tags in CBDK's own filing). Sourced from company "
        "presentations/press releases, not the financial-statement XBRL. Data gap for "
        "CBDK's pre-sales-growth invalidator."
    ),
    "bbri_npl_ratios": (
        "BBRI does not file idx-cor:NonPerformingFinancingGross or ...Net at all "
        "(verified against var/raw/BBRI_2025_audit.zip, 2026-08-27). The npl_gross_ratio / "
        "npl_net_ratio BANK_ITEMS entries above therefore resolve for BBCA only. Pre-existing "
        "since Phase 3 and unnoticed because no BBRI fixture existed; recorded here rather "
        "than fixed, because no ratio this phase computes consumes them."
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


# IND-08: statements whose CurrentYearDuration values are year-to-date CUMULATIVE in IDX
# quarterly filings (measured: BBCA 2025 interest income tw1 24.37T -> FY 98.91T).
FLOW_STATEMENTS: frozenset[Statement] = frozenset({"IS", "CF"})


def flow_item_keys() -> frozenset[str]:
    return frozenset(
        i.item_key
        for i in (*COMMON_ITEMS, *BANK_ITEMS, *GENERAL_ITEMS)
        if i.statement in FLOW_STATEMENTS
    )
