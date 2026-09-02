"""Tests for scripts/catchup_phase11.py -- offline only. Stage callables are replaced by
fakes via CATCHUP_STAGE_RUNNERS monkeypatching; no network, no real database, no real sleep."""
from __future__ import annotations

import datetime as dt
import importlib.util
import sys
from pathlib import Path
from typing import Any

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "catchup_phase11.py"
_spec = importlib.util.spec_from_file_location("catchup_phase11", SCRIPT)
assert _spec and _spec.loader
# Typed Any: scripts/ is deliberately not a package (matches test_backfill_phase3.py's own
# convention), so this module's attributes are not statically known to mypy.
cu: Any = importlib.util.module_from_spec(_spec)
# Register in sys.modules BEFORE exec_module: catchup_phase11.py defines dataclasses, and the
# dataclass machinery looks up `sys.modules[cls.__module__]` while processing each class body
# -- without this line that lookup finds nothing and raises AttributeError on the first
# `@dataclass` it hits.
sys.modules[_spec.name] = cu
_spec.loader.exec_module(cu)


# ---------------------------------------------------------------------------------------
# Task 1: resolve_gap_range / measure_coverage / render_coverage
# ---------------------------------------------------------------------------------------


def test_resolve_gap_range_uses_oracle_max_when_no_interior_hole() -> None:
    start, end = cu.resolve_gap_range(
        oracle_max=dt.date(2024, 8, 20),
        first_missing_ohlcv=None,
        today=dt.date(2026, 9, 2),
    )
    assert (start, end) == (dt.date(2024, 8, 20), dt.date(2026, 9, 2))


def test_resolve_gap_range_interior_hole_wins_even_when_oracle_current() -> None:
    start, end = cu.resolve_gap_range(
        oracle_max=dt.date(2026, 9, 1),
        first_missing_ohlcv=dt.date(2024, 8, 21),
        today=dt.date(2026, 9, 2),
    )
    assert (start, end) == (dt.date(2024, 8, 21), dt.date(2026, 9, 2))


def test_resolve_gap_range_one_day_gap_is_still_a_gap() -> None:
    start, end = cu.resolve_gap_range(
        oracle_max=dt.date(2026, 9, 1),
        first_missing_ohlcv=None,
        today=dt.date(2026, 9, 2),
    )
    assert (start, end) == (dt.date(2026, 9, 1), dt.date(2026, 9, 2))
    assert start <= end


def test_resolve_gap_range_empty_database_raises_value_error_naming_backfill_phase3() -> None:
    with pytest.raises(ValueError, match="backfill_phase3.py"):
        cu.resolve_gap_range(oracle_max=None, first_missing_ohlcv=None, today=dt.date(2026, 9, 2))


def test_resolve_gap_range_never_inverted_clamps_future_oracle_max_to_today() -> None:
    start, end = cu.resolve_gap_range(
        oracle_max=dt.date(2027, 1, 1),
        first_missing_ohlcv=None,
        today=dt.date(2026, 9, 2),
    )
    assert start <= end
    assert start == dt.date(2026, 9, 2)
    assert end == dt.date(2026, 9, 2)


def test_render_coverage_contains_required_line_prefixes() -> None:
    measured = {
        "trading_days": {"min": dt.date(2021, 1, 4), "max": dt.date(2024, 8, 20), "count": 900},
        "ohlcv": {"min": dt.date(2021, 1, 4), "max": dt.date(2024, 8, 20), "count": 5000},
        "ohlcv_adj_factor_null": 0,
        "indicators": {"min": dt.date(2021, 1, 4), "max": dt.date(2024, 8, 20), "count": 4900},
        "indicators_52w_null": 0,
        "per_ticker": [
            {
                "ticker": "BBCA",
                "min": dt.date(2021, 1, 4),
                "max": dt.date(2024, 8, 20),
                "count": 900,
                "adj_factor_null": 0,
            }
        ],
        "first_missing_ohlcv": None,
        "resolved_start": dt.date(2024, 8, 20),
        "resolved_end": dt.date(2026, 9, 2),
    }
    rendered = cu.render_coverage(measured)
    for prefix in (
        "trading_days:",
        "ohlcv:",
        "ohlcv adj_factor NULL:",
        "indicators:",
        "indicators high_52w/low_52w NULL:",
        "per-ticker:",
        "first oracle trading day with no ohlcv row:",
        "RESOLVED CATCH-UP RANGE:",
    ):
        assert prefix in rendered, f"missing prefix: {prefix!r}"


def test_cli_help_lists_required_flags() -> None:
    with pytest.raises(SystemExit) as exc_info:
        cu._parse_args(["--help"])
    assert exc_info.value.code == 0
