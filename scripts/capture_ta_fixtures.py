"""scripts/capture_ta_fixtures.py -- Phase 20 D-08 deep fixtures + A2 holiday-week verification.

Exports ~5 years of raw OHLCV + the stored adj_factor + the trading_days oracle for
BBCA/BBRI/CBDK from the live database into compact JSON fixtures under
engine/tests/fixtures/ta/{ticker}_5y.json, and reports which ISO weeks in the exported window
contain a mid-week holiday (an internal Mon-Fri gap), naming the research candidates
2024-W52 and 2025-W22 explicitly.

READ-ONLY against the database; never prints the DSN. Refuses (non-zero exit, nothing written)
on a NULL adj_factor or an over-cap file.

Usage:
    uv run python scripts/capture_ta_fixtures.py --dsn "$IDX_POSTGRES_DSN"
    uv run python scripts/capture_ta_fixtures.py --dsn "$IDX_POSTGRES_DSN" --report-only
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from collections import defaultdict
from collections.abc import Mapping, Sequence
from decimal import Decimal
from pathlib import Path
from typing import Any

import psycopg

from engine.etl import calendar, db

OUT_DIR = Path(__file__).resolve().parents[1] / "engine" / "tests" / "fixtures" / "ta"
DEFAULT_TICKERS = ("BBCA", "BBRI", "CBDK")
YEARS = 5
MAX_BYTES = 1_000_000  # headroom under GOV-02's 1_048_576
CANDIDATE_WEEKS = ("2024-W52", "2025-W22")
COLUMNS = ("ts", "open", "high", "low", "close", "volume", "value", "adj_factor")

Row = tuple[dt.date, Decimal, Decimal, Decimal, Decimal, int, int, Decimal | None]


class CaptureError(RuntimeError):
    """A condition that would make the captured fixture misleading."""


def iso_label(day: dt.date) -> str:
    iso = day.isocalendar()
    return f"{iso.year}-W{iso.week:02d}"


def resolve_window(
    *,
    latest_by_ticker: Mapping[str, dt.date],
    oracle: tuple[dt.date, dt.date],
    years: int = YEARS,
) -> tuple[dt.date, dt.date]:
    end = min(min(latest_by_ticker.values()), oracle[1])
    try:
        back = dt.date(end.year - years, end.month, end.day)
    except ValueError:  # Feb 29
        back = dt.date(end.year - years, end.month, 28)
    start = max(oracle[0], back)
    if start >= end:
        raise CaptureError(f"empty window: start {start} >= end {end}")
    return start, end


def internal_gap_weeks(trading_days: Sequence[dt.date]) -> list[tuple[str, list[dt.date]]]:
    groups: dict[str, list[dt.date]] = defaultdict(list)
    for day in sorted(trading_days):
        groups[iso_label(day)].append(day)
    out: list[tuple[str, list[dt.date]]] = []
    for label, days in groups.items():
        if any((b - a).days > 1 for a, b in zip(days, days[1:], strict=False)):
            out.append((label, days))
    out.sort(key=lambda item: item[1][0])
    return out


def candidate_report(trading_days: Sequence[dt.date]) -> list[str]:
    by_label: dict[str, list[dt.date]] = defaultdict(list)
    for day in sorted(trading_days):
        by_label[iso_label(day)].append(day)
    gaps = {label for label, _ in internal_gap_weeks(trading_days)}
    lines: list[str] = []
    for label in CANDIDATE_WEEKS:
        days = by_label.get(label)
        if not days:
            lines.append(f"{label}: outside exported window")
            continue
        joined = ", ".join(d.isoformat() for d in days)
        flag = "yes" if label in gaps else "no"
        lines.append(f"{label}: traded {joined} -- internal gap: {flag}")
    return lines


def build_payload(
    *,
    ticker: str,
    rows: Sequence[Row],
    trading_days: Sequence[dt.date],
    window: tuple[dt.date, dt.date],
    captured_at: dt.datetime,
) -> dict[str, Any]:
    out_rows: list[list[Any]] = []
    for ts, o, h, lo, c, vol, val, adj in rows:
        if adj is None:
            raise CaptureError(f"{ticker}: NULL adj_factor at {ts.isoformat()}")
        out_rows.append(
            [ts.isoformat(), str(o), str(h), str(lo), str(c), int(vol), int(val), str(adj)]
        )
    return {
        "ticker": ticker,
        "captured_at": captured_at.isoformat(),
        "source": "live ohlcv export via scripts/capture_ta_fixtures.py",
        "window": {"start": window[0].isoformat(), "end": window[1].isoformat()},
        "columns": list(COLUMNS),
        "rows": out_rows,
        "trading_days": [d.isoformat() for d in trading_days],
    }


def render(payload: Mapping[str, Any]) -> str:
    return json.dumps(payload, separators=(",", ":")) + "\n"


def write_capped(path: Path, text: str, *, max_bytes: int = MAX_BYTES) -> int:
    size = len(text.encode("utf-8"))
    if size > max_bytes:
        raise CaptureError(f"{path.name}: {size} bytes exceeds cap {max_bytes}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return size


# ---------------------------------------------------------------------------
# DB read path (read-only)
# ---------------------------------------------------------------------------

_ROWS_SQL = (
    "SELECT ts, open, high, low, close, volume, value, adj_factor FROM ohlcv "
    "WHERE ticker = %(ticker)s AND ts BETWEEN %(start)s AND %(end)s ORDER BY ts"
)
_LATEST_SQL = "SELECT max(ts) FROM ohlcv WHERE ticker = %(ticker)s"


def fetch_rows(
    conn: psycopg.Connection[Any], *, ticker: str, start: dt.date, end: dt.date
) -> list[Row]:
    cur = conn.execute(_ROWS_SQL, {"ticker": ticker, "start": start, "end": end})
    rows: list[Row] = []
    for ts, o, h, lo, c, vol, val, adj in cur.fetchall():
        rows.append(
            (
                ts,
                Decimal(str(o)),
                Decimal(str(h)),
                Decimal(str(lo)),
                Decimal(str(c)),
                int(vol),
                int(val),
                None if adj is None else Decimal(str(adj)),
            )
        )
    return rows


def latest_by_ticker(
    conn: psycopg.Connection[Any], tickers: Sequence[str]
) -> dict[str, dt.date]:
    out: dict[str, dt.date] = {}
    for ticker in tickers:
        row = conn.execute(_LATEST_SQL, {"ticker": ticker}).fetchone()
        if row is None or row[0] is None:
            raise CaptureError(f"{ticker}: no ohlcv rows")
        out[ticker] = row[0]
    return out


def capture(
    conn: psycopg.Connection[Any],
    *,
    tickers: Sequence[str],
    out_dir: Path,
    now: dt.datetime,
    report_only: bool,
) -> dict[str, int]:
    oracle = calendar.loaded_range(conn)
    window = resolve_window(latest_by_ticker=latest_by_ticker(conn, tickers), oracle=oracle)
    trading_days = calendar.trading_days_between(conn, *window)
    print(f"window {window[0]}..{window[1]}, {len(trading_days)} trading days")
    for line in candidate_report(trading_days):
        print(line)
    labels = [label for label, _ in internal_gap_weeks(trading_days)]
    print("internal-gap weeks: " + ", ".join(labels))
    if report_only:
        return {}

    texts: dict[str, tuple[int, str]] = {}
    for ticker in tickers:
        rows = fetch_rows(conn, ticker=ticker, start=window[0], end=window[1])
        payload = build_payload(
            ticker=ticker, rows=rows, trading_days=trading_days, window=window, captured_at=now
        )
        texts[ticker] = (len(rows), render(payload))
    for ticker, (_, text) in texts.items():
        if len(text.encode("utf-8")) > MAX_BYTES:
            raise CaptureError(f"{ticker}: fixture exceeds cap {MAX_BYTES}")

    written: dict[str, int] = {}
    for ticker, (n_rows, text) in texts.items():
        size = write_capped(out_dir / f"{ticker.lower()}_5y.json", text)
        written[ticker] = size
        print(f"{ticker}: {n_rows} rows, {size} bytes")
    return written


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="capture_ta_fixtures.py", description=__doc__)
    parser.add_argument("--dsn", default=None)
    parser.add_argument("--tickers", default=",".join(DEFAULT_TICKERS))
    parser.add_argument("--out-dir", type=Path, default=OUT_DIR)
    parser.add_argument("--report-only", action="store_true")
    args = parser.parse_args(argv[1:])
    tickers = [t.strip().upper() for t in args.tickers.split(",") if t.strip()]
    try:
        with db.connect(args.dsn) as conn:
            capture(
                conn,
                tickers=tickers,
                out_dir=args.out_dir,
                now=dt.datetime.now(dt.UTC),
                report_only=args.report_only,
            )
    except CaptureError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
