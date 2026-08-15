"""engine/etl/macro.py -- DATA-15/DATA-16. The two macro series D-11 scoped: the Bank
Indonesia 7-day repo rate (BI-Rate) and the BI Kurs Transaksi USD/IDR daily reference rate.

Inflation/CPI is explicitly out of scope -- that is BPS, a second source with no invalidator
in any current thesis referencing it (D-11).

`bi.go.id` RST-drops connections carrying library-default User-Agent strings but is NOT
behind Cloudflare bot management (03-RESEARCH.md Pitfall 4, confirmed empirically by testing
multiple UA strings live). `engine.ingest.httpx_fetch.HttpxFetcher` is therefore the correct
fetch adapter here -- reaching for the TLS-fingerprint-impersonating client used for
idx.co.id would encode a threat model that does not apply to this host.

This task (Task 1 of plan 03-10) covers the USD/IDR half only -- one GET covers up to five
years in a single response (XML, not JSON). BI-Rate's paginated pull is Task 2, added on top
of this same module.

DATA-16: this series stores no derived mid-rate -- only what Bank Indonesia itself published
(`beli_subkurslokal`/`jual_subkurslokal` as distinct BUY/SELL rows). A computed mid alongside
two measurements would blur the measured/derived line DATA-16 exists to keep sharp; a
downstream phase can derive it from these two rows if it ever needs to.
"""
from __future__ import annotations

import datetime as dt
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any

import psycopg
from lxml import etree

from engine.etl import db, run_log
from engine.ingest.idx_fetch import Fetcher
from engine.ingest.result import StaleData, TextFetchResult

ETL_SOURCE = "macro"  # etl_run_log.source -- distinct from the per-row macro.source below
BI_BASE_URL = "https://www.bi.go.id"
KURS_PATH = "/biwebservice/wskursbi.asmx/getSubKursLokal3"

SOURCE_KURS = "BI_KURS_TRANSAKSI"  # macro.source for USDIDR_BUY/USDIDR_SELL rows

SERIES_USDIDR_BUY = "USDIDR_BUY"
SERIES_USDIDR_SELL = "USDIDR_SELL"

MACRO_COLUMNS = ("series_id", "ts", "value", "source", "as_of")
MACRO_CONFLICT_KEY = ("series_id", "ts")

# T-03-41/T-03-42 (XXE / billion-laughs): the XML this parses is fetched over a channel this
# project already treats as adversarial (bi.go.id is a public, unauthenticated endpoint).
# Defense in depth is free here -- disable entity resolution and network access, and refuse
# to expand huge trees.
XML_PARSER = etree.XMLParser(resolve_entities=False, no_network=True, huge_tree=False)


RunStatus = run_log.RunStatus


@dataclass(frozen=True)
class RunOutcome:
    """Summary returned by `run_usdidr` -- distinct from `run_log.RunHandle`, which is the
    mutable in-flight handle; this is the immutable result the caller (and the future CLI)
    inspects after the `with run_log.run(...)` block has closed."""

    status: RunStatus
    rows_written: int
    skipped: bool = False
    detail: dict[str, object] | None = None


# ---------------------------------------------------------------------------------------
# USD/IDR -- single-request pull
# ---------------------------------------------------------------------------------------


def _bi_date(d: dt.date) -> str:
    """'M/D/YYYY', no zero padding -- BI's own format (03-RESEARCH.md, verified live)."""
    return f"{d.month}/{d.day}/{d.year}"


def fetch_usdidr(fetcher: Fetcher, *, start: dt.date, end: dt.date) -> TextFetchResult:
    path = f"{KURS_PATH}?mts=USD&startdate={_bi_date(start)}&enddate={_bi_date(end)}"
    return fetcher.fetch_text(path, referer_page="")


def parse_usdidr(xml_text: str) -> list[tuple[dt.date, Decimal, Decimal]]:
    """Total, non-raising decode. Returns exactly what BI published -- no mid-rate is
    computed anywhere in this function (DATA-16)."""
    if not xml_text:
        return []
    try:
        root = etree.fromstring(xml_text.encode("utf-8"), parser=XML_PARSER)
    except etree.XMLSyntaxError:
        return []

    pairs: list[tuple[dt.date, Decimal, Decimal]] = []
    for table in root.iter("Table"):
        date_text = table.findtext("tgl_subkurslokal")
        buy_text = table.findtext("beli_subkurslokal")
        sell_text = table.findtext("jual_subkurslokal")
        if not date_text or not buy_text or not sell_text:
            continue
        try:
            row_date = dt.date.fromisoformat(date_text.strip()[:10])
            buy = Decimal(buy_text.strip())
            sell = Decimal(sell_text.strip())
        except (ValueError, InvalidOperation):
            # A malformed row is skipped, not fatal -- the rest of the response is still
            # usable, and this function must never raise past its own boundary.
            continue
        pairs.append((row_date, buy, sell))
    return pairs


def usdidr_rows(
    pairs: Sequence[tuple[dt.date, Decimal, Decimal]], *, as_of: dt.date
) -> list[dict[str, object]]:
    """Two `macro` rows per date: USDIDR_BUY and USDIDR_SELL. Deliberately does NOT emit a
    third, derived mid-rate row (DATA-16) -- a computed mid alongside two measurements would
    blur the measured/derived line this requirement exists to keep sharp."""
    rows: list[dict[str, object]] = []
    for row_date, buy, sell in pairs:
        rows.append(
            {
                "series_id": SERIES_USDIDR_BUY,
                "ts": row_date,
                "value": buy,
                "source": SOURCE_KURS,
                "as_of": as_of,
            }
        )
        rows.append(
            {
                "series_id": SERIES_USDIDR_SELL,
                "ts": row_date,
                "value": sell,
                "source": SOURCE_KURS,
                "as_of": as_of,
            }
        )
    return rows


def run_usdidr(
    conn: psycopg.Connection[Any],
    fetcher: Fetcher,
    *,
    start: dt.date,
    end: dt.date,
    as_of: dt.date,
    force: bool = False,
) -> RunOutcome:
    run_key = f"usdidr:{start.isoformat()}..{end.isoformat()}"
    with run_log.run(conn, source=ETL_SOURCE, run_key=run_key, skip_if_done=not force) as handle:
        if handle.skipped:
            return RunOutcome(status="OK", rows_written=0, skipped=True)

        result = fetch_usdidr(fetcher, start=start, end=end)
        if isinstance(result, StaleData):
            handle.mark_stale(result.reason)
            return RunOutcome(
                status="STALE", rows_written=0, detail={"reason": result.reason}
            )

        pairs = parse_usdidr(result.text)
        rows = usdidr_rows(pairs, as_of=as_of)
        db.upsert_many(
            conn,
            table="macro",
            columns=list(MACRO_COLUMNS),
            conflict_key=list(MACRO_CONFLICT_KEY),
            rows=rows,
        )
        handle.rows_written = len(rows)
        return RunOutcome(status=handle.status, rows_written=len(rows))
