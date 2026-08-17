"""engine/etl/corporate_actions.py -- D-06/D-07/D-08. yfinance actions + announcement
cross-check + CA-ratio manual-entry handoff.

Two empirical facts this design rests on:

1. yfinance is CORRECT for splits and dividends and BLIND to rights issues (HMETD).
   Confirmed, not suspected (CLAUDE.md 3.3): BBRI's September 2021 rights issue shows zero
   yfinance corporate actions and a `Close/Adj Close` ratio flat at 1.4057 straight through
   the ex-date -- no theoretical-ex-rights-price adjustment was applied at all.

2. The IDX announcement feed (`engine.etl.announcements`) retains nothing before
   `RETENTION_FLOOR` (~2023-07-01). That boundary is a property of the feed, not of market
   history, and this module's cross-check therefore CANNOT catch a pre-retention rights issue
   BY CONSTRUCTION -- not by parser failure. Those actions are manual-entry-only
   (scripts/manual_ca_entry.py); this plan's Task 3 is the explicit blocking operator
   checkpoint for entering the ones the project needs (BBRI's 2021 HMETD first among them).

A ratio the automated path cannot resolve with confidence -- an unmatched rights-shaped
announcement whose attachment text does not `ca_ratio.resolve()`, or a yfinance split factor
that is not a clean small rational -- is queued to `PENDING_MANUAL_PATH` with full evidence and
NEVER guessed. A wrong ratio silently corrupts every adjusted price series downstream while
computing without error, which is strictly worse than asking the operator one more question.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from typing import Any, cast

import pandas as pd
import psycopg
import psycopg.rows
from psycopg.types.json import Jsonb

from engine.config import Settings, get_settings
from engine.etl import db, run_log
from engine.etl.announcements import RETENTION_FLOOR as RETENTION_FLOOR
from engine.etl.run_log import RunStatus
from engine.ingest.ca_ratio import RatioCandidate, extract_pdf_text, find_ratio_candidates, resolve
from engine.ingest.idx_fetch import REQUEST_TIMEOUT, CurlCffiFetcher, Fetcher, pace
from engine.schema.corporate_action import MAX_RATIO_SIDE, CorporateAction, CorporateActionAdapter
from engine.schema.tracked_universe import load_tracked_universe

ETL_SOURCE = "corporate_actions"
SOURCE_YF = "YFINANCE"
SOURCE_ANN = "IDX_ANNOUNCEMENT"
CA_COLUMNS = (
    "id",
    "ticker",
    "action_type",
    "cum_date",
    "ex_date",
    "record_date",
    "payment_date",
    "ratio_old_shares",
    "ratio_new_shares",
    "cash_amount",
    # Phase 4 / DATA-07: RIGHTS-only. Added here (not just to the Pydantic model) so it
    # actually reaches Postgres -- see import_manual_ledger's docstring for why this column
    # was silently dropped between validation and storage before this plan.
    "subscription_price",
    "ratio_confidence",
    "evidence",
    "raw",
    "source",
    "as_of",
)

RIGHTS_MARKERS = (
    "hmetd",
    "pmhmetd",
    "hak memesan efek terlebih dahulu",
    "rights issue",
    "penambahan modal dengan memberikan hak memesan efek",
)
# PMTHMETD ("Penambahan Modal TANPA Hak Memesan Efek Terlebih Dahulu") is a capital raise
# WITHOUT pre-emptive rights -- the OPPOSITE event from a rights issue -- but "hmetd" is a
# literal substring of "pmthmetd", so RIGHTS_MARKERS alone false-positives on it. Live-verified
# 2026-08-14 in scripts/capture_phase3_fixtures.py (commit 609bf82), which added this same
# exclusion to its own keyword matcher; engine/etl/corporate_actions.py never inherited it
# until an independent code review caught the gap on 2026-08-16.
RIGHTS_EXCLUDE_MARKERS = ("tanpa hmetd", "tanpa hak memesan", "pmthmetd")
MATCH_WINDOW_DAYS = 30
MAX_SPLIT_DENOMINATOR = 100  # split factors are resolved as Fraction(...).limit_denominator
SPLIT_ROUND_TRIP_TOLERANCE = 1e-9  # a "clean" ratio round-trips to (near-)exactly this factor
MAX_ATTACHMENT_BYTES = 25 * 1024 * 1024

# A share-count-changing yfinance action type is the only thing that can plausibly "cover" a
# rights-shaped announcement -- a coincidental DIVIDEND near the same date must never count
# (cross_check's own behaviour contract).
RIGHTS_COMPATIBLE_TYPES = frozenset({"SPLIT", "REVERSE_SPLIT"})

PENDING_MANUAL_PATH = Path("ledger") / "pending_corporate_actions.jsonl"


# ---------------------------------------------------------------------------
# Task 1: yfinance actions and the announcement cross-check
# ---------------------------------------------------------------------------


def fetch_actions(ticker: str, *, start: dt.date, end: dt.date) -> pd.DataFrame:
    """yfinance access, matching scripts/lookup_ref_price.py's convention. Not called
    directly -- callers go through the `YF_FETCHER` module seam so tests never touch the
    network. Returns `yf.Ticker(f'{ticker}.JK').actions` (columns ['Dividends',
    'Stock Splits'], DatetimeIndex) sliced to `[start, end]`. yfinance returns an empty frame
    SILENTLY on failure (CLAUDE.md free-tier-limits table) -- this function does not assert;
    `yfinance_actions` below is the caller that must treat an empty frame as a real outcome
    ('empty_frame'), never a crash."""
    import yfinance as yf  # type: ignore[import-untyped]

    frame = cast("pd.DataFrame", yf.Ticker(f"{ticker}.JK").actions)
    if frame.empty:
        return frame
    dates = cast("pd.DatetimeIndex", frame.index).date
    mask = (dates >= start) & (dates <= end)
    return frame.loc[mask]


def _row_date(ts: object) -> dt.date:
    if isinstance(ts, pd.Timestamp):
        return ts.date()
    if isinstance(ts, dt.datetime):
        return ts.date()
    if isinstance(ts, dt.date):
        return ts
    return pd.Timestamp(cast("Any", ts)).date()


def _resolve_split_ratio(factor: float) -> tuple[int, int, str] | None:
    """`Fraction(factor).limit_denominator(MAX_SPLIT_DENOMINATOR)`, rejected unless
    converting back is within `SPLIT_ROUND_TRIP_TOLERANCE` of the original factor -- a factor
    that does not resolve to a clean ratio (e.g. a value with no small-denominator rational
    representation) is never rounded into a fabricated pair; it goes to `needs_manual`."""
    frac = Fraction(factor).limit_denominator(MAX_SPLIT_DENOMINATOR)
    if frac.numerator <= 0 or frac.denominator <= 0:
        return None
    if abs(float(frac) - factor) > SPLIT_ROUND_TRIP_TOLERANCE:
        return None
    if frac.numerator > MAX_RATIO_SIDE or frac.denominator > MAX_RATIO_SIDE:
        return None
    if frac >= 1:
        return frac.denominator, frac.numerator, "SPLIT"
    return frac.denominator, frac.numerator, "REVERSE_SPLIT"


def yfinance_actions(
    frame: pd.DataFrame, *, ticker: str, as_of: dt.date
) -> tuple[list[CorporateAction], list[dict[str, object]], list[str]]:
    """Turns a yfinance actions frame into structured `CorporateAction` records.

    Returns `(actions, needs_manual, notes)`:
      - `actions`: validated SPLIT/REVERSE_SPLIT/DIVIDEND records, `source='YFINANCE'`.
      - `needs_manual`: split-factor rows that did not resolve to a clean ratio -- queued by
        the caller (`run_for_ticker`) to `PENDING_MANUAL_PATH`, never guessed.
      - `notes`: total-failure markers. An empty frame produces `([], [], ['empty_frame'])` --
        never raises, mirrors scripts/lookup_ref_price.py's "never trust a silent empty frame".
    """
    if frame is None or frame.empty:
        return [], [], ["empty_frame"]

    actions: list[CorporateAction] = []
    needs_manual: list[dict[str, object]] = []

    for ts, row in frame.iterrows():
        ex_date = _row_date(ts)

        split_factor = row.get("Stock Splits")
        if split_factor is not None and float(split_factor) != 0.0 and float(split_factor) != 1.0:
            factor = float(split_factor)
            resolved = _resolve_split_ratio(factor)
            if resolved is None:
                needs_manual.append(
                    {
                        "ex_date": ex_date.isoformat(),
                        "factor": factor,
                        "reason": "unresolvable_split_ratio",
                    }
                )
            else:
                old_shares, new_shares, action_type = resolved
                actions.append(
                    CorporateActionAdapter.validate_python(
                        {
                            "schema_version": 1,
                            "ticker": ticker,
                            "action_type": action_type,
                            "ex_date": ex_date,
                            "ratio_old_shares": old_shares,
                            "ratio_new_shares": new_shares,
                            "ratio_confidence": "high",
                            "evidence": f"yfinance Stock Splits={factor}",
                            "source": SOURCE_YF,
                            "as_of": as_of,
                        }
                    )
                )

        dividend = row.get("Dividends")
        if dividend is not None and float(dividend) != 0.0:
            actions.append(
                CorporateActionAdapter.validate_python(
                    {
                        "schema_version": 1,
                        "ticker": ticker,
                        "action_type": "DIVIDEND",
                        "ex_date": ex_date,
                        "cash_amount": Decimal(str(dividend)),
                        "source": SOURCE_YF,
                        "as_of": as_of,
                    }
                )
            )

    return actions, needs_manual, []


def rights_shaped_announcements(
    rows: Sequence[Mapping[str, object]],
) -> list[Mapping[str, object]]:
    """Lowercase substring containment against `RIGHTS_MARKERS` -- NO regex. Matches on the
    announcement's title and category fields. `RIGHTS_EXCLUDE_MARKERS` is checked first: a
    PMTHMETD (capital raise WITHOUT pre-emptive rights) announcement contains "hmetd" as a
    literal substring and must never be classified as rights-shaped."""
    matched: list[Mapping[str, object]] = []
    for row in rows:
        title = str(row.get("title") or "").lower()
        category = str(row.get("category") or "").lower()
        haystack = f"{title} {category}"
        if any(x in haystack for x in RIGHTS_EXCLUDE_MARKERS):
            continue
        if any(marker in haystack for marker in RIGHTS_MARKERS):
            matched.append(row)
    return matched


def _announcement_date(row: Mapping[str, object]) -> dt.date | None:
    published_at = row.get("published_at")
    if isinstance(published_at, dt.datetime):
        return published_at.date()
    if isinstance(published_at, dt.date):
        return published_at
    if isinstance(published_at, str) and published_at:
        try:
            return dt.date.fromisoformat(published_at[:10])
        except ValueError:
            return None
    return None


def cross_check(
    yf_actions: Sequence[CorporateAction],
    announcements: Sequence[Mapping[str, object]],
    *,
    window_days: int = MATCH_WINDOW_DAYS,
) -> list[Mapping[str, object]]:
    """Rights-shaped announcements (filtered via `rights_shaped_announcements`) with no
    yfinance action of a share-count-changing type (SPLIT/REVERSE_SPLIT) within
    `window_days` of the announcement's date are returned as `unmatched`. A DIVIDEND near the
    same date is never treated as covering a rights issue -- matching is by ex-date proximity
    AND action-type compatibility, not proximity alone."""
    candidates = rights_shaped_announcements(announcements)
    compatible = [a for a in yf_actions if a.action_type in RIGHTS_COMPATIBLE_TYPES]

    unmatched: list[Mapping[str, object]] = []
    for row in candidates:
        ann_date = _announcement_date(row)
        if ann_date is None:
            unmatched.append(row)
            continue
        matched = any(abs((a.ex_date - ann_date).days) <= window_days for a in compatible)
        if not matched:
            unmatched.append(row)
    return unmatched


# ---------------------------------------------------------------------------
# Task 2: run_for_ticker -- parse, upsert, and queue what needs a human
# ---------------------------------------------------------------------------


def _action_row(
    action: CorporateAction, *, raw: Mapping[str, object] | None = None
) -> dict[str, object]:
    dumped = action.model_dump()
    row: dict[str, object] = {
        column: dumped.get(column) for column in CA_COLUMNS if column not in ("id", "raw")
    }
    row["id"] = action.action_id()
    row["raw"] = dict(raw) if raw is not None else None
    return row


def _for_db(row: Mapping[str, object]) -> dict[str, object]:
    result = dict(row)
    result["raw"] = Jsonb(row["raw"]) if row.get("raw") is not None else None
    return result


def _upsert_actions(
    conn: psycopg.Connection[Any], rows: Sequence[Mapping[str, object]]
) -> int:
    return db.upsert_many(
        conn,
        table="corporate_actions",
        columns=list(CA_COLUMNS),
        conflict_key=["id"],
        rows=list(rows),
    )


def _fetch_announcements(
    conn: psycopg.Connection[Any], *, ticker: str, start: dt.date, end: dt.date
) -> list[dict[str, object]]:
    with conn.cursor(row_factory=psycopg.rows.dict_row) as cur:
        cur.execute(
            "SELECT id, ticker, published_at, title, url, category, attachments "
            "FROM announcements WHERE ticker = %(ticker)s "
            "AND published_at::date >= %(start)s AND published_at::date <= %(end)s "
            "ORDER BY published_at",
            {"ticker": ticker, "start": start, "end": end},
        )
        return list(cur.fetchall())


def _queue_pending(entry: Mapping[str, object]) -> None:
    """Appends one line to the module-level `PENDING_MANUAL_PATH` seam (read at call time,
    not bound at def time, so tests can monkeypatch the module attribute to a scratch path)."""
    path = PENDING_MANUAL_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(dict(entry), default=str) + "\n")


def _print_manual_entry_required(ticker: str, date: str | None, title: str) -> None:
    print(f"MANUAL ENTRY REQUIRED: {ticker} {date} {title}")
    print(f"  run: uv run python scripts/manual_ca_entry.py --evidence-file {PENDING_MANUAL_PATH}")


def _download_attachment(
    fetcher: Fetcher,
    url: str,
    *,
    raw_dir: Path,
    ann_id: str,
    max_bytes: int = MAX_ATTACHMENT_BYTES,
) -> Path | None:
    """Downloads a disclosure attachment through the fetcher's underlying session -- same
    reach-in pattern as engine/etl/financials.py's `_download_archive` (the `Fetcher`
    protocol itself is JSON/text-shaped only). Refuses before or immediately after reading
    anything oversized. Cached under `raw_dir` (gitignored `var/raw` by default, GOV-02 --
    `.pdf` is a forbidden extension in the repo tree), never committed."""
    session = getattr(fetcher, "_session", None)
    url_fn = getattr(fetcher, "_url", None)
    if session is None or url_fn is None:
        return None
    full_url = url if url.startswith(("http://", "https://")) else url_fn(url)
    try:
        resp = session.get(full_url, headers={}, timeout=REQUEST_TIMEOUT)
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
    raw_dir.mkdir(parents=True, exist_ok=True)
    path = raw_dir / f"ca_{ann_id}.pdf"
    path.write_bytes(bytes(payload))
    return path


def _resolve_rights_announcement(
    row: Mapping[str, object],
    *,
    ticker: str,
    as_of: dt.date,
    raw_dir: Path,
    fetcher: Fetcher,
) -> tuple[CorporateAction | None, bool]:
    """Returns `(action, queued)`. `action` is always `None` and `queued` is always `True` --
    the announcement (with every candidate `find_ratio_candidates` saw, the resolved ratio if
    `ca_ratio.resolve()` was confident, or the explicit fact there were none) is queued to
    `PENDING_MANUAL_PATH` -- never guessed.

    Phase 4 / DATA-07: `CorporateAction` now requires `subscription_price` for every RIGHTS
    row, and `ca_ratio.py` extracts only the share ratio from disclosure text, never a price
    (no narrative or regex pattern for it exists). This function therefore can NEVER produce a
    schema-valid RIGHTS `CorporateAction` on its own, regardless of ratio confidence -- auto-
    writing was removed rather than left to raise `ValidationError` uncaught mid-ETL-run. Every
    rights-shaped announcement this cross-check finds routes to `scripts/manual_ca_entry.py`,
    which prompts for the subscription price alongside the ratio."""
    attachments = row.get("attachments")
    url = attachments[0] if isinstance(attachments, list) and attachments else None
    ann_id = row.get("id")
    title = str(row.get("title") or "")
    ann_date = _announcement_date(row)

    candidates: tuple[RatioCandidate, ...] = ()
    resolved: RatioCandidate | None = None
    if url:
        pdf_path = _download_attachment(fetcher, str(url), raw_dir=raw_dir, ann_id=str(ann_id))
        if pdf_path is not None:
            text = extract_pdf_text(pdf_path)
            candidates = find_ratio_candidates(text)
            resolved = resolve(text)

    entry_date = ann_date.isoformat() if ann_date else None
    entry: dict[str, object] = {
        "ticker": ticker,
        "kind": "rights_announcement",
        "announcement_id": ann_id,
        "title": title,
        "url": url,
        "date": entry_date,
        "resolved_ratio": (
            {
                "old_shares": resolved.old_shares,
                "new_shares": resolved.new_shares,
                "confidence": resolved.confidence,
                "evidence": resolved.evidence,
            }
            if resolved is not None
            else None
        ),
        "candidates": [
            {
                "old_shares": c.old_shares,
                "new_shares": c.new_shares,
                "confidence": c.confidence,
                "evidence": c.evidence,
            }
            for c in candidates
        ],
        "reason": "subscription_price required for RIGHTS but not extractable from disclosure text",
    }
    _queue_pending(entry)
    _print_manual_entry_required(ticker, entry_date, title)
    return None, True


@dataclass(frozen=True)
class RunOutcome:
    ticker: str
    run_key: str
    status: str
    rows_written: int
    yf_actions_written: int = 0
    announcement_actions_written: int = 0
    pending_manual_queued: int = 0
    needs_manual_splits: int = 0
    detail: dict[str, object] | None = field(default=None)
    skipped: bool = False


def run_for_ticker(
    conn: psycopg.Connection[Any],
    fetcher: Fetcher,
    *,
    ticker: str,
    start: dt.date,
    end: dt.date,
    as_of: dt.date,
    raw_dir: Path,
    force: bool = False,
) -> RunOutcome:
    """run_key = '{ticker}:{start}..{end}'. See module docstring for the two empirical facts
    this pipeline rests on. Steps: gate on run_log -> yfinance actions -> upsert -> cross-check
    the announcement feed for rights issues yfinance missed -> resolve or queue each unmatched
    one -> if the window starts before RETENTION_FLOOR, record the gap explicitly and never
    report the run as fully 'OK'."""
    run_key = f"{ticker}:{start.isoformat()}..{end.isoformat()}"

    with run_log.run(conn, source=ETL_SOURCE, run_key=run_key, skip_if_done=not force) as handle:
        if handle.skipped:
            return RunOutcome(
                ticker=ticker, run_key=run_key, status="OK", rows_written=0, skipped=True
            )

        yf_frame = YF_FETCHER(ticker, start=start, end=end)
        yf_actions, split_needs_manual, _notes = yfinance_actions(
            yf_frame, ticker=ticker, as_of=as_of
        )

        yf_rows = [_for_db(_action_row(a)) for a in yf_actions]
        yf_written = _upsert_actions(conn, yf_rows)
        handle.rows_written += yf_written

        pending_queued = 0
        for item in split_needs_manual:
            _queue_pending({"ticker": ticker, "kind": "split_factor", **item})
            _print_manual_entry_required(
                ticker, cast("str | None", item.get("ex_date")), "unresolved yfinance split factor"
            )
            pending_queued += 1

        ann_rows = _fetch_announcements(conn, ticker=ticker, start=start, end=end)
        unmatched = cross_check(yf_actions, ann_rows, window_days=MATCH_WINDOW_DAYS)

        ann_written = 0
        for row in unmatched:
            action, queued = _resolve_rights_announcement(
                row, ticker=ticker, as_of=as_of, raw_dir=raw_dir, fetcher=fetcher
            )
            if action is not None:
                db_row = _for_db(_action_row(action, raw={"announcement_id": row.get("id")}))
                written = _upsert_actions(conn, [db_row])
                ann_written += written
                handle.rows_written += written
            if queued:
                pending_queued += 1

        detail: dict[str, object] = {}
        status: RunStatus = "OK"
        if start < RETENTION_FLOOR:
            detail["pre_retention_window"] = True
            print(
                f"FEED GAP: corporate actions for {ticker} before 2023-07-01 cannot be "
                "detected automatically (GetAnnouncement retains nothing earlier). Enter "
                "known actions with scripts/manual_ca_entry.py -- BBRI's September 2021 "
                "rights issue is the known case."
            )
            status = "PARTIAL"

        handle.status = status
        handle.detail = detail or None

        return RunOutcome(
            ticker=ticker,
            run_key=run_key,
            status=status,
            rows_written=handle.rows_written,
            yf_actions_written=yf_written,
            announcement_actions_written=ann_written,
            pending_manual_queued=pending_queued,
            needs_manual_splits=len(split_needs_manual),
            detail=detail or None,
        )


def backfill(
    conn: psycopg.Connection[Any],
    fetcher: Fetcher,
    *,
    tickers: Sequence[str],
    start: dt.date,
    end: dt.date,
    as_of: dt.date,
    raw_dir: Path,
    sleep: Callable[[float], None] | None = None,
    force: bool = False,
) -> list[RunOutcome]:
    """Walks `tickers`, paced with `idx_fetch.pace()` between them."""
    resolved_sleep = sleep if sleep is not None else SLEEP
    outcomes: list[RunOutcome] = []
    first = True
    for ticker in tickers:
        if not first:
            pace(sleep=resolved_sleep)
        first = False
        outcomes.append(
            run_for_ticker(
                conn,
                fetcher,
                ticker=ticker,
                start=start,
                end=end,
                as_of=as_of,
                raw_dir=raw_dir,
                force=force,
            )
        )
    return outcomes


# ---------------------------------------------------------------------------
# Task 3 (04-03): import the git-authoritative manual ledger into Postgres
# ---------------------------------------------------------------------------

MANUAL_LEDGER_PATH = Path("ledger") / "manual_corporate_actions.jsonl"


def import_manual_ledger(
    conn: psycopg.Connection[Any], *, path: Path | None = None
) -> int:
    """Load the git-authoritative manual corporate-action ledger into `corporate_actions`.

    ledger/manual_corporate_actions.jsonl is where actions no automation can discover live
    (pre-retention rights issues, ratios engine/ingest/ca_ratio.py refused to guess). Until
    Phase 4 nothing imported it, so BBRI's 2021 HMETD and PANI's 2022 HMETD existed in git
    and nowhere the compute plane could see them -- which would have made every adjusted
    price series across both ex-dates silently wrong.

    Idempotent: rows are keyed on CorporateAction.action_id() =
    sha256(ticker|action_type|ex_date|source), so a rerun updates in place rather than
    duplicating. Returns the number of rows submitted.
    """
    resolved_path = path if path is not None else MANUAL_LEDGER_PATH
    if not resolved_path.exists():
        raise FileNotFoundError(f"manual ledger not found: {resolved_path}")

    rows: list[dict[str, object]] = []
    for line_no, line in enumerate(
        resolved_path.read_text(encoding="utf-8").splitlines(), start=1
    ):
        if not line.strip():
            continue
        try:
            action = CorporateActionAdapter.validate_json(line)
        except Exception as exc:
            raise ValueError(
                f"{resolved_path}:{line_no}: invalid manual corporate action -- {exc}"
            ) from exc
        rows.append(_for_db(_action_row(action)))

    return _upsert_actions(conn, rows)


def _default_fetcher_factory(settings: Settings) -> Fetcher:
    return CurlCffiFetcher(base_url=settings.base_url)


# Module-level seams the test suite monkeypatches -- no network access and no real
# wall-clock sleep offline. YF_FETCHER wraps fetch_actions so tests never touch yfinance.
YF_FETCHER: Callable[..., pd.DataFrame] = fetch_actions
FETCHER_FACTORY: Callable[[Settings], Fetcher] = _default_fetcher_factory
SLEEP: Callable[[float], None] = time.sleep


def _parse_csv(value: str) -> list[str]:
    return [item.strip().upper() for item in value.split(",") if item.strip()]


def main(argv: list[str]) -> int:
    """CLI: --tickers ... --start YYYY-MM-DD --end YYYY-MM-DD [--force]. Exit code 0 even
    when manual entries are queued -- a queued human task is a normal outcome, not a job
    failure -- but the pending count is printed as the last line."""
    parser = argparse.ArgumentParser(
        prog="python -m engine.etl.corporate_actions",
        description="D-06/D-07/D-08: yfinance corporate actions + IDX announcement cross-check.",
    )
    parser.add_argument(
        "--tickers", default=None, help="comma-separated, e.g. BBCA,BBRI (default: tracked.yml)"
    )
    parser.add_argument("--start", default=None, help="YYYY-MM-DD")
    parser.add_argument("--end", default=None, help="YYYY-MM-DD")
    parser.add_argument("--force", action="store_true")
    parser.add_argument(
        "--import-manual-ledger",
        action="store_true",
        help=(
            "Load ledger/manual_corporate_actions.jsonl into corporate_actions and exit "
            "(Phase 4 / DATA-07) instead of running the yfinance/announcement backfill"
        ),
    )
    args = parser.parse_args(argv[1:])

    if args.import_manual_ledger:
        with db.connect() as conn:
            imported = import_manual_ledger(conn)
        print(f"manual ledger: {imported} row(s) submitted")
        return 0

    if args.start is None or args.end is None:
        parser.error("--start and --end are required unless --import-manual-ledger is given")

    tickers = _parse_csv(args.tickers) if args.tickers else list(load_tracked_universe().codes())
    start = dt.date.fromisoformat(args.start)
    end = dt.date.fromisoformat(args.end)

    settings = get_settings()
    fetcher = FETCHER_FACTORY(settings)
    as_of = dt.date.today()

    with db.connect() as conn:
        outcomes = backfill(
            conn,
            fetcher,
            tickers=tickers,
            start=start,
            end=end,
            as_of=as_of,
            raw_dir=settings.raw_data_dir,
            force=args.force,
        )

    pending_total = 0
    for outcome in outcomes:
        print(
            f"{outcome.ticker} {outcome.run_key}: {outcome.status} "
            f"rows_written={outcome.rows_written} pending={outcome.pending_manual_queued}"
        )
        pending_total += outcome.pending_manual_queued

    if start < RETENTION_FLOOR:
        gap_end = min(end, RETENTION_FLOOR - dt.timedelta(days=1))
        print(
            f"FEED GAP: {start.isoformat()}..{gap_end.isoformat()} is below GetAnnouncement "
            "retention -- corporate actions in that window are manual-entry-only "
            "(see scripts/manual_ca_entry.py)."
        )

    print(f"pending manual entries queued: {pending_total}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
