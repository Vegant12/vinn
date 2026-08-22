"""engine/ledger/grading.py -- LEDGER-04. The daily engine's grading step.

D-10: maturity detection is a plain date-comparison scan of ledger/predictions.jsonl for rows
where `matures_at <= today AND graded_at IS NULL`. There is no new trigger type and no separate
schedule -- the scan runs at the top of every daily invocation and is a no-op on almost every day.

D-11: grade()'s three float inputs are `ohlcv.close` for the ticker on matures_at, and
`index_daily.close` for index_code='COMPOSITE' on made_at and matures_at. `matures_at` is
`made_at + horizon_days` CALENDAR days (engine/schema/prediction.py::_coherent) and is therefore
frequently NOT a trading day -- every lookup here resolves to the greatest ts <= the target date
and records which date it actually used, rather than silently returning nothing.

A prediction with no usable price is left UNGRADED and reported, never graded against a
substituted price: a wrong grade is worse than a late one, because the scorecard treats grades
as facts.
"""
from __future__ import annotations  # noqa: I001 -- grade imported before GradedResult, on purpose

import datetime as dt
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Protocol

from engine.compute.grader import grade, GradedResult
from engine.schema.prediction import PredictionRow

MAX_PRICE_LOOKBACK_DAYS = 10   # calendar days; covers Lebaran and the year-end break
COMPOSITE_INDEX_CODE = "COMPOSITE"


class _Cursor(Protocol):
    def fetchone(self) -> Any: ...


class _Connection(Protocol):
    def execute(self, query: str, params: dict[str, Any]) -> _Cursor: ...


@dataclass(frozen=True)
class MaturedGrade:
    prediction: PredictionRow
    result: GradedResult
    outcome_px: float
    outcome_px_ts: dt.date       # the ohlcv.ts actually used (may precede matures_at)
    bench_start: float
    bench_start_ts: dt.date
    bench_end: float
    bench_end_ts: dt.date

    def patch(self) -> dict[str, object]:
        """The graded-fields-only dict handed to the store module's ledger-rewrite function."""
        return {
            "graded_at": self.outcome_px_ts,
            "outcome_px": self.outcome_px,
            "raw_return": self.result.raw_return,
            "bench_return": self.result.bench_return,
            "alpha": self.result.alpha,
            "hit": self.result.hit,
        }


@dataclass(frozen=True)
class SkippedGrade:
    prediction: PredictionRow
    reason: str                  # names the exact missing field, e.g.
                                  # "ohlcv.close for BBCA on or before 2026-12-19 (searched back
                                  # 10 days)"


@dataclass(frozen=True)
class GradingOutcome:
    graded: tuple[MaturedGrade, ...]
    skipped: tuple[SkippedGrade, ...]


def find_matured(rows: Sequence[PredictionRow], *, today: dt.date) -> tuple[PredictionRow, ...]:
    """Pure, no I/O. D-10's scan: matures_at <= today AND graded_at IS NULL. Sorted by
    (matures_at, ticker)."""
    matured = [r for r in rows if r.matures_at <= today and r.graded_at is None]
    return tuple(sorted(matured, key=lambda r: (r.matures_at, r.ticker)))


def _close_on_or_before(
    conn: _Connection, *, ticker: str, day: dt.date
) -> tuple[float, dt.date] | None:
    row = conn.execute(
        "SELECT close, ts FROM ohlcv WHERE ticker = %(ticker)s AND ts <= %(day)s "
        "AND ts >= %(floor)s ORDER BY ts DESC LIMIT 1",
        {"ticker": ticker, "day": day,
         "floor": day - dt.timedelta(days=MAX_PRICE_LOOKBACK_DAYS)},
    ).fetchone()
    return (float(row[0]), row[1]) if row is not None else None


def _index_close_on_or_before(conn: _Connection, *, day: dt.date) -> tuple[float, dt.date] | None:
    # index_code is a module constant, never caller-supplied -- still bound, not interpolated.
    row = conn.execute(
        "SELECT close, ts FROM index_daily WHERE index_code = %(code)s AND ts <= %(day)s "
        "AND ts >= %(floor)s ORDER BY ts DESC LIMIT 1",
        {"code": COMPOSITE_INDEX_CODE, "day": day,
         "floor": day - dt.timedelta(days=MAX_PRICE_LOOKBACK_DAYS)},
    ).fetchone()
    return (float(row[0]), row[1]) if row is not None else None


def grade_matured(
    conn: _Connection,
    rows: Sequence[PredictionRow],
    *,
    today: dt.date,
    dry_run: bool = False,
) -> GradingOutcome:
    """Scan for matured predictions, resolve their outcome/benchmark prices, and grade them via
    the pure grade(). Does NOT write the ledger -- the caller (plan 06-08's orchestrator) is
    responsible for taking `{g.prediction.id: g.patch() for g in outcome.graded}` and handing it
    to the store module's ledger-rewrite function. `dry_run` performs the same lookups and
    returns the same GradingOutcome but is a documentation marker only: this function never
    writes regardless."""
    del dry_run  # this function never writes; the flag exists so callers can express intent

    matured = find_matured(rows, today=today)
    if not matured:
        return GradingOutcome((), ())

    graded: list[MaturedGrade] = []
    skipped: list[SkippedGrade] = []

    for prediction in matured:
        outcome = _close_on_or_before(conn, ticker=prediction.ticker, day=prediction.matures_at)
        if outcome is None:
            skipped.append(
                SkippedGrade(
                    prediction=prediction,
                    reason=(
                        f"ohlcv.close for {prediction.ticker} on or before "
                        f"{prediction.matures_at.isoformat()} (searched back "
                        f"{MAX_PRICE_LOOKBACK_DAYS} days)"
                    ),
                )
            )
            continue

        bench_start = _index_close_on_or_before(conn, day=prediction.made_at)
        if bench_start is None:
            skipped.append(
                SkippedGrade(
                    prediction=prediction,
                    reason=(
                        f"index_daily.close for {COMPOSITE_INDEX_CODE} on or before "
                        f"{prediction.made_at.isoformat()} (searched back "
                        f"{MAX_PRICE_LOOKBACK_DAYS} days)"
                    ),
                )
            )
            continue

        bench_end = _index_close_on_or_before(conn, day=prediction.matures_at)
        if bench_end is None:
            skipped.append(
                SkippedGrade(
                    prediction=prediction,
                    reason=(
                        f"index_daily.close for {COMPOSITE_INDEX_CODE} on or before "
                        f"{prediction.matures_at.isoformat()} (searched back "
                        f"{MAX_PRICE_LOOKBACK_DAYS} days)"
                    ),
                )
            )
            continue

        outcome_px, outcome_px_ts = outcome
        bench_start_px, bench_start_ts = bench_start
        bench_end_px, bench_end_ts = bench_end

        try:
            result = grade(
                prediction,
                outcome_px=outcome_px,
                bench_start=bench_start_px,
                bench_end=bench_end_px,
            )
        except ValueError as exc:
            skipped.append(SkippedGrade(prediction=prediction, reason=str(exc)))
            continue

        graded.append(
            MaturedGrade(
                prediction=prediction,
                result=result,
                outcome_px=outcome_px,
                outcome_px_ts=outcome_px_ts,
                bench_start=bench_start_px,
                bench_start_ts=bench_start_ts,
                bench_end=bench_end_px,
                bench_end_ts=bench_end_ts,
            )
        )

    return GradingOutcome(tuple(graded), tuple(skipped))
