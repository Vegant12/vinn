# ruff: noqa: E501
from __future__ import annotations

from typing import Final

# Statements are byte-identical to policy/ta-confirmation.md and are not wrapped.
CONFIRM_RULES: Final[dict[str, str]] = {
    "MOM-01": "Tier 3 computes RSI14, the MACD line, signal and histogram (MACD_FAST_PERIOD, MACD_SLOW_PERIOD, MACD_SIGNAL_PERIOD) and OBV per timeframe over closed bars only, with the same TA-Lib calls and periods as the stored daily indicators row, so a daily value equals the stored value; a value whose history is too short is unavailable, never computed over a shortened window.",
    "MOM-02": "OBV uses the adjusted share volume; the liquidity context adtv20_idr is the median of the RAW IDR turnover of the last 20 daily bars, reported on the daily timeframe only and never derived from close times volume or from the adjusted series.",
    "MOM-03": "vol_ma20 and vol_ratio are never recomputed by Tier 3; every volume ratio Tier 3 reports or compares is read from the Tier 1 timeframe indicators.",
    "MOM-04": "The momentum state at the as-of bar carries RSI14, the MACD line, signal and histogram, the number of consecutive bars ending at the as-of bar on which the histogram rose and on which it fell, the RSI14 change over the last MOMENTUM_SLOPE_BARS bars, and on daily only the percent distance of the close from the Tier 1 SMA200.",
    "VOL-01": "Volume quality is unavailable when vol_ratio is unavailable, strong at or above CONF_VOL_RATIO_HIGH, adequate at or above BREAKOUT_VOL_RATIO_MIN and weak otherwise; both thresholds are read from the Tier 1 and Tier 2 parameter files and never redefined, so a Tier 1 confirmed breakout is never reported with weak or unavailable volume.",
    "VOL-02": "For every reported Tier 1 breakout and breakdown, Tier 3 reports the trigger's vol_ratio and quality, volume_confirmed (vol_ratio at or above BREAKOUT_VOL_RATIO_MIN), price_confirmed (unavailable while the Tier 1 status is developing, otherwise true when the status is not failed and distance_atr is at least BREAKOUT_DIST_ATR_MIN) and obv_agrees (the OBV change over the VOL_OBV_BARS bars ending at the trigger bar has the sign of the move); the Tier 1 status is never changed.",
    "VOL-03": "For every reported pattern with a confirmation bar, Tier 3 reports vol_ratio at that bar and its quality; Tier 2 confidence is never changed.",
    "VOL-04": "Trend volume is reported only when the trend at the as-of bar is bullish or bearish: over the last TREND_VOLUME_BARS bars it reports the OBV change, whether its sign matches the trend, and the mean vol_ratio of bars closing with and against the trend; the label is volume_supports_trend when OBV agrees and the with-trend mean exceeds the against-trend mean, volume_diverges_from_trend when OBV disagrees and the with-trend mean is below the against-trend mean, unavailable when any input is unavailable, and mixed otherwise.",
    "VOL-05": "A volume climax is a bar among the last VOL_REPORT_BARS bars whose vol_ratio is at least EXHAUST_VOL_RATIO_MIN, whose high-low range is at least EXHAUST_RANGE_ATR_MIN times the prior bar's ATR14, and whose close moves in the direction of the bullish or bearish trend at that bar; a climax is possible-exhaustion evidence, never a reversal call.",
    "VOL-06": "Volume contraction is measured over each reported developing triangle, wedge, flag or pennant from its first anchor to the as-of bar, and over the last CONTRACTION_BARS bars when the trend at the as-of bar is sideways; it reports the mean vol_ratio and the means of the first and second halves of the window, and is contracting when the mean is at most CONTRACTION_VOL_RATIO_MAX and the second-half mean is at most the first-half mean.",
    "DIV-01": "Divergence anchors are two consecutive settled reversal-scale swings of the same kind (SWING-04), never the provisional tail and never adjacent bars, whose pivot bars are between DIV_MIN_SPAN_BARS and DIV_MAX_SPAN_BARS bars apart.",
    "DIV-02": "Each indicator value is read at the anchor's pivot bar, never at its confirmation bar or the as-of bar, and a pair with an unavailable indicator value or an unavailable or zero ATR14 at the second pivot bar yields no divergence.",
    "DIV-03": "A bearish divergence is a second high above the first by more than DIV_PRICE_MIN_ATR times ATR14 at the second pivot bar with the indicator lower at the second high by at least the indicator's minimum delta; a bullish divergence is the mirror over two lows; the RSI minimum delta is DIV_RSI_MIN_DELTA points and the MACD minimum delta is DIV_MACD_MIN_DELTA_ATR times that ATR14.",
    "DIV-04": "RSI14 and the MACD line are independent detectors over the same anchor pairs; hidden divergence is not detected.",
    "DIV-05": "A divergence is detected on the second anchor's settled_on, the first date on which both anchors are final, and is never reported before that date.",
    "DIV-06": "Status is replayed bar by bar on closes from the bar after detection: invalidated by a close beyond the second anchor's price against the divergence, otherwise confirmed by a Tier 1 BOS or CHoCH in the divergence's direction or, failing that, a Tier 1 breakout trigger in that direction (breakdown for bearish) on that bar, and expired when neither happens within DIV_MAX_AGE_BARS bars; terminal states never change, and a divergence is supporting evidence, never a signal.",
    "DIV-07": "The reported divergences are the most recent MAX_DIVERGENCES_REPORTED by detection date.",
    "DIV-08": "A reported divergence is live at the as-of bar when its status is detected, or when it is confirmed and its resolution bar is one of the last DIV_CONFIRMED_LIVE_BARS bars, the as-of bar included; invalidated and expired divergences are never live, and liveness never changes a status or removes a divergence from the reported set.",
    "FAIL-01": "A Tier 1 breakout or breakdown whose status is failed inside the follow-through window is reported as a within_follow_through failure on its Tier 1 resolution date; the Tier 1 status and its terminal meaning (D-21-04) are unchanged.",
    "FAIL-02": "A Tier 1 breakout or breakdown whose status is confirmed or weak fails after_follow_through on the first close at or back inside the trigger's edge within the FAIL_LATE_WINDOW_BARS bars that follow the follow-through window.",
    "FAIL-03": "Every failure carries the Tier 1 trigger unchanged (zone band, zone sources, edge, trigger date, trend at trigger), the Tier 1 retest status, the trend at the failure bar and the last BOS or CHoCH known at the trigger bar, so it links back to the level and structure state it failed against.",
    "FAIL-04": "Failures are found by forward replay of closes from the trigger bar, at most one per trigger, and a failure is never known before its failure date.",
    "FAIL-05": "A failed move is named failed_breakout or failed_breakdown, and the reported failures are the most recent MAX_FAILURES_REPORTED by failure date.",
    "CFL-01": "Conflict names come from a closed vocabulary and are listed in vocabulary order, at most once each; conflicts are listed, never ranked, weighted, netted or resolved, and no code maps a conflict to a direction or trend.",
    "CFL-02": "The structure side is the trend at the as-of bar; a sideways or insufficient_data trend produces no structure conflict.",
    "CFL-03": "A structure-versus-divergence conflict exists when a reported RSI or MACD divergence of the opposite kind to a bullish or bearish structure is live (DIV-08).",
    "CFL-04": "A breakout-versus-weak-volume conflict exists while a reported Tier 1 breakout (breakdown) is developing and its trigger bar's vol_ratio is below WEAK_VOLUME_CONFLICT_RATIO_MAX, a Tier 3 threshold never above BREAKOUT_VOL_RATIO_MIN; the volume quality ladder (VOL-01) and the Tier 1 status are unchanged.",
    "CFL-05": "A structure-versus-failed-move conflict exists when a bullish structure has a failed_breakout, or a bearish structure a failed_breakdown, whose failure date lies within the last FAILED_MOVE_LIVE_BARS bars and whose trigger edge the as-of close is still at or back inside; a close back beyond the edge ends the conflict.",
    "CFL-06": "On the daily timeframe only, a bullish structure conflicts with a close at least EXTENSION_SMA200_PCT percent above SMA200, and a bearish structure with a close at least that percent below it.",
    "CFL-07": "A bearish structure conflicts with improving momentum, a MACD histogram that rose on each of the last MOMENTUM_SLOPE_BARS bars with RSI14 above its value MOMENTUM_SLOPE_BARS bars earlier; a bullish structure conflicts with the mirror, deteriorating momentum.",
    "CFL-08": "Every conflict carries the dates of the evidence that produced it (detection, trigger, failure or as-of bar dates), so each listed conflict is traceable to Tier 1-3 evidence.",
}

CONFIRM_RULE_MODULES: Final[dict[str, str]] = {
    "MOM": "engine/ta/momentum.py",
    "VOL": "engine/ta/volume.py",
    "DIV": "engine/ta/divergence.py",
    "FAIL": "engine/ta/failures.py",
    "CFL": "engine/ta/conflicts.py",
}
