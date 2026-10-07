"""engine/ta/rules.py -- the Tier 1 rule registry (RESEARCH Pattern 7).

RULES maps a stable rule ID to its statement. policy/ta-structure.md holds the identical text and
engine/tests/test_ta_policy_parity.py fails when the two differ. Implementing modules cite rule
IDs in docstrings; RULE_MODULES says which module owns each ID prefix.
"""
# ruff: noqa: E501
from __future__ import annotations

from typing import Final

# Statements are byte-identical to policy/ta-structure.md and are not wrapped.
RULES: Final[dict[str, str]] = {
    "STRUCT-01": "Each confirmed swing is labelled against the previous confirmed swing of the same kind in formation order: a high is HH above it, LH below it and EH when equal within tolerance; a low is HL above it, LL below it and EL when equal within tolerance; the first swing of each kind is unlabelled.",
    "STRUCT-02": "The equality tolerance is EQUAL_TOL_ATR times ATR14 of the same timeframe at the later swing's confirmation bar, and zero when that ATR14 is unavailable.",
    "STRUCT-03": "Trend is bullish when the latest labelled high is HH and the latest labelled low is HL, bearish when they are LH and LL, sideways otherwise, and insufficient_data while fewer than MIN_SWINGS_PER_KIND confirmed swings of either kind exist.",
    "STRUCT-04": "A swing is known at bar t only when its confirmed_date is on or before the close date of bar t, and no structure output reads a bar or pivot after as_of.",
    "BOS-01": "In a bullish trend a close above the latest confirmed swing high is a bullish BOS; in a bearish trend a close below the latest confirmed swing low is a bearish BOS.",
    "BOS-02": "Breaks are close-based: a wick beyond a level without a close beyond it is not a break.",
    "BOS-03": "Each swing level is broken at most once; a level already broken never produces a second BOS or CHoCH.",
    "BOS-04": "No BOS or CHoCH is emitted while the trend at bar t is sideways or insufficient_data; range breaks are left to the zone breakout rules.",
    "CHOCH-01": "In a bullish trend a close below the latest confirmed swing low is a bearish CHoCH; in a bearish trend a close above the latest confirmed swing high is a bullish CHoCH.",
    "CHOCH-02": "A CHoCH does not change the reported trend, which stays label-derived; the most recent BOS or CHoCH is reported beside it as last_break.",
    "ZONE-01": "Zone candidates are confirmed pivot highs and lows whose confirmed_date falls within the last LEVEL_LOOKBACK_BARS bars of the timeframe, plus, on daily only, the SMA200 and the 52-week high and low at the evaluation bar when available.",
    "ZONE-02": "Candidates are sorted ascending and clustered anchor-to-min: a candidate joins the open cluster when it is within CLUSTER_WIDTH_ATR times ATR14 of that cluster's lowest member, otherwise it opens a new cluster; no zones exist while ATR14 is unavailable.",
    "ZONE-03": "A zone spans its members from lowest to highest and is widened symmetrically about its midpoint to a half-width of at least the larger of SINGLE_SOURCE_HALF_BAND_ATR times ATR14 and MIN_ZONE_HALF_WIDTH_PCT percent of the midpoint, so price_low is always strictly below price_high.",
    "ZONE-04": "A zone is support when its price_high is below the last close, resistance when its price_low is above the last close, and contested when the last close lies within it.",
    "ZONE-05": "A touch is a bar within the lookback window whose low-to-high range intersects the zone; touching bars separated by TOUCH_COOLDOWN_BARS bars or fewer are one visit, touch_count counts visits, and last_tested is the close date of the most recent touching bar.",
    "ZONE-06": "Strength points are touches (touch_count capped at STRENGTH_TOUCH_CAP), sources (distinct sources minus one, capped at STRENGTH_SOURCE_CAP) and recency (one point when last_tested is within the last STRENGTH_RECENT_BARS bars); strength is strong at STRENGTH_STRONG_MIN points or more, moderate at STRENGTH_MODERATE_MIN or more, and weak otherwise.",
    "ZONE-07": "distance_pct is the signed percent from the last close to the nearest zone edge, positive above, negative below and zero when contested, and distance_atr is the same signed distance in ATR14 units, unavailable when ATR14 is zero or unavailable.",
    "ZONE-08": "At most MAX_ZONES_PER_SIDE resistance zones nearest above the last close and MAX_ZONES_PER_SIDE support zones nearest below it are reported, together with every contested zone.",
    "ZONE-09": "A reported zone containing the broken edge of a confirmed or weak breakout or breakdown gains the broken_level source and has its strength recomputed.",
    "BRK-01": "A breakout triggers at bar t when the close of bar t-1 is at or below a zone's price_high, the close of bar t is above it and the zone is armed for a breakout under BRK-09, and a breakdown when the close of bar t-1 is at or above a zone's price_low, the close of bar t is below it and the zone is armed for a breakdown under BRK-09, using only zones built from data through bar t-1.",
    "BRK-02": "At the trigger bar the event records vol_ratio, volume over its VOLUME_MA_PERIOD-bar average including that bar and unavailable when the average is zero or undefined, and distance_atr, the close's distance beyond the broken edge in ATR14 units at bar t-1 and unavailable when that ATR14 is zero.",
    "BRK-03": "An event is failed as soon as a close within the FOLLOW_THROUGH_BARS bars after the trigger is back at or inside the broken edge.",
    "BRK-04": "An event is developing while fewer than FOLLOW_THROUGH_BARS bars have closed after the trigger and none of them failed it.",
    "BRK-05": "An event is confirmed when all FOLLOW_THROUGH_BARS follow-through closes held beyond the edge, vol_ratio is at least BREAKOUT_VOL_RATIO_MIN and distance_atr is at least BREAKOUT_DIST_ATR_MIN.",
    "BRK-06": "An event is weak when all follow-through closes held but the volume or distance criterion of BRK-05 is not met, including when vol_ratio or distance_atr is unavailable.",
    "BRK-07": "For confirmed and weak events the first bar within RETEST_WINDOW_BARS bars after the follow-through window that trades back to the broken edge is the retest, tested_held when its close stays beyond the edge and tested_failed otherwise; retest is none when the window passes without one and pending while it is open.",
    "BRK-08": "Each event carries its zone range, zone sources and the structure trend at the trigger bar; invalidation after the follow-through window and volume or momentum qualification belong to Phase 23 (TA-17).",
    "BRK-09": "A zone is armed for a breakout at bar t when the most recent close among bars t-1 back to t-LEVEL_LOOKBACK_BARS that is either above its price_high or below its price_low by more than REARM_MARGIN_ATR times ATR14 at bar t-1 is below its price_low, and armed for a breakdown when the most recent such close that is either below its price_low or above its price_high by more than that margin is above its price_high; with no such close in that window it is armed for neither.",
    "BRK-10": "When several zones trigger in the same direction at bar t, only the zone whose broken edge is nearest the close of bar t-1 produces an event, the lowest price_high for a breakout and the highest price_low for a breakdown.",
    "MTF-01": "Each timeframe is evaluated on closed bars only and reports as_of_bar, the close date of its last closed bar, sessions_since_bar_close, the trading sessions after that date up to as_of, and provisional, true on weekly or monthly when an in-progress period has already traded.",
    "MTF-02": "The alignment label is the first matching rule: insufficient_data when daily is insufficient_data; insufficient_higher_timeframe when weekly and monthly are both insufficient_data; aligned_bullish, or bullish_short_term_with_higher_timeframe_resistance when higher-timeframe resistance is near, when daily and every available higher timeframe are bullish; aligned_bearish, or bearish_short_term_with_higher_timeframe_support when higher-timeframe support is near, when they are all bearish; daily_counter_trend_to_higher_timeframe when daily is bullish or bearish and an available higher timeframe has the opposite trend; mixed otherwise.",
    "MTF-03": "Higher-timeframe resistance is near when the nearest reported weekly or monthly zone lying entirely above the latest daily close is within MTF_NEAR_ATR times that timeframe's ATR14 of it, and higher-timeframe support is near under the mirrored condition below the close.",
    "MTF-04": "Conflicts list every timeframe pair whose trends are one bullish and one bearish, formatted <timeframe>_<trend>_vs_<timeframe>_<trend>, in daily-weekly, daily-monthly, weekly-monthly order.",
    "MTF-05": "A higher timeframe whose trend is insufficient_data is excluded from the alignment label rather than counted as agreement or disagreement.",
}

RULE_MODULES: Final[dict[str, str]] = {
    "STRUCT": "engine/ta/structure.py",
    "BOS": "engine/ta/structure.py",
    "CHOCH": "engine/ta/structure.py",
    "ZONE": "engine/ta/levels.py",
    "BRK": "engine/ta/breakouts.py",
    "MTF": "engine/ta/alignment.py",
}
