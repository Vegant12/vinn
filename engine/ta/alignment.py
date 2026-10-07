"""engine/ta/alignment.py -- TA-07. Per-timeframe closed-bar state and cross-timeframe alignment.

Implements rules MTF-01..MTF-05 of policy/ta-structure.md. Pitfall 6 / Phase 20 D-05: weekly and
monthly evidence lags until the period closes, so every timeframe block discloses as_of_bar (the
close date of its last closed bar), sessions_since_bar_close and provisional. Labels are
descriptive enums, never directional verdicts.
"""
from __future__ import annotations

import bisect
import datetime as dt
from collections.abc import Sequence

from engine.ta.types import Timeframe, TimeframeBar, TimeframeState


def timeframe_state(
    tf_bars: Sequence[TimeframeBar],
    *,
    timeframe: Timeframe,
    as_of: dt.date,
    trading_days: Sequence[dt.date],
) -> TimeframeState:
    # MTF-01: a datetime as_of is rejected (a datetime is also a date, so check it first)
    if isinstance(as_of, dt.datetime) or not isinstance(as_of, dt.date):
        raise ValueError("MTF-01: as_of must be a datetime.date, not a datetime")
    if not tf_bars:
        return TimeframeState(timeframe, "no_closed_bars", None, None, False)  # MTF-01
    last = tf_bars[-1].closed_on
    if last > as_of:  # MTF-01: closed-only guard
        raise ValueError("MTF-01: bar not closed by as_of")
    days = sorted(trading_days)
    # MTF-01: trading sessions strictly after the last closed bar, up to and including as_of
    sessions = bisect.bisect_right(days, as_of) - bisect.bisect_right(days, last)
    provisional = timeframe != "daily" and sessions > 0  # MTF-01
    return TimeframeState(timeframe, "ok", last, sessions, provisional)
