"""engine/triggers/thresholds.py -- TRIG-04 / D-04. THE ONLY file in the phase that holds a
tunable numeric constant.

Plan 05-10's D-04 hand-tuning loop edits this file and nothing else. Any edit here requires a
`TRIGGER_RULESET_VER` bump (engine/triggers/version.py) in the same commit -- 05-RESEARCH.md
Pitfall 8: without that discipline, a later threshold change is indistinguishable in the data
from a genuine change in market behavior.

Every constant is a `Decimal`, never a `float` -- matching `engine/compute/`'s discipline of
never doing money/ratio arithmetic in binary floating point.
"""
from __future__ import annotations

from decimal import Decimal

# Blueprint 7.2: abs(ret_1d) > 1.5 x stdev(ret_60d)
MOVE_SIGMA_MULTIPLE = Decimal("1.5")
# Blueprint 7.2: abs(open/prev_close - 1) > 3%
GAP_THRESHOLD_PCT = Decimal("3")
# Blueprint 7.2: volume > 2.5 x vol_ma20
VOLUME_RATIO_MULTIPLE = Decimal("2.5")
# Blueprint 7.2: adtv20_idr < position_value x 20. NOT the same threshold as RISK-02's
# `position_value <= 20 x adtv20_idr / 100` -- see policy/IPS.md "## Portfolio Value".
VALUE_DRY_MULTIPLE = Decimal("20")
# Blueprint 7.2: rsi14 > 70 or < 30
RSI_OVERBOUGHT = Decimal("70")
RSI_OVERSOLD = Decimal("30")
# Blueprint 7.2: last_reviewed older than 90 days
STALE_REVIEW_DAYS = 90
# Blueprint 7.2: ex_date within 5 trading days
CA_LOOKAHEAD_TRADING_DAYS = 5
# Blueprint 7.2: USD/IDR 5d move > 2%
MACRO_FX_MOVE_PCT = Decimal("2")
MACRO_FX_WINDOW_DAYS = 5
# TRIG-04 / D-01 / D-02. Percentile of the ticker's OWN adjusted move-in-IDR and volume
# distribution used as the absolute floor. P75, not P50: the ratio condition already biases
# toward larger-than-typical moves, so a median floor adds little independent filtering power.
# Starting hypothesis from 05-RESEARCH Pattern 1's measured percentiles; the D-04 loop may move it.
FLOOR_PERCENTILE = Decimal("0.75")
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
