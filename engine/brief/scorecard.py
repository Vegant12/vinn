"""engine/brief/scorecard.py -- LEDGER-05/06. reports/scorecard.md's generator.

RAW COUNTS ONLY. LEDGER-05's "no interpretation" is a hard constraint on this module's output
vocabulary: no adjectives, no good/poor/improving, no ranking, no advice, no trend claims. A
number and the count it was computed from, and nothing else. The reader draws conclusions; the
scorecard does not draw them for the reader.

D-13 (revised 2026-08-22): the UNCALIBRATED threshold and the conviction->probability mapping are
read from policy/conviction-scale.yml through engine.ledger.store.load_conviction_scale. Neither
number appears as a literal anywhere in this module, and neither is duplicated into
policy/IPS.md -- one canonical source, matching the discipline
engine/tests/test_policy_docs.py::test_conviction_prose_matches_yaml already enforces for the
prose/YAML pair.

Phase 4 D-05: `hit` is None for a HOLD, because a HOLD is not a falsifiable directional bet. HOLD
rows count toward `graded` (they matured and were processed) but are excluded from `scored` (the
hit-rate denominator). Conflating the two would silently deflate every hit rate.
"""
from __future__ import annotations

import datetime as dt
from collections.abc import Sequence
from dataclasses import dataclass

from engine.ledger.store import ConvictionScale
from engine.schema.prediction import PredictionRow

BUY_SIDE: frozenset[str] = frozenset({"BUY", "STRONG_BUY"})
SELL_SIDE: frozenset[str] = frozenset({"SELL", "STRONG_SELL"})
BUY_SIDE_LABEL = "BUY / STRONG_BUY"
SELL_SIDE_LABEL = "SELL / STRONG_SELL"

PIPELINE = "scorecard"
MODEL_VERSION = "deterministic"
UNCALIBRATED_BANNER = "> **UNCALIBRATED** — {graded} of {threshold} graded predictions."


@dataclass(frozen=True)
class Bucket:
    label: str
    scored: int
    hits: int
    declared_probability: float | None = None   # set only for conviction buckets

    @property
    def hit_rate(self) -> float | None:
        return (self.hits / self.scored) if self.scored else None


@dataclass(frozen=True)
class ScorecardStats:
    total: int          # every row in the ledger
    graded: int         # graded_at is not None
    scored: int         # graded AND hit is not None (HOLD excluded)
    hits: int
    by_rating_side: tuple[Bucket, ...]   # always exactly two, even at zero
    by_conviction: tuple[Bucket, ...]    # only levels with >= 1 scored row, ascending
    uncalibrated: bool
    threshold: int
    first_calibration_review_at: int

    @property
    def hit_rate(self) -> float | None:
        return (self.hits / self.scored) if self.scored else None

    @property
    def remaining_to_calibration(self) -> int:
        return max(0, self.threshold - self.graded)


def compute_scorecard(
    *, rows: Sequence[PredictionRow], scale: ConvictionScale
) -> ScorecardStats:
    graded_rows = [r for r in rows if r.graded_at is not None]
    scored_rows = [r for r in graded_rows if r.hit is not None]

    total_hits = sum(1 for r in scored_rows if r.hit)

    buy_rows = [r for r in scored_rows if r.rating in BUY_SIDE]
    sell_rows = [r for r in scored_rows if r.rating in SELL_SIDE]
    by_rating_side = (
        Bucket(
            label=BUY_SIDE_LABEL,
            scored=len(buy_rows),
            hits=sum(1 for r in buy_rows if r.hit),
        ),
        Bucket(
            label=SELL_SIDE_LABEL,
            scored=len(sell_rows),
            hits=sum(1 for r in sell_rows if r.hit),
        ),
    )

    levels_present = sorted({r.conviction for r in scored_rows})
    by_conviction = tuple(
        Bucket(
            label=str(level),
            scored=sum(1 for r in scored_rows if r.conviction == level),
            hits=sum(1 for r in scored_rows if r.conviction == level and r.hit),
            declared_probability=scale.conviction_probability.get(level),
        )
        for level in levels_present
    )

    uncalibrated = len(graded_rows) < scale.uncalibrated_until_graded

    return ScorecardStats(
        total=len(rows),
        graded=len(graded_rows),
        scored=len(scored_rows),
        hits=total_hits,
        by_rating_side=by_rating_side,
        by_conviction=by_conviction,
        uncalibrated=uncalibrated,
        threshold=scale.uncalibrated_until_graded,
        first_calibration_review_at=scale.first_calibration_review_at,
    )


def _pct(rate: float | None) -> str:
    return "n/a" if rate is None else f"{rate * 100:.1f}%"


def _prob(p: float | None) -> str:
    return "n/a" if p is None else f"{p:.2f}"


def render_scorecard(stats: ScorecardStats, *, generated_at: dt.datetime) -> str:
    lines: list[str] = [
        "---",
        f"model_version: {MODEL_VERSION}",
        f"generated_at: {generated_at.isoformat(timespec='seconds')}",
        f"pipeline: {PIPELINE}",
        "---",
        "",
        "# Prediction Scorecard",
        "",
    ]

    if stats.uncalibrated:
        lines.append(
            UNCALIBRATED_BANNER.format(graded=stats.graded, threshold=stats.threshold)
        )
        lines.append(
            "> Hit-rate numbers below are shown for information only and must not be used to "
            "adjust"
        )
        lines.append(
            f"> `policy/conviction-scale.yml`. Next calibration review at "
            f"{stats.first_calibration_review_at} graded predictions."
        )
        lines.append("")

    lines.extend(
        [
            "## Overall",
            "",
            "| Metric | Value |",
            "|---|---|",
            f"| Predictions in ledger | {stats.total} |",
            f"| Graded (matured) | {stats.graded} |",
            f"| Scored (directional; HOLD excluded) | {stats.scored} |",
            f"| Hits | {stats.hits} |",
            f"| Hit rate | {_pct(stats.hit_rate)} |",
            "",
            "## By rating side",
            "",
            "| Side | Scored | Hits | Hit rate |",
            "|---|---|---|---|",
        ]
    )
    for bucket in stats.by_rating_side:
        lines.append(
            f"| {bucket.label} | {bucket.scored} | {bucket.hits} | {_pct(bucket.hit_rate)} |"
        )

    lines.extend(
        [
            "",
            "## By conviction",
            "",
            "| Conviction | Declared probability | Scored | Hits | Hit rate |",
            "|---|---|---|---|---|",
        ]
    )
    if stats.by_conviction:
        for bucket in stats.by_conviction:
            lines.append(
                f"| {bucket.label} | {_prob(bucket.declared_probability)} | "
                f"{bucket.scored} | {bucket.hits} | {_pct(bucket.hit_rate)} |"
            )
    else:
        lines.append("| _no scored predictions yet_ | | | | |")

    lines.extend(
        [
            "",
            "---",
            "",
            "Counts only. This file states what happened; it draws no conclusions.",
            "Sources: `ledger/predictions.jsonl` (graded rows), `policy/conviction-scale.yml` "
            "(threshold and",
            "declared probabilities). Regenerated by `scripts/daily_engine.py` on every trading "
            "day.",
        ]
    )

    return "\n".join(lines) + "\n"
