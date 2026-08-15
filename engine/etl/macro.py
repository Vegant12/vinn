"""engine/etl/macro.py -- DATA-15/DATA-16. The two macro series D-11 scoped: the Bank
Indonesia 7-day repo rate (BI-Rate) and the BI Kurs Transaksi USD/IDR daily reference rate.

Inflation/CPI is explicitly out of scope -- that is BPS, a second source with no invalidator
in any current thesis referencing it (D-11).

`bi.go.id` RST-drops connections carrying library-default User-Agent strings but is NOT
behind Cloudflare bot management (03-RESEARCH.md Pitfall 4, confirmed empirically by testing
multiple UA strings live). `engine.ingest.httpx_fetch.HttpxFetcher` is therefore the correct
fetch adapter here -- reaching for the TLS-fingerprint-impersonating client used for
idx.co.id would encode a threat model that does not apply to this host.

Two independent pulls:
  - USD/IDR: one GET covers up to five years in a single response (XML, not JSON).
  - BI-Rate: an ASP.NET WebForms page, ~10 rows per page, walked via `__doPostBack`
    postbacks with hidden VIEWSTATE fields preserved and re-scraped fresh from every
    response (03-RESEARCH.md Assumption A5 -- never hardcode a control id).

DATA-16: neither series stores a derived mid-rate for USD/IDR -- only what Bank Indonesia
itself published (`beli_subkurslokal`/`jual_subkurslokal` as distinct BUY/SELL rows). A
computed mid alongside two measurements would blur the measured/derived line DATA-16 exists
to keep sharp; a downstream phase can derive it from these two rows if it ever needs to.
"""
from __future__ import annotations

import argparse
import datetime as dt
import re
import sys
from collections.abc import Callable, Container, Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any, Protocol, cast

import psycopg
from lxml import etree
from lxml import html as lxml_html

from engine.etl import db, run_log
from engine.ingest.classify import HasHeadersAndText, classify_text_response
from engine.ingest.httpx_fetch import BROWSER_UA, HttpxFetcher, pace_httpx
from engine.ingest.idx_fetch import Fetcher
from engine.ingest.result import REASON_HTTP_ERROR, StaleData, TextFetchResult

ETL_SOURCE = "macro"  # etl_run_log.source -- distinct from the per-row macro.source below
BI_BASE_URL = "https://www.bi.go.id"
KURS_PATH = "/biwebservice/wskursbi.asmx/getSubKursLokal3"
BI_RATE_PATH = "/id/statistik/indikator/bi-rate.aspx"

SOURCE_KURS = "BI_KURS_TRANSAKSI"  # macro.source for USDIDR_BUY/USDIDR_SELL rows
SOURCE_RATE = "BI_7DRR"            # macro.source for BI_RATE rows

SERIES_USDIDR_BUY = "USDIDR_BUY"
SERIES_USDIDR_SELL = "USDIDR_SELL"
SERIES_BI_RATE = "BI_RATE"

MACRO_COLUMNS = ("series_id", "ts", "value", "source", "as_of")
MACRO_CONFLICT_KEY = ("series_id", "ts")

MAX_PAGES = 12  # ~60 rows over 5 years at 10 rows/page; the cap is a loop guard, not a
                # target -- an ASP.NET pager that always offers a next link must not
                # produce an unbounded crawl of someone else's public service (T-03-44).

# T-03-41/T-03-42 (XXE / billion-laughs): the XML this parses is fetched over a channel this
# project already treats as adversarial (bi.go.id is a public, unauthenticated endpoint).
# Defense in depth is free here -- disable entity resolution and network access, and refuse
# to expand huge trees.
XML_PARSER = etree.XMLParser(resolve_entities=False, no_network=True, huge_tree=False)

_INDONESIAN_MONTHS = {
    "januari": 1,
    "februari": 2,
    "maret": 3,
    "april": 4,
    "mei": 5,
    "juni": 6,
    "juli": 7,
    "agustus": 8,
    "september": 9,
    "oktober": 10,
    "november": 11,
    "desember": 12,
}

_HIDDEN_FIELD_NAMES = ("__VIEWSTATE", "__VIEWSTATEGENERATOR", "__EVENTVALIDATION")

# T-03-43 (ReDoS): both patterns below use bounded quantifiers over an already-narrow,
# already-scoped input (a single href/cell-text string, never the whole 260 KB page) --
# no unbounded-width wildcard is used anywhere in this module.
_DOPOSTBACK_RE = re.compile(r"__doPostBack\('([A-Za-z0-9_$]{1,200})'")
_RATE_RE = re.compile(r"^\s*([0-9]{1,3}(?:[.,][0-9]{1,4})?)\s*%")


def _xpath(node: Any, expression: str) -> list[Any]:
    """lxml's `.xpath()` return type is a broad union (elements, attribute-value strings,
    floats, bools) depending on the expression -- every call site in this module uses it
    either for a list of elements or a list of attribute-value strings, so narrow it once
    here rather than fighting the stub's return type at every call site."""
    return cast(list[Any], node.xpath(expression))


RunStatus = run_log.RunStatus


@dataclass(frozen=True)
class RunOutcome:
    """Summary returned by `run_usdidr`/`run_bi_rate` -- distinct from `run_log.RunHandle`,
    which is the mutable in-flight handle; this is the immutable result the caller (and the
    CLI) inspects after the `with run_log.run(...)` block has closed."""

    status: RunStatus
    rows_written: int
    skipped: bool = False
    detail: dict[str, object] | None = None


class FormPoster(Protocol):
    """Structural shape this module needs to POST an ASP.NET postback. Defined locally --
    `engine/ingest/httpx_fetch.py` exposes GET only and belongs to plan 03-03 (already
    merged, not to be reopened here); a POST helper for one caller does not earn a place in
    that shared module."""

    def post(
        self,
        url: str,
        *,
        headers: dict[str, str] | None,
        data: Mapping[str, str],
        timeout: int,
    ) -> HasHeadersAndText: ...


def _default_form_poster() -> FormPoster:
    import httpx

    # httpx.Client.post's signature is broader than FormPoster's -- same rationale as the
    # matching type: ignore in engine/ingest/httpx_fetch.py.
    return httpx.Client(timeout=30)  # type: ignore[return-value]


# Module-level seam the test suite monkeypatches -- no network access offline, matching the
# FETCHER_FACTORY/SLEEP convention already established in scripts/spike_idx_access.py.
FORM_POSTER_FACTORY: Callable[[], FormPoster] = _default_form_poster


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


# ---------------------------------------------------------------------------------------
# BI-Rate -- VIEWSTATE-preserving pagination
# ---------------------------------------------------------------------------------------


def postback_fields(html: str) -> dict[str, str]:
    """Extract the hidden ASP.NET postback fields from THIS page's markup. XPath attribute
    lookup, not regex -- these values are opaque base64-ish blobs, not something a bounded
    regex should try to delimit."""
    if not html:
        return {}
    try:
        doc = lxml_html.fromstring(html)
    except Exception:
        return {}
    fields: dict[str, str] = {}
    for name in _HIDDEN_FIELD_NAMES:
        values = _xpath(doc, f'//input[@name="{name}"]/@value')
        if values:
            fields[name] = str(values[0])
    return fields


def next_event_target(html: str, *, seen: Container[str] = ()) -> str | None:
    """The `__doPostBack` control id for the following page, re-scraped from THIS page's
    markup every time (03-RESEARCH.md Assumption A5) -- never a hardcoded id. Returns None
    when the page offers no further pager link, or when the scraped target has already been
    visited this walk (`seen`) -- both are natural stop conditions for `run_bi_rate`."""
    if not html:
        return None
    try:
        doc = lxml_html.fromstring(html)
    except Exception:
        return None

    actives = _xpath(
        doc, '//span[contains(@class,"page-link--custom") and contains(@class,"active")]'
    )
    if not actives:
        return None
    next_links = _xpath(actives[0], "following-sibling::a[1]")
    if not next_links:
        return None

    href = str(next_links[0].get("href") or "")
    match = _DOPOSTBACK_RE.search(href)
    if match is None:
        return None
    target = match.group(1)
    if target in seen:
        return None
    return target


def _parse_indonesian_date(text: str) -> dt.date | None:
    parts = text.strip().split()
    if len(parts) != 3:
        return None
    day_text, month_text, year_text = parts
    month = _INDONESIAN_MONTHS.get(month_text.strip().lower())
    if month is None:
        return None
    try:
        return dt.date(int(year_text), month, int(day_text))
    except ValueError:
        return None


def parse_bi_rate_table(html: str) -> list[tuple[dt.date, Decimal]]:
    """Total, non-raising decode of the BI-Rate results table. Returns [] (never raises) for
    empty input, HTML with no results table, or a challenge/error page."""
    if not html:
        return []
    try:
        doc = lxml_html.fromstring(html)
    except Exception:
        return []

    rows: list[tuple[dt.date, Decimal]] = []
    for tr in _xpath(doc, '//table[contains(@class,"table-striped")]//tbody/tr'):
        cells = _xpath(tr, "./td")
        if len(cells) < 2:
            continue
        row_date = _parse_indonesian_date(str(cells[0].text_content()))
        if row_date is None:
            continue
        match = _RATE_RE.match(str(cells[1].text_content()))
        if match is None:
            continue
        try:
            rate = Decimal(match.group(1).replace(",", "."))
        except InvalidOperation:
            continue
        rows.append((row_date, rate))
    return rows


def fetch_bi_rate_page(
    fetcher: Fetcher, *, form: Mapping[str, str] | None = None
) -> TextFetchResult:
    """GET on the first call (form is None); POST of the preserved hidden fields plus
    __EVENTTARGET/__EVENTARGUMENT thereafter. Every response is classified through
    `classify_text_response` so BI failures degrade to StaleData exactly like every other
    source in this project -- a POST is not a special case for that discipline."""
    if form is None:
        return fetcher.fetch_text(BI_RATE_PATH, referer_page="")

    poster = FORM_POSTER_FACTORY()
    try:
        resp = poster.post(
            BI_BASE_URL + BI_RATE_PATH,
            headers={"User-Agent": BROWSER_UA, "Referer": BI_BASE_URL + BI_RATE_PATH},
            data=form,
            timeout=30,
        )
    except Exception as exc:
        return StaleData(
            feed=BI_RATE_PATH,
            reason=f"{REASON_HTTP_ERROR}: {type(exc).__name__}",
            retriable=True,
        )
    return classify_text_response(resp, feed=BI_RATE_PATH)


def run_bi_rate(
    conn: psycopg.Connection[Any],
    fetcher: Fetcher,
    *,
    as_of: dt.date,
    force: bool = False,
    max_pages: int = MAX_PAGES,
) -> RunOutcome:
    run_key = f"bi_rate:{as_of.isoformat()}"
    with run_log.run(conn, source=ETL_SOURCE, run_key=run_key, skip_if_done=not force) as handle:
        if handle.skipped:
            return RunOutcome(status="OK", rows_written=0, skipped=True)

        collected: dict[dt.date, Decimal] = {}
        seen_targets: set[str] = set()
        form: dict[str, str] | None = None
        pages_completed = 0
        page_cap_reached = False
        stale_reason: str | None = None

        for _page in range(max_pages):
            result = fetch_bi_rate_page(fetcher, form=form)
            if isinstance(result, StaleData):
                stale_reason = result.reason
                break

            for row_date, rate in parse_bi_rate_table(result.text):
                collected[row_date] = rate  # T-03-46: duplicate (date, rate) across pages
                                             # collapses to one row.
            pages_completed += 1

            target = next_event_target(result.text, seen=seen_targets)
            if target is None:
                break
            seen_targets.add(target)
            fields = postback_fields(result.text)
            form = {**fields, "__EVENTTARGET": target, "__EVENTARGUMENT": ""}
            pace_httpx()  # T-03-13/T-03-44: pace between pages, never burst a public service.
        else:
            page_cap_reached = True

        rows: list[dict[str, object]] = [
            {
                "series_id": SERIES_BI_RATE,
                "ts": row_date,
                "value": rate,
                "source": SOURCE_RATE,
                "as_of": as_of,
            }
            for row_date, rate in sorted(collected.items())
        ]
        if rows:
            db.upsert_many(
                conn,
                table="macro",
                columns=list(MACRO_COLUMNS),
                conflict_key=list(MACRO_CONFLICT_KEY),
                rows=rows,
            )
        handle.rows_written = len(rows)

        # T-03-46: a walk that did not reach its natural end (either a mid-walk StaleData or
        # the MAX_PAGES safety cap while the pager still offered a next target) is recorded
        # PARTIAL, with what was actually collected still written -- a partial rate history
        # is useful and its extent is recorded, not hidden behind a generic failure.
        detail: dict[str, object] = {"pages_completed": pages_completed}
        partial = False
        if page_cap_reached:
            detail["page_cap_reached"] = True
            partial = True
        if stale_reason is not None:
            detail["reason"] = stale_reason
            partial = True

        if partial:
            handle.status = "PARTIAL"
        handle.detail = detail
        return RunOutcome(status=handle.status, rows_written=len(rows), detail=detail)


# ---------------------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------------------


def _default_start(as_of: dt.date) -> dt.date:
    try:
        return as_of.replace(year=as_of.year - 5)
    except ValueError:
        # Feb 29 on a non-leap target year.
        return as_of.replace(year=as_of.year - 5, day=28)


def _parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="macro.py",
        description=(
            "DATA-15/DATA-16: Bank Indonesia macro ETL -- BI-Rate (7-day repo rate) and "
            "BI Kurs Transaksi USD/IDR. No CPI (BPS, out of scope per D-11)."
        ),
    )
    parser.add_argument("--usdidr", action="store_true", help="run the USD/IDR pull")
    parser.add_argument("--start", type=str, default=None, help="YYYY-MM-DD (usdidr only)")
    parser.add_argument("--end", type=str, default=None, help="YYYY-MM-DD (usdidr only)")
    parser.add_argument("--bi-rate", action="store_true", help="run the BI-Rate pagination walk")
    parser.add_argument("--all", action="store_true", help="run both --usdidr and --bi-rate")
    parser.add_argument(
        "--force", action="store_true", help="bypass the (source, run_key) idempotency gate"
    )
    return parser.parse_args(argv)


def main(argv: list[str]) -> int:
    args = _parse_args(argv)
    if not (args.usdidr or args.bi_rate or args.all):
        print("one of --usdidr, --bi-rate, --all is required", file=sys.stderr)
        return 2

    as_of = dt.date.today()
    start = dt.date.fromisoformat(args.start) if args.start else _default_start(as_of)
    end = dt.date.fromisoformat(args.end) if args.end else as_of

    fetcher = HttpxFetcher(base_url=BI_BASE_URL)
    with db.connect() as conn:
        if args.usdidr or args.all:
            outcome = run_usdidr(
                conn, fetcher, start=start, end=end, as_of=as_of, force=args.force
            )
            label = "SKIPPED" if outcome.skipped else outcome.status
            print(f"usdidr: {label} rows={outcome.rows_written}")
        if args.bi_rate or args.all:
            outcome = run_bi_rate(conn, fetcher, as_of=as_of, force=args.force)
            label = "SKIPPED" if outcome.skipped else outcome.status
            print(f"bi_rate: {label} rows={outcome.rows_written}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
