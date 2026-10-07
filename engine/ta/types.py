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


# ---------------------------------------------------------------------------------------------
# Phase 21 -- Tier 1 output types (market structure, zones, breakouts, alignment).
# Enum-only labels: no prose fields and no rating vocabulary (T-21-02). Collections are tuples so
# every instance stays hashable.
# ---------------------------------------------------------------------------------------------
Trend = Literal["bullish", "bearish", "sideways", "insufficient_data"]
TRENDS: Final[tuple[Trend, ...]] = ("bullish", "bearish", "sideways", "insufficient_data")
SwingLabel = Literal["HH", "LH", "EH", "HL", "LL", "EL"]
SWING_LABELS: Final[tuple[SwingLabel, ...]] = ("HH", "LH", "EH", "HL", "LL", "EL")
Direction = Literal["bullish", "bearish"]
StructureEventType = Literal["BOS", "CHoCH"]
ZoneType = Literal["support", "resistance", "contested"]
ZONE_TYPES: Final[tuple[ZoneType, ...]] = ("support", "resistance", "contested")
ZoneSource = Literal[
    "pivot_high", "pivot_low", "sma200", "52w_high", "52w_low", "broken_level"
]
ZONE_SOURCES: Final[tuple[ZoneSource, ...]] = (
    "pivot_high", "pivot_low", "sma200", "52w_high", "52w_low", "broken_level",
)
BandBasis = Literal["members", "atr", "pct_floor"]
BAND_BASES: Final[tuple[BandBasis, ...]] = ("members", "atr", "pct_floor")
ZoneStrength = Literal["weak", "moderate", "strong"]
ZONE_STRENGTHS: Final[tuple[ZoneStrength, ...]] = ("weak", "moderate", "strong")
BreakoutDirection = Literal["breakout", "breakdown"]
BREAKOUT_DIRECTIONS: Final[tuple[BreakoutDirection, ...]] = ("breakout", "breakdown")
BreakoutStatus = Literal["developing", "confirmed", "weak", "failed"]
BREAKOUT_STATUSES: Final[tuple[BreakoutStatus, ...]] = (
    "developing", "confirmed", "weak", "failed",
)
RetestStatus = Literal["pending", "none", "tested_held", "tested_failed"]
RETEST_STATUSES: Final[tuple[RetestStatus, ...]] = (
    "pending", "none", "tested_held", "tested_failed",
)
TimeframeStatus = Literal["ok", "no_closed_bars"]
AlignmentLabel = Literal[
    "aligned_bullish", "aligned_bearish",
    "bullish_short_term_with_higher_timeframe_resistance",
    "bearish_short_term_with_higher_timeframe_support",
    "daily_counter_trend_to_higher_timeframe", "mixed",
    "insufficient_higher_timeframe", "insufficient_data",
]
ALIGNMENT_LABELS: Final[tuple[AlignmentLabel, ...]] = (
    "aligned_bullish", "aligned_bearish",
    "bullish_short_term_with_higher_timeframe_resistance",
    "bearish_short_term_with_higher_timeframe_support",
    "daily_counter_trend_to_higher_timeframe", "mixed",
    "insufficient_higher_timeframe", "insufficient_data",
)


@dataclass(frozen=True)
class LabeledSwing:
    """A confirmed swing with its STRUCT-01 label. label None = first swing of its kind.
    formed_on is for ordering and identity only, never as-of logic (D-21-11)."""
    timeframe: Timeframe
    kind: PivotKind
    label: SwingLabel | None
    formed_on: dt.date
    confirmed_date: dt.date
    price: Decimal
    prev_price: Decimal | None

    @classmethod
    def from_pivot(
        cls, p: Pivot, *, label: SwingLabel | None, prev_price: Decimal | None
    ) -> LabeledSwing:
        return cls(
            timeframe=p.timeframe,
            kind=p.kind,
            label=label,
            formed_on=p.formation_date,
            confirmed_date=p.confirmed_date,
            price=p.price,
            prev_price=prev_price,
        )


@dataclass(frozen=True)
class StructureEvent:
    """A BOS or CHoCH (BOS-01, CHOCH-01)."""
    timeframe: Timeframe
    type: StructureEventType
    direction: Direction
    trend_at_break: Trend
    level_kind: PivotKind
    level_price: Decimal
    level_formed_on: dt.date
    level_confirmed_date: dt.date
    broken_on: dt.date
    close: Decimal


@dataclass(frozen=True)
class ZoneBand:
    """A price band, never a single price (ZONE-03)."""
    timeframe: Timeframe
    price_low: Decimal
    price_high: Decimal
    band_basis: BandBasis
    sources: tuple[ZoneSource, ...]
    member_count: int

    def __post_init__(self) -> None:
        if not self.price_low < self.price_high:
            raise ValueError("ZONE-03: price_low must be strictly below price_high")


@dataclass(frozen=True)
class Zone:
    """A reported support/resistance/contested zone (ZONE-01..09). No single `price` field."""
    timeframe: Timeframe
    type: ZoneType
    price_low: Decimal
    price_high: Decimal
    band_basis: BandBasis
    sources: tuple[ZoneSource, ...]
    member_count: int
    touch_count: int
    last_tested: dt.date | None
    strength_points: tuple[tuple[str, int], ...]
    strength: ZoneStrength
    distance_pct: Decimal
    distance_atr: Decimal | None

    def __post_init__(self) -> None:
        if not self.price_low < self.price_high:
            raise ValueError("ZONE-03: price_low must be strictly below price_high")


@dataclass(frozen=True)
class BreakoutTrigger:
    """Immutable facts known at trigger_date (BRK-01, BRK-02, BRK-08)."""
    timeframe: Timeframe
    direction: BreakoutDirection
    trigger_date: dt.date
    zone_low: Decimal
    zone_high: Decimal
    zone_sources: tuple[ZoneSource, ...]
    edge: Decimal
    close: Decimal
    vol_ratio: Decimal | None
    distance_atr: Decimal | None
    trend_at_trigger: Trend


@dataclass(frozen=True)
class BreakoutEvent:
    """A trigger plus its status as of the evaluation date (BRK-03..07)."""
    trigger: BreakoutTrigger
    status: BreakoutStatus
    bars_observed: int
    resolved_on: dt.date | None
    retest: RetestStatus | None


@dataclass(frozen=True)
class TimeframeState:
    """Closed-bar bookkeeping (MTF-01)."""
    timeframe: Timeframe
    status: TimeframeStatus
    as_of_bar: dt.date | None
    sessions_since_bar_close: int | None
    provisional: bool


@dataclass(frozen=True)
class TimeframeEvidence:
    timeframe: Timeframe
    state: TimeframeState
    bar_count: int
    close: Decimal | None
    atr14: Decimal | None
    trend: Trend
    swings: tuple[LabeledSwing, ...]
    structure_events: tuple[StructureEvent, ...]
    last_break: StructureEvent | None
    zones: tuple[Zone, ...]
    breakouts: tuple[BreakoutEvent, ...]


@dataclass(frozen=True)
class Alignment:
    """Cross-timeframe alignment (MTF-02..05)."""
    label: AlignmentLabel
    trends: tuple[tuple[Timeframe, Trend], ...]
    conflicts: tuple[str, ...]
    near_higher_timeframe_resistance: bool
    near_higher_timeframe_support: bool


@dataclass(frozen=True)
class TAEvidence:
    """Tier 1 evidence for one ticker at one as_of. Evidence only, never a rating."""
    ticker: str
    as_of: dt.date
    ta_engine_ver: str
    timeframes: tuple[TimeframeEvidence, ...]
    alignment: Alignment
