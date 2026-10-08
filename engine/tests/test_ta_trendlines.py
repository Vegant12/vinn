"""engine/tests/test_ta_trendlines.py -- TL-01..TL-07 (Phase 22). Hermetic, synthetic swings."""
from __future__ import annotations

import ast
import datetime as dt
from decimal import Decimal
from pathlib import Path

import pytest

from engine.ta.trendlines import (
    contained,
    converges,
    level_at,
    line_through,
    lines_meet_index,
    slope_atr,
    slope_class,
    touches,
    width_at,
)
from engine.ta.types import PivotKind, Swing, TrendLine

REPO_ROOT = Path(__file__).resolve().parents[2]
D = dt.date(2024, 1, 2)
ATR = Decimal(10)


def sw(kind: PivotKind, index: int, price: int | str) -> Swing:
    return Swing("daily", kind, D, D, Decimal(price), index, None)


def test_tl_01_line_through_uses_exact_anchors() -> None:
    """TL-01 the line passes through exactly the first and last anchor."""
    line = line_through(sw("high", 10, 100), sw("high", 20, 120))
    assert line == TrendLine(10, Decimal(100), 20, Decimal(120))


def test_tl_01_rejects_mixed_kind_and_bad_order() -> None:
    """TL-01 mixed-kind anchors and non-increasing indices are rejected."""
    with pytest.raises(ValueError):
        line_through(sw("high", 10, 100), sw("low", 20, 90))
    with pytest.raises(ValueError):
        line_through(sw("high", 20, 100), sw("high", 20, 90))
    with pytest.raises(ValueError):
        line_through(sw("high", 30, 100), sw("high", 20, 90))


def test_tl_03_tl_05_level_at_exact_and_index_only() -> None:
    """TL-03 / TL-05 projection is exact in bar-index space and ignores calendar dates."""
    line = TrendLine(10, Decimal(100), 20, Decimal(120))
    assert level_at(line, 25) == Decimal(130)
    assert level_at(line, 10) == Decimal(100)
    assert level_at(line, 20) == Decimal(120)
    other_dates = line_through(
        Swing("daily", "high", dt.date(2020, 5, 5), dt.date(2020, 5, 9), Decimal(100), 10, None),
        Swing("daily", "high", dt.date(2021, 7, 7), dt.date(2021, 7, 9), Decimal(120), 20, None),
    )
    assert level_at(other_dates, 25) == level_at(line, 25)


def test_tl_05_projection_extends_beyond_and_before_anchors() -> None:
    """TL-05 a line's level at bar j is the straight-line projection from its two anchors."""
    line = TrendLine(10, Decimal(100), 20, Decimal(120))
    assert level_at(line, 30) == Decimal(140)
    assert level_at(line, 5) == Decimal(90)


@pytest.mark.parametrize(
    ("per_bar", "slope", "cls"),
    [
        ("0.1", "0.01", "flat"),
        ("0.5", "0.05", "rising"),
        ("-0.5", "-0.05", "falling"),
        ("0.3", "0.03", "indeterminate"),
        ("0.2", "0.02", "flat"),
        ("0.4", "0.04", "rising"),
        ("-0.4", "-0.04", "falling"),
    ],
)
def test_tl_04_slope_in_atr_per_bar_and_classes(per_bar: str, slope: str, cls: str) -> None:
    """TL-04 slope is price per bar over reference ATR; boundaries 0.02 and 0.04 inclusive."""
    line = TrendLine(0, Decimal(100), 10, Decimal(100) + Decimal(per_bar) * 10)
    s = slope_atr(line, ATR)
    assert s == Decimal(slope)
    assert slope_class(s) == cls


def test_tl_04_rejects_non_positive_atr() -> None:
    """TL-04 a non-positive reference ATR is rejected."""
    with pytest.raises(ValueError):
        slope_atr(TrendLine(0, Decimal(1), 1, Decimal(2)), Decimal(0))


def test_tl_02_contained_upper_and_lower_tolerance() -> None:
    """TL-02 a swing at level + 5 is contained, at level + 5.01 is not; lower mirrors."""
    line = TrendLine(0, Decimal(100), 10, Decimal(100))
    assert contained(line, [sw("high", 5, 105)], side="upper", atr_ref=ATR)
    assert not contained(line, [sw("high", 5, "105.01")], side="upper", atr_ref=ATR)
    assert contained(line, [sw("low", 5, 95)], side="lower", atr_ref=ATR)
    assert not contained(line, [sw("low", 5, "94.99")], side="lower", atr_ref=ATR)
    assert contained(line, [], side="upper", atr_ref=ATR)
    assert contained(line, [], side="lower", atr_ref=ATR)


def test_conf_10_touches_counts_both_sides_with_anchors() -> None:
    """CONF-10 touches counts swings within tolerance of the line, anchors included."""
    line = TrendLine(0, Decimal(100), 10, Decimal(100))
    swings = [
        sw("high", 0, 100), sw("high", 5, 104), sw("low", 6, 96), sw("high", 10, 100),
        sw("high", 8, 106),
    ]
    assert touches(line, swings, atr_ref=ATR) == 4


def test_tl_06_converges_threshold_and_degenerate_widths() -> None:
    """TL-06 widths 10 -> 6 converge, 10 -> 8 do not; non-positive widths never do."""
    upper = TrendLine(0, Decimal(110), 20, Decimal(108))
    lower = TrendLine(0, Decimal(100), 20, Decimal(102))
    assert width_at(upper, lower, 0) == Decimal(10)
    assert width_at(upper, lower, 20) == Decimal(6)
    assert converges(upper, lower, start_index=0, end_index=20)
    mild = TrendLine(0, Decimal(100), 20, Decimal(100))
    mild_upper = TrendLine(0, Decimal(110), 20, Decimal(108))
    assert width_at(mild_upper, mild, 20) == Decimal(8)
    assert not converges(mild_upper, mild, start_index=0, end_index=20)
    crossed_lower = TrendLine(0, Decimal(100), 20, Decimal(110))
    assert not converges(upper, crossed_lower, start_index=0, end_index=20)
    assert not converges(lower, upper, start_index=0, end_index=20)


def test_tl_06_lines_meet_index() -> None:
    """TL-06 lines_meet_index is the first integer index, at or after the later anchor, with
    width <= 0."""
    upper = TrendLine(0, Decimal(110), 20, Decimal(108))
    lower = TrendLine(0, Decimal(100), 20, Decimal(102))
    # width 10 - 0.2*i -> 0 at index 50
    assert lines_meet_index(upper, lower) == 50
    uneven = TrendLine(0, Decimal(110), 20, Decimal(108))
    uneven_lower = TrendLine(0, Decimal(100), 20, Decimal(101))  # width 10 - 0.15 i -> 66.67
    assert lines_meet_index(uneven, uneven_lower) == 67
    parallel_lower = TrendLine(0, Decimal(100), 20, Decimal(98))
    assert lines_meet_index(upper, parallel_lower) is None
    diverging = TrendLine(0, Decimal(100), 20, Decimal(95))
    assert lines_meet_index(upper, diverging) is None
    already = TrendLine(0, Decimal(90), 30, Decimal(120))
    assert lines_meet_index(upper, already) == 30


def _trendline_calls(root: Path, patterns: tuple[str, ...]) -> set[str]:
    found: set[str] = set()
    for pattern in patterns:
        for path in sorted(root.glob(pattern)):
            tree = ast.parse(path.read_text("utf-8"))
            for node in ast.walk(tree):
                if not isinstance(node, ast.Call):
                    continue
                f = node.func
                if (isinstance(f, ast.Name) and f.id == "TrendLine") or (
                    isinstance(f, ast.Attribute) and f.attr == "TrendLine"
                ):
                    found.add(str(path.relative_to(root)))
    return found


def test_tl_07_trendline_constructed_only_in_trendlines_module() -> None:
    """TL-07 TrendLine( is called only in engine/ta/trendlines.py."""
    found = _trendline_calls(REPO_ROOT, ("engine/ta/*.py", "scripts/*.py"))
    assert found == {"engine/ta/trendlines.py"}


def test_tl_07_scan_bites(tmp_path: Path) -> None:
    """TL-07 the scanner flags a module that builds a TrendLine directly."""
    (tmp_path / "engine" / "ta").mkdir(parents=True)
    (tmp_path / "engine" / "ta" / "rogue.py").write_text(
        "from engine.ta.types import TrendLine\nx = TrendLine(0, 1, 2, 3)\n", "utf-8"
    )
    assert _trendline_calls(tmp_path, ("engine/ta/*.py",)) == {"engine/ta/rogue.py"}
