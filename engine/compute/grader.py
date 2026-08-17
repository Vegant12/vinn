"""engine/compute/grader.py -- LEDGER-03. Mechanical grading of a matured prediction.

A PURE FUNCTION by requirement: no database handle, no I/O, no import from the ETL layer.
The caller (Phase 6's LEDGER-04 daily wiring) fetches outcome_px (the close on
matures_at) and the two IHSG closes and passes them in as plain floats.

`hit` here is NOT the Brier-score mechanism in policy/conviction-scale.md. That one is
thesis-level and probability-based; this one is a rating-direction boolean. They are
deliberately separate statistics -- do not merge them.

Deliberate `float`, not `Decimal`, throughout: `PredictionRow.ref_price` and `outcome_px`
are already typed `float` in the Phase 1 schema (engine/schema/prediction.py), so matching
that type is correct -- introducing a Decimal boundary inside this one module would create
a mixed regime for no benefit. engine/compute/adjust.py (plan 04-01) is Decimal-only; the
two modules differ on purpose, do not "fix" this one into Decimal.
"""
from __future__ import annotations

from dataclasses import dataclass

from engine.schema.prediction import PredictionRow, Rating


@dataclass(frozen=True)
class GradedResult:
    raw_return: float
    bench_return: float
    alpha: float
    hit: bool | None  # D-05: None for HOLD -- a HOLD is not a falsifiable directional bet


# D-04: hit is ALPHA-relative, not raw-return-relative. A BUY that merely tracked a rising
# index is not a hit. STRONG_BUY uses the identical sign rule as BUY -- conviction's
# magnitude signal lives in the Brier mechanism, not in this boolean.
# HOLD is deliberately absent from this map; .get() returning None is what produces
# hit=None (D-05).
_DIRECTIONAL: dict[Rating, int] = {
    "STRONG_BUY": 1,
    "BUY": 1,
    "SELL": -1,
    "STRONG_SELL": -1,
}


def grade(
    prediction: PredictionRow,
    *,
    outcome_px: float,
    bench_start: float,
    bench_end: float,
) -> GradedResult:
    if outcome_px <= 0:
        raise ValueError(f"outcome_px must be positive; got {outcome_px!r}")
    if bench_start <= 0 or bench_end <= 0:
        raise ValueError(
            f"benchmark closes must be positive; got start={bench_start!r} end={bench_end!r}"
        )

    raw_return = (outcome_px / prediction.ref_price) - 1.0
    bench_return = (bench_end / bench_start) - 1.0
    alpha = raw_return - bench_return

    direction = _DIRECTIONAL.get(prediction.rating)
    hit = (alpha * direction > 0) if direction is not None else None

    return GradedResult(
        raw_return=raw_return, bench_return=bench_return, alpha=alpha, hit=hit
    )
