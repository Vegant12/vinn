"""engine/etl/announcements.py -- DATA-14/DATA-16. IDX disclosure feed ingestion.

DATA-14: ingest GetAnnouncement for the tracked tickers with content-hash deduplication
(`id = sha256(url + title)`, `ON CONFLICT (id) DO NOTHING`). DATA-16: every row carries a
source and an as-of date, and the feed's real retention boundary is recorded as an explicit
gap, never as a silent zero.

RETENTION FINDING (verified 2026-08-14, see 03-RESEARCH.md Pattern 3): GetAnnouncement returns
zero rows before approximately 2023-07-01; that boundary is a property of the feed, and this
module must never let it read as an absence of events. A window entirely below the floor
records `STALE`/`below_retention_floor`; a window straddling the floor fetches only the
retained part and records `partial_window: True`; a retained window returning zero results is
recorded as `OK` with `rows_written=0` -- that distinction is the whole point of the guard.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import re
import sys
import time
import zoneinfo
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, cast

import psycopg
from psycopg.types.json import Jsonb

from engine.config import Settings, get_settings
from engine.etl import db, run_log
from engine.ingest.idx_fetch import CurlCffiFetcher, Fetcher, fetch_with_retry, pace
from engine.ingest.result import FetchResult, StaleData
from engine.schema.tracked_universe import load_tracked_universe

ETL_SOURCE = "announcements"
SOURCE = "IDX_GETANNOUNCEMENT"
ANNOUNCEMENT_PATH = "/primary/ListedCompany/GetAnnouncement"
ANNOUNCEMENT_REFERER = "/id/perusahaan-tercatat/keterbukaan-informasi"
RETENTION_FLOOR = dt.date(2023, 7, 1)  # empirically bisected 2026-08-14; see module docstring
PAGE_SIZE = 200

ANNOUNCEMENT_COLUMNS = (
    "id",
    "ticker",
    "published_at",
    "title",
    "url",
    "category",
    "attachments",
    "raw",
    "source",
    "as_of",
)

JAKARTA_TZ = zoneinfo.ZoneInfo("Asia/Jakarta")
_WHITESPACE_RE = re.compile(r"\s+")
_DATE_FORMATS = ("%d/%m/%Y %H:%M:%S", "%d/%m/%Y", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d")


def _normalize_title(title: str) -> str:
    """Strip + collapse internal whitespace -- the feed re-serves the same item with
    cosmetic whitespace variation, and identity must not depend on it."""
    return _WHITESPACE_RE.sub(" ", title.strip())


def _strip_portals(path: str) -> str:
    """`/Portals/0/StaticData/x` -> `/StaticData/x` (CLAUDE.md 3.1 / 9: the `/Portals/0`
    prefix 403s; every attachment URL must be stored with it stripped)."""
    if path.startswith("/Portals/0"):
        return path[len("/Portals/0") :]
    return path


def announcement_id(url: str, title: str) -> str:
    """Stable content-hash identity: sha256(url + normalized title). Two records differing
    only in whitespace around the title collide by design; two records with different URLs
    never collide."""
    return hashlib.sha256(f"{url}{_normalize_title(title)}".encode()).hexdigest()


def _clean_title(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    normalized = _normalize_title(value)
    return normalized or None


def _clean_optional(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    trimmed = value.strip()
    return trimmed or None


def _parse_tickers(value: object) -> list[str]:
    """`Kode_Emiten` may hold multiple comma-separated codes -- one row per code."""
    if not isinstance(value, str):
        return []
    codes = [part.strip().upper() for part in value.split(",")]
    return [code for code in codes if code]


def _extract_attachments(value: object) -> list[str]:
    """`attachments[].FullSavePath`, each with `/Portals/0` stripped. A record with no
    attachments produces `[]`, never `None`."""
    if not isinstance(value, list):
        return []
    urls: list[str] = []
    for item in value:
        if isinstance(item, Mapping):
            path = item.get("FullSavePath")
            if isinstance(path, str) and path.strip():
                urls.append(_strip_portals(path.strip()))
    return urls


def _fallback_url(pengumuman: Mapping[str, object]) -> str:
    """A record with no attachments still needs a stable identity component -- fall back to
    the feed's own announcement number rather than an empty string when one is present."""
    no_pengumuman = pengumuman.get("NoPengumuman")
    if isinstance(no_pengumuman, str) and no_pengumuman.strip():
        return f"idx:no-pengumuman:{no_pengumuman.strip()}"
    return ""


def _parse_published_at(value: object) -> dt.datetime | None:
    """`TglPengumuman` -> timezone-aware UTC. Naive timestamps are interpreted as Asia/Jakarta
    (IDX's own timezone) before conversion. Total: never raises, returns None on anything it
    cannot parse."""
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip()
    parsed: dt.datetime | None = None
    try:
        parsed = dt.datetime.fromisoformat(text)
    except ValueError:
        for fmt in _DATE_FORMATS:
            try:
                parsed = dt.datetime.strptime(text, fmt)
                break
            except ValueError:
                continue
    if parsed is None:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=JAKARTA_TZ)
    return parsed.astimezone(dt.UTC)


def to_announcement_rows(
    record: Mapping[str, object], *, as_of: dt.date
) -> list[dict[str, object]]:
    """Map one GetAnnouncement reply to zero or more announcement rows -- one row per ticker
    code in a (possibly comma-separated) `Kode_Emiten`, each sharing the same content-hash id
    (the ids collide by design; dedup across tickers happens at the caller via
    `ON CONFLICT (id) DO NOTHING`). Total: returns `[]` for a record missing a usable title or
    publication date, and never raises. The whole source record is preserved in `raw` so a
    later re-interpretation never needs a re-scrape.

    A live Reply nests everything except `attachments` under a `pengumuman` sub-object --
    `{"pengumuman": {"JudulPengumuman": ..., "TglPengumuman": ..., "Kode_Emiten": ..., ...},
    "attachments": [...]}`. Confirmed live 2026-08-16: a prior draft of this function read
    those fields off the top-level record, which matched no real response and silently
    dropped every record (title/date always None). A record with no `pengumuman` sub-object
    returns `[]` rather than raising."""
    pengumuman = record.get("pengumuman")
    if not isinstance(pengumuman, Mapping):
        return []

    title = _clean_title(pengumuman.get("JudulPengumuman"))
    if title is None:
        return []

    published_at = _parse_published_at(pengumuman.get("TglPengumuman"))
    if published_at is None:
        return []

    tickers = _parse_tickers(pengumuman.get("Kode_Emiten"))
    if not tickers:
        return []

    attachments = _extract_attachments(record.get("attachments"))
    url = attachments[0] if attachments else _fallback_url(pengumuman)
    category = _clean_optional(pengumuman.get("JenisPengumuman"))
    ann_id = announcement_id(url, title)

    return [
        {
            "id": ann_id,
            "ticker": ticker,
            "published_at": published_at,
            "title": title,
            "url": url,
            "category": category,
            "attachments": attachments,
            "raw": dict(record),
            "source": SOURCE,
            "as_of": as_of,
        }
        for ticker in tickers
    ]


def _for_db(row: Mapping[str, object]) -> dict[str, object]:
    """JSONB columns need explicit `Jsonb(...)` wrapping before reaching psycopg (matches
    run_log.finish_run's `detail` handling) -- `to_announcement_rows` itself stays plain-Python
    so tests can compare its output directly."""
    result = dict(row)
    result["attachments"] = Jsonb(row["attachments"])
    result["raw"] = Jsonb(row["raw"])
    return result


def _replies(payload: object) -> list[dict[str, object]]:
    """Unwrap `{'ResultCount': N, 'Replies': [...]}` defensively -- a payload that is not a
    mapping, or has no 'Replies' list, returns `[]` rather than raising."""
    if not isinstance(payload, Mapping):
        return []
    replies = payload.get("Replies")
    if not isinstance(replies, list):
        return []
    return [item for item in replies if isinstance(item, dict)]


def fetch_window(
    fetcher: Fetcher,
    *,
    date_from: dt.date,
    date_to: dt.date,
    index_from: int,
    ticker: str | None = None,
) -> FetchResult:
    """One page of GetAnnouncement. `indexFrom`, `pageSize=PAGE_SIZE`, `dateFrom`/`dateTo` as
    YYYYMMDD, `lang='en'`, `emitenType='s'`, and `kodeEmiten` when a ticker is given.

    `lang='en'` is not cosmetic: it's the only language parameter 03-RESEARCH.md's live
    verification actually tested (see Sources section, retention-boundary bisection). An
    earlier draft of this module's `<interfaces>` spec transcribed it as `lang=id`, which was
    never live-tested and returns responses `to_announcement_rows` cannot parse -- confirmed
    empirically during the Phase 3 backfill: every window returned HTTP 200 (`status='OK'`)
    but wrote zero rows, across 7 tickers and 3+ years of history including BBCA/BBRI.
    """
    query = (
        f"indexFrom={index_from}&pageSize={PAGE_SIZE}"
        f"&dateFrom={date_from:%Y%m%d}&dateTo={date_to:%Y%m%d}"
        "&lang=en&emitenType=s"
    )
    if ticker:
        query += f"&kodeEmiten={ticker.strip().upper()}"
    path = f"{ANNOUNCEMENT_PATH}?{query}"
    feed = f"announcements:{date_from.isoformat()}..{date_to.isoformat()}:{index_from}"
    return fetch_with_retry(fetcher, path, referer_page=ANNOUNCEMENT_REFERER, feed=feed)


@dataclass(frozen=True)
class RunOutcome:
    run_key: str
    status: str
    rows_written: int
    detail: dict[str, object] | None = None
    skipped: bool = False


def run_for_window(
    conn: psycopg.Connection[Any],
    fetcher: Fetcher,
    *,
    date_from: dt.date,
    date_to: dt.date,
    tickers: Sequence[str],
    as_of: dt.date,
    force: bool = False,
) -> RunOutcome:
    """run_key = '{date_from}..{date_to}'.

    RETENTION GUARD (mandatory): if `date_to < RETENTION_FLOOR`, no fetch happens at all --
    status 'STALE', detail `{'reason': 'below_retention_floor', 'floor': '2023-07-01'}`. If
    `date_from < RETENTION_FLOOR <= date_to`, only the `[RETENTION_FLOOR, date_to]` part is
    fetched, and detail records `{'partial_window': True, 'unretained_from': ...,
    'unretained_to': ...}`. A zero-result window at or above the floor is a genuine
    'no announcements' and records OK
    with `rows_written=0` -- the distinction between the two is the whole point of this guard.

    Pages via `index_from += PAGE_SIZE` until a page returns fewer than `PAGE_SIZE` items,
    pacing with `idx_fetch.pace()` between pages. Upserts with `conflict_key=('id',)` and
    `update_columns=[]` (`ON CONFLICT DO NOTHING`) -- a re-ingested announcement is absorbed,
    never duplicated and never overwritten. A `StaleData` mid-paging stops the window, records
    `PARTIAL` with the pages completed, and never raises.
    """
    run_key = f"{date_from.isoformat()}..{date_to.isoformat()}"
    tracked = {t.strip().upper() for t in tickers}

    with run_log.run(conn, source=ETL_SOURCE, run_key=run_key, skip_if_done=not force) as handle:
        if handle.skipped:
            return RunOutcome(run_key=run_key, status="OK", rows_written=0, skipped=True)

        if date_to < RETENTION_FLOOR:
            handle.status = "STALE"
            handle.detail = {
                "reason": "below_retention_floor",
                "floor": RETENTION_FLOOR.isoformat(),
            }
            return RunOutcome(
                run_key=run_key, status=handle.status, rows_written=0, detail=handle.detail
            )

        fetch_from = date_from
        partial_detail: dict[str, object] | None = None
        if date_from < RETENTION_FLOOR:
            fetch_from = RETENTION_FLOOR
            partial_detail = {
                "partial_window": True,
                "unretained_from": date_from.isoformat(),
                "unretained_to": (RETENTION_FLOOR - dt.timedelta(days=1)).isoformat(),
            }

        index_from = 1
        pages_completed = 0
        rows_written = 0
        seen: set[tuple[str, str]] = set()
        first_page = True

        while True:
            if not first_page:
                pace(sleep=SLEEP)
            first_page = False

            result = fetch_window(
                fetcher, date_from=fetch_from, date_to=date_to, index_from=index_from
            )
            if isinstance(result, StaleData):
                detail: dict[str, object] = {
                    "reason": result.reason,
                    "pages_completed": pages_completed,
                }
                if partial_detail is not None:
                    detail.update(partial_detail)
                handle.status = "PARTIAL"
                handle.detail = detail
                handle.rows_written = rows_written
                return RunOutcome(
                    run_key=run_key,
                    status=handle.status,
                    rows_written=rows_written,
                    detail=detail,
                )

            records = _replies(result.data)
            pages_completed += 1

            batch: list[dict[str, object]] = []
            for record in records:
                for row in to_announcement_rows(record, as_of=as_of):
                    ticker = cast(str, row["ticker"])
                    if ticker not in tracked:
                        continue
                    row_id = cast(str, row["id"])
                    key = (ticker, row_id)
                    if key in seen:
                        continue
                    seen.add(key)
                    batch.append(_for_db(row))

            written = db.upsert_many(
                conn,
                table="announcements",
                columns=list(ANNOUNCEMENT_COLUMNS),
                conflict_key=["id"],
                update_columns=[],
                rows=batch,
            )
            rows_written += written
            handle.rows_written = rows_written

            if len(records) < PAGE_SIZE:
                break
            index_from += PAGE_SIZE

        if partial_detail is not None:
            handle.detail = partial_detail
        return RunOutcome(
            run_key=run_key, status=handle.status, rows_written=rows_written, detail=handle.detail
        )


def backfill(
    conn: psycopg.Connection[Any],
    fetcher: Fetcher,
    *,
    start: dt.date,
    end: dt.date,
    tickers: Sequence[str],
    as_of: dt.date,
    window_days: int = 30,
    force: bool = False,
    sleep: Callable[[float], None] | None = None,
) -> list[RunOutcome]:
    """Walk [start, end] in `window_days` chunks, newest first."""
    resolved_sleep = sleep if sleep is not None else SLEEP
    outcomes: list[RunOutcome] = []
    window_end = end
    first_window = True
    while window_end >= start:
        if not first_window:
            pace(sleep=resolved_sleep)
        first_window = False
        window_start = max(start, window_end - dt.timedelta(days=window_days - 1))
        outcome = run_for_window(
            conn,
            fetcher,
            date_from=window_start,
            date_to=window_end,
            tickers=tickers,
            as_of=as_of,
            force=force,
        )
        outcomes.append(outcome)
        window_end = window_start - dt.timedelta(days=1)
    return outcomes


def _default_fetcher_factory(settings: Settings) -> Fetcher:
    return CurlCffiFetcher(base_url=settings.base_url)


# Module-level seams the test suite monkeypatches -- no network access and no real wall-clock
# sleep offline. Callers read these through the module attribute, never a bound local, so a
# monkeypatch after import still takes effect.
FETCHER_FACTORY: Callable[[Settings], Fetcher] = _default_fetcher_factory
SLEEP: Callable[[float], None] = time.sleep


def main(argv: list[str]) -> int:
    """CLI: --start YYYY-MM-DD --end YYYY-MM-DD [--tickers ...] [--window-days N] [--force].
    Prints, at the end, an explicit line naming any portion of the requested range that fell
    below RETENTION_FLOOR."""
    parser = argparse.ArgumentParser(
        prog="python -m engine.etl.announcements",
        description="DATA-14/DATA-16: ingest the IDX GetAnnouncement disclosure feed.",
    )
    parser.add_argument("--start", required=True, help="YYYY-MM-DD")
    parser.add_argument("--end", required=True, help="YYYY-MM-DD")
    parser.add_argument(
        "--tickers", nargs="*", default=None, help="defaults to universe/tracked.yml"
    )
    parser.add_argument("--window-days", type=int, default=30)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args(argv[1:])

    start = dt.date.fromisoformat(args.start)
    end = dt.date.fromisoformat(args.end)
    settings = get_settings()
    tickers: list[str] = (
        list(args.tickers) if args.tickers else list(load_tracked_universe().codes())
    )
    fetcher = FETCHER_FACTORY(settings)
    as_of = dt.date.today()

    with db.connect() as conn:
        outcomes = backfill(
            conn,
            fetcher,
            start=start,
            end=end,
            tickers=tickers,
            as_of=as_of,
            window_days=args.window_days,
            force=args.force,
        )

    for outcome in outcomes:
        print(f"{outcome.run_key}: {outcome.status} rows_written={outcome.rows_written}")

    if start < RETENTION_FLOOR:
        gap_end = min(end, RETENTION_FLOOR - dt.timedelta(days=1))
        if start <= gap_end:
            print(
                f"FEED GAP: {start.isoformat()}..{gap_end.isoformat()} is below GetAnnouncement "
                "retention -- corporate actions in that window are manual-entry-only "
                "(see scripts/manual_ca_entry.py)."
            )

    return 1 if any(outcome.status == "FAILED" for outcome in outcomes) else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
