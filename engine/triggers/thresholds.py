"""engine/triggers/thresholds.py -- TRIG-04 / D-04. THE ONLY file in the phase that holds a
tunable numeric constant.

Plan 05-10's D-04 hand-tuning loop edits this file for every threshold/floor constant change.
Any edit here requires a `TRIGGER_RULESET_VER` bump (engine/triggers/version.py) in the same
commit -- 05-RESEARCH.md Pitfall 8: without that discipline, a later threshold change is
indistinguishable in the data from a genuine change in market behavior.

[Rule 1 deviation, plan 05-10] The loop also had to touch one file outside this one:
`engine/triggers/engine.py::_load_macro`'s `prev_bi_rate` computation was a genuine logic bug
(compared the current BI_RATE observation against the one two RDG meetings back, rather than
day-over-day), not a tunable threshold -- see that function's own comment and
05-CALIBRATION.md's `## Changes` table for the full before/after evidence. That fix was
necessary for TRIG-06 to be reachable at all: T_MACRO's BI_RATE_CHANGE branch, driven by that
bug, was structurally capping the achievable quiet-day rate at ~44% regardless of any constant
in this file, before the fix.

Every constant is a `Decimal`, never a `float` -- matching `engine/compute/`'s discipline of
never doing money/ratio arithmetic in binary floating point.
"""
from __future__ import annotations

from decimal import Decimal

# Blueprint 7.2 starting point: abs(ret_1d) > 1.5 x stdev(ret_60d). Raised to 2.0 by the D-04
# hand-tuning loop (plan 05-10): after the FLOOR_PERCENTILE change, T_MOVE was still the largest
# tunable contributor at 57 fires (of 252 evaluated dates x 3 tickers); a deliberate departure
# from the blueprint's 1.5, still within the conventional "roughly 2-sigma" range for a
# statistically-unusual-move filter, removed 20 more T_MOVE fires (57 -> 37) -- see
# 05-CALIBRATION.md.
MOVE_SIGMA_MULTIPLE = Decimal("2.0")
# Blueprint 7.2 starting point: abs(open/prev_close - 1) > 3%. Raised to 5% by the D-04
# hand-tuning loop (plan 05-10), the fifth and final iteration under the 5-pass cap: T_GAP was
# still the largest remaining tunable contributor after the move/volume/RSI changes (22 of 252
# evaluated dates x 3 tickers), consistent with 05-RESEARCH Pattern 1's finding that CBDK alone
# averages ~3% daily moves against BBCA's ~1.15%, so a 3% gap threshold is close to CBDK's
# typical daily range rather than an unusual one; 5% removed 13 T_GAP fires (22 -> 9) -- see
# 05-CALIBRATION.md.
GAP_THRESHOLD_PCT = Decimal("5")
# Blueprint 7.2 starting point: volume > 2.5 x vol_ma20. Raised to 3.0 by the D-04 hand-tuning
# loop (plan 05-10): T_VOLUME still fired 17 of 252 evaluated dates x 3 tickers after the floor
# change; a deliberate departure from the blueprint's 2.5 removed 5 more T_VOLUME fires
# (17 -> 12) -- see 05-CALIBRATION.md.
VOLUME_RATIO_MULTIPLE = Decimal("3.0")
# Blueprint 7.2: adtv20_idr < position_value x 20. NOT the same threshold as RISK-02's
# `position_value <= 20 x adtv20_idr / 100` -- see policy/IPS.md "## Portfolio Value".
VALUE_DRY_MULTIPLE = Decimal("20")
# Blueprint 7.2 starting point: rsi14 > 70 or < 30. Widened to 75/25 by the D-04 hand-tuning
# loop (plan 05-10): T_RSI was the largest remaining tunable contributor after the move/volume
# changes (65 of 252 evaluated dates x 3 tickers); 75/25 is still a recognised RSI convention
# (a coarser, less noisy overbought/oversold band than the textbook 70/30) and removed 45 T_RSI
# fires (65 -> 20) against these fixtures -- see 05-CALIBRATION.md.
RSI_OVERBOUGHT = Decimal("75")
RSI_OVERSOLD = Decimal("25")
# Blueprint 7.2: last_reviewed older than 90 days
STALE_REVIEW_DAYS = 90
# Blueprint 7.2: ex_date within 5 trading days
CA_LOOKAHEAD_TRADING_DAYS = 5
# Blueprint 7.2: USD/IDR 5d move > 2%. Examined but NOT changed by the D-04 hand-tuning loop
# (plan 05-10): once engine.py::_load_macro's bug was fixed, T_MACRO's fire reasons against the
# TRIG-06 fixtures were overwhelmingly BI_RATE_CHANGE (15 of 21) or BOTH (3 of 21) -- only 3 of
# 21 fires were FX_MOVE alone -- so this constant is not what the report implicates, and
# tightening it further would not have moved the quiet-day rate meaningfully. Left at blueprint.
MACRO_FX_MOVE_PCT = Decimal("2")
MACRO_FX_WINDOW_DAYS = 5
# TRIG-04 / D-01 / D-02. Percentile of the ticker's OWN adjusted move-in-IDR and volume
# distribution used as the absolute floor. Moved from P75 to P90 by the D-04 hand-tuning loop
# (plan 05-10): 05-RESEARCH Pattern 1 measured BBCA/CBDK/AMMN's own P90 move-in-IDR/volume
# distributions and flagged P75->P90 as the intended first lever; against the TRIG-06 replay
# fixtures this removed 16 T_MOVE fires (73 -> 57) and 2 T_VOLUME fires (19 -> 17) with the
# macro-loading fix in place -- see 05-CALIBRATION.md.
FLOOR_PERCENTILE = Decimal("0.90")
# Below this many usable bars the floor is not computable and T_MOVE/T_VOLUME return
# UNEVALUABLE rather than firing with no floor at all.
MIN_FLOOR_SAMPLE_ROWS = 60
# indicators.realized_vol60 is ANNUALIZED (engine/compute/indicators.py, sqrt(252)).
# Blueprint 7.2's stdev(ret_60d) is DAILY. This is the de-annualization divisor.
TRADING_DAYS_PER_YEAR = 252
# Named zero for the t_ma_cross sign-change comparison (today's sma50-sma200 spread vs.
# yesterday's), so rules.py never carries a bare `0` literal alongside the constants above --
# keeps the "every threshold lives here" discipline honest even for a zero-crossing test.
ZERO = Decimal("0")
