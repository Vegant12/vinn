"""engine/etl/financials.py -- DATA-12/13/16, D-10. GetFinancialReport -> XBRL archive
-> facts -> `financials` rows.

Annual (`audit`) plus all three quarterlies (`tw1`/`tw2`/`tw3`) per D-10 -- several
existing invalidators are quarter-over-quarter statements, so annual-only extraction
cannot evaluate them.

Pipeline per (ticker, year, periode): gate on (source, run_key) -> fetch the filing
index -> pick the XBRL archive attachment -> download it (size-capped, cached under
the gitignored raw_data_dir, never the repo -- .zip is a GOV-02 forbidden extension)
-> read members in memory with zip-slip/zip-bomb guards -> xbrl.extract_facts ->
map facts through financial_items.items_for_ticker(ticker) -> group by statement ->
one upsert row per statement, unmapped facts recorded visibly rather than dropped.

999.1: the fact->item mapping is CONTEXT-AWARE, not last-write-wins. A tag can appear
at several XBRL contexts in the same filing (current period, prior period, and any
number of member-scoped dimensional breakdowns); only the undimensioned CURRENT-period
context is stored as an item's `value`, and the undimensioned PRIOR-period context is
captured alongside it as `prior_value` so a two-period average needs no cross-period
join. See `_context_preferences`/`_is_dimensional` below for the exact rule, and
`reextract_from_cache` for replaying this correction over archives already cached in
`var/raw/` without a network request.
"""
from __future__ import annotations

import argparse
import datetime as dt
import io
import sys
import time
import zipfile
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

import psycopg
from psycopg.types.json import Jsonb

from engine.config import Settings, get_settings
from engine.etl import db, run_log
from engine.etl.financial_items import items_for_ticker
from engine.etl.run_log import RunStatus
from engine.ingest.idx_fetch import (
    REQUEST_TIMEOUT,
    CurlCffiFetcher,
    Fetcher,
    fetch_with_retry,
    pace,
)
from engine.ingest.result import FetchResult, Ok
from engine.ingest.xbrl import UnknownXbrlFormat, XbrlFact, extract_facts

ETL_SOURCE = "financials"
SOURCE = "IDX_XBRL"
FINANCIAL_REPORT_PATH = "/primary/ListedCompany/GetFinancialReport"
# Live-verified 2026-08-14/15 (03-03/03-11 fixture capture): this referer, not a guess,
# is the one that actually keeps the Cloudflare warm-up session valid for this endpoint.
FINANCIAL_REPORT_REFERER = "/en/listed-companies/company-profiles"
PERIODES = ("audit", "tw1", "tw2", "tw3")  # D-10: annual AND all 3 quarterlies
MAX_ARCHIVE_BYTES = 25 * 1024 * 1024
MAX_MEMBER_BYTES = 200 * 1024 * 1024
UNMAPPED_TAGS_CAP = 500
FINANCIALS_COLUMNS: tuple[str, ...] = (
    "ticker",
    "period",
    "statement",
    "payload",
    "xbrl_format",
    "unmapped_tags",
    "filed_at",
    "source",
    "as_of",
)

_PORTALS_ZERO_PREFIX = "/Portals/0"
_STATEMENTS: tuple[str, ...] = ("IS", "BS", "CF", "RATIO")


@dataclass(frozen=True)
class RunOutcome:
    ticker: str
    year: int
    periode: str
    status: RunStatus
    reason: str | None = None
    rows_written: int = 0


def fetch_filing_index(fetcher: Fetcher, *, ticker: str, year: int, periode: str) -> FetchResult:
    path = (
        f"{FINANCIAL_REPORT_PATH}?year={year}&reportType=rdf&periode={periode}"
        f"&kodeEmiten={ticker}&EmitenType=s&indexFrom=1&pageSize=100"
    )
    feed = f"financials_index:{ticker}:{year}:{periode}"
    return fetch_with_retry(fetcher, path, referer_page=FINANCIAL_REPORT_REFERER, feed=feed)


def _strip_portals_prefix(path: str) -> str:
    if path.startswith(_PORTALS_ZERO_PREFIX):
        return path[len(_PORTALS_ZERO_PREFIX) :]
    return path


def pick_xbrl_attachment(index_payload: object) -> str | None:
    """Return the attachment path for the XBRL archive -- matching on CONTENTS-
    independent criteria: a member whose file name ends '.zip' and whose name contains
    'instance' or 'xbrl' (case-insensitive). Both `inlineXBRL.zip` and `instance.zip`
    are real (03-RESEARCH.md). Strips a leading '/Portals/0' -- unstripped paths 403."""
    if not isinstance(index_payload, Mapping):
        return None
    results = index_payload.get("Results")
    if not isinstance(results, list):
        return None
    for filing in results:
        if not isinstance(filing, Mapping):
            continue
        attachments = filing.get("Attachments")
        if not isinstance(attachments, list):
            continue
        for attachment in attachments:
            if not isinstance(attachment, Mapping):
                continue
            name = attachment.get("File_Name")
            if not isinstance(name, str):
                continue
            lowered = name.lower()
            if lowered.endswith(".zip") and ("instance" in lowered or "xbrl" in lowered):
                file_path = attachment.get("File_Path")
                if isinstance(file_path, str):
                    return _strip_portals_prefix(file_path)
    return None


def period_label(year: int, periode: str) -> str:
    if periode == "audit":
        return f"{year}FY"
    quarter = {"tw1": "Q1", "tw2": "Q2", "tw3": "Q3"}.get(periode)
    if quarter is None:
        raise ValueError(f"unknown periode: {periode!r}")
    return f"{year}{quarter}"


def _download_archive(
    fetcher: Fetcher, path: str, *, referer_page: str, max_bytes: int
) -> bytes | None:
    """Downloads a binary archive through the fetcher's underlying session -- the
    Fetcher protocol itself is JSON/text-shaped only, so this reaches into the same
    private _session/_url attributes scripts/capture_phase3_fixtures.py's
    _download_idx_binary already established as this project's pattern for binary
    IDX downloads. Refuses before or immediately after reading anything oversized."""
    session = getattr(fetcher, "_session", None)
    url_fn = getattr(fetcher, "_url", None)
    if session is None or url_fn is None:
        return None
    url = path if path.startswith(("http://", "https://")) else url_fn(path)
    referer = url_fn(referer_page) if referer_page else url
    try:
        resp = session.get(url, headers={"Referer": referer}, timeout=REQUEST_TIMEOUT)
    except Exception:
        return None
    if resp.status_code >= 400:
        return None
    content_length = resp.headers.get("content-length") or resp.headers.get("Content-Length")
    if content_length is not None:
        try:
            if int(content_length) > max_bytes:
                return None
        except ValueError:
            pass
    payload = getattr(resp, "content", None)
    if payload is None:
        payload = resp.text.encode("utf-8")
    if len(payload) > max_bytes:
        return None
    return bytes(payload)


def _is_unsafe_member_name(name: str) -> bool:
    # zip-slip guard, checked BEFORE any read.
    return ".." in name or name.startswith("/")


def _read_relevant_members_safely(
    archive_bytes: bytes, *, max_member_bytes: int
) -> dict[str, bytes] | None:
    """Reads only the members xbrl.extract_facts can use (.html or instance.xbrl),
    rejecting zip-slip names and refusing any member whose declared file_size exceeds
    max_member_bytes BEFORE reading it (zip-bomb guard, T-03-48). Returns None if the
    archive itself cannot be opened as a zip."""
    try:
        archive = zipfile.ZipFile(io.BytesIO(archive_bytes))
    except zipfile.BadZipFile:
        return None
    members: dict[str, bytes] = {}
    for info in archive.infolist():
        name = info.filename
        if _is_unsafe_member_name(name):
            continue
        lowered = name.lower()
        if not (lowered.endswith(".html") or lowered.endswith(".xbrl")):
            continue
        if info.file_size > max_member_bytes:
            continue
        members[name] = archive.read(info)
    return members


# 999.1 / D-04(b). Context selection. The pre-999.1 loop was last-write-wins over every
# context a tag appears in, which stored the PRIOR period for every item (measured: BBCA
# interest_income held PriorYearDuration 94,796,454,000,000 instead of CurrentYearDuration
# 98,912,652,000,000) and, for CBDK revenue, a nil-valued dimensional member context
# (PriorYearDuration_2618000_ExportRevenueMember). Every ratio this phase computes would
# have been silently one period stale.
#
# The IDX/Fujitsu generator emits exactly seven undimensioned context ids across both real
# fixtures; every member-scoped context contains an underscore. Instant contexts carry
# balance-sheet and filed-ratio facts; duration contexts carry income-statement and
# cash-flow facts. `FinancialItem.statement` therefore IS the instant/stock vs
# duration/flow selector -- which is also what keeps the credit-cost numerator on the P&L
# provisioning CHARGE rather than the balance-sheet allowance STOCK (999.1-RESEARCH.md
# Pitfall 2), because the same @name can appear in both context kinds.
CURRENT_INSTANT_CONTEXT = "CurrentYearInstant"
CURRENT_DURATION_CONTEXT = "CurrentYearDuration"
PRIOR_INSTANT_CONTEXTS: tuple[str, ...] = ("PriorEndYearInstant", "PriorYearInstant")
PRIOR_DURATION_CONTEXTS: tuple[str, ...] = ("PriorYearDuration", "PriorEndYearDuration")

# BS and RATIO facts are instants; IS and CF facts are durations.
_INSTANT_STATEMENTS: frozenset[str] = frozenset({"BS", "RATIO"})


def _context_preferences(statement: str) -> tuple[str, tuple[str, ...]]:
    """Return (current_context_id, prior_context_ids_in_priority_order) for a statement."""
    if statement in _INSTANT_STATEMENTS:
        return CURRENT_INSTANT_CONTEXT, PRIOR_INSTANT_CONTEXTS
    return CURRENT_DURATION_CONTEXT, PRIOR_DURATION_CONTEXTS


def _is_dimensional(context_ref: str | None) -> bool:
    """Member-scoped contexts carry an underscore-suffixed dimension segment, e.g.
    'CurrentYearInstant_4621100_RupiahMember_ThirdPartiesMember'. Only the bare context
    id is a consolidated, whole-entity figure."""
    return context_ref is None or "_" in context_ref


def _extract_and_upsert(
    conn: psycopg.Connection[Any],
    archive_bytes: bytes,
    *,
    ticker: str,
    year: int,
    periode: str,
    as_of: dt.date,
) -> tuple[RunStatus, str | None, int]:
    """999.1. The post-download half of the pipeline: safe member extraction ->
    xbrl.extract_facts -> context-aware fact->item mapping -> upsert. Shared by
    `run_for_filing` (network path) and `reextract_from_cache` (cache-only replay path,
    999.1) so the two cannot drift apart. Returns (status, reason, rows_written)."""
    members = _read_relevant_members_safely(archive_bytes, max_member_bytes=MAX_MEMBER_BYTES)
    if members is None or not members:
        return "STALE", "zip_read_failed_or_no_relevant_members", 0

    try:
        extract_result = extract_facts(members)
    except UnknownXbrlFormat as exc:
        return "PARTIAL", f"unknown_xbrl_format: {exc}", 0

    item_set = items_for_ticker(ticker)
    by_xbrl_name = {item.xbrl_name: item for item in item_set}
    expected_statements = {item.statement for item in item_set}
    period = period_label(year, periode)

    grouped: dict[str, dict[str, dict[str, object]]] = {s: {} for s in _STATEMENTS}
    unmapped_names: set[str] = set()

    # Pass 1 -- index the undimensioned facts, and record which mapped tags were seen
    # at all (a tag seen ONLY in dimensional contexts still counts as seen, so it
    # renders as an explicit null entry rather than vanishing from the payload).
    by_context: dict[tuple[str, str], XbrlFact] = {}
    seen_names: set[str] = set()
    for fact in extract_result.facts:
        if fact.name is None:
            continue
        if by_xbrl_name.get(fact.name) is None:
            unmapped_names.add(fact.name)
            continue
        seen_names.add(fact.name)
        if _is_dimensional(fact.context_ref):
            continue
        key = (fact.name, cast("str", fact.context_ref))
        # First occurrence wins within a single context id -- the generator emits one
        # consolidated fact per (tag, context); a repeat is a note-schedule echo.
        by_context.setdefault(key, fact)

    # Pass 2 -- one payload entry per mapped item that appeared in this filing.
    for item in item_set:
        if item.xbrl_name not in seen_names:
            continue
        current_ctx, prior_ctxs = _context_preferences(item.statement)
        current = by_context.get((item.xbrl_name, current_ctx))
        prior: XbrlFact | None = None
        prior_ctx_used: str | None = None
        for candidate_ctx in prior_ctxs:
            prior = by_context.get((item.xbrl_name, candidate_ctx))
            if prior is not None:
                prior_ctx_used = candidate_ctx
                break

        grouped[item.statement][item.item_key] = {
            "value": None if current is None or current.value is None else str(current.value),
            "context_ref": current_ctx if current is not None else None,
            "prior_value": None if prior is None or prior.value is None else str(prior.value),
            "prior_context_ref": prior_ctx_used,
            "xbrl_name": item.xbrl_name,
            "scale": None if current is None else current.scale,
            "sign": None if current is None else current.sign,
            "raw_text": None if current is None else current.raw_text,
        }

    unmapped_sorted = sorted(unmapped_names)
    if len(unmapped_sorted) > UNMAPPED_TAGS_CAP:
        unmapped_payload: list[str] = [
            *unmapped_sorted[:UNMAPPED_TAGS_CAP],
            "...(truncated)",
        ]
    else:
        unmapped_payload = unmapped_sorted

    empty_expected = sorted(s for s in expected_statements if not grouped[s])

    rows: list[dict[str, object]] = []
    for statement in _STATEMENTS:
        payload = grouped[statement]
        if not payload:
            continue
        rows.append(
            {
                "ticker": ticker,
                "period": period,
                "statement": statement,
                "payload": Jsonb(payload),
                "xbrl_format": extract_result.xbrl_format,
                "unmapped_tags": Jsonb(unmapped_payload),
                "filed_at": as_of,
                "source": SOURCE,
                "as_of": as_of,
            }
        )

    if not rows:
        reason = f"no_items_matched:{','.join(empty_expected) or '*'}"
        return "PARTIAL", reason, 0

    written = db.upsert_many(
        conn,
        table="financials",
        columns=FINANCIALS_COLUMNS,
        conflict_key=("ticker", "period", "statement"),
        rows=rows,
    )

    if empty_expected:
        reason = f"no_items_matched:{','.join(empty_expected)}"
        return "PARTIAL", reason, written

    return "OK", None, written


def run_for_filing(
    conn: psycopg.Connection[Any],
    fetcher: Fetcher,
    *,
    ticker: str,
    year: int,
    periode: str,
    as_of: dt.date,
    raw_dir: Path,
    force: bool = False,
) -> RunOutcome:
    run_key = f"{ticker}:{year}:{periode}"

    with run_log.run(conn, source=ETL_SOURCE, run_key=run_key, skip_if_done=not force) as handle:
        if handle.skipped:
            return RunOutcome(
                ticker=ticker, year=year, periode=periode, status="OK", reason="skipped"
            )

        index_result = fetch_filing_index(fetcher, ticker=ticker, year=year, periode=periode)
        if not isinstance(index_result, Ok):
            handle.mark_stale(index_result.reason)
            return RunOutcome(
                ticker=ticker,
                year=year,
                periode=periode,
                status="STALE",
                reason=index_result.reason,
            )

        attachment_path = pick_xbrl_attachment(index_result.data)
        if attachment_path is None:
            handle.status = "PARTIAL"
            handle.detail = {"reason": "no_xbrl_attachment"}
            return RunOutcome(
                ticker=ticker,
                year=year,
                periode=periode,
                status="PARTIAL",
                reason="no_xbrl_attachment",
            )

        pace(sleep=SLEEP)
        archive_bytes = _download_archive(
            fetcher,
            attachment_path,
            referer_page=FINANCIAL_REPORT_REFERER,
            max_bytes=MAX_ARCHIVE_BYTES,
        )
        if archive_bytes is None:
            handle.mark_stale("archive_download_failed_or_oversized")
            return RunOutcome(
                ticker=ticker,
                year=year,
                periode=periode,
                status="STALE",
                reason="archive_download_failed_or_oversized",
            )

        raw_dir.mkdir(parents=True, exist_ok=True)
        (raw_dir / f"{ticker}_{year}_{periode}.zip").write_bytes(archive_bytes)

        status, reason, written = _extract_and_upsert(
            conn, archive_bytes, ticker=ticker, year=year, periode=periode, as_of=as_of
        )
        handle.rows_written = written
        if status != "OK":
            handle.status = status
            handle.detail = {"reason": reason} if reason is not None else None
            return RunOutcome(
                ticker=ticker,
                year=year,
                periode=periode,
                status=status,
                reason=reason,
                rows_written=written,
            )

        return RunOutcome(
            ticker=ticker, year=year, periode=periode, status="OK", rows_written=written
        )


def reextract_from_cache(
    conn: psycopg.Connection[Any],
    *,
    ticker: str,
    year: int,
    periode: str,
    as_of: dt.date,
    raw_dir: Path,
) -> RunOutcome:
    """999.1. Replay the fact->item mapping over an archive already cached in `raw_dir`,
    with NO network access at all -- no Fetcher, no IDX request, no `etl_run_log` gate.

    Exists because 999.1's context-selection fix changes what every existing
    `financials.payload` MEANS, and re-deriving that from cached bytes must not cost 176
    paced requests against a Cloudflare-gated origin (CLAUDE.md, engine/ingest/idx_fetch.py).

    Returns status 'PARTIAL' with reason 'no_cached_archive' when the zip is absent -- the
    caller decides whether to fall back to `run_for_filing`; this function never fetches.
    """
    path = raw_dir / f"{ticker}_{year}_{periode}.zip"
    if not path.exists():
        return RunOutcome(
            ticker=ticker,
            year=year,
            periode=periode,
            status="PARTIAL",
            reason="no_cached_archive",
        )
    if path.stat().st_size > MAX_ARCHIVE_BYTES:
        return RunOutcome(
            ticker=ticker,
            year=year,
            periode=periode,
            status="STALE",
            reason="cached_archive_oversized",
        )

    status, reason, written = _extract_and_upsert(
        conn, path.read_bytes(), ticker=ticker, year=year, periode=periode, as_of=as_of
    )
    return RunOutcome(
        ticker=ticker,
        year=year,
        periode=periode,
        status=status,
        reason=reason,
        rows_written=written,
    )


def backfill(
    conn: psycopg.Connection[Any],
    fetcher: Fetcher,
    *,
    tickers: Sequence[str],
    years: Sequence[int],
    periodes: Sequence[str] = PERIODES,
    as_of: dt.date,
    raw_dir: Path,
    sleep: Callable[[float], None] | None = None,
    force: bool = False,
) -> list[RunOutcome]:
    """Cross-product walk, paced with idx_fetch.pace() between filings."""
    sleep_fn = sleep if sleep is not None else SLEEP
    outcomes: list[RunOutcome] = []
    for ticker in tickers:
        for year in years:
            for periode in periodes:
                outcomes.append(
                    run_for_filing(
                        conn,
                        fetcher,
                        ticker=ticker,
                        year=year,
                        periode=periode,
                        as_of=as_of,
                        raw_dir=raw_dir,
                        force=force,
                    )
                )
                pace(sleep=sleep_fn)
    return outcomes


def _default_fetcher_factory(settings: Settings) -> Fetcher:
    return CurlCffiFetcher(base_url=settings.base_url)


# Module-level seams the test suite monkeypatches -- no network access and no real
# wall-clock sleep offline.
FETCHER_FACTORY: Callable[[Settings], Fetcher] = _default_fetcher_factory
SLEEP: Callable[[float], None] = time.sleep


def _parse_csv(value: str) -> list[str]:
    return [item.strip() for item in value.split(",") if item.strip()]


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="python -m engine.etl.financials")
    parser.add_argument("--tickers", required=True, help="comma-separated, e.g. BBCA,CBDK")
    parser.add_argument("--years", required=True, help="comma-separated, e.g. 2024,2025")
    parser.add_argument(
        "--periodes", default=",".join(PERIODES), help="comma-separated, e.g. audit,tw1,tw2,tw3"
    )
    parser.add_argument("--force", action="store_true", help="re-run even if already OK")
    parser.add_argument(
        "--from-cache",
        action="store_true",
        help=(
            "re-extract from archives already cached in IDX_RAW_DATA_DIR; "
            "makes zero network requests"
        ),
    )
    args = parser.parse_args(argv)

    tickers = [t.upper() for t in _parse_csv(args.tickers)]
    years = [int(y) for y in _parse_csv(args.years)]
    periodes = _parse_csv(args.periodes)

    settings = get_settings()
    as_of = dt.date.today()

    with db.connect() as conn:
        if args.from_cache:
            # 999.1: cache-only replay -- do not construct a Fetcher at all, because
            # `_default_fetcher_factory` performs an IDX session warm-up request and this
            # path must make zero network requests.
            outcomes = [
                reextract_from_cache(
                    conn,
                    ticker=ticker,
                    year=year,
                    periode=periode,
                    as_of=as_of,
                    raw_dir=settings.raw_data_dir,
                )
                for ticker in tickers
                for year in years
                for periode in periodes
            ]
        else:
            fetcher = FETCHER_FACTORY(settings)
            outcomes = backfill(
                conn,
                fetcher,
                tickers=tickers,
                years=years,
                periodes=periodes,
                as_of=as_of,
                raw_dir=settings.raw_data_dir,
                force=args.force,
            )

    for outcome in outcomes:
        print(outcome)

    return 1 if any(o.status == "FAILED" for o in outcomes) else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
