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

import datetime as dt
import hashlib
import re
import zoneinfo
from collections.abc import Mapping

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


def _fallback_url(record: Mapping[str, object]) -> str:
    """A record with no attachments still needs a stable identity component -- fall back to
    the feed's own announcement number rather than an empty string when one is present."""
    no_pengumuman = record.get("NoPengumuman")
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
    later re-interpretation never needs a re-scrape."""
    title = _clean_title(record.get("JudulPengumuman"))
    if title is None:
        return []

    published_at = _parse_published_at(record.get("TglPengumuman"))
    if published_at is None:
        return []

    tickers = _parse_tickers(record.get("Kode_Emiten"))
    if not tickers:
        return []

    attachments = _extract_attachments(record.get("attachments"))
    url = attachments[0] if attachments else _fallback_url(record)
    category = _clean_optional(record.get("JenisPengumuman"))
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
