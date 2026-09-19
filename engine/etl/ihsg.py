"""engine/etl/ihsg.py -- DATA-08. Ingest IHSG (the IDX Composite) as a first-class daily series.

`GetStockSummary` (the ohlcv_flow source, 03-05) carries NO index rows -- confirmed empirically
by searching all ~963 tickers returned for a date, zero index-like rows among them. The
trading-day oracle therefore needs two genuinely different, previously undocumented endpoints
discovered in 03-RESEARCH.md (2026-08-14):

  DigitalStatistic/GetApiData (urlName=LINK_DAILY_IDX_INDICES) -- the HISTORICAL path. One call
  per calendar month returns every daily close in that month. 60 calls cover a 5-year backfill.
  This is the only endpoint that accepts an arbitrary historical period.

  helper/GetIndexChart -- the TRAILING-WINDOW top-up path. `period` accepts ONLY one of
  1D/1W/1M/1Q/1Y -- there is no arbitrary date-range parameter. 1Y is always trailing-from-today,
  not an arbitrary window (03-RESEARCH.md Pitfall 5): requesting 5Y/MAX/YTD does not error, it
  silently returns `ChartData: null`, which would misread as "the market was closed all year" if
  not guarded against. `fetch_chart` therefore raises ValueError for any period outside
  VALID_CHART_PERIODS rather than let a typo produce empty-but-plausible data.

CORRECTION (2026-09-02, live-reproduced): both endpoints ARE behind idx.co.id's Cloudflare bot
management. Plain httpx now gets HTTP 403 with a cf-ray header and a "Just a moment..." JS
challenge body on DigitalStatistic/GetApiData AND on helper/GetIndexChart. The claim that stood
here -- that neither path was gated, so plain httpx was the right-sized tool -- was true when
03-RESEARCH.md was written and is false now. Both are therefore fetched via
engine.ingest.idx_fetch.CurlCffiFetcher, the same TLS-impersonating fetcher every other IDX
module uses (CLAUDE.md section 3.1). Until this was corrected, the plain-httpx fetcher silently
degraded scripts/daily_engine.py's nightly pre-gate ihsg.top_up() to STALE every run, freezing
the trading-day oracle at 2026-07-31. This is exactly the swap engine/ingest/httpx_fetch.py's own
module docstring pre-authorised: "swap in engine.ingest.idx_fetch's TLS-impersonating fetcher
for that specific base URL. Same domain, same Fetcher protocol, no redesign required."

Retry and pacing still route through httpx_fetch.default_httpx_retrying / pace_httpx (a 0.5-1.5s
floor, against idx_fetch.pace()'s 2-5s). Fine for top_up, which makes one request per run; a
known under-pace for backfill()'s 60-month walk now that the endpoint is gated. Deliberately left
unchanged by this fix and tracked as a separate follow-up rather than bundled in.
"""
from __future__ import annotations

import argparse
import base64
import datetime as dt
import json
import sys
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any

import psycopg

from engine.config import Settings, load_settings
from engine.etl import db, run_log
from engine.ingest.httpx_fetch import default_httpx_retrying, pace_httpx
from engine.ingest.idx_fetch import CurlCffiFetcher, Fetcher
from engine.ingest.result import FetchResult, StaleData

INDEX_CODE = "COMPOSITE"  # IHSG
SOURCE_MONTH = "IDX_DIGITALSTATISTIC"
SOURCE_CHART = "IDX_GETINDEXCHART"
ETL_SOURCE = "ihsg"  # etl_run_log.source
# DigitalStatistic/GetApiData's `data` list carries one entry PER IDX INDEX (Composite, LQ45,
# every sector index -- 38 entries for a single month, live-verified 2026-08-15), each with its
# own `months` array. This is the exact `Name` IDX uses for IHSG; parse_month must filter on it
# rather than flatten every entry's months together (see parse_month's docstring).
MONTH_INDEX_NAME = "Composite Index"
DIGITAL_STATISTIC_PATH = "/primary/DigitalStatistic/GetApiData"
INDEX_CHART_PATH = "/primary/helper/GetIndexChart"
INDEX_REFERER = "/en/market-data/stock-index"
VALID_CHART_PERIODS = frozenset({"1D", "1W", "1M", "1Q", "1Y"})

INDEX_DAILY_COLUMNS = ("index_code", "ts", "close", "source", "as_of")
DEFAULT_BACKFILL_MONTHS = 60  # 5 years -- roadmap Success Criterion 2 / D-01 backfill scale


def month_query(year: int, month: int) -> str:
    """Base64 of `{"year": Y, "month": M, "quarter": 0, "type": "monthly"}`, no whitespace --
    the exact shape DigitalStatistic/GetApiData's `query` parameter expects."""
    payload = {"year": year, "month": month, "quarter": 0, "type": "monthly"}
    raw = json.dumps(payload, separators=(",", ":")).encode("ascii")
    return base64.b64encode(raw).decode("ascii")


def fetch_month(fetcher: Fetcher, year: int, month: int) -> FetchResult:
    """The historical-backfill path: one calendar month per call."""
    query = month_query(year, month)
    path = (
        f"{DIGITAL_STATISTIC_PATH}?urlName=LINK_DAILY_IDX_INDICES&query={query}"
        "&isPrint=False&cumulative=false"
    )
    feed = f"ihsg_month:{year:04d}-{month:02d}"
    retrying = default_httpx_retrying(feed)
    result: FetchResult = retrying(fetcher.fetch_json, path, referer_page=INDEX_REFERER)
    return result


def fetch_chart(fetcher: Fetcher, period: str = "1Y") -> FetchResult:
    """The trailing-window top-up path. Raises ValueError for a period outside
    VALID_CHART_PERIODS -- '5Y' silently returns an empty ChartData, which would look like
    "the market was closed all year" (Pitfall 5) rather than a loud, fixable mistake."""
    if period not in VALID_CHART_PERIODS:
        raise ValueError(
            f"invalid GetIndexChart period {period!r}; only {sorted(VALID_CHART_PERIODS)} are "
            "legal -- '5Y'/'MAX'/'YTD' silently return ChartData: null (03-RESEARCH Pitfall 5)"
        )
    path = f"{INDEX_CHART_PATH}?indexCode={INDEX_CODE}&period={period}"
    feed = f"ihsg_chart:{period}"
    retrying = default_httpx_retrying(feed)
    result: FetchResult = retrying(fetcher.fetch_json, path, referer_page=INDEX_REFERER)
    return result


def _decimal(value: object) -> Decimal | None:
    """Tolerant numeric coercion. Returns None (never raises) for None, '', '-', or anything
    unparseable -- a null/absent close is a gap, never a zero."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, int | float):
        try:
            return Decimal(str(value))
        except InvalidOperation:
            return None
    if isinstance(value, str):
        cleaned = value.strip().replace(",", "")
        if not cleaned or cleaned == "-":
            return None
        try:
            return Decimal(cleaned)
        except InvalidOperation:
            return None
    return None


def _parse_iso_date(value: object) -> dt.date | None:
    if not isinstance(value, str):
        return None
    try:
        return dt.date.fromisoformat(value)
    except ValueError:
        return None


def _parse_epoch_millis(value: object) -> dt.date | None:
    """GetIndexChart's `Date` field arrives as an epoch-millisecond integer (verified against
    the real captured fixture: `{"Date": 1755216000000, ...}`) -- NOT a 'YYYY-MM-DD' string like
    the DigitalStatistic month payload. The two IHSG endpoints do not share a date encoding and
    this function must not assume they do."""
    if isinstance(value, bool):
        return None
    if not isinstance(value, int | float):
        return None
    try:
        return dt.datetime.fromtimestamp(value / 1000, tz=dt.UTC).date()
    except (OverflowError, OSError, ValueError):
        return None


def parse_month(payload: object) -> list[tuple[dt.date, Decimal]]:
    """Total, non-raising decode of the DigitalStatistic month payload. A row whose close is
    null/0/unparseable is dropped, not stored as 0 -- a suspended/no-trade bar is a gap, and IDX
    has no calendar month with zero trading days, so an all-dropped month is suspicious rather
    than legitimate (see run_for_month's 'no_rows_parsed' PARTIAL handling).

    LIVE-VERIFIED CORRECTION (2026-08-15): the real payload's top-level `data` list is NOT one
    entry per requested month -- it is one entry PER IDX INDEX (Composite, LQ45, IDX30, every
    sector index, 38 entries total for a single month request), each carrying its own `months`
    array. Flattening every entry's `months` together silently multiplies IHSG's 22 real trading
    days into 22 x 38 = 836 phantom rows -- caught by the calendar.py integration tests seeding
    real data, not by an offline fixture-shape assumption. Only the entry named
    MONTH_INDEX_NAME ("Composite Index") is IHSG; every other entry is a different index and
    must be skipped."""
    if not isinstance(payload, dict):
        return []
    data = payload.get("data")
    if not isinstance(data, list):
        return []
    rows: list[tuple[dt.date, Decimal]] = []
    for entry in data:
        if not isinstance(entry, dict):
            continue
        if entry.get("Name") != MONTH_INDEX_NAME:
            continue
        months = entry.get("months")
        if not isinstance(months, list):
            continue
        for month_row in months:
            if not isinstance(month_row, dict):
                continue
            day = _parse_iso_date(month_row.get("date"))
            if day is None:
                continue
            close_obj = month_row.get("close")
            close_value = close_obj.get("value") if isinstance(close_obj, dict) else None
            close = _decimal(close_value)
            if close is None or close <= 0:
                continue
            rows.append((day, close))
    return rows


def parse_chart(payload: object) -> list[tuple[dt.date, Decimal]]:
    """Total, non-raising decode of the GetIndexChart trailing-window payload. Returns [] for a
    `ChartData: null` payload (an invalid period, or a genuine empty window)."""
    if not isinstance(payload, dict):
        return []
    chart_data = payload.get("ChartData")
    if not isinstance(chart_data, list):
        return []
    rows: list[tuple[dt.date, Decimal]] = []
    for entry in chart_data:
        if not isinstance(entry, dict):
            continue
        day = _parse_epoch_millis(entry.get("Date"))
        if day is None:
            continue
        close = _decimal(entry.get("Close"))
        if close is None or close <= 0:
            continue
        rows.append((day, close))
    return rows


@dataclass(frozen=True)
class RunOutcome:
    """Outcome of one run_for_month/top_up call. `reason` is populated for STALE/PARTIAL,
    None for OK/SKIPPED."""

    run_key: str
    status: str  # 'OK' | 'PARTIAL' | 'STALE' | 'SKIPPED'
    rows_written: int
    source: str
    reason: str | None = None


def _upsert_index_daily(
    conn: psycopg.Connection[Any],
    rows: list[tuple[dt.date, Decimal]],
    *,
    source: str,
    as_of: dt.date,
) -> int:
    db_rows = [
        {"index_code": INDEX_CODE, "ts": day, "close": close, "source": source, "as_of": as_of}
        for day, close in rows
    ]
    return db.upsert_many(
        conn,
        table="index_daily",
        columns=INDEX_DAILY_COLUMNS,
        conflict_key=("index_code", "ts"),
        rows=db_rows,
    )


def _has_bar(conn: psycopg.Connection[Any], day: dt.date) -> bool:
    row = conn.execute(
        "SELECT 1 FROM index_daily WHERE index_code = %(index_code)s AND ts = %(day)s",
        {"index_code": INDEX_CODE, "day": day},
    ).fetchone()
    return row is not None


def run_for_month(
    conn: psycopg.Connection[Any],
    fetcher: Fetcher,
    year: int,
    month: int,
    *,
    as_of: dt.date,
    force: bool = False,
) -> RunOutcome:
    """One calendar month. Gate -> fetch -> parse -> upsert into index_daily, keyed
    (source=ETL_SOURCE, run_key='YYYY-MM') in etl_run_log. A StaleData fetch result degrades to
    STALE with zero writes (ACCESS-04); a month that parses to zero rows is PARTIAL with reason
    'no_rows_parsed' rather than a silent OK, because an empty month is never legitimate."""
    run_key = f"{year:04d}-{month:02d}"
    with run_log.run(conn, source=ETL_SOURCE, run_key=run_key, skip_if_done=not force) as handle:
        if handle.skipped:
            return RunOutcome(
                run_key=run_key, status="SKIPPED", rows_written=0, source=SOURCE_MONTH
            )

        result = fetch_month(fetcher, year, month)
        if isinstance(result, StaleData):
            handle.mark_stale(result.reason)
            return RunOutcome(
                run_key=run_key,
                status="STALE",
                rows_written=0,
                source=SOURCE_MONTH,
                reason=result.reason,
            )

        rows = parse_month(result.data)
        if not rows:
            handle.status = "PARTIAL"
            handle.detail = {"reason": "no_rows_parsed"}
            return RunOutcome(
                run_key=run_key,
                status="PARTIAL",
                rows_written=0,
                source=SOURCE_MONTH,
                reason="no_rows_parsed",
            )

        written = _upsert_index_daily(conn, rows, source=SOURCE_MONTH, as_of=as_of)
        handle.rows_written = written
        return RunOutcome(run_key=run_key, status="OK", rows_written=written, source=SOURCE_MONTH)


def top_up(
    conn: psycopg.Connection[Any],
    fetcher: Fetcher,
    *,
    as_of: dt.date,
    period: str = "1M",
    force: bool = False,
) -> RunOutcome:
    """Daily-cadence path: fetch the trailing chart window and upsert. run_key is
    'chart:{as_of.isoformat()}'. Used by the daily pipeline in Phase 7; the backfill uses
    run_for_month. Later writes win on ON CONFLICT DO UPDATE (db.upsert_many's default), and
    `source` is recorded per row so a month-vs-chart divergence on the same date is traceable,
    never silently overwritten without a trace.

    An OK run only proves the fetch worked, not that IDX had published `as_of`'s bar yet (a
    pre-market or pre-publication fetch is OK with a chart ending at as_of-1). So the DATA-17 skip
    also requires the bar to be in index_daily; otherwise a later same-day fire (the 22:00
    fallback) would be a no-op and the day would never be ingested. A day that never gets a bar
    (weekend/holiday) simply refetches once per fire -- one idempotent request."""
    run_key = f"chart:{as_of.isoformat()}"
    skip_if_done = not force and _has_bar(conn, as_of)
    with run_log.run(conn, source=ETL_SOURCE, run_key=run_key, skip_if_done=skip_if_done) as handle:
        if handle.skipped:
            return RunOutcome(
                run_key=run_key, status="SKIPPED", rows_written=0, source=SOURCE_CHART
            )

        result = fetch_chart(fetcher, period=period)
        if isinstance(result, StaleData):
            handle.mark_stale(result.reason)
            return RunOutcome(
                run_key=run_key,
                status="STALE",
                rows_written=0,
                source=SOURCE_CHART,
                reason=result.reason,
            )

        rows = parse_chart(result.data)
        if not rows:
            handle.status = "PARTIAL"
            handle.detail = {"reason": "no_rows_parsed"}
            return RunOutcome(
                run_key=run_key,
                status="PARTIAL",
                rows_written=0,
                source=SOURCE_CHART,
                reason="no_rows_parsed",
            )

        written = _upsert_index_daily(conn, rows, source=SOURCE_CHART, as_of=as_of)
        handle.rows_written = written
        return RunOutcome(run_key=run_key, status="OK", rows_written=written, source=SOURCE_CHART)


def _iter_months(start: tuple[int, int], end: tuple[int, int]) -> Iterator[tuple[int, int]]:
    year, month = start
    end_year, end_month = end
    while (year, month) <= (end_year, end_month):
        yield year, month
        if month == 12:
            year, month = year + 1, 1
        else:
            month += 1


def backfill(
    conn: psycopg.Connection[Any],
    fetcher: Fetcher,
    *,
    start_year_month: tuple[int, int],
    end_year_month: tuple[int, int],
    as_of: dt.date,
    force: bool = False,
    sleep: Callable[[float], None] | None = None,
) -> list[RunOutcome]:
    """Walk months inclusive, pacing with httpx_fetch.pace_httpx() between fetched months --
    never after a SKIPPED month (no request was made) and never after the last month."""
    months = list(_iter_months(start_year_month, end_year_month))
    last_index = len(months) - 1
    outcomes: list[RunOutcome] = []
    for index, (year, month) in enumerate(months):
        outcome = run_for_month(conn, fetcher, year, month, as_of=as_of, force=force)
        outcomes.append(outcome)
        if outcome.status != "SKIPPED" and index != last_index:
            pace_httpx(sleep=sleep if sleep is not None else time.sleep)
    return outcomes


def _default_fetcher_factory(settings: Settings) -> Fetcher:
    return CurlCffiFetcher(base_url=settings.base_url)


# Module-level seams the test suite monkeypatches -- no network access and no real wall-clock
# sleep offline. Callers read these through the module attribute, never a bound local.
FETCHER_FACTORY: Callable[[Settings], Fetcher] = _default_fetcher_factory
SLEEP: Callable[[float], None] = time.sleep


def _parse_year_month(value: str) -> tuple[int, int]:
    year_str, month_str = value.split("-", 1)
    return int(year_str), int(month_str)


def _shift_month(year_month: tuple[int, int], delta: int) -> tuple[int, int]:
    year, month = year_month
    total = year * 12 + (month - 1) + delta
    return total // 12, total % 12 + 1


def _parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python -m engine.etl.ihsg",
        description=(
            "DATA-08: ingest IHSG (the IDX Composite) as a first-class daily series -- the "
            "trading-day oracle's write side. Default: backfill 60 months (5 years) ending "
            "this month."
        ),
    )
    parser.add_argument("--start", type=str, default=None, help="YYYY-MM backfill start month")
    parser.add_argument(
        "--end", type=str, default=None, help="YYYY-MM backfill end month (default: this month)"
    )
    parser.add_argument(
        "--force", action="store_true", help="re-run months/top-ups already recorded OK"
    )
    parser.add_argument(
        "--top-up",
        action="store_true",
        help="run the trailing GetIndexChart top-up instead of the month backfill",
    )
    parser.add_argument(
        "--period",
        type=str,
        default="1M",
        choices=sorted(VALID_CHART_PERIODS),
        help="GetIndexChart trailing window for --top-up",
    )
    parser.add_argument(
        "--dsn", type=str, default=None, help="Postgres DSN override (default: IDX_POSTGRES_DSN)"
    )
    return parser.parse_args(argv)


def _print_outcome(outcome: RunOutcome) -> None:
    print(
        f"{outcome.run_key}: {outcome.status} rows={outcome.rows_written} "
        f"source={outcome.source} reason={outcome.reason}"
    )


def main(argv: list[str]) -> int:
    args = _parse_args(argv[1:])
    settings = load_settings()
    fetcher = FETCHER_FACTORY(settings)
    today = dt.date.today()

    with db.connect(dsn=args.dsn) as conn:
        if args.top_up:
            outcome = top_up(conn, fetcher, as_of=today, period=args.period, force=args.force)
            _print_outcome(outcome)
            return 0

        end = _parse_year_month(args.end) if args.end else (today.year, today.month)
        start = (
            _parse_year_month(args.start)
            if args.start
            else _shift_month(end, -(DEFAULT_BACKFILL_MONTHS - 1))
        )

        outcomes = backfill(
            conn,
            fetcher,
            start_year_month=start,
            end_year_month=end,
            as_of=today,
            force=args.force,
            sleep=SLEEP,
        )
        tally: dict[str, int] = {}
        for outcome in outcomes:
            _print_outcome(outcome)
            tally[outcome.status] = tally.get(outcome.status, 0) + 1
        print(f"ihsg backfill tally: {tally}")
        return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
