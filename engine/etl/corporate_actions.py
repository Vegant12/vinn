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
   (scripts/manual_ca_entry.py); Task 3 of this plan is the explicit blocking operator
   checkpoint for entering the ones the project needs (BBRI's 2021 HMETD first among them).

A ratio the automated path cannot resolve with confidence -- an unmatched rights-shaped
announcement whose attachment text does not `ca_ratio.resolve()`, or a yfinance split factor
that is not a clean small rational -- is queued to a manual-entry ledger with full evidence and
NEVER guessed. A wrong ratio silently corrupts every adjusted price series downstream while
computing without error, which is strictly worse than asking the operator one more question.

(Task 1 of this plan: yfinance actions and the announcement cross-check. Task 2 adds
run_for_ticker/backfill/main -- the fetch/parse/upsert/queue pipeline -- on top of this.)
"""
from __future__ import annotations

import datetime as dt
from collections.abc import Mapping, Sequence
from decimal import Decimal
from fractions import Fraction
from typing import Any, cast

import pandas as pd

from engine.schema.corporate_action import MAX_RATIO_SIDE, CorporateAction, CorporateActionAdapter

SOURCE_YF = "YFINANCE"

RIGHTS_MARKERS = (
    "hmetd",
    "pmhmetd",
    "hak memesan efek terlebih dahulu",
    "rights issue",
    "penambahan modal dengan memberikan hak memesan efek",
)
MATCH_WINDOW_DAYS = 30
MAX_SPLIT_DENOMINATOR = 100  # split factors are resolved as Fraction(...).limit_denominator
SPLIT_ROUND_TRIP_TOLERANCE = 1e-9  # a "clean" ratio round-trips to (near-)exactly this factor

# A share-count-changing yfinance action type is the only thing that can plausibly "cover" a
# rights-shaped announcement -- a coincidental DIVIDEND near the same date must never count
# (cross_check's own behaviour contract).
RIGHTS_COMPATIBLE_TYPES = frozenset({"SPLIT", "REVERSE_SPLIT"})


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
        the caller (`run_for_ticker`, Task 2) to a manual-entry ledger, never guessed.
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
    announcement's title and category fields."""
    matched: list[Mapping[str, object]] = []
    for row in rows:
        title = str(row.get("title") or "").lower()
        category = str(row.get("category") or "").lower()
        haystack = f"{title} {category}"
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


# Module-level seam the test suite monkeypatches -- no network access offline.
YF_FETCHER: Any = fetch_actions
