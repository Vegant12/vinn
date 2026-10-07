"""engine/ta/params.py -- the ONLY file holding Tier 1 tunables (D-21-09).

Mirrored in policy/ta-structure.md and parity-tested by engine/tests/test_ta_policy_parity.py.
Any edit changes TA output and requires a TA_ENGINE_VER bump in the same commit.
Each value's sign-off status lives in the policy parameter table.
"""
from __future__ import annotations

from decimal import Decimal
from typing import Final

ATR_PERIOD: Final = 14  # STRUCT-02, ZONE-02, BRK-02 (matches compute_from_bars)
VOLUME_MA_PERIOD: Final = 20  # BRK-02 (matches compute_from_bars)
SMA_LONG_PERIOD: Final = 200  # ZONE-01 (matches compute_from_bars)
EQUAL_TOL_ATR: Final = Decimal("0.10")  # STRUCT-02
MIN_SWINGS_PER_KIND: Final = 2  # STRUCT-03
LEVEL_LOOKBACK_BARS_DAILY: Final = 250  # ZONE-01, ZONE-05
LEVEL_LOOKBACK_BARS_WEEKLY: Final = 104  # ZONE-01, ZONE-05
LEVEL_LOOKBACK_BARS_MONTHLY: Final = 60  # ZONE-01, ZONE-05
CLUSTER_WIDTH_ATR: Final = Decimal("0.75")  # ZONE-02
SINGLE_SOURCE_HALF_BAND_ATR: Final = Decimal("0.25")  # ZONE-03
MIN_ZONE_HALF_WIDTH_PCT: Final = Decimal("0.25")  # ZONE-03 (percent units)
TOUCH_COOLDOWN_BARS: Final = 3  # ZONE-05
STRENGTH_TOUCH_CAP: Final = 4  # ZONE-06
STRENGTH_SOURCE_CAP: Final = 2  # ZONE-06
STRENGTH_RECENT_BARS: Final = 20  # ZONE-06
STRENGTH_MODERATE_MIN: Final = 3  # ZONE-06
STRENGTH_STRONG_MIN: Final = 5  # ZONE-06
MAX_ZONES_PER_SIDE: Final = 3  # ZONE-08
BREAKOUT_VOL_RATIO_MIN: Final = Decimal("1.5")  # BRK-05
BREAKOUT_DIST_ATR_MIN: Final = Decimal("0.5")  # BRK-05
FOLLOW_THROUGH_BARS: Final = 3  # BRK-03, BRK-04, BRK-05
RETEST_WINDOW_BARS: Final = 10  # BRK-07
REARM_MARGIN_ATR: Final = Decimal("0.5")  # BRK-09
MTF_NEAR_ATR: Final = Decimal("2.0")  # MTF-03
MAX_SWINGS_REPORTED: Final = 6  # evidence payload bound (Pitfall 7)
MAX_STRUCTURE_EVENTS_REPORTED: Final = 3  # evidence payload bound
MAX_BREAKOUTS_REPORTED: Final = 3  # evidence payload bound
PRICE_QUANT_DP: Final = 4  # decimal places for emitted prices (NUMERIC(18,4) basis)
RATIO_QUANT_DP: Final = 2  # decimal places for distance_pct / distance_atr / emitted ratios
