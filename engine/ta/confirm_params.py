"""engine/ta/confirm_params.py -- the ONLY file holding Tier 3 tunables (D-23-14).

Mirrored in policy/ta-confirmation.md and parity-tested by
engine/tests/test_ta_confirmation_policy_parity.py. Any edit changes TA output and requires a
TA_ENGINE_VER bump in the same commit. Modules read these at call time (`cp.NAME`, never
`from ... import NAME`, never cached in a module-level dict) so the report's sensitivity grid
can patch them. Each value's sign-off status lives in the policy parameter table.
"""
from __future__ import annotations

from decimal import Decimal
from typing import Final

from engine.ta.types import Timeframe

RSI_PERIOD: Final = 14  # MOM-01 (matches compute_from_bars)
MACD_FAST_PERIOD: Final = 12  # MOM-01 (matches compute_from_bars)
MACD_SLOW_PERIOD: Final = 26  # MOM-01 (matches compute_from_bars)
MACD_SIGNAL_PERIOD: Final = 9  # MOM-01 (matches compute_from_bars)
MOMENTUM_SLOPE_BARS_DAILY: Final = 3  # MOM-04, CFL-07
MOMENTUM_SLOPE_BARS_WEEKLY: Final = 3  # MOM-04, CFL-07
MOMENTUM_SLOPE_BARS_MONTHLY: Final = 2  # MOM-04, CFL-07
VOL_OBV_BARS_DAILY: Final = 10  # VOL-02
VOL_OBV_BARS_WEEKLY: Final = 4  # VOL-02
VOL_OBV_BARS_MONTHLY: Final = 3  # VOL-02
TREND_VOLUME_BARS_DAILY: Final = 20  # VOL-04
TREND_VOLUME_BARS_WEEKLY: Final = 10  # VOL-04
TREND_VOLUME_BARS_MONTHLY: Final = 6  # VOL-04
EXHAUST_VOL_RATIO_MIN: Final = Decimal("3.0")  # VOL-05
EXHAUST_RANGE_ATR_MIN: Final = Decimal("1.5")  # VOL-05
VOL_REPORT_BARS_DAILY: Final = 20  # VOL-05
VOL_REPORT_BARS_WEEKLY: Final = 8  # VOL-05
VOL_REPORT_BARS_MONTHLY: Final = 4  # VOL-05
CONTRACTION_VOL_RATIO_MAX: Final = Decimal("0.8")  # VOL-06
CONTRACTION_BARS_DAILY: Final = 20  # VOL-06
CONTRACTION_BARS_WEEKLY: Final = 10  # VOL-06
CONTRACTION_BARS_MONTHLY: Final = 6  # VOL-06
DIV_MIN_SPAN_BARS_DAILY: Final = 5  # DIV-01
DIV_MIN_SPAN_BARS_WEEKLY: Final = 3  # DIV-01
DIV_MIN_SPAN_BARS_MONTHLY: Final = 2  # DIV-01
DIV_MAX_SPAN_BARS_DAILY: Final = 130  # DIV-01
DIV_MAX_SPAN_BARS_WEEKLY: Final = 52  # DIV-01
DIV_MAX_SPAN_BARS_MONTHLY: Final = 24  # DIV-01
DIV_PRICE_MIN_ATR: Final = Decimal("0.10")  # DIV-03
DIV_RSI_MIN_DELTA: Final = Decimal("3.0")  # DIV-03 (RSI points)
DIV_MACD_MIN_DELTA_ATR: Final = Decimal("0.10")  # DIV-03
DIV_MAX_AGE_BARS_DAILY: Final = 60  # DIV-06
DIV_MAX_AGE_BARS_WEEKLY: Final = 26  # DIV-06
DIV_MAX_AGE_BARS_MONTHLY: Final = 12  # DIV-06
MAX_DIVERGENCES_REPORTED: Final = 4  # DIV-07
DIV_CONFIRMED_LIVE_BARS_DAILY: Final = 10  # DIV-08
DIV_CONFIRMED_LIVE_BARS_WEEKLY: Final = 4  # DIV-08
DIV_CONFIRMED_LIVE_BARS_MONTHLY: Final = 3  # DIV-08
FAIL_LATE_WINDOW_BARS_DAILY: Final = 10  # FAIL-02
FAIL_LATE_WINDOW_BARS_WEEKLY: Final = 4  # FAIL-02
FAIL_LATE_WINDOW_BARS_MONTHLY: Final = 3  # FAIL-02
MAX_FAILURES_REPORTED: Final = 3  # FAIL-05
EXTENSION_SMA200_PCT: Final = Decimal("25")  # CFL-06 (percent units)
FAILED_MOVE_LIVE_BARS_DAILY: Final = 10  # CFL-05
FAILED_MOVE_LIVE_BARS_WEEKLY: Final = 4  # CFL-05
FAILED_MOVE_LIVE_BARS_MONTHLY: Final = 3  # CFL-05
WEAK_VOLUME_CONFLICT_RATIO_MAX: Final = Decimal("1.0")  # CFL-04


def per_timeframe(name: str, timeframe: Timeframe) -> int:
    """Bar-count parameter for a timeframe, read at call time (sensitivity-grid safe)."""
    value = globals()[f"{name}_{timeframe.upper()}"]
    if not isinstance(value, int) or isinstance(value, bool):
        raise TypeError(f"{name}_{timeframe.upper()} is not an int bar count")
    return value
