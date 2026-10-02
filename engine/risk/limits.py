"""engine/risk/limits.py -- RISK-02, RISK-05. Every remaining limit constant, transcribed from
`policy/IPS.md` (`## Liquidity`) and blueprint 7.3 (correlated clusters). The position-sizing
constants were removed 2026-10-02 (Phase 17); IPS.md now states no position-size limit applies.
A change to any constant below requires a RISK_RULESET_VER bump (see engine/risk/version.py).
"""
from __future__ import annotations

from decimal import Decimal

# policy/IPS.md "## Liquidity": position value <= 20 x adtv20_idr / 100
LIQUIDITY_MULTIPLE = Decimal("20")
LIQUIDITY_DIVISOR = Decimal("100")

# policy/IPS.md / blueprint 7.3: ">= 3 positions with 120d return corr > 0.75 -> Warn"
CORRELATION_THRESHOLD = Decimal("0.75")
CORRELATION_WINDOW_DAYS = 120        # trading-day returns, not calendar days
CORRELATION_MIN_CLUSTER = 3
