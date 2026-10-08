"""TRI / WEDGE tests: geometry table and converging-line detection (plan 22-08)."""
from __future__ import annotations

from decimal import Decimal

import pytest

from engine.ta import pattern_params as pp
from engine.ta.patterns_converging import classify_geometry
from engine.ta.types import PatternFamily

SLOPES = tuple(
    Decimal(s)
    for s in (
        "-0.20", "-0.10", "-0.06", "-0.04", "-0.03", "-0.02", "-0.01", "0",
        "0.01", "0.02", "0.03", "0.04", "0.06", "0.10", "0.20",
    )
)


def _cls(s: Decimal) -> str:
    """Independent classification written from the TL-04 text."""
    if abs(s) <= Decimal("0.02"):
        return "flat"
    if s >= Decimal("0.04"):
        return "rising"
    if s <= Decimal("-0.04"):
        return "falling"
    return "ind"


def _oracle(u: Decimal, lo: Decimal) -> PatternFamily | None:
    cu, cl = _cls(u), _cls(lo)
    if (cu, cl) == ("flat", "rising"):
        return "ascending_triangle"
    if (cu, cl) == ("falling", "flat"):
        return "descending_triangle"
    if (cu, cl) == ("falling", "rising"):
        r = abs(u) / abs(lo)
        return "symmetrical_triangle" if Decimal("0.5") <= r <= Decimal("2.0") else None
    if (cu, cl) == ("rising", "rising"):
        return "rising_wedge" if lo > u else None
    if (cu, cl) == ("falling", "falling"):
        return "falling_wedge" if u < lo else None
    return None


def test_tri03_geometry_grid_matches_oracle() -> None:
    """TRI-03 every one of the 225 slope pairs maps to exactly the oracle outcome."""
    seen: set[PatternFamily] = set()
    count = 0
    for u in SLOPES:
        for lo in SLOPES:
            got = classify_geometry(u, lo)
            assert got == _oracle(u, lo), (u, lo)
            count += 1
            if got is not None:
                seen.add(got)
    assert count == 225
    assert seen == {
        "ascending_triangle", "descending_triangle", "symmetrical_triangle",
        "rising_wedge", "falling_wedge",
    }


def test_tri03_geometry_indeterminate_and_degenerate_are_none() -> None:
    """TRI-03 indeterminate slopes, flat/flat, parallel and diverging pairs are no pattern."""
    ind = (Decimal("0.03"), Decimal("-0.03"))
    for s in SLOPES:
        for i in ind:
            assert classify_geometry(i, s) is None
            assert classify_geometry(s, i) is None
    assert classify_geometry(Decimal(0), Decimal(0)) is None
    assert classify_geometry(Decimal("0.06"), Decimal("0.06")) is None
    assert classify_geometry(Decimal("0.06"), Decimal("-0.06")) is None
    assert classify_geometry(Decimal("-0.06"), Decimal("-0.06")) is None


def test_tri03_geometry_symmetry_boundary() -> None:
    """TRI-03 symmetrical ratio gate is inclusive at 0.5 and exclusive beyond 2.0."""
    assert classify_geometry(Decimal("-0.10"), Decimal("0.20")) == "symmetrical_triangle"
    assert classify_geometry(Decimal("-0.10"), Decimal("0.06")) == "symmetrical_triangle"
    assert classify_geometry(Decimal("-0.20"), Decimal("0.06")) is None


def test_tri03_geometry_wedge_orientation() -> None:
    """TRI-03 wedge: both lines rising with lower steeper is a rising wedge; mirrored."""
    assert classify_geometry(Decimal("0.06"), Decimal("0.10")) == "rising_wedge"
    assert classify_geometry(Decimal("0.10"), Decimal("0.06")) is None
    assert classify_geometry(Decimal("-0.10"), Decimal("-0.06")) == "falling_wedge"
    assert classify_geometry(Decimal("-0.06"), Decimal("-0.10")) is None


def test_tri03_geometry_thresholds_read_at_call_time(monkeypatch: pytest.MonkeyPatch) -> None:
    """TRI-03 patching MIN_SLOPE_ATR_PER_BAR changes the outcome (no cached threshold)."""
    assert classify_geometry(Decimal("0.06"), Decimal("0.10")) == "rising_wedge"
    monkeypatch.setattr(pp, "MIN_SLOPE_ATR_PER_BAR", Decimal("0.07"))
    assert classify_geometry(Decimal("0.06"), Decimal("0.10")) is None
