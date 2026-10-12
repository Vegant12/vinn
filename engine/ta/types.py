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
    """Tier 1-4 evidence for one ticker at one as_of. Evidence only, never a rating."""
    ticker: str
    as_of: dt.date
    ta_engine_ver: str
    timeframes: tuple[TimeframeEvidence, ...]
    alignment: Alignment
    # Phase 24 Tier 4 (TA-19..22); None only for direct constructions in tests
    synthesis: SynthesisSet | None = None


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


# ---------------------------------------------------------------------------------------------
# Phase 24 -- Tier 4 setup synthesis (TA-19..TA-22). Deterministic evidence composed from Tiers
# 1-3: closed enums only, zones never single prices, no rating/order/size/composite vocabulary
# (T-24-01, D-24-03). Entry and target appear only as the identifiers entry_zone, target_zone(s).
# ---------------------------------------------------------------------------------------------
SetupType = Literal[
    "failed_breakout", "failed_breakdown", "bullish_reversal", "bearish_reversal",
    "bullish_breakout", "bearish_breakdown", "pullback_bullish_trend", "pullback_bearish_trend",
    "trend_continuation", "range_bound",
]
SETUP_TYPES: Final[tuple[SetupType, ...]] = (  # SET-08 precedence
    "failed_breakout", "failed_breakdown", "bullish_reversal", "bearish_reversal",
    "bullish_breakout", "bearish_breakdown", "pullback_bullish_trend", "pullback_bearish_trend",
    "trend_continuation", "range_bound",
)

SynthSide = Literal["bullish", "neutral", "bearish"]
SYNTH_SIDES: Final[tuple[SynthSide, ...]] = ("bullish", "neutral", "bearish")  # SCN-01 order

Availability = Literal["available", "unavailable"]
AVAILABILITIES: Final[tuple[Availability, ...]] = ("available", "unavailable")

ReasonCode = Literal[
    "no_daily_evidence", "insufficient_trend_data", "no_resistance_zone", "no_support_zone",
    "no_range_zones", "not_defined_for_setup", "no_invalidation", "no_zone_at_level",
    "no_qualifying_swing", "no_zone_beyond_price", "no_zone_at_projection",
    "bar_dates_mismatch", "projection_not_beyond_price", "projection_zone_is_next_level",
    "close_inside_invalidation_zone",
]
REASON_CODES: Final[tuple[ReasonCode, ...]] = (
    "no_daily_evidence", "insufficient_trend_data", "no_resistance_zone", "no_support_zone",
    "no_range_zones", "not_defined_for_setup", "no_invalidation", "no_zone_at_level",
    "no_qualifying_swing", "no_zone_beyond_price", "no_zone_at_projection",
    "bar_dates_mismatch", "projection_not_beyond_price", "projection_zone_is_next_level",
    "close_inside_invalidation_zone",
)
ZONE_DISTANCE_RATIO_REASONS: Final[tuple[ReasonCode, ...]] = (
    "no_invalidation", "close_inside_invalidation_zone", "no_zone_beyond_price",
    "not_defined_for_setup",
)  # ZON-09
SYNTHESIS_UNAVAILABLE_REASONS: Final[tuple[ReasonCode, ...]] = (
    "no_daily_evidence", "bar_dates_mismatch",
)  # SYN-01

EvidenceKind = Literal[
    "trend", "structure_event", "swing", "zone", "breakout", "breakout_volume", "trend_volume",
    "pattern", "momentum", "divergence", "failed_move", "conflict", "alignment",
]
EVIDENCE_KINDS: Final[tuple[EvidenceKind, ...]] = (
    "trend", "structure_event", "swing", "zone", "breakout", "breakout_volume", "trend_volume",
    "pattern", "momentum", "divergence", "failed_move", "conflict", "alignment",
)

ZoneRole = Literal["entry_zone", "target_zone", "invalidation_zone"]
ZONE_ROLES: Final[tuple[ZoneRole, ...]] = ("entry_zone", "target_zone", "invalidation_zone")

ZoneLabel = Literal[
    "level", "next_level", "measured_move", "broken_level", "pattern_boundary", "last_pivot",
    "range_bounds",
]
ZONE_LABELS: Final[tuple[ZoneLabel, ...]] = (
    "level", "next_level", "measured_move", "broken_level", "pattern_boundary", "last_pivot",
    "range_bounds",
)

ZoneOrigin = Literal["tier1_zone", "breakout_trigger"]
ZONE_ORIGINS: Final[tuple[ZoneOrigin, ...]] = ("tier1_zone", "breakout_trigger")

ScenarioCondition = Literal[
    "close_above_resistance_with_volume", "price_stays_between_support_and_resistance",
    "close_below_support",
]
SCENARIO_CONDITIONS: Final[tuple[ScenarioCondition, ...]] = (
    "close_above_resistance_with_volume", "price_stays_between_support_and_resistance",
    "close_below_support",
)

ScenarioImplication = Literal[
    "bullish_continuation_evidence_strengthens", "range_upside_break_evidence_strengthens",
    "bearish_structure_weakens", "consolidation_continues", "bullish_structure_weakens",
    "range_downside_break_evidence_strengthens", "bearish_continuation_evidence_strengthens",
]
SCENARIO_IMPLICATIONS: Final[tuple[ScenarioImplication, ...]] = (
    "bullish_continuation_evidence_strengthens", "range_upside_break_evidence_strengthens",
    "bearish_structure_weakens", "consolidation_continues", "bullish_structure_weakens",
    "range_downside_break_evidence_strengthens", "bearish_continuation_evidence_strengthens",
)

ComponentName = Literal[
    "trend_structure", "pattern", "volume_confirmation", "momentum", "support_resistance",
    "divergence", "multi_timeframe_alignment", "conflicts",
]
COMPONENT_NAMES: Final[tuple[ComponentName, ...]] = (  # CMP-01 order
    "trend_structure", "pattern", "volume_confirmation", "momentum", "support_resistance",
    "divergence", "multi_timeframe_alignment", "conflicts",
)

ComponentReading = Literal[
    "bullish", "bearish", "neutral", "mixed", "listed", "none_listed", "unavailable"
]
COMPONENT_READINGS: Final[tuple[ComponentReading, ...]] = (
    "bullish", "bearish", "neutral", "mixed", "listed", "none_listed", "unavailable",
)

CONFLICT_COMPONENT_READINGS: Final[tuple[ComponentReading, ...]] = (
    "listed", "none_listed", "unavailable",
)
DIRECTIONAL_COMPONENT_READINGS: Final[tuple[ComponentReading, ...]] = (
    "bullish", "bearish", "neutral", "mixed", "unavailable",
)
PULLBACK_SETUPS: Final[tuple[SetupType, ...]] = ("pullback_bullish_trend", "pullback_bearish_trend")
SETUP_FIXED_SIDES: Final[dict[SetupType, SynthSide | None]] = {
    "failed_breakout": "bearish",
    "failed_breakdown": "bullish",
    "bullish_reversal": "bullish",
    "bearish_reversal": "bearish",
    "bullish_breakout": "bullish",
    "bearish_breakdown": "bearish",
    "pullback_bullish_trend": "bullish",
    "pullback_bearish_trend": "bearish",
    "trend_continuation": None,
    "range_bound": "neutral",
}
DIVERGENCE_REF_NAMES: Final[tuple[str, ...]] = (
    "rsi_bullish", "rsi_bearish", "macd_bullish", "macd_bearish",
)
REF_NAMES: Final[dict[EvidenceKind, tuple[str, ...]]] = {
    "trend": TRENDS,
    "structure_event": ("BOS", "CHoCH"),
    "swing": (*SWING_LABELS, *PIVOT_KINDS),
    "zone": ZONE_TYPES,
    "breakout": BREAKOUT_DIRECTIONS,
    "breakout_volume": VOLUME_QUALITIES,
    "trend_volume": TREND_VOLUME_LABELS,
    "pattern": PATTERN_FAMILIES,
    "momentum": ("momentum_state",),
    "divergence": DIVERGENCE_REF_NAMES,
    "failed_move": FAILED_MOVES,
    "conflict": CONFLICT_NAMES,
    "alignment": ALIGNMENT_LABELS,
}


@dataclass(frozen=True)
class EvidenceRef:
    """SYN-05: one Tier 1-3 object a setup or component was composed from."""
    kind: EvidenceKind
    timeframe: Timeframe
    name: str
    dates: tuple[dt.date, ...]
    prices: tuple[Decimal, ...]

    def __post_init__(self) -> None:
        if self.name not in REF_NAMES[self.kind]:
            raise ValueError(f"SYN-05: {self.name!r} is not a {self.kind} reference name")
        if any(a > b for a, b in zip(self.dates, self.dates[1:], strict=False)):
            raise ValueError("SYN-05: reference dates must be ascending")


@dataclass(frozen=True)
class ZoneRef:
    """ZON-01: a Tier 1 bound (zone or breakout trigger band) reused verbatim."""
    origin: ZoneOrigin
    timeframe: Timeframe
    zone_type: ZoneType | None
    price_low: Decimal
    price_high: Decimal
    sources: tuple[ZoneSource, ...]
    on: dt.date | None

    def __post_init__(self) -> None:
        if not self.price_low < self.price_high:
            raise ValueError("ZON-01: a zone reference is never a single price")
        trigger = self.origin == "breakout_trigger"
        if trigger != (self.zone_type is None) or trigger != (self.on is not None):
            raise ValueError("ZON-01: inconsistent zone reference origin")


@dataclass(frozen=True)
class SetupZone:
    role: ZoneRole
    label: ZoneLabel | None
    status: Availability
    reason: ReasonCode | None
    refs: tuple[ZoneRef, ...]
    price_low: Decimal | None
    price_high: Decimal | None
    distance_pct: Decimal | None
    distance_atr: Decimal | None

    def __post_init__(self) -> None:
        if self.status == "available":
            ok = (
                self.reason is None
                and self.label is not None
                and len(self.refs) > 0
                and self.price_low is not None
                and self.price_high is not None
                and self.price_low < self.price_high
                and self.distance_pct is not None
            )
        else:
            ok = (
                self.reason is not None
                and self.refs == ()
                and self.price_low is None
                and self.price_high is None
                and self.distance_pct is None
                and self.distance_atr is None
            )
        if not ok:
            raise ValueError(f"ZON-01: inconsistent {self.status} {self.role}")


@dataclass(frozen=True)
class Setup:
    type: SetupType
    side: SynthSide
    primary: bool
    activated_on: dt.date
    evidence: tuple[EvidenceRef, ...]
    risk_factors: tuple[EvidenceRef, ...]
    entry_zone: SetupZone
    target_zones: tuple[SetupZone, ...]
    invalidation_zone: SetupZone
    zone_distance_ratio: Decimal | None
    zone_distance_ratio_reason: ReasonCode | None

    def __post_init__(self) -> None:
        if not self.evidence:
            raise ValueError("SYN-05: a setup must cite its evidence")
        fixed = SETUP_FIXED_SIDES[self.type]
        if fixed is not None:
            if self.side != fixed:
                raise ValueError(f"SET-08: {self.type} has side {fixed}")
        elif self.side not in ("bullish", "bearish"):
            raise ValueError(f"SET-08: {self.type} has a bullish or bearish side")
        if (
            self.entry_zone.role != "entry_zone"
            or self.invalidation_zone.role != "invalidation_zone"
            or not 1 <= len(self.target_zones) <= 2
            or any(z.role != "target_zone" for z in self.target_zones)
            or self.target_zones[0].label != "next_level"
            or (len(self.target_zones) == 2 and self.target_zones[1].label != "measured_move")
        ):
            raise ValueError("ZON-06: inconsistent setup zone roles or target labels")
        if self.type not in PULLBACK_SETUPS and not (
            self.entry_zone.status == "unavailable"
            and self.entry_zone.reason == "not_defined_for_setup"
        ):
            raise ValueError("ZON-05: only a pullback setup has an entry zone")
        if self.invalidation_zone.status == "unavailable" and (
            self.entry_zone.status == "available"
            or any(
                z.status == "available" or z.reason != "no_invalidation"
                for z in self.target_zones
            )
        ):
            raise ValueError("ZON-04: no invalidation means no entry zone and no target zone")
        if self.zone_distance_ratio is not None and (
            self.zone_distance_ratio < 0
            or self.invalidation_zone.status != "available"
            or not any(z.status == "available" for z in self.target_zones)
        ):
            raise ValueError("ZON-09: inconsistent zone_distance_ratio")
        self._check_ratio_reason()

    def _check_ratio_reason(self) -> None:
        r = self.zone_distance_ratio
        why = self.zone_distance_ratio_reason
        inv = self.invalidation_zone
        inv_zero = inv.status == "available" and inv.distance_pct == 0
        if (r is None) == (why is None):
            raise ValueError(
                "ZON-09: exactly one of zone_distance_ratio and zone_distance_ratio_reason"
            )
        if r is not None and inv_zero:
            raise ValueError("ZON-09: a ratio needs a non-zero invalidation distance")
        if why is None:
            return
        if why not in ZONE_DISTANCE_RATIO_REASONS:
            raise ValueError(f"ZON-09: {why} is not a zone_distance_ratio_reason")
        if (inv.status != "available") != (why == "no_invalidation"):
            raise ValueError("ZON-09: no_invalidation matches an unavailable invalidation zone")
        if why == "close_inside_invalidation_zone" and not inv_zero:
            raise ValueError("ZON-09: close_inside_invalidation_zone needs a zero distance")
        if why in ("no_zone_beyond_price", "not_defined_for_setup") and (
            inv_zero
            or any(z.status == "available" for z in self.target_zones)
            or why != self.target_zones[0].reason
        ):
            raise ValueError("ZON-09: reason must be the first target zone's reason")


@dataclass(frozen=True)
class Scenario:
    side: SynthSide
    status: Availability
    reason: ReasonCode | None
    condition: ScenarioCondition | None
    implication: ScenarioImplication | None
    zone_refs: tuple[ZoneRef, ...]
    price_low: Decimal | None
    price_high: Decimal | None
    vol_ratio_min: Decimal | None
    text: str | None

    def __post_init__(self) -> None:
        if self.status == "available":
            ok = (
                self.reason is None
                and self.condition is not None
                and self.implication is not None
                and self.text is not None
                and len(self.zone_refs) > 0
                and self.price_low is not None
                and self.price_high is not None
                and self.price_low < self.price_high
                and (self.vol_ratio_min is not None)
                == (self.condition == "close_above_resistance_with_volume")
            )
        else:
            ok = (
                self.reason is not None
                and self.condition is None
                and self.implication is None
                and self.price_low is None
                and self.price_high is None
                and self.vol_ratio_min is None
                and self.text is None
                and self.zone_refs == ()
            )
        if not ok:
            raise ValueError(f"SCN-01: inconsistent {self.status} {self.side} scenario")


@dataclass(frozen=True)
class EvidenceComponent:
    name: ComponentName
    reading: ComponentReading
    evidence: tuple[EvidenceRef, ...]

    def __post_init__(self) -> None:
        allowed = (
            CONFLICT_COMPONENT_READINGS if self.name == "conflicts"
            else DIRECTIONAL_COMPONENT_READINGS
        )
        if self.reading not in allowed:
            raise ValueError(f"CMP-01: {self.name} cannot read {self.reading!r}")


@dataclass(frozen=True)
class SynthesisSet:
    """Tier 4 output for the daily timeframe. Decomposed components only, never a composite."""
    timeframe: Timeframe
    status: Availability
    reason: ReasonCode | None
    setups: tuple[Setup, ...]
    scenarios: tuple[Scenario, ...]
    components: tuple[EvidenceComponent, ...]

    def __post_init__(self) -> None:
        if self.timeframe != "daily":
            raise ValueError("SYN-01: Tier 4 reads the daily timeframe only")
        if tuple(s.side for s in self.scenarios) != SYNTH_SIDES:
            raise ValueError("SCN-01: exactly three scenarios in bullish, neutral, bearish order")
        if tuple(c.name for c in self.components) != COMPONENT_NAMES:
            raise ValueError("CMP-01: eight components in brief order")
        idx = [SETUP_TYPES.index(s.type) for s in self.setups]
        if any(a >= b for a, b in zip(idx, idx[1:], strict=False)):
            raise ValueError("SET-08: at most one setup per type, in SETUP_TYPES order")
        if tuple(s.primary for s in self.setups) != tuple(i == 0 for i in range(len(idx))):
            raise ValueError("SET-08: the first setup, and only it, is primary")
        if self.status == "available":
            if self.reason is not None:
                raise ValueError("SYN-01: an available synthesis has no reason")
        elif (
            self.reason not in SYNTHESIS_UNAVAILABLE_REASONS
            or self.setups
            or any(
                s.status != "unavailable" or s.reason != self.reason
                for s in self.scenarios
            )
            or any(c.reading != "unavailable" for c in self.components)
        ):
            raise ValueError("SYN-01: an unavailable synthesis reports nothing")
