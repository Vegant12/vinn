"""engine/ta/confirmation.py -- Tier 3 assembler (TA-15..TA-18).

Composes momentum, volume, divergence, failure and conflict evidence for one timeframe from Tier
1/2 inputs already computed by compute_ta_evidence; recomputes none of them and persists nothing
(D-21-01, D-23-13). Evidence only, never a rating.
"""
from __future__ import annotations

from collections.abc import Sequence

from engine.ta.conflicts import find_conflicts
from engine.ta.divergence import detect_divergences, divergence_set
from engine.ta.failures import detect_failures, failure_set
from engine.ta.indicators import TimeframeIndicators
from engine.ta.momentum import compute_tf_momentum, momentum_state
from engine.ta.patterns import PatternAnalysis
from engine.ta.structure import StructureResult
from engine.ta.types import (
    BreakoutEvent,
    ConfirmationSet,
    MomentumState,
    Timeframe,
    TimeframeBar,
    VolumeSet,
)
from engine.ta.volume import volume_evidence


def confirmation_evidence(
    tf_bars: Sequence[TimeframeBar],
    ind: TimeframeIndicators,
    structure: StructureResult,
    events: Sequence[BreakoutEvent],
    analysis: PatternAnalysis,
    *,
    timeframe: Timeframe,
) -> ConfirmationSet:
    """Tier 3 evidence as of the last closed bar. `events` is the FULL detect_breakouts list."""
    if not tf_bars:
        return ConfirmationSet(
            MomentumState(None, None, None, None, 0, 0, None, None),
            VolumeSet(None, None, (), (), None, (), ()),
            (),
            (),
            (),
        )
    mom = compute_tf_momentum(tf_bars)
    momentum = momentum_state(tf_bars, mom, ind)
    volume = volume_evidence(tf_bars, ind, mom, structure, events, analysis)
    divergences = divergence_set(detect_divergences(analysis.ctx, mom, structure, events))
    failures = failure_set(detect_failures(tf_bars, structure, events))
    conflicts = find_conflicts(
        tf_bars, structure.trend, momentum, volume, divergences, failures, timeframe=timeframe
    )
    return ConfirmationSet(momentum, volume, divergences, failures, conflicts)
