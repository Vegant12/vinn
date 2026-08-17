"""Tests for engine/compute/lot_tick.py -- IND-07.

All offline, pure-function tests: no network, no database, no filesystem. One test per
tick-band boundary (mirroring engine/tests/test_auto_rejection.py's per-tier style), a
structural test on TICK_BANDS itself, and a never-float source-inspection guard.
"""
from __future__ import annotations

import inspect
from decimal import Decimal

import pytest

from engine.compute import lot_tick
from engine.compute.lot_tick import LOT_SIZE, TICK_BANDS, tick_for_price

# ---------------------------------------------------------------------------
# tick_for_price
# ---------------------------------------------------------------------------


def test_tick_for_price_below_200_is_rp1() -> None:
    assert tick_for_price(Decimal("199")) == Decimal("1")


def test_tick_for_price_at_200_boundary_is_rp2() -> None:
    assert tick_for_price(Decimal("200")) == Decimal("2")


def test_tick_for_price_just_below_500_is_rp2() -> None:
    assert tick_for_price(Decimal("499")) == Decimal("2")


def test_tick_for_price_at_500_boundary_is_rp5() -> None:
    assert tick_for_price(Decimal("500")) == Decimal("5")


def test_tick_for_price_just_below_2000_is_rp5() -> None:
    assert tick_for_price(Decimal("1999")) == Decimal("5")


def test_tick_for_price_at_2000_boundary_is_rp10() -> None:
    assert tick_for_price(Decimal("2000")) == Decimal("10")


def test_tick_for_price_just_below_5000_is_rp10() -> None:
    assert tick_for_price(Decimal("4999")) == Decimal("10")


def test_tick_for_price_at_5000_boundary_is_rp25() -> None:
    assert tick_for_price(Decimal("5000")) == Decimal("25")


def test_tick_for_price_real_bbca_pre_split_close_is_rp25() -> None:
    assert tick_for_price(Decimal("36600")) == Decimal("25")


def test_tick_for_price_zero_raises() -> None:
    with pytest.raises(ValueError):
        tick_for_price(Decimal("0"))


def test_tick_for_price_negative_raises() -> None:
    with pytest.raises(ValueError):
        tick_for_price(Decimal("-1"))


# ---------------------------------------------------------------------------
# round_to_tick
# ---------------------------------------------------------------------------


def test_round_to_tick_rounds_to_nearest() -> None:
    assert lot_tick.round_to_tick(Decimal("3733"), Decimal("3910")) == Decimal("3730")


def test_round_to_tick_half_even_on_exact_half_tick() -> None:
    assert lot_tick.round_to_tick(Decimal("3735"), Decimal("3910")) == Decimal("3740")


@pytest.mark.parametrize(
    "price,prev_close",
    [
        (Decimal("150"), Decimal("150")),
        (Decimal("333"), Decimal("300")),
        (Decimal("777"), Decimal("900")),
        (Decimal("1234"), Decimal("1500")),
        (Decimal("3733"), Decimal("3910")),
        (Decimal("36601"), Decimal("36600")),
    ],
)
def test_round_to_tick_result_is_always_on_tick(price: Decimal, prev_close: Decimal) -> None:
    tick = tick_for_price(prev_close)
    result = lot_tick.round_to_tick(price, prev_close)
    assert result % tick == 0


# ---------------------------------------------------------------------------
# shares_to_lots / lots_to_shares
# ---------------------------------------------------------------------------


def test_shares_to_lots_converts_whole_lots() -> None:
    assert lot_tick.shares_to_lots(500) == 5


def test_shares_to_lots_zero_is_zero_lots() -> None:
    assert lot_tick.shares_to_lots(0) == 0


def test_shares_to_lots_non_whole_lot_raises_named_error() -> None:
    with pytest.raises(ValueError) as exc_info:
        lot_tick.shares_to_lots(150)
    message = str(exc_info.value)
    assert "150" in message
    assert str(LOT_SIZE) in message


def test_shares_to_lots_negative_raises() -> None:
    with pytest.raises(ValueError):
        lot_tick.shares_to_lots(-100)


def test_lots_to_shares_converts() -> None:
    assert lot_tick.lots_to_shares(5) == 500


def test_lots_to_shares_negative_raises() -> None:
    with pytest.raises(ValueError):
        lot_tick.lots_to_shares(-1)


# ---------------------------------------------------------------------------
# structural / discipline guards
# ---------------------------------------------------------------------------


def test_tick_bands_are_ascending_and_only_last_is_unbounded() -> None:
    bounded: list[Decimal] = []
    for upper, _tick in TICK_BANDS[:-1]:
        assert upper is not None
        bounded.append(upper)
    assert bounded == sorted(bounded)
    assert TICK_BANDS[-1][0] is None


def test_lot_tick_never_uses_float() -> None:
    """Source-inspection guard: no float() call anywhere in the module."""
    source = inspect.getsource(lot_tick)
    assert "float(" not in source


def test_lot_tick_does_not_reference_auto_rejection() -> None:
    """The docstring may mention auto_rejection in prose, but the module must not import it --
    the two band systems are deliberately never merged."""
    source = inspect.getsource(lot_tick)
    assert not any(
        "auto_rejection" in line
        for line in source.splitlines()
        if line.startswith(("import ", "from "))
    )
