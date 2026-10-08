"""engine/ta/pattern_params.py -- the ONLY file holding Tier 2 tunables (D-22-10).

Mirrored in policy/ta-patterns.md and parity-tested by
engine/tests/test_ta_pattern_policy_parity.py. Any edit changes TA output and requires a
TA_ENGINE_VER bump in the same commit. Modules read these at call time (`pp.NAME`, never
`from ... import NAME`, never cached in a module-level dict) so the report's sensitivity grid
can patch them. Each value's sign-off status lives in the policy parameter table.
"""
from __future__ import annotations

from decimal import Decimal
from typing import Final

from engine.ta.types import Timeframe

SWING_MIN_ATR_REVERSAL: Final = Decimal("3.0")  # SWING-02, SWING-05
SWING_MIN_ATR_CONVERGING: Final = Decimal("2.0")  # SWING-02, SWING-05
TRENDLINE_TOL_ATR: Final = Decimal("0.5")  # TL-02, CONF-10
FLAT_SLOPE_ATR_PER_BAR: Final = Decimal("0.02")  # TL-04, FLAG-04
MIN_SLOPE_ATR_PER_BAR: Final = Decimal("0.04")  # TL-04
CONVERGENCE_MIN: Final = Decimal("0.30")  # TL-06
SYMMETRY_SLOPE_RATIO_MIN: Final = Decimal("0.5")  # TRI-03
SYMMETRY_SLOPE_RATIO_MAX: Final = Decimal("2.0")  # TRI-03
DOUBLE_SIMILARITY_ATR: Final = Decimal("1.0")  # DBL-02, DBL-05
REVERSAL_MIN_SPAN_BARS_DAILY: Final = 10  # DBL-03, HS-03, CONF-06
REVERSAL_MIN_SPAN_BARS_WEEKLY: Final = 5  # DBL-03, HS-03, CONF-06
REVERSAL_MIN_SPAN_BARS_MONTHLY: Final = 3  # DBL-03, HS-03, CONF-06
PATTERN_MAX_SPAN_BARS_DAILY: Final = 130  # DBL-03, HS-03, TRI-02, CONF-06
PATTERN_MAX_SPAN_BARS_WEEKLY: Final = 52  # DBL-03, HS-03, TRI-02, CONF-06
PATTERN_MAX_SPAN_BARS_MONTHLY: Final = 24  # DBL-03, HS-03, TRI-02, CONF-06
HS_HEAD_PROMINENCE_ATR: Final = Decimal("1.0")  # HS-02
HS_SHOULDER_TOL_ATR: Final = Decimal("1.5")  # HS-02, HS-05
NECKLINE_MAX_SLOPE_ATR_PER_BAR: Final = Decimal("0.15")  # HS-03
TRIANGLE_MIN_BARS_DAILY: Final = 21  # TRI-02, CONF-06
TRIANGLE_MIN_BARS_WEEKLY: Final = 10  # TRI-02, CONF-06
TRIANGLE_MIN_BARS_MONTHLY: Final = 6  # TRI-02, CONF-06
POLE_MIN_ATR: Final = Decimal("5.0")  # FLAG-01
POLE_MAX_BARS_DAILY: Final = 10  # FLAG-01
POLE_MAX_BARS_WEEKLY: Final = 6  # FLAG-01
POLE_MAX_BARS_MONTHLY: Final = 4  # FLAG-01
FLAG_MIN_BARS_DAILY: Final = 5  # FLAG-03, CONF-06
FLAG_MIN_BARS_WEEKLY: Final = 4  # FLAG-03, CONF-06
FLAG_MIN_BARS_MONTHLY: Final = 4  # FLAG-03, CONF-06
FLAG_MAX_BARS_DAILY: Final = 20  # FLAG-03, CONF-06
FLAG_MAX_BARS_WEEKLY: Final = 9  # FLAG-03, CONF-06
FLAG_MAX_BARS_MONTHLY: Final = 5  # FLAG-03, CONF-06
FLAG_POLE_BARS_MULTIPLE: Final = Decimal("3")  # FLAG-03
FLAG_MAX_RETRACE: Final = Decimal("0.50")  # FLAG-03
FLAG_PARALLEL_TOL_ATR_PER_BAR: Final = Decimal("0.03")  # FLAG-04
CUP_MIN_BARS_DAILY: Final = 30  # CUP-02, CONF-06
CUP_MIN_BARS_WEEKLY: Final = 7  # CUP-02, CONF-06
CUP_MIN_BARS_MONTHLY: Final = 6  # CUP-02, CONF-06
CUP_MAX_BARS_DAILY: Final = 325  # CUP-02, CONF-06
CUP_MAX_BARS_WEEKLY: Final = 65  # CUP-02, CONF-06
CUP_MAX_BARS_MONTHLY: Final = 15  # CUP-02, CONF-06
CUP_RIM_TOL_ATR: Final = Decimal("1.5")  # CUP-02, CUP-06
CUP_DEPTH_PCT_MIN: Final = Decimal("12")  # CUP-02 (percent units)
CUP_DEPTH_PCT_MAX: Final = Decimal("50")  # CUP-02 (percent units)
CUP_DWELL_MIN_BARS_DAILY: Final = 5  # CUP-03
CUP_DWELL_MIN_BARS_WEEKLY: Final = 3  # CUP-03
CUP_DWELL_MIN_BARS_MONTHLY: Final = 2  # CUP-03
CUP_DWELL_BAND_PCT: Final = Decimal("3")  # CUP-03 (percent units)
CUP_HANDLE_MAX_DEPTH_FRAC: Final = Decimal("0.33")  # CUP-04
CUP_HANDLE_MAX_DURATION_FRAC: Final = Decimal("0.33")  # CUP-04
PATTERN_CONFIRM_MARGIN_ATR: Final = Decimal("0.25")  # PSTAT-02, PSTAT-07
PATTERN_MAX_AGE_BARS_DAILY: Final = 60  # PSTAT-05
PATTERN_MAX_AGE_BARS_WEEKLY: Final = 26  # PSTAT-05
PATTERN_MAX_AGE_BARS_MONTHLY: Final = 12  # PSTAT-05
PATTERN_REPORT_BARS_DAILY: Final = 20  # PAT-07
PATTERN_REPORT_BARS_WEEKLY: Final = 8  # PAT-07
PATTERN_REPORT_BARS_MONTHLY: Final = 4  # PAT-07
MAX_PATTERNS_REPORTED: Final = 6  # PAT-07
CONF_MOVE_HIGH_ATR: Final = Decimal("6.0")  # CONF-05
CONF_MOVE_LOW_ATR: Final = Decimal("4.0")  # CONF-05
CONF_SIMILARITY_TIGHT_FRAC: Final = Decimal("0.33")  # CONF-09
CONF_SIMILARITY_LOOSE_FRAC: Final = Decimal("0.67")  # CONF-09
CONF_TOUCH_MIN_COUNT: Final = 3  # CONF-10
CONF_RETRACE_SHALLOW_FRAC: Final = Decimal("0.25")  # FLAG-07
CONF_RETRACE_MODERATE_FRAC: Final = Decimal("0.38")  # FLAG-07
CONF_VOL_RATIO_HIGH: Final = Decimal("2.0")  # CONF-08
CONF_VOL_RATIO_LOW: Final = Decimal("1.5")  # CONF-08
CONF_HIGH_MIN_POINTS: Final = 8  # CONF-03
CONF_MEDIUM_MIN_POINTS: Final = 5  # CONF-03


def per_timeframe(name: str, timeframe: Timeframe) -> int:
    """Bar-count parameter for a timeframe, read at call time (sensitivity-grid safe)."""
    value = globals()[f"{name}_{timeframe.upper()}"]
    if not isinstance(value, int) or isinstance(value, bool):
        raise TypeError(f"{name}_{timeframe.upper()} is not an int bar count")
    return value
