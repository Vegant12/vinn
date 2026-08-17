"""engine/tests/test_portfolio_value.py -- RISK-02 policy input. No DB."""
from __future__ import annotations

import datetime as dt
from pathlib import Path

import pytest

from engine.risk.portfolio import (
    PortfolioValue,
    PortfolioValueError,
    load_portfolio_value,
    position_value_idr,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
IPS_PATH = REPO_ROOT / "policy" / "IPS.md"


def test_load_portfolio_value_against_real_ips() -> None:
    """A future operator edit that changes the number without updating consumers is visible
    in this test's diff."""
    pv = load_portfolio_value(IPS_PATH)
    assert pv == PortfolioValue(total_equity_idr=523_049_803, as_of=dt.date(2026, 8, 17))


def test_position_value_idr_bbca() -> None:
    pv = load_portfolio_value(IPS_PATH)
    assert position_value_idr(28.7, pv) == 150_115_293


def test_position_value_idr_cbdk() -> None:
    pv = load_portfolio_value(IPS_PATH)
    assert position_value_idr(9.6, pv) == 50_212_781


def test_position_value_idr_zero_weight() -> None:
    pv = load_portfolio_value(IPS_PATH)
    assert position_value_idr(0.0, pv) == 0


def test_position_value_idr_rejects_negative_weight() -> None:
    pv = load_portfolio_value(IPS_PATH)
    with pytest.raises(ValueError):
        position_value_idr(-1, pv)


def test_position_value_idr_rejects_over_100_weight() -> None:
    pv = load_portfolio_value(IPS_PATH)
    with pytest.raises(ValueError):
        position_value_idr(101, pv)


def test_load_portfolio_value_raises_when_heading_missing(tmp_path: Path) -> None:
    target = tmp_path / "IPS.md"
    target.write_text("# IPS\n\n## Position Sizing\n\nsome text\n", encoding="utf-8")
    with pytest.raises(PortfolioValueError):
        load_portfolio_value(target)


def test_load_portfolio_value_raises_when_value_line_missing(tmp_path: Path) -> None:
    target = tmp_path / "IPS.md"
    target.write_text(
        "# IPS\n\n## Portfolio Value\n\n**As of:** 2026-08-17\n\n## Position Sizing\n",
        encoding="utf-8",
    )
    with pytest.raises(PortfolioValueError):
        load_portfolio_value(target)


def test_load_portfolio_value_raises_when_value_line_malformed(tmp_path: Path) -> None:
    """No 'Rp ' prefix, no thousands commas -- must not be silently accepted."""
    target = tmp_path / "IPS.md"
    target.write_text(
        "# IPS\n\n## Portfolio Value\n\n"
        "**Total equity portfolio value:** 523049803\n"
        "**As of:** 2026-08-17\n\n## Position Sizing\n",
        encoding="utf-8",
    )
    with pytest.raises(PortfolioValueError):
        load_portfolio_value(target)


def test_load_portfolio_value_scopes_to_its_own_section(tmp_path: Path) -> None:
    """A LATER section also carries a '**As of:**' line -- the parser must not pick it up."""
    target = tmp_path / "IPS.md"
    target.write_text(
        "# IPS\n\n"
        "## Portfolio Value\n\n"
        "**Total equity portfolio value:** Rp 100,000,000\n"
        "**As of:** 2026-01-01\n\n"
        "## Some Other Section\n\n"
        "**As of:** 2099-12-31\n",
        encoding="utf-8",
    )
    pv = load_portfolio_value(target)
    assert pv == PortfolioValue(total_equity_idr=100_000_000, as_of=dt.date(2026, 1, 1))
