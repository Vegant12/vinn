"""engine/etl/ownership.py -- DATA-04/DATA-16. Monthly local/foreign ownership from KSEI.

KSEI (`web.ksei.co.id`) is free, unauthenticated and NOT Cloudflare-gated (03-RESEARCH.md,
CLAUDE.md 3.5) -- no `curl_cffi` TLS impersonation is needed here, unlike idx.co.id.
`engine.ingest.httpx_fetch.HttpxFetcher` (a plain-httpx, browser-UA adapter) is the fetch path.

DUPLICATE-COLUMN HAZARD: the KSEI `BalanceposEfek*.txt` header contains the literal string
`Total` TWICE -- once as the local ownership subtotal (column index 14), once as the foreign
ownership subtotal (column index 24). A name-keyed parse (e.g. `csv.DictReader`) would silently
collide the two and overwrite one with the other. This module resolves both POSITIONALLY by
fixed column index, never by header name, and documents that choice everywhere it matters.

Archive handling (`extract_single_txt`) is bounded and traversal-safe: `MAX_MEMBER_BYTES` caps
any single uncompressed member (a zip-bomb guard, checked via `ZipInfo.file_size` before any
read), and member names are rejected outright if they could escape the extraction target
(zip-slip). The downloaded archive itself lands under an operator-supplied `raw_dir`, never
inside the tracked repo tree -- `.zip` is a GOV-02 forbidden extension.
"""
from __future__ import annotations

import argparse
import datetime as dt
import io
import sys
import time
import zipfile
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any

import psycopg
from psycopg.types.json import Jsonb

from engine.config import Settings, get_settings
from engine.etl import db, run_log
from engine.etl.run_log import RunStatus
from engine.ingest.httpx_fetch import BytesOk, HttpxFetcher, pace_httpx
from engine.ingest.result import REASON_HTTP_ERROR, StaleData
from engine.schema.tracked_universe import load_tracked_universe

ETL_SOURCE = "ownership"
SOURCE = "KSEI_BALANCEPOS"
KSEI_BASE_URL = "https://web.ksei.co.id"
KSEI_DOWNLOAD_PATH = "/Download/BalanceposEfek{yyyymmdd}.zip"
KSEI_REFERER = "/archive_download/holding_composition?setLocale=en-US"
MAX_ARCHIVE_BYTES = 25 * 1024 * 1024  # compressed download cap (T-03-36)
MAX_MEMBER_BYTES = 200 * 1024 * 1024  # uncompressed member cap -- zip-bomb guard (T-03-36)

LOCAL_CATEGORIES = ("IS", "CP", "PF", "IB", "ID", "MF", "SC", "FD", "OT")
FOREIGN_CATEGORIES = LOCAL_CATEGORIES

# Fixed positional column indices in the pipe-delimited BalanceposEfek*.txt data lines.
# Column 14 and column 24 are BOTH literally named "Total" in the header -- resolving them by
# position (not by name) is the entire point of this module. See module docstring.
COL_DATE = 0
COL_CODE = 1
COL_LOCAL_START = 5  # 9 columns: 5..13 (Local IS .. Local OT)
COL_LOCAL_TOTAL = 14  # POSITIONAL: the FIRST "Total" column -- the local subtotal
COL_FOREIGN_START = 15  # 9 columns: 15..23 (Foreign IS .. Foreign OT)
COL_FOREIGN_TOTAL = 24  # POSITIONAL: the SECOND "Total" column -- the foreign subtotal
EXPECTED_COLUMN_COUNT = 25

OWNERSHIP_COLUMNS = (
    "ticker",
    "period",
    "local_shares",
    "foreign_shares",
    "total_shares",
    "local_pct",
    "foreign_pct",
    "breakdown",
    "source",
    "as_of",
)

_MONTH_ABBR = {
    "JAN": 1,
    "FEB": 2,
    "MAR": 3,
    "APR": 4,
    "MAY": 5,
    "JUN": 6,
    "JUL": 7,
    "AUG": 8,
    "SEP": 9,
    "OCT": 10,
    "NOV": 11,
    "DEC": 12,
}


@dataclass(frozen=True)
class OwnershipRecord:
    """One data line from a KSEI BalanceposEfek*.txt file, fully parsed.

    `local_shares`/`foreign_shares` are the file's own declared subtotals (columns 14/24,
    resolved positionally). `total_shares` is their sum. `breakdown` carries all 18 raw
    category counts, keyed `local_{CODE}`/`foreign_{CODE}`. `total_mismatch` is True when the
    declared subtotal disagrees with the sum of that side's own category columns by more than
    1 share -- recorded, never silently corrected.
    """

    ticker: str
    period: dt.date
    local_shares: int
    foreign_shares: int
    total_shares: int
    breakdown: dict[str, int]
    local_pct: Decimal | None
    foreign_pct: Decimal | None
    total_mismatch: bool


@dataclass(frozen=True)
class ParseResult:
    records: tuple[OwnershipRecord, ...]
    skipped: tuple[tuple[int, str], ...]  # (line_index, reason) -- RemarksDecode.unmapped spirit


def _parse_int(raw: str) -> int:
    """Numeric fields may carry thousands separators or surrounding whitespace."""
    cleaned = raw.strip().replace(",", "")
    return int(cleaned)


def _parse_ksei_date(raw: str) -> dt.date:
    """KSEI's Date column is '30-JUN-2026'. Parsed against an explicit month-abbreviation
    table rather than strptime's locale-sensitive %b, so this never depends on host locale."""
    parts = raw.strip().split("-")
    if len(parts) != 3:
        raise ValueError(f"unparseable KSEI date: {raw!r}")
    day_str, mon_str, year_str = parts
    month = _MONTH_ABBR[mon_str.strip().upper()]
    return dt.date(int(year_str), month, int(day_str))


def _parse_row(fields: list[str]) -> OwnershipRecord:
    period = _parse_ksei_date(fields[COL_DATE])
    ticker = fields[COL_CODE].strip().upper()

    local_values = [_parse_int(fields[COL_LOCAL_START + i]) for i in range(9)]
    foreign_values = [_parse_int(fields[COL_FOREIGN_START + i]) for i in range(9)]
    declared_local_total = _parse_int(fields[COL_LOCAL_TOTAL])
    declared_foreign_total = _parse_int(fields[COL_FOREIGN_TOTAL])

    breakdown: dict[str, int] = {}
    for category, value in zip(LOCAL_CATEGORIES, local_values, strict=True):
        breakdown[f"local_{category}"] = value
    for category, value in zip(FOREIGN_CATEGORIES, foreign_values, strict=True):
        breakdown[f"foreign_{category}"] = value

    local_shares = declared_local_total
    foreign_shares = declared_foreign_total
    total_shares = local_shares + foreign_shares

    total_mismatch = (
        abs(sum(local_values) - declared_local_total) > 1
        or abs(sum(foreign_values) - declared_foreign_total) > 1
    )

    if total_shares > 0:
        local_pct: Decimal | None = (
            Decimal(local_shares) / Decimal(total_shares) * 100
        ).quantize(Decimal("0.0001"))
        foreign_pct: Decimal | None = (
            Decimal(foreign_shares) / Decimal(total_shares) * 100
        ).quantize(Decimal("0.0001"))
    else:
        local_pct = None
        foreign_pct = None

    return OwnershipRecord(
        ticker=ticker,
        period=period,
        local_shares=local_shares,
        foreign_shares=foreign_shares,
        total_shares=total_shares,
        breakdown=breakdown,
        local_pct=local_pct,
        foreign_pct=foreign_pct,
        total_mismatch=total_mismatch,
    )


def parse_balancepos(text: str) -> ParseResult:
    """Total, non-raising parse of a KSEI BalanceposEfek*.txt payload (RemarksDecode spirit --
    engine/ingest/remarks.py). A blank line, a repeated/duplicate header line, a line with the
    wrong column count, or a line whose numeric/date fields don't parse is skipped and recorded
    in `skipped` -- never raised on."""
    if not text:
        return ParseResult(records=(), skipped=())

    records: list[OwnershipRecord] = []
    skipped: list[tuple[int, str]] = []

    for index, raw_line in enumerate(text.splitlines()):
        line = raw_line.strip()
        if not line:
            skipped.append((index, "blank_line"))
            continue
        if line.startswith("Date|Code|Type"):
            skipped.append((index, "header_line"))
            continue

        fields = line.split("|")
        if len(fields) != EXPECTED_COLUMN_COUNT:
            skipped.append((index, f"wrong_column_count:{len(fields)}"))
            continue

        try:
            record = _parse_row(fields)
        except (ValueError, KeyError) as exc:
            skipped.append((index, f"unparseable_row:{type(exc).__name__}"))
            continue

        records.append(record)

    return ParseResult(records=tuple(records), skipped=tuple(skipped))


def extract_single_txt(archive: bytes) -> str:
    """Open the KSEI zip from memory and return the decoded text of its one .txt member.

    Before reading any member: reject names containing '..' or a leading '/' (zip-slip), and
    reject any member whose ZipInfo.file_size exceeds MAX_MEMBER_BYTES (zip-bomb guard, checked
    against the DECLARED size before any decompression). Expect exactly one .txt member; more
    than one or none raises a clear ValueError naming what was found."""
    with zipfile.ZipFile(io.BytesIO(archive)) as zf:
        txt_members: list[zipfile.ZipInfo] = []
        for info in zf.infolist():
            name = info.filename
            if ".." in name or name.startswith("/"):
                raise ValueError(f"refusing zip member with unsafe path: {name!r}")
            if info.file_size > MAX_MEMBER_BYTES:
                raise ValueError(
                    f"refusing oversized zip member {name!r}: "
                    f"{info.file_size} bytes > {MAX_MEMBER_BYTES} cap"
                )
            if name.lower().endswith(".txt"):
                txt_members.append(info)

        if not txt_members:
            raise ValueError(f"no .txt member found in archive; contents: {zf.namelist()}")
        if len(txt_members) > 1:
            names = [member.filename for member in txt_members]
            raise ValueError(f"expected exactly one .txt member, found {len(names)}: {names}")

        with zf.open(txt_members[0]) as fh:
            return fh.read().decode("utf-8", errors="replace")


# ---------------------------------------------------------------------------
# Task 2: monthly fetch job, month-end resolution, and upserts
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class RunOutcome:
    run_key: str
    status: RunStatus
    rows_written: int
    detail: dict[str, object]


def month_end_candidates(year: int, month: int) -> list[dt.date]:
    """KSEI names files by an actual month-END TRADING date, which is not always the calendar
    last day (holidays). Return the calendar month-end and the four preceding calendar days,
    newest first -- the job tries each in order and stops at the first that downloads. This is
    deliberately a small bounded probe, not a crawl of the index page."""
    next_month_first = (
        dt.date(year + 1, 1, 1) if month == 12 else dt.date(year, month + 1, 1)
    )
    month_end = next_month_first - dt.timedelta(days=1)
    return [month_end - dt.timedelta(days=offset) for offset in range(5)]


def _is_404_shaped(result: StaleData) -> bool:
    """A genuine non-2xx HTTP error that fetch_bytes marked non-retriable (a real 404, in
    practice) -- distinct from a transport exception (reason carries a suffix) or a retriable
    server error, both of which must stop the candidate probe rather than continue it."""
    return result.reason == REASON_HTTP_ERROR and not result.retriable


def _record_to_row(record: OwnershipRecord, *, source: str, as_of: dt.date) -> dict[str, object]:
    breakdown = dict(record.breakdown)
    breakdown["total_mismatch"] = record.total_mismatch
    return {
        "ticker": record.ticker,
        "period": record.period,
        "local_shares": record.local_shares,
        "foreign_shares": record.foreign_shares,
        "total_shares": record.total_shares,
        "local_pct": record.local_pct,
        "foreign_pct": record.foreign_pct,
        "breakdown": Jsonb(breakdown),
        "source": source,
        "as_of": as_of,
    }


def run_for_month(
    conn: psycopg.Connection[Any],
    fetcher: HttpxFetcher,
    year: int,
    month: int,
    *,
    tickers: Sequence[str],
    as_of: dt.date,
    raw_dir: Path,
    force: bool = False,
) -> RunOutcome:
    """run_key = f'{year:04d}-{month:02d}'. Gate -> for each month_end_candidate:
    fetch_bytes(max_bytes=MAX_ARCHIVE_BYTES) ->
      - BytesOk: save the archive under raw_dir (gitignored -- .zip is a GOV-02 forbidden
        extension), extract, parse, filter to tracked tickers, upsert with
        conflict_key=('ticker', 'period'), status OK/PARTIAL, and STOP trying candidates.
      - StaleData with a 404-shaped reason: try the next candidate.
      - StaleData otherwise: mark_stale and return without trying further candidates.
    All candidates exhausted -> status 'PARTIAL', detail {'reason': 'no_file_for_month',
    'tried': [...]} -- a missing month is a recorded gap, and prior months are untouched.
    A tracked ticker absent from the file (legitimately -- no KSEI holding record) is listed in
    detail['missing_tickers'] rather than written as zero."""
    run_key = f"{year:04d}-{month:02d}"
    tracked = {ticker.strip().upper() for ticker in tickers}

    with run_log.run(conn, source=ETL_SOURCE, run_key=run_key, skip_if_done=not force) as handle:
        if handle.skipped:
            return RunOutcome(
                run_key=run_key, status="OK", rows_written=0, detail={"skipped": True}
            )

        tried: list[str] = []
        for candidate in month_end_candidates(year, month):
            tried.append(candidate.isoformat())
            path = KSEI_DOWNLOAD_PATH.format(yyyymmdd=f"{candidate:%Y%m%d}")
            result = fetcher.fetch_bytes(
                path, referer_page=KSEI_REFERER, max_bytes=MAX_ARCHIVE_BYTES
            )

            if isinstance(result, BytesOk):
                raw_dir.mkdir(parents=True, exist_ok=True)
                archive_path = raw_dir / f"BalanceposEfek{candidate:%Y%m%d}.zip"
                archive_path.write_bytes(result.payload)

                text = extract_single_txt(result.payload)
                parsed = parse_balancepos(text)
                filtered = [record for record in parsed.records if record.ticker in tracked]
                found_tickers = {record.ticker for record in filtered}
                missing_tickers = sorted(tracked - found_tickers)

                rows = [_record_to_row(record, source=SOURCE, as_of=as_of) for record in filtered]
                written = db.upsert_many(
                    conn,
                    table="ownership",
                    columns=OWNERSHIP_COLUMNS,
                    conflict_key=("ticker", "period"),
                    rows=rows,
                )

                handle.rows_written = written
                handle.status = "PARTIAL" if missing_tickers else "OK"
                handle.detail = {
                    "period_resolved": candidate.isoformat(),
                    "tried": tried,
                    "missing_tickers": missing_tickers,
                    "skipped_lines": len(parsed.skipped),
                }
                return RunOutcome(
                    run_key=run_key,
                    status=handle.status,
                    rows_written=written,
                    detail=handle.detail,
                )

            if _is_404_shaped(result):
                continue

            handle.mark_stale(result.reason)
            return RunOutcome(
                run_key=run_key,
                status="STALE",
                rows_written=0,
                detail={"tried": tried, "reason": result.reason},
            )

        detail: dict[str, object] = {"reason": "no_file_for_month", "tried": tried}
        handle.status = "PARTIAL"
        handle.detail = detail
        return RunOutcome(run_key=run_key, status="PARTIAL", rows_written=0, detail=detail)


def _month_range(start_year_month: str, end_year_month: str) -> list[tuple[int, int]]:
    start_year, start_month = (int(part) for part in start_year_month.split("-"))
    end_year, end_month = (int(part) for part in end_year_month.split("-"))

    months: list[tuple[int, int]] = []
    year, month = start_year, start_month
    while (year, month) <= (end_year, end_month):
        months.append((year, month))
        if month == 12:
            year, month = year + 1, 1
        else:
            month += 1
    return months


def backfill(
    conn: psycopg.Connection[Any],
    fetcher: HttpxFetcher,
    *,
    start_year_month: str,
    end_year_month: str,
    tickers: Sequence[str],
    as_of: dt.date,
    raw_dir: Path,
    force: bool = False,
    sleep: Callable[[float], None] | None = None,
) -> list[RunOutcome]:
    """Walk `start_year_month`..`end_year_month` inclusive, calling `run_for_month` for each
    month and pacing (T-03-13) between them. Resumable -- each call re-checks `already_done`
    through `run_for_month`'s own gate, so re-running a partial backfill only fetches what is
    still missing."""
    outcomes: list[RunOutcome] = []
    for year, month in _month_range(start_year_month, end_year_month):
        outcome = run_for_month(
            conn,
            fetcher,
            year,
            month,
            tickers=tickers,
            as_of=as_of,
            raw_dir=raw_dir,
            force=force,
        )
        outcomes.append(outcome)
        pace_httpx(sleep=sleep or time.sleep)
    return outcomes


def _default_fetcher_factory(settings: Settings) -> HttpxFetcher:
    return HttpxFetcher(base_url=KSEI_BASE_URL)


DEFAULT_BACKFILL_MONTHS = 60  # 5 years, matching engine/etl/ihsg.py's DEFAULT_BACKFILL_MONTHS


def _default_start_end(today: dt.date) -> tuple[str, str]:
    """Default: 60 months back through the current month, inclusive -- i.e. the current month
    plus the 59 preceding it. Subtracting 60 rather than 59 here previously produced a 61-month
    window (confirmed: today=2026-08 gave start=2021-08, one month past the documented "60
    months back"); engine/etl/ihsg.py's sibling `_shift_month(end, -(DEFAULT_BACKFILL_MONTHS -
    1))` was already correct -- this mirrors that."""
    end = f"{today.year:04d}-{today.month:02d}"
    total_months_before = today.year * 12 + (today.month - 1) - (DEFAULT_BACKFILL_MONTHS - 1)
    start_year, start_month0 = divmod(total_months_before, 12)
    start = f"{start_year:04d}-{start_month0 + 1:02d}"
    return start, end


# Module-level seams the test suite monkeypatches -- no network access and no real wall-clock
# sleep offline (matches engine/etl/idx_sources.py's FETCHER_FACTORY/SLEEP convention).
FETCHER_FACTORY: Callable[[Settings], HttpxFetcher] = _default_fetcher_factory
SLEEP: Callable[[float], None] = time.sleep


def main(argv: list[str]) -> int:
    """CLI: --start YYYY-MM --end YYYY-MM [--force] [--tickers ...]. Default: 60 months back."""
    parser = argparse.ArgumentParser(description="KSEI monthly ownership ETL (DATA-04).")
    parser.add_argument("--start", help="YYYY-MM, default: 60 months back")
    parser.add_argument("--end", help="YYYY-MM, default: current month")
    parser.add_argument("--force", action="store_true", help="re-fetch even if already OK")
    parser.add_argument("--tickers", nargs="*", default=None, help="default: tracked universe")
    args = parser.parse_args(argv)

    settings = get_settings()
    today = dt.date.today()
    default_start, default_end = _default_start_end(today)
    start = args.start or default_start
    end = args.end or default_end

    tickers = list(args.tickers) if args.tickers else list(load_tracked_universe().codes())
    fetcher = FETCHER_FACTORY(settings)

    with db.connect() as conn:
        outcomes = backfill(
            conn,
            fetcher,
            start_year_month=start,
            end_year_month=end,
            tickers=tickers,
            as_of=today,
            raw_dir=settings.raw_data_dir,
            force=args.force,
            sleep=SLEEP,
        )

    for outcome in outcomes:
        print(f"{outcome.run_key}: {outcome.status} ({outcome.rows_written} rows)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
