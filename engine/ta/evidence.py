"""engine/ta/evidence.py -- Phase 21-24 Tier 1-4 evidence (TA-02..22).

A pure function (`compute_ta_evidence`), a thin I/O shell (`compute_ta_evidence_for`) and a CLI
(`python -m engine.ta.evidence`). D-21-01: computed on demand, nothing is persisted. The output is
evidence (enums and numbers), never a rating. The live shell reads pivots only through
engine.ta.store.pivots_as_of (D-03) and refuses to compute from stale stored pivots.
"""
from __future__ import annotations

import argparse
import dataclasses
import datetime as dt
import json
import os
import sys
from collections.abc import Mapping, Sequence
from decimal import Decimal
from typing import Any, cast

import psycopg

from engine.compute.adjust import AdjustedBar, adjusted_bars
from engine.compute.version import TA_ENGINE_VER
from engine.etl import db
from engine.schema.tracked_universe import load_tracked_universe
from engine.ta import params
from engine.ta.alignment import align, timeframe_state
from engine.ta.breakouts import broken_edges, detect_breakouts
from engine.ta.confirmation import confirmation_evidence
from engine.ta.indicators import compute_tf_indicators
from engine.ta.levels import build_zones, level_context, tag_broken_levels
from engine.ta.patterns import pattern_analysis
from engine.ta.pivots import confirmed_as_of, detect_pivots, pivots_from_bars
from engine.ta.store import (
    _oracle_days,
    _validate_as_of,
    _validate_ticker,
    latest_ohlcv_date,
    pivots_as_of,
)
from engine.ta.structure import analyze_structure
from engine.ta.synthesis import synthesize
from engine.ta.timeframes import to_timeframe
from engine.ta.types import (
    TIMEFRAMES,
    Pivot,
    TAEvidence,
    Timeframe,
    TimeframeEvidence,
)


class StalePivotsError(RuntimeError):
    """Stored ta_pivots differ from a recompute as of the requested date."""


def compute_ta_evidence(
    ticker: str,
    bars: Sequence[AdjustedBar],
    trading_days: Sequence[dt.date],
    as_of: dt.date,
    *,
    pivots: Mapping[Timeframe, Sequence[Pivot]] | None = None,
) -> TAEvidence:
    _validate_ticker(ticker)
    _validate_as_of(as_of)
    days = [d for d in trading_days if d <= as_of]
    per_tf: list[TimeframeEvidence] = []
    daily_dates: tuple[dt.date, ...] = ()
    for tf in TIMEFRAMES:
        tf_bars = to_timeframe(bars, timeframe=tf, as_of=as_of, trading_days=days)
        if tf == "daily":
            daily_dates = tuple(b.closed_on for b in tf_bars)
        pv = (
            confirmed_as_of(pivots[tf], as_of)
            if pivots is not None
            else confirmed_as_of(detect_pivots(tf_bars), as_of)
        )
        ind = compute_tf_indicators(tf_bars, trading_days=days)
        structure = analyze_structure(tf_bars, pv, ind.atr14)
        ctx = level_context(tf_bars, pv, ind)
        events = detect_breakouts(ctx, structure)
        zones = tag_broken_levels(build_zones(ctx), broken_edges(events), tf_bars=tf_bars)
        analysis = pattern_analysis(tf_bars, pv, ind, structure.trend_by_bar, timeframe=tf)
        confirmation = confirmation_evidence(tf_bars, ind, structure, events, analysis, timeframe=tf)  # noqa: E501
        state = timeframe_state(tf_bars, timeframe=tf, as_of=as_of, trading_days=days)
        per_tf.append(
            TimeframeEvidence(
                tf,
                state,
                len(tf_bars),
                tf_bars[-1].close if tf_bars else None,
                ind.atr14[-1] if tf_bars else None,
                structure.trend,
                tuple(structure.swings[-params.MAX_SWINGS_REPORTED:]),
                tuple(structure.events[-params.MAX_STRUCTURE_EVENTS_REPORTED:]),
                structure.events[-1] if structure.events else None,
                tuple(zones),
                tuple(events[-params.MAX_BREAKOUTS_REPORTED:]),
                analysis.pattern_set,
                confirmation=confirmation,
            )
        )
    daily_close = per_tf[0].close
    alignment = align(per_tf, price=daily_close)
    return TAEvidence(
        ticker, as_of, TA_ENGINE_VER, tuple(per_tf), alignment,
        synthesis=synthesize(per_tf, alignment, bar_dates=daily_dates),
    )


def _jsonable(value: object) -> object:
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, dt.date):  # datetime is a date subclass; isoformat covers both
        return value.isoformat()
    if isinstance(value, dict):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    return value


def evidence_to_jsonable(e: TAEvidence) -> dict[str, object]:
    return cast("dict[str, object]", _jsonable(dataclasses.asdict(e)))


def compute_ta_evidence_for(
    conn: psycopg.Connection[Any], *, ticker: str, as_of: dt.date
) -> TAEvidence:
    _validate_ticker(ticker)
    _validate_as_of(as_of)
    row = conn.execute(
        "SELECT min(ts) FROM ohlcv WHERE ticker = %(ticker)s AND ts <= %(as_of)s",
        {"ticker": ticker, "as_of": as_of},
    ).fetchone()
    if row is None or row[0] is None:
        raise ValueError(f"{ticker}: no ohlcv rows on or before {as_of}")
    bars = adjusted_bars(conn, ticker=ticker, start=cast(dt.date, row[0]), end=as_of)
    days = _oracle_days(conn, as_of)
    stored = {
        tf: pivots_as_of(conn, ticker=ticker, timeframe=tf, as_of=as_of) for tf in TIMEFRAMES
    }  # D-03
    for tf in TIMEFRAMES:  # never present stale derived data as current
        fresh = pivots_from_bars(bars, timeframe=tf, as_of=as_of, trading_days=days)
        if stored[tf] != fresh:
            raise StalePivotsError(
                f"{ticker} {tf}: ta_pivots differ from a recompute as of {as_of}; "
                f"run `python -m engine.ta.store --tickers {ticker}`"
            )
    return compute_ta_evidence(ticker, bars, days, as_of, pivots=stored)


def _parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python -m engine.ta.evidence",
        description="Phase 21-24: print Tier 1-4 TA evidence as JSON (nothing is persisted).",
    )
    parser.add_argument("--tickers", type=str, default=None,
                        help="comma-separated ticker codes, default: universe/tracked.yml")
    parser.add_argument("--as-of", type=str, default=None,
                        help="YYYY-MM-DD, default: each ticker's latest ohlcv date")
    parser.add_argument("--dsn", type=str, default=os.environ.get("IDX_POSTGRES_DSN"),
                        help="Postgres DSN, default: IDX_POSTGRES_DSN")
    return parser.parse_args(argv)


def main(argv: list[str]) -> int:
    args = _parse_args(argv[1:])
    tickers: tuple[str, ...]
    if args.tickers:
        tickers = tuple(t.strip().upper() for t in args.tickers.split(","))
    else:
        tickers = load_tracked_universe().codes()

    had_error = False
    with db.connect(args.dsn) as conn:
        for ticker in tickers:
            try:
                as_of = (
                    dt.date.fromisoformat(args.as_of)
                    if args.as_of
                    else latest_ohlcv_date(conn, _validate_ticker(ticker))
                )
                if as_of is None:
                    print(f"{ticker}: no ohlcv rows -- skipped", file=sys.stderr)
                    continue
                evidence = compute_ta_evidence_for(conn, ticker=ticker, as_of=as_of)
                print(json.dumps(evidence_to_jsonable(evidence), indent=2))
            except Exception as exc:  # noqa: BLE001 -- one bad ticker must not abort the rest
                print(f"{ticker}: ERROR {exc}", file=sys.stderr)
                had_error = True
    return 1 if had_error else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
