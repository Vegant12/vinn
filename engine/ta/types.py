"""engine/ta/types.py -- TA-01/TA-06. The shared value types of the TA compute plane.

Every TA module builds against these. Frozen dataclasses so instances are hashable: the
walk-forward harness (engine/tests/walk_forward.py) compares pivot SETS across as-of dates.
Prices are Decimal on the same adjusted basis as engine.compute.adjust.AdjustedBar (D-04).
"""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from decimal import Decimal
from typing import Final, Literal

Timeframe = Literal["daily", "weekly", "monthly"]
TIMEFRAMES: Final[tuple[Timeframe, ...]] = ("daily", "weekly", "monthly")

PivotKind = Literal["high", "low"]
PIVOT_KINDS: Final[tuple[PivotKind, ...]] = ("high", "low")

# ta_pivots rows are derived; their "source" is the compute plane itself (indicators precedent).
TA_PIVOT_SOURCE: Final = "COMPUTED"

# Single source of truth for the ta_pivots column list (engine/ta/store.py upserts with it;
# engine/tests/test_schema_sql.py asserts infra/schema.sql matches it).
TA_PIVOT_COLUMNS: Final[tuple[str, ...]] = (
    "ticker", "timeframe", "formation_date", "kind", "confirmed_date",
    "price", "ta_engine_ver", "source", "computed_as_of",
)


@dataclass(frozen=True)
class TimeframeBar:
    """One closed bar in a given timeframe. For daily: first_ts == ts == closed_on, bar_count 1.
    For weekly/monthly: first_ts/ts are the first/last TRADED day in the period, closed_on is the
    date the period counts as closed under engine.ta.timeframes.period_close_date (D-05/D-06)."""
    timeframe: Timeframe
    first_ts: dt.date
    ts: dt.date
    closed_on: dt.date
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: int   # adjusted share count, summed
    value: int    # RAW IDR turnover, summed -- never adjusted
    bar_count: int


@dataclass(frozen=True)
class Pivot:
    """A k=2 Williams fractal pivot (D-02). formation_date = ts of the pivot bar;
    confirmed_date = closed_on of the bar k=2 bars later IN THE SAME TIMEFRAME. Any as-of
    consumer keys off confirmed_date only (TA-01, D-03)."""
    timeframe: Timeframe
    kind: PivotKind
    formation_date: dt.date
    confirmed_date: dt.date
    price: Decimal
