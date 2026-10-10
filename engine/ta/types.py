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
    # Phase 22 Tier 2 (TA-08..14); None only for direct constructions in tests
    patterns: PatternSet | None = None
    # Phase 23 Tier 3 (TA-15..18); None only for direct constructions in tests
    confirmation: ConfirmationSet | None = None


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


# Phase 22 -- Tier 2 chart-pattern types (TA-08..TA-14). Enum-only labels: no prose fields and no
# rating vocabulary (T-22-01). Collections are tuples so every instance stays hashable.
SwingScale = Literal["reversal", "converging"]
SWING_SCALES: Final[tuple[SwingScale, ...]] = ("reversal", "converging")

PatternFamily = Literal[
    "double_top", "double_bottom", "head_and_shoulders", "inverse_head_and_shoulders",
    "ascending_triangle", "descending_triangle", "symmetrical_triangle",
    "rising_wedge", "falling_wedge", "bull_flag", "bear_flag", "pennant", "cup_and_handle",
]
PATTERN_FAMILIES: Final[tuple[PatternFamily, ...]] = (
    "double_top", "double_bottom", "head_and_shoulders", "inverse_head_and_shoulders",
    "ascending_triangle", "descending_triangle", "symmetrical_triangle",
    "rising_wedge", "falling_wedge", "bull_flag", "bear_flag", "pennant", "cup_and_handle",
)

PatternStatus = Literal["developing", "confirmed", "invalidated"]
PATTERN_STATUSES: Final[tuple[PatternStatus, ...]] = ("developing", "confirmed", "invalidated")

Confidence = Literal["low", "medium", "high"]
CONFIDENCE_BANDS: Final[tuple[Confidence, ...]] = ("low", "medium", "high")

TextbookBias = Literal["bullish", "bearish", "neutral"]
TEXTBOOK_BIASES: Final[tuple[TextbookBias, ...]] = ("bullish", "bearish", "neutral")

LevelRole = Literal["neckline", "breakout", "invalidation"]
LEVEL_ROLES: Final[tuple[LevelRole, ...]] = ("neckline", "breakout", "invalidation")

LevelSide = Literal["up", "down"]
LEVEL_SIDES: Final[tuple[LevelSide, ...]] = ("up", "down")

AnchorRole = Literal[
    "p1", "n", "p2", "left_shoulder", "t1", "head", "t2", "right_shoulder",
    "upper", "lower", "pole_start", "pole_end",
    "left_rim", "cup_low", "right_rim", "handle_low",
]
ANCHOR_ROLES: Final[tuple[AnchorRole, ...]] = (
    "p1", "n", "p2", "left_shoulder", "t1", "head", "t2", "right_shoulder",
    "upper", "lower", "pole_start", "pole_end",
    "left_rim", "cup_low", "right_rim", "handle_low",
)

ConfidenceComponent = Literal[
    "swing_prominence", "similarity", "duration", "reaction_depth", "trend_context",
    "breakout_volume",
]
CONFIDENCE_COMPONENTS: Final[tuple[ConfidenceComponent, ...]] = (
    "swing_prominence", "similarity", "duration", "reaction_depth", "trend_context",
    "breakout_volume",
)

# A fixed family classification, never a forecast (D-22-11); a pennant instance takes its
# pole's direction (FLAG-06).
TEXTBOOK_BIAS: Final[dict[PatternFamily, TextbookBias]] = {
    "double_top": "bearish", "double_bottom": "bullish", "head_and_shoulders": "bearish",
    "inverse_head_and_shoulders": "bullish", "ascending_triangle": "bullish",
    "descending_triangle": "bearish", "symmetrical_triangle": "neutral",
    "rising_wedge": "bearish", "falling_wedge": "bullish", "bull_flag": "bullish",
    "bear_flag": "bearish", "pennant": "neutral", "cup_and_handle": "bullish",
}


@dataclass(frozen=True)
class Swing:
    """A significant (or raw) swing (SWING-01..05). index is the pivot bar's position in the
    timeframe's closed bars; settled_on None = provisional or raw. formed_on is identity and
    ordering only, never as-of logic."""
    timeframe: Timeframe
    kind: PivotKind
    formed_on: dt.date
    confirmed_date: dt.date
    price: Decimal
    index: int
    settled_on: dt.date | None

    @classmethod
    def from_pivot(
        cls, p: Pivot, *, index: int, settled_on: dt.date | None = None
    ) -> Swing:
        return cls(
            p.timeframe, p.kind, p.formation_date, p.confirmed_date, p.price, index, settled_on
        )


@dataclass(frozen=True)
class TrendLine:
    """A straight line through two anchors in (bar index, price) space. Constructed only by
    engine/ta/trendlines.py (TL-07)."""
    a_index: int
    a_price: Decimal
    b_index: int
    b_price: Decimal

    def __post_init__(self) -> None:
        if not self.a_index < self.b_index:
            raise ValueError("TL-01: a line needs two anchors in increasing bar order")


@dataclass(frozen=True)
class PatternPoint:
    """One named anchor of a pattern."""
    role: AnchorRole
    formed_on: dt.date
    index: int
    price: Decimal


@dataclass(frozen=True)
class LevelSpec:
    """A level definition: a fixed price or a line, never both. side is the direction of the
    move the level belongs to."""
    role: LevelRole
    side: LevelSide
    price: Decimal | None
    line: TrendLine | None

    def __post_init__(self) -> None:
        if (self.price is None) == (self.line is None):
            raise ValueError(
                "PSTAT-06: a level is either a fixed price or a line, never both or neither"
            )


@dataclass(frozen=True)
class PatternLevel:
    """An emitted, projected level."""
    role: LevelRole
    side: LevelSide
    price: Decimal


@dataclass(frozen=True)
class PatternCandidate:
    """Immutable facts known at created_on (PAT-03); static_points holds the first five
    CONFIDENCE_COMPONENTS in order (breakout_volume is scored at confirmation)."""
    timeframe: Timeframe
    family: PatternFamily
    textbook_bias: TextbookBias
    anchors: tuple[PatternPoint, ...]
    lines: tuple[TrendLine, ...]
    level_specs: tuple[LevelSpec, ...]
    created_on: dt.date
    created_index: int
    reference_atr: Decimal
    height: Decimal
    static_points: tuple[tuple[ConfidenceComponent, int], ...]


@dataclass(frozen=True)
class PatternEvent:
    """State as of the evaluation date. Built only by engine.ta.pattern_confidence.build_event
    (CONF-04). Evidence only, never a rating."""
    candidate: PatternCandidate
    status: PatternStatus
    confirmed_on: dt.date | None
    confirmed_side: LevelSide | None
    invalidated_on: dt.date | None
    levels: tuple[PatternLevel, ...]
    confidence_points: tuple[tuple[ConfidenceComponent, int], ...]
    confidence: Confidence
    confidence_ceiling: Confidence
    ceiling_applied: bool


@dataclass(frozen=True)
class PatternRecord:
    """Full-history lifecycle of one instance for instrumentation (TA-26); end_index is the
    first bar index at which it is no longer reported, None while still reported at the last
    bar."""
    event: PatternEvent
    confirmed_index: int | None
    invalidated_index: int | None
    expired_index: int | None
    end_index: int | None


@dataclass(frozen=True)
class PatternSet:
    events: tuple[PatternEvent, ...]
    conflicts: tuple[str, ...]
    settled_reversal_swings: int
    settled_converging_swings: int


@dataclass(frozen=True)
class PatternContext:
    """Everything one timeframe's pattern detectors read (PAT-08); built by
    engine.ta.swings.pattern_context."""
    timeframe: Timeframe
    tf_bars: tuple[TimeframeBar, ...]
    atr14: tuple[Decimal | None, ...]
    vol_ratio: tuple[Decimal | None, ...]
    trend_by_bar: tuple[Trend, ...]
    raw: tuple[Swing, ...]
    reversal: tuple[Swing, ...]
    converging: tuple[Swing, ...]


# Phase 23 -- Tier 3 confirmation evidence (TA-15..TA-18). Enum-only labels: no prose fields and no
# rating vocabulary (T-23-01). Evidence qualifies Tiers 1-2 and is never resolved into a verdict.
VolumeQuality = Literal["strong", "adequate", "weak", "unavailable"]
VOLUME_QUALITIES: Final[tuple[VolumeQuality, ...]] = ("strong", "adequate", "weak", "unavailable")

TrendVolumeLabel = Literal[
    "volume_supports_trend", "volume_diverges_from_trend", "mixed", "unavailable"
]
TREND_VOLUME_LABELS: Final[tuple[TrendVolumeLabel, ...]] = (
    "volume_supports_trend", "volume_diverges_from_trend", "mixed", "unavailable",
)

ContractionBasis = Literal["pattern", "sideways_trend"]
CONTRACTION_BASES: Final[tuple[ContractionBasis, ...]] = ("pattern", "sideways_trend")

DivergenceIndicator = Literal["rsi", "macd"]
DIVERGENCE_INDICATORS: Final[tuple[DivergenceIndicator, ...]] = ("rsi", "macd")

DivergenceKind = Literal["bullish", "bearish"]
DIVERGENCE_KINDS: Final[tuple[DivergenceKind, ...]] = ("bullish", "bearish")

DivergenceStatus = Literal["detected", "confirmed", "invalidated", "expired"]
DIVERGENCE_STATUSES: Final[tuple[DivergenceStatus, ...]] = (
    "detected", "confirmed", "invalidated", "expired",
)

FailedMove = Literal["failed_breakout", "failed_breakdown"]
FAILED_MOVES: Final[tuple[FailedMove, ...]] = ("failed_breakout", "failed_breakdown")

FailureKind = Literal["within_follow_through", "after_follow_through"]
FAILURE_KINDS: Final[tuple[FailureKind, ...]] = (
    "within_follow_through", "after_follow_through",
)

ConflictName = Literal[
    "bullish_structure_vs_bearish_rsi_divergence",
    "bullish_structure_vs_bearish_macd_divergence",
    "bearish_structure_vs_bullish_rsi_divergence",
    "bearish_structure_vs_bullish_macd_divergence",
    "bullish_breakout_vs_weak_volume",
    "bearish_breakdown_vs_weak_volume",
    "bullish_structure_vs_failed_breakout",
    "bearish_structure_vs_failed_breakdown",
    "bullish_structure_vs_extended_above_sma200",
    "bearish_structure_vs_extended_below_sma200",
    "bearish_structure_vs_improving_momentum",
    "bullish_structure_vs_deteriorating_momentum",
]
CONFLICT_NAMES: Final[tuple[ConflictName, ...]] = (
    "bullish_structure_vs_bearish_rsi_divergence",
    "bullish_structure_vs_bearish_macd_divergence",
    "bearish_structure_vs_bullish_rsi_divergence",
    "bearish_structure_vs_bullish_macd_divergence",
    "bullish_breakout_vs_weak_volume",
    "bearish_breakdown_vs_weak_volume",
    "bullish_structure_vs_failed_breakout",
    "bearish_structure_vs_failed_breakdown",
    "bullish_structure_vs_extended_above_sma200",
    "bearish_structure_vs_extended_below_sma200",
    "bearish_structure_vs_improving_momentum",
    "bullish_structure_vs_deteriorating_momentum",
)


@dataclass(frozen=True)
class MomentumState:
    rsi14: Decimal | None
    macd: Decimal | None
    macd_signal: Decimal | None
    macd_hist: Decimal | None
    hist_rising_bars: int
    hist_falling_bars: int
    rsi14_change: Decimal | None
    dist_to_sma200_pct: Decimal | None


@dataclass(frozen=True)
class StructureRef:
    type: StructureEventType
    direction: Direction
    level_kind: PivotKind
    level_formed_on: dt.date
    broken_on: dt.date

    @classmethod
    def from_event(cls, e: StructureEvent) -> StructureRef:
        return cls(e.type, e.direction, e.level_kind, e.level_formed_on, e.broken_on)


@dataclass(frozen=True)
class BreakoutVolume:
    trigger: BreakoutTrigger
    tier1_status: BreakoutStatus
    price_confirmed: bool | None
    volume_confirmed: bool | None
    vol_ratio: Decimal | None
    quality: VolumeQuality
    obv_agrees: bool | None


@dataclass(frozen=True)
class PatternVolume:
    family: PatternFamily
    created_on: dt.date
    confirmed_on: dt.date
    confirmed_side: LevelSide
    vol_ratio: Decimal | None
    quality: VolumeQuality


@dataclass(frozen=True)
class TrendVolume:
    trend: Trend
    window_bars: int
    obv_change: int | None
    obv_agrees: bool | None
    with_trend_vol_ratio: Decimal | None
    against_trend_vol_ratio: Decimal | None
    label: TrendVolumeLabel


@dataclass(frozen=True)
class VolumeClimax:
    on: dt.date
    trend: Trend
    vol_ratio: Decimal
    range_atr: Decimal


@dataclass(frozen=True)
class VolumeContraction:
    basis: ContractionBasis
    family: PatternFamily | None
    start_on: dt.date
    window_bars: int
    mean_vol_ratio: Decimal | None
    first_half_vol_ratio: Decimal | None
    second_half_vol_ratio: Decimal | None
    contracting: bool | None


@dataclass(frozen=True)
class VolumeSet:
    vol_ratio: Decimal | None
    adtv20_idr: int | None
    breakouts: tuple[BreakoutVolume, ...]
    patterns: tuple[PatternVolume, ...]
    trend: TrendVolume | None
    climaxes: tuple[VolumeClimax, ...]
    contractions: tuple[VolumeContraction, ...]


@dataclass(frozen=True)
class DivergenceFact:
    """Immutable facts known at detected_on. first_formed_on/second_formed_on are identity
    only, never as-of logic."""
    timeframe: Timeframe
    indicator: DivergenceIndicator
    kind: DivergenceKind
    first_formed_on: dt.date
    second_formed_on: dt.date
    first_index: int
    second_index: int
    first_price: Decimal
    second_price: Decimal
    first_value: Decimal
    second_value: Decimal
    span_bars: int
    detected_on: dt.date


@dataclass(frozen=True)
class DivergenceEvent:
    fact: DivergenceFact
    status: DivergenceStatus
    resolved_on: dt.date | None
    confirmed_by_structure: StructureRef | None
    confirmed_by_trigger: BreakoutTrigger | None
    live: bool

    def __post_init__(self) -> None:
        refs = (self.confirmed_by_structure is not None) + (
            self.confirmed_by_trigger is not None
        )
        if self.status == "detected":
            ok = self.resolved_on is None and refs == 0
        elif self.status == "confirmed":
            ok = self.resolved_on is not None and refs == 1
        else:
            ok = self.resolved_on is not None and refs == 0
        if not ok:
            raise ValueError(f"DIV-06: inconsistent divergence status {self.status!r}")
        if (self.status == "detected" and not self.live) or (
            self.status in ("invalidated", "expired") and self.live
        ):
            raise ValueError(f"DIV-08: inconsistent liveness for status {self.status!r}")


@dataclass(frozen=True)
class FailedBreakout:
    move: FailedMove
    failure_kind: FailureKind
    trigger: BreakoutTrigger
    failed_on: dt.date
    bars_after_trigger: int
    failure_close: Decimal
    trend_at_failure: Trend
    retest: RetestStatus | None
    structure_at_trigger: StructureRef | None

    def __post_init__(self) -> None:
        expected = "breakout" if self.move == "failed_breakout" else "breakdown"
        if self.trigger.direction != expected:
            raise ValueError(f"FAIL-05: {self.move} requires a {expected} trigger")


@dataclass(frozen=True)
class Conflict:
    name: ConflictName
    timeframe: Timeframe
    evidence_on: tuple[dt.date, ...]

    def __post_init__(self) -> None:
        e = self.evidence_on
        if not e or any(a > b for a, b in zip(e, e[1:], strict=False)):
            raise ValueError("CFL-08: evidence_on must be non-empty and ascending")


@dataclass(frozen=True)
class ConfirmationSet:
    """Tier 3 evidence for one timeframe. Listed, never resolved."""
    momentum: MomentumState
    volume: VolumeSet
    divergences: tuple[DivergenceEvent, ...]
    failures: tuple[FailedBreakout, ...]
    conflicts: tuple[Conflict, ...]
