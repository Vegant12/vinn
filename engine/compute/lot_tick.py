"""engine/compute/lot_tick.py -- IND-07. IDX lot size and tick size (fraksi harga).

These are a SEPARATE IDX rule system from the ARA/ARB auto-rejection percentage bands in
policy/auto_rejection_regimes.yml (3 tiers: Rp50-200, Rp201-5000, Rp5001+) which
engine/etl/auto_rejection.py already owns. Both are "price bands"; they are administered
and revised independently and their tier boundaries do not line up. Do not merge the two
tables, and do not extend this module to answer auto-rejection questions.

Unlike the ARA/ARB regimes, these bands are NOT operator-editable policy -- they are a
stable exchange rule (unchanged since 2014-01-06, no 2024-2026 revision found), so they
are code-level constants here rather than a YAML file behind a Pydantic model.
"""
from __future__ import annotations

from decimal import ROUND_HALF_EVEN, Decimal

LOT_SIZE = 100  # shares per lot, IDX-wide since 2014-01-06

# (upper_bound_exclusive, tick) -- ordered ascending by lower bound, walked top-down by
# tick_for_price. `None` marks the final, unbounded top band.
TICK_BANDS: tuple[tuple[Decimal | None, Decimal], ...] = (
    (Decimal("200"), Decimal("1")),
    (Decimal("500"), Decimal("2")),
    (Decimal("2000"), Decimal("5")),
    (Decimal("5000"), Decimal("10")),
    (None, Decimal("25")),  # None == unbounded top band
)


def tick_for_price(prev_close: Decimal) -> Decimal:
    """The IDX tick size (fraksi harga) for a security whose previous close is `prev_close`.
    Band selection is by the previous closing price, per the exchange rule -- never by the
    current/candidate price. Walks `TICK_BANDS` and returns the first tick whose `upper` is
    `None` (unbounded top band) or `prev_close < upper`. Raises `ValueError` when
    `prev_close <= 0` -- a non-positive previous close is an invalid input state, not a band
    miss, so it gets a named error rather than a guess."""
    if prev_close <= 0:
        raise ValueError(f"prev_close must be positive; got {prev_close!r}")
    for upper, tick in TICK_BANDS:
        if upper is None or prev_close < upper:
            return tick
    raise AssertionError("unreachable: TICK_BANDS's final band is unbounded")


def round_to_tick(price: Decimal, prev_close: Decimal) -> Decimal:
    """Round `price` to the nearest exact multiple of the tick implied by `prev_close`, using
    banker's rounding (ROUND_HALF_EVEN) on an exact .5-tick tie. Never `round()`, never
    `float` -- Decimal quantize only, matching engine/etl/reconcile.py's discipline."""
    tick = tick_for_price(prev_close)
    units = (price / tick).quantize(Decimal("1"), rounding=ROUND_HALF_EVEN)
    return units * tick


def shares_to_lots(shares: int) -> int:
    """Convert a whole share count into IDX board lots. Raises `ValueError` naming the
    offending share count and the lot size when `shares` is not a whole number of lots, or
    when `shares < 0` -- a non-whole-lot count is an invalid input state, not a guess to
    truncate silently (matching engine/etl/auto_rejection.py's named-error discipline)."""
    if shares < 0:
        raise ValueError(f"shares must be non-negative; got {shares!r}")
    if shares % LOT_SIZE != 0:
        raise ValueError(f"{shares} is not a whole number of lots (IDX lot size {LOT_SIZE})")
    return shares // LOT_SIZE


def lots_to_shares(lots: int) -> int:
    """Convert a whole number of IDX board lots into shares. Raises `ValueError` when
    `lots < 0`."""
    if lots < 0:
        raise ValueError(f"lots must be non-negative; got {lots!r}")
    return lots * LOT_SIZE
