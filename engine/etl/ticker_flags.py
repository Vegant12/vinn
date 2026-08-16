"""engine/etl/ticker_flags.py -- DATA-09/10/11: daily ticker flag history.

`decode_remarks()` is NOT used to populate this table -- Spike 2 cross-validation FAILED
(0-3 of 12 tickers agreed, and the official notasi khusus page turned out to be a JS-rendered
SPA whose table never lands in the raw HTML `curl_cffi` fetches; see
`.planning/phases/02-idx-access-host-foundation/02-SPIKE-2-RECORD.md`). The settled sources are
board membership (`GetSecuritiesStock.ListingBoard` via `remarks.flags_from_listing_board`) and
the announcement feed (`engine/etl/announcements.py`'s `announcements` table), filtered on
UMA/suspension/notation categories.

The auto-rejection regime and limit-hit label (DATA-11) are stamped only when the applicable
regime is operator-confirmed (`engine/etl/auto_rejection.py`); an unconfirmed or unknown regime
stores NULL and records why, never a guess.
"""
from __future__ import annotations

import argparse
import datetime as dt
import re
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any, cast

import psycopg

from engine.config import Settings, get_settings
from engine.etl import auto_rejection, db, run_log
from engine.etl.announcements import JAKARTA_TZ
from engine.etl.auto_rejection import Regime, RegimeUnknownError
from engine.etl.idx_sources import (
    fetch_securities_stock,
    fetch_stock_summary,
    rows_for_tickers,
    summary_records,
)
from engine.etl.run_log import RunStatus
from engine.ingest.idx_fetch import CurlCffiFetcher, Fetcher, pace
from engine.ingest.remarks import FULL_CALL_AUCTION_FLAG, flags_from_listing_board
from engine.ingest.result import StaleData
from engine.schema.tracked_universe import load_tracked_universe

ETL_SOURCE = "ticker_flags"  # etl_run_log.source
SOURCE = "IDX_BOARD+ANNOUNCEMENTS"

FLAG_COLUMNS = (
    "ticker",
    "ts",
    "uma",
    "suspended",
    "special_notation",
    "full_call_auction",
    "listing_board",
    "auto_rejection_regime",
    "limit_hit",
    "source",
    "as_of",
)

# Announcement-title / category matchers. Indonesian first, English second -- the feed serves
# both. Plain lowercase substring containment against a fixed tuple of literals, never regex
# over untrusted text -- no backtracking surface (threat T-03-29).
UMA_PATTERNS = ("unusual market activity", "uma")
SUSPENSION_PATTERNS = (
    "penghentian sementara perdagangan",
    "suspensi",
    "suspension",
    "trading halt",
    "trading suspension",
)
UNSUSPENSION_PATTERNS = (
    "pembukaan kembali perdagangan",
    "pencabutan penghentian sementara",
    "resumption of trading",
)
NOTATION_PATTERNS = ("notasi khusus", "special notation")

# Best-effort notation-code extraction: look for a "notasi khusus:"/"special notation:" header
# followed by a comma/whitespace-separated list of single uppercase letters. The feed's title
# format for notation codes is not documented (Spike 2 could not confirm even which letters are
# valid) -- this regex only isolates the text AFTER the header; individual tokens are then
# validated one at a time in `_extract_notation_codes`, never assumed.
_NOTATION_HEADER_RE = re.compile(
    r"(?:notasi khusus|special notation)\s*[:\-]?\s*(.*)", re.IGNORECASE
)
_CODE_TOKEN_RE = re.compile(r"^[A-Z]$")


def _matches(text: str | None, patterns: Sequence[str]) -> bool:
    if not text:
        return False
    lowered = text.lower()
    return any(pattern in lowered for pattern in patterns)


def _wib_date(published_at: object) -> object:
    """`published_at` from the real `announcements` table is UTC-aware (announcements.py
    converts every timestamp via `.astimezone(dt.UTC)`); this returns the WIB calendar date
    a human would recognize the announcement as belonging to. A naive `datetime` (as used by
    this module's offline unit tests, which aren't asserting anything about real timezone
    conversion) is returned as-is via `.date()` rather than assumed to be in the host
    machine's local timezone -- `.astimezone()` on a naive value is non-deterministic across
    hosts and would make tests flaky."""
    if isinstance(published_at, dt.datetime) and published_at.tzinfo is not None:
        return published_at.astimezone(JAKARTA_TZ).date()
    if hasattr(published_at, "date"):
        return published_at.date()
    return published_at


def _extract_notation_codes(title: str) -> tuple[frozenset[str], tuple[str, ...]]:
    """Best-effort extraction of individual notation-code letters from a notasi-khusus
    announcement title. Returns `(codes, unparsed_tokens)`. A title with no recognizable header
    produces `(frozenset(), ())` -- callers must not read that as "this announcement carried
    zero codes", only as "no codes were extracted from this particular title"."""
    match = _NOTATION_HEADER_RE.search(title)
    if match is None:
        return frozenset(), ()

    remainder = match.group(1)
    tokens = [tok.strip().upper() for tok in re.split(r"[,\s]+", remainder) if tok.strip()]

    codes: set[str] = set()
    unparsed: list[str] = []
    for token in tokens:
        if _CODE_TOKEN_RE.match(token):
            codes.add(token)
        else:
            unparsed.append(token)
    return frozenset(codes), tuple(unparsed)


def _num(value: object) -> Decimal | None:
    """Tolerant numeric coercion, matching engine/etl/ohlcv_flow.py's `_num`: never raises."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, int | float):
        try:
            return Decimal(str(value))
        except InvalidOperation:
            return None
    if isinstance(value, str):
        cleaned = value.replace(",", "").strip()
        if cleaned in ("", "-"):
            return None
        try:
            return Decimal(cleaned)
        except InvalidOperation:
            return None
    return None


@dataclass(frozen=True)
class AnnouncementSignals:
    uma: bool
    suspended: bool


def announcement_signals(
    conn: psycopg.Connection[Any], *, ticker: str, day: dt.date
) -> AnnouncementSignals:
    """Parameterized SELECT over `announcements` for this ticker up to and including `day`.
    UMA is a same-day event flag. Suspension is STATEFUL: a suspension announcement sets the
    flag until a matching resumption announcement clears it, so `suspended` reflects the state
    in force on `day`, not merely "an announcement happened today"."""
    rows = conn.execute(
        "SELECT published_at, title, category FROM announcements "
        "WHERE ticker = %(ticker)s AND published_at::date <= %(day)s "
        "ORDER BY published_at ASC",
        {"ticker": ticker, "day": day},
    ).fetchall()

    uma = False
    suspended = False
    for published_at, title, category in rows:
        # `day` is a WIB trading date from the trading_days oracle -- comparing it against a
        # bare `.date()` on `published_at`'s UTC value would misattribute any announcement
        # published 00:00-06:59 WIB to the PRECEDING UTC calendar date, silently dropping
        # same-day UMA flags for early-morning disclosures. See `_wib_date`.
        published_date = _wib_date(published_at)
        text = f"{title or ''} {category or ''}"
        if published_date == day and _matches(text, UMA_PATTERNS):
            uma = True
        # UNSUSPENSION checked FIRST: IDX's real resumption title ("Pencabutan Penghentian
        # Sementara Perdagangan...") literally contains SUSPENSION_PATTERNS' "penghentian
        # sementara perdagangan" as a substring. Checking suspension first would classify
        # every resumption announcement as a new suspension and never clear the flag.
        if _matches(text, UNSUSPENSION_PATTERNS):
            suspended = False
        elif _matches(text, SUSPENSION_PATTERNS):
            suspended = True

    return AnnouncementSignals(uma=uma, suspended=suspended)


def special_notation_codes(
    conn: psycopg.Connection[Any], *, ticker: str, day: dt.date
) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """DATA-10: returns `(codes, unparsed)` -- `codes` is a sorted, de-duplicated tuple of
    individual notation-code letters extracted from matching notasi-khusus announcements'
    titles up to and including `day`; `codes` is stored as a Postgres `TEXT[]`, never a single
    concatenated string. `unparsed` collects anything this extractor could not confidently
    parse (the `remarks.RemarksDecode.unmapped` discipline) -- the caller folds this into the
    run_log detail as `unparsed_notation` rather than silently dropping it, because a
    silently-dropped flag is exactly the failure mode DATA-09/DATA-10 and T_FLAG cannot
    tolerate."""
    rows = conn.execute(
        "SELECT title, category FROM announcements "
        "WHERE ticker = %(ticker)s AND published_at::date <= %(day)s",
        {"ticker": ticker, "day": day},
    ).fetchall()

    codes: set[str] = set()
    unparsed: list[str] = []
    for title, category in rows:
        text = f"{title or ''} {category or ''}"
        if not _matches(text, NOTATION_PATTERNS):
            continue
        extracted_codes, extracted_unparsed = _extract_notation_codes(title or "")
        codes.update(extracted_codes)
        unparsed.extend(extracted_unparsed)

    return tuple(sorted(codes)), tuple(unparsed)


def to_flags_row(
    *,
    ticker: str,
    ts: dt.date,
    summary_record: Mapping[str, object] | None,
    listing_board: str | None,
    signals: AnnouncementSignals,
    notation_codes: Sequence[str],
    regime: Regime | None,
    as_of: dt.date,
) -> tuple[dict[str, object], dict[str, object]]:
    """Build one `ticker_flags` insert row plus a diagnostics dict for the caller to fold into
    the run_log detail (keys: `regime_unconfirmed`, present only when relevant).

    `full_call_auction = FULL_CALL_AUCTION_FLAG in flags_from_listing_board(listing_board)`.
    `auto_rejection_regime = regime.id`, but ONLY when `regime.confirmed` is True; when the
    regime is unconfirmed (or unknown for this date), NULL is stored and the diagnostics dict
    records `regime_unconfirmed` rather than stamping a value the operator has not verified.
    `limit_hit` is stored as NULL (not `'NONE'`) whenever `auto_rejection_regime` is NULL --
    `classify_limit_hit` is only ever called against a confirmed regime.
    """
    board_flags = flags_from_listing_board(listing_board)
    full_call_auction = FULL_CALL_AUCTION_FLAG in board_flags

    diagnostics: dict[str, object] = {}
    auto_rejection_regime: str | None = None
    limit_hit: str | None = None

    if regime is None:
        diagnostics["regime_unknown"] = True
    elif not regime.confirmed:
        diagnostics["regime_unconfirmed"] = regime.id
    else:
        auto_rejection_regime = regime.id
        prev_close = _num(summary_record.get("Previous")) if summary_record else None
        close = _num(summary_record.get("Close")) if summary_record else None
        limit_hit = auto_rejection.classify_limit_hit(prev_close, close, regime)

    row: dict[str, object] = {
        "ticker": ticker,
        "ts": ts,
        "uma": signals.uma,
        "suspended": signals.suspended,
        "special_notation": list(notation_codes),
        "full_call_auction": full_call_auction,
        "listing_board": listing_board,
        "auto_rejection_regime": auto_rejection_regime,
        "limit_hit": limit_hit,
        "source": SOURCE,
        "as_of": as_of,
    }
    return row, diagnostics


@dataclass(frozen=True)
class RunOutcome:
    day: dt.date
    status: str  # 'OK' | 'PARTIAL' | 'STALE' | 'SKIPPED'
    rows: int
    missing: tuple[str, ...]
    reason: str | None


def _board_map(records: Sequence[Mapping[str, object]]) -> dict[str, str | None]:
    result: dict[str, str | None] = {}
    for record in records:
        code = record.get("Code")
        if isinstance(code, str) and code.strip():
            normalized = code.strip().upper()
            board = record.get("ListingBoard")
            result[normalized] = board if isinstance(board, str) else None
    return result


def run_for_date(
    conn: psycopg.Connection[Any],
    fetcher: Fetcher,
    day: dt.date,
    *,
    tickers: Sequence[str],
    as_of: dt.date,
    regimes: tuple[Regime, ...] | None = None,
    force: bool = False,
) -> RunOutcome:
    """One trading date, DATA-17-gated by `etl_run_log(source='ticker_flags', run_key=day)`.

    - Already OK and not force: zero fetches, `status='SKIPPED'`.
    - `GetSecuritiesStock` (board membership -- the DATA-09 primary flag source) degraded:
      zero upserts, `status='STALE'`, never raises.
    - `GetStockSummary` degraded: flags still write (board + announcements are independent of
      it), but `limit_hit`/`auto_rejection_regime` cannot be computed for that day and the
      run detail records `summary_stale`.
    - Otherwise: upsert one row per tracked ticker; `status='OK'` when every tracked ticker was
      present on the board feed, `'PARTIAL'` otherwise, with missing codes recorded in the
      run_log detail.
    """
    run_key = day.isoformat()
    with run_log.run(conn, source=ETL_SOURCE, run_key=run_key, skip_if_done=not force) as handle:
        if handle.skipped:
            return RunOutcome(day=day, status="SKIPPED", rows=0, missing=(), reason=None)

        board_result = fetch_securities_stock(fetcher)
        if isinstance(board_result, StaleData):
            handle.mark_stale(board_result.reason)
            return RunOutcome(
                day=day, status="STALE", rows=0, missing=(), reason=board_result.reason
            )
        board_map = _board_map(summary_records(board_result.data))

        summary_result = fetch_stock_summary(fetcher, day)
        summary_stale_reason: str | None = None
        summary_map: dict[str, dict[str, object]] = {}
        if isinstance(summary_result, StaleData):
            summary_stale_reason = summary_result.reason
        else:
            summary_map = rows_for_tickers(summary_records(summary_result.data), tickers)

        resolved_regimes = regimes if regimes is not None else auto_rejection.load_regimes()
        try:
            regime: Regime | None = auto_rejection.regime_for_date(resolved_regimes, day)
        except RegimeUnknownError:
            regime = None

        rows: list[dict[str, object]] = []
        missing: list[str] = []
        regime_unconfirmed: dict[str, str] = {}
        unparsed_notation: dict[str, list[str]] = {}

        for ticker in tickers:
            normalized = ticker.strip().upper()
            listing_board = board_map.get(normalized)
            if normalized not in board_map:
                missing.append(normalized)

            signals = announcement_signals(conn, ticker=normalized, day=day)
            codes, unparsed = special_notation_codes(conn, ticker=normalized, day=day)
            if unparsed:
                unparsed_notation[normalized] = list(unparsed)

            row, diagnostics = to_flags_row(
                ticker=normalized,
                ts=day,
                summary_record=summary_map.get(normalized),
                listing_board=listing_board,
                signals=signals,
                notation_codes=codes,
                regime=regime,
                as_of=as_of,
            )
            rows.append(row)
            if "regime_unconfirmed" in diagnostics:
                regime_unconfirmed[normalized] = cast(str, diagnostics["regime_unconfirmed"])

        written = db.upsert_many(
            conn,
            table="ticker_flags",
            columns=list(FLAG_COLUMNS),
            conflict_key=("ticker", "ts"),
            rows=rows,
        )

        detail: dict[str, object] = {}
        if summary_stale_reason:
            detail["summary_stale"] = summary_stale_reason
        if regime is None:
            detail["regime_unknown"] = True
        if regime_unconfirmed:
            detail["regime_unconfirmed"] = regime_unconfirmed
        if unparsed_notation:
            detail["unparsed_notation"] = unparsed_notation
        if missing:
            detail["missing_board"] = missing

        status: RunStatus = "PARTIAL" if (missing or summary_stale_reason) else "OK"
        handle.status = status
        handle.rows_written = written
        handle.detail = detail or None

        return RunOutcome(
            day=day,
            status=status,
            rows=written,
            missing=tuple(missing),
            reason=summary_stale_reason,
        )


def backfill(
    conn: psycopg.Connection[Any],
    fetcher: Fetcher,
    *,
    start: dt.date,
    end: dt.date,
    tickers: Sequence[str],
    as_of: dt.date,
    sleep: Callable[[float], None] | None = None,
    force: bool = False,
) -> list[RunOutcome]:
    """Walk dates from `end` backwards to `start` inclusive, pacing between FETCHED dates only
    -- a SKIPPED date costs no request and no sleep. Loads the regime table once per call
    rather than once per date."""
    dates: list[dt.date] = []
    current = end
    while current >= start:
        dates.append(current)
        current -= dt.timedelta(days=1)

    resolved_sleep = sleep if sleep is not None else SLEEP
    regimes = auto_rejection.load_regimes()
    outcomes: list[RunOutcome] = []
    last_index = len(dates) - 1
    for index, day in enumerate(dates):
        outcome = run_for_date(
            conn, fetcher, day, tickers=tickers, as_of=as_of, regimes=regimes, force=force
        )
        outcomes.append(outcome)
        if outcome.status != "SKIPPED" and index < last_index:
            pace(sleep=resolved_sleep)
    return outcomes


def _default_fetcher_factory(settings: Settings) -> Fetcher:
    return CurlCffiFetcher(base_url=settings.base_url)


# Module-level seams the test suite monkeypatches -- no network access and no real wall-clock
# sleep offline.
FETCHER_FACTORY: Callable[[Settings], Fetcher] = _default_fetcher_factory
SLEEP: Callable[[float], None] = time.sleep


def _tally(outcomes: Sequence[RunOutcome]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for outcome in outcomes:
        counts[outcome.status] = counts.get(outcome.status, 0) + 1
    return counts


def _print_outcomes(outcomes: Sequence[RunOutcome]) -> None:
    for outcome in outcomes:
        print(
            f"{outcome.day.isoformat()} {outcome.status} rows={outcome.rows} "
            f"missing={list(outcome.missing)}"
        )
    print(f"TALLY: {_tally(outcomes)}")


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m engine.etl.ticker_flags",
        description=(
            "DATA-09/10/11: daily ticker_flags ingestion from board membership, "
            "announcements, and the auto-rejection regime table."
        ),
    )
    parser.add_argument("--start", type=str, default=None, help="YYYY-MM-DD, default: --end")
    parser.add_argument("--end", type=str, default=None, help="YYYY-MM-DD, default: today")
    parser.add_argument(
        "--force", action="store_true", help="re-fetch and re-upsert even if already OK"
    )
    parser.add_argument(
        "--tickers",
        type=str,
        default=None,
        help="comma-separated ticker codes, default: universe/tracked.yml",
    )
    parser.add_argument(
        "--dsn", type=str, default=None, help="Postgres DSN, default: IDX_POSTGRES_DSN"
    )
    args = parser.parse_args(argv[1:])

    end = dt.date.fromisoformat(args.end) if args.end else dt.date.today()
    start = dt.date.fromisoformat(args.start) if args.start else end

    tickers: tuple[str, ...]
    if args.tickers:
        tickers = tuple(t.strip().upper() for t in args.tickers.split(","))
    else:
        tickers = load_tracked_universe().codes()

    settings = get_settings()
    fetcher = FETCHER_FACTORY(settings)
    with db.connect(args.dsn) as conn:
        outcomes = backfill(
            conn,
            fetcher,
            start=start,
            end=end,
            tickers=tickers,
            as_of=end,
            sleep=SLEEP,
            force=args.force,
        )
    _print_outcomes(outcomes)
    return 1 if any(outcome.status == "FAILED" for outcome in outcomes) else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
