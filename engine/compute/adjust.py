"""engine/compute/adjust.py -- DATA-06/DATA-07.

Corporate-action adjustment factors, computed here and stored in ohlcv.adj_factor -- never
copied from a source. yfinance's `Adj Close` is not read anywhere in this project (CLAUDE.md
3.3: it carries no rights-issue adjustment at all, confirmed empirically for BBRI 2021 where
Close/Adj Close is flat at 1.4057 straight through the ex-date); engine/etl/reconcile.py
refuses it for the same reason.

Three invariants:
  1. adj_factor(t) = product of every share-ratio action's per-event factor whose
     ex_date is STRICTLY AFTER t. The current regime is therefore exactly 1.0 by
     construction, not by a stored default.
  2. The factor scales open, high, low and close IDENTICALLY -- a single multiplicative
     factor scales a whole OHLC bar consistently. ATR and Bollinger read the full bar, so
     adjusting close alone would produce nonsense.
  3. `value` (IDX-reported IDR turnover) is NEVER adjusted. It is already cash-
     denominated and invariant under a share-count change (price_adj * volume_adj ==
     price_raw * volume_raw). IND-05 assertion 1 tests exactly this.

DIVIDEND is deliberately NOT adjusted for. DATA-07 names four action types -- rights
issues, splits, reverse splits and bonus shares -- and a total-return series is a
different product from a price series. WARRANT and MERGER carry no ratio semantics this
project has defined and are skipped explicitly: `load_share_actions` (added by the
database-pipeline half of this module) filters to SHARE_RATIO_ACTIONS only, so a
WARRANT/MERGER row is never fetched into this module's arithmetic -- a documented
omission rather than a silent one.
"""
from __future__ import annotations

import datetime as dt
from collections.abc import Sequence
from decimal import ROUND_HALF_EVEN, Decimal

from engine.schema.corporate_action import CorporateAction

ADJ_FACTOR_QUANT = Decimal("0.00000001")  # ohlcv.adj_factor NUMERIC(18,8)


class AdjustmentError(LookupError):
    """An adjustment could not be computed from stored data. Named rather than a bare
    ValueError, mirroring engine/etl/calendar.CalendarRangeError: "we cannot compute this"
    and "the factor is 1.0" are different facts and must not collapse into each other."""


def terp_factor(
    p_cum: Decimal, ratio_old: int, ratio_new: int, subscription_price: Decimal
) -> Decimal:
    """TERP = (P_cum*N + PR*M) / (N + M), the standard theoretical ex-rights price
    (04-RESEARCH Architecture Patterns 1, cross-verified against CRSP's "actual
    cum-rights price / theoretical ex-rights price" methodology).
    N = ratio_old_shares (shares held), M = ratio_new_shares (shares subscribable)."""
    if p_cum <= 0:
        raise AdjustmentError(f"p_cum must be positive; got {p_cum!r}")
    if ratio_old <= 0 or ratio_new <= 0:
        raise AdjustmentError(
            f"ratio sides must be positive; got old={ratio_old!r} new={ratio_new!r}"
        )
    if subscription_price <= 0:
        raise AdjustmentError(f"subscription_price must be positive; got {subscription_price!r}")

    n, m = Decimal(ratio_old), Decimal(ratio_new)
    terp = (p_cum * n + subscription_price * m) / (n + m)
    return (terp / p_cum).quantize(ADJ_FACTOR_QUANT, rounding=ROUND_HALF_EVEN)


def ratio_factor(action_type: str, ratio_old: int, ratio_new: int) -> Decimal:
    """SPLIT / REVERSE_SPLIT: `old` shares BECOME `new` shares, so historical prices scale
    by old/new. 1:5 split -> 0.2 (five times as many shares at a fifth the price);
    10:1 reverse split -> 10 (prices scale UP).

    BONUS: `new` shares are issued IN ADDITION to `old` held, so the post-action holding
    is old+new and the factor is old/(old+new). A 4:1 bonus -> 0.8.
    ASSUMED (04-RESEARCH Assumptions Log A3): that this project's sources record bonus
    ratios additively ("X held entitles Y additional"), the standard convention. No real
    BONUS row exists in corporate_actions as of 2026-08-17 (all share-ratio rows are
    SPLIT or RIGHTS), so this branch is unit-tested only. If a real bonus row ever lands,
    re-verify the source's convention before trusting the adjusted series across it."""
    if action_type not in {"SPLIT", "REVERSE_SPLIT", "BONUS"}:
        raise AdjustmentError(f"ratio_factor does not support action_type={action_type!r}")
    if ratio_old <= 0 or ratio_new <= 0:
        raise AdjustmentError(
            f"ratio sides must be positive; got old={ratio_old!r} new={ratio_new!r}"
        )

    n, m = Decimal(ratio_old), Decimal(ratio_new)
    if action_type == "BONUS":
        return (n / (n + m)).quantize(ADJ_FACTOR_QUANT, rounding=ROUND_HALF_EVEN)
    return (n / m).quantize(ADJ_FACTOR_QUANT, rounding=ROUND_HALF_EVEN)


def event_factor(action: CorporateAction, p_cum: Decimal | None) -> Decimal:
    """Dispatch: RIGHTS needs both `p_cum` and `action.subscription_price` and routes to
    `terp_factor`; the other three SHARE_RATIO_ACTIONS route to `ratio_factor` and ignore
    `p_cum` entirely."""
    if action.ratio_old_shares is None or action.ratio_new_shares is None:
        raise AdjustmentError(
            f"{action.ticker} {action.action_type} ex_date={action.ex_date.isoformat()} "
            "has no share ratio to adjust by"
        )
    if action.action_type == "RIGHTS":
        if p_cum is None or action.subscription_price is None:
            raise AdjustmentError(
                f"{action.ticker} RIGHTS ex_date={action.ex_date.isoformat()} requires both "
                "a cum-date price and a subscription_price to compute TERP"
            )
        return terp_factor(
            p_cum, action.ratio_old_shares, action.ratio_new_shares, action.subscription_price
        )
    return ratio_factor(action.action_type, action.ratio_old_shares, action.ratio_new_shares)


def cumulative_factor(as_of: dt.date, events: Sequence[tuple[dt.date, Decimal]]) -> Decimal:
    """The adjustment factor at date `as_of` is the product of every event's per-event
    factor whose `ex_date` is STRICTLY AFTER `as_of` -- (04-RESEARCH Architecture Patterns
    3, CRSP's CFACPR methodology: "an adjustment base date is chosen as the anchor date...
    all data on this date are unadjusted, while other data are converted based on the split
    events between the base date and the time of that data"). The most recent regime
    (as_of on/after every ex_date) is therefore exactly 1.0 by construction of this
    algorithm, never a stored default. Order of `events` does not matter -- multiplication
    is commutative, and every event is independently gated by its own `ex_date > as_of`
    test rather than by position in the sequence."""
    product = Decimal("1")
    for ex_date, factor in events:
        if ex_date > as_of:
            product *= factor
    return product.quantize(ADJ_FACTOR_QUANT, rounding=ROUND_HALF_EVEN)
