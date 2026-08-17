"""engine/risk/limits.py -- RISK-01..06. Every limit constant, transcribed verbatim from
`policy/IPS.md`.

Blueprint §7.3's own defaults (8% single position / 4% conviction<=3 / 30% sector / 55%
top-5) are DELIBERATELY NOT USED anywhere in this module. `policy/IPS.md`'s own words
("## Position Sizing"):

    "These are deliberately looser than blueprint §7.3's defaults (8% / 4% / 30% / 55%),
    set by the operator for a sub-five-position book. Blueprint §7.3's numbers do not apply
    to this project -- they were derived for a diversified book this portfolio is not yet
    at, and applying them verbatim would fire the risk checker on every single run until
    the book diversifies, training the operator to ignore it."

A change to any constant below requires a `RISK_RULESET_VER` bump (see
`engine/risk/version.py` for the exact procedure) because it changes numeric risk-verdict
output.
"""
from __future__ import annotations

from decimal import Decimal
from typing import Literal

# policy/IPS.md "## Position Sizing"
SINGLE_POSITION_CAP_PCT = Decimal("30")        # informational only: the per-position cap
CONVICTION_LOW_CAP_PCT = Decimal("15")         #   actually applied is read from
CONVICTION_LOW_THRESHOLD = 3                   #   position.position_cap_pct, NOT re-derived
                                               #   here (05-RESEARCH Pattern 6). These three
                                               #   constants exist ONLY to power
                                               #   check_single_position's non-binding
                                               #   cap_coupling_ok sanity check.
SECTOR_CAP_PCT = Decimal("50")
TOP5_CAP_PCT = Decimal("90")
TOP5_COUNT = 5

# policy/IPS.md "## Liquidity": position value <= 20 x adtv20_idr / 100
LIQUIDITY_MULTIPLE = Decimal("20")
LIQUIDITY_DIVISOR = Decimal("100")

# policy/IPS.md "## Grandfathered Breaches" -> "How Phase 5 must treat it (RISK-04)": the
# top-5 line is marked "Compliant" in IPS.md's grandfather table and its own
# "## Position Sizing" row records "Warn" as the action on breach, unlike the other three
# rows which all say "Block increase". check_top5_concentration therefore never returns
# BLOCK -- this constant is that decision, named rather than inlined as a magic string.
TOP5_BREACH_VERDICT: Literal["WARN"] = "WARN"

# policy/IPS.md / blueprint 7.3: ">= 3 positions with 120d return corr > 0.75 -> Warn"
CORRELATION_THRESHOLD = Decimal("0.75")
CORRELATION_WINDOW_DAYS = 120        # trading-day returns, not calendar days
CORRELATION_MIN_CLUSTER = 3
