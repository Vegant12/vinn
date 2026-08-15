"""Tests for engine/etl/auto_rejection.py -- DATA-11.

All offline: no network. Uses small in-memory Regime/Tier objects for the pure classifier tests,
plus the real `policy/auto_rejection_regimes.yml` for the file-level validation tests.
"""
from __future__ import annotations

import datetime as dt
from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import ValidationError

from engine.etl import auto_rejection
from engine.etl.auto_rejection import Regime, RegimeFileAdapter, Tier

REAL_REGIME_PATH = Path("policy/auto_rejection_regimes.yml")


def _symmetric_15pct_regime(*, confirmed: bool = True) -> Regime:
    return Regime(
        id="test-symmetric-15",
        effective_from=dt.date(2024, 1, 1),
        effective_to=None,
        symmetric=True,
        confirmed=confirmed,
        reference="synthetic test fixture",
        tiers=(
            Tier(price_min=Decimal(50), price_max=None, ara_pct=Decimal(15), arb_pct=Decimal(15)),
        ),
    )


# ---------------------------------------------------------------------------
# load_regimes
# ---------------------------------------------------------------------------


def test_load_regimes_orders_by_effective_from(tmp_path: Path) -> None:
    path = tmp_path / "regimes.yml"
    path.write_text(
        """
schema_version: 1
regimes:
  - id: later
    effective_from: 2023-01-01
    effective_to: null
    symmetric: true
    confirmed: false
    reference: "x"
    tiers:
      - price_min: 50
        price_max: null
        ara_pct: 20
        arb_pct: 20
  - id: earlier
    effective_from: 2020-01-01
    effective_to: 2022-12-31
    symmetric: true
    confirmed: false
    reference: "x"
    tiers:
      - price_min: 50
        price_max: null
        ara_pct: 20
        arb_pct: 20
""",
        encoding="utf-8",
    )

    regimes = auto_rejection.load_regimes(path)

    assert [regime.id for regime in regimes] == ["earlier", "later"]


def test_load_regimes_over_the_real_policy_file_validates() -> None:
    regimes = auto_rejection.load_regimes(REAL_REGIME_PATH)
    assert len(regimes) >= 1
    for regime in regimes:
        assert regime.reference
        assert regime.tiers


def test_load_regimes_rejects_overlapping_regimes(tmp_path: Path) -> None:
    path = tmp_path / "regimes.yml"
    path.write_text(
        """
schema_version: 1
regimes:
  - id: a
    effective_from: 2020-01-01
    effective_to: 2023-06-01
    symmetric: true
    confirmed: false
    reference: "x"
    tiers:
      - price_min: 50
        price_max: null
        ara_pct: 20
        arb_pct: 20
  - id: b
    effective_from: 2023-01-01
    effective_to: null
    symmetric: true
    confirmed: false
    reference: "x"
    tiers:
      - price_min: 50
        price_max: null
        ara_pct: 20
        arb_pct: 20
""",
        encoding="utf-8",
    )

    with pytest.raises(ValidationError):
        auto_rejection.load_regimes(path)


def test_load_regimes_rejects_overlapping_tiers(tmp_path: Path) -> None:
    path = tmp_path / "regimes.yml"
    path.write_text(
        """
schema_version: 1
regimes:
  - id: a
    effective_from: 2020-01-01
    effective_to: null
    symmetric: true
    confirmed: false
    reference: "x"
    tiers:
      - price_min: 50
        price_max: 300
        ara_pct: 20
        arb_pct: 20
      - price_min: 200
        price_max: null
        ara_pct: 20
        arb_pct: 20
""",
        encoding="utf-8",
    )

    with pytest.raises(ValidationError):
        auto_rejection.load_regimes(path)


# ---------------------------------------------------------------------------
# regime_for_date / require_confirmed
# ---------------------------------------------------------------------------


def test_regime_for_date_returns_latest_matching_regime() -> None:
    early = _symmetric_15pct_regime()
    late = Regime(
        id="later",
        effective_from=dt.date(2025, 1, 1),
        effective_to=None,
        symmetric=True,
        confirmed=True,
        reference="synthetic",
        tiers=early.tiers,
    )
    regimes = (early, late)

    assert auto_rejection.regime_for_date(regimes, dt.date(2024, 6, 1)).id == "test-symmetric-15"
    assert auto_rejection.regime_for_date(regimes, dt.date(2025, 6, 1)).id == "later"


def test_regime_for_date_before_earliest_raises() -> None:
    regimes = (_symmetric_15pct_regime(),)

    with pytest.raises(auto_rejection.RegimeUnknownError):
        auto_rejection.regime_for_date(regimes, dt.date(2020, 1, 1))


def test_regime_for_date_on_unconfirmed_regime_is_retrievable_but_flagged() -> None:
    unconfirmed = _symmetric_15pct_regime(confirmed=False)

    regime = auto_rejection.regime_for_date((unconfirmed,), dt.date(2024, 6, 1))

    assert regime.confirmed is False
    with pytest.raises(auto_rejection.RegimeUnconfirmedError):
        auto_rejection.require_confirmed(regime)


def test_require_confirmed_passes_through_a_confirmed_regime() -> None:
    confirmed = _symmetric_15pct_regime(confirmed=True)
    assert auto_rejection.require_confirmed(confirmed) is confirmed


# ---------------------------------------------------------------------------
# classify_limit_hit
# ---------------------------------------------------------------------------


def test_classify_limit_hit_ara() -> None:
    regime = _symmetric_15pct_regime()
    result = auto_rejection.classify_limit_hit(Decimal(1000), Decimal(1150), regime)
    assert result == "ARA"


def test_classify_limit_hit_arb_mirror_case() -> None:
    regime = _symmetric_15pct_regime()
    result = auto_rejection.classify_limit_hit(Decimal(1000), Decimal(850), regime)
    assert result == "ARB"


def test_classify_limit_hit_inside_band_is_none_status() -> None:
    regime = _symmetric_15pct_regime()
    result = auto_rejection.classify_limit_hit(Decimal(1000), Decimal(1000), regime)
    assert result == "NONE"


@pytest.mark.parametrize("prev_close", [None, Decimal(0)])
def test_classify_limit_hit_unknown_prev_close_returns_none(prev_close: Decimal | None) -> None:
    regime = _symmetric_15pct_regime()
    assert auto_rejection.classify_limit_hit(prev_close, Decimal(1000), regime) is None


def test_classify_limit_hit_missing_close_returns_none() -> None:
    regime = _symmetric_15pct_regime()
    assert auto_rejection.classify_limit_hit(Decimal(1000), None, regime) is None


def test_classify_limit_hit_tier_selected_by_prev_close_not_close() -> None:
    """A two-tier regime where prev_close sits in the low tier (35%) but close would fall in
    the high tier's range if (incorrectly) used for tier selection."""
    regime = Regime(
        id="two-tier",
        effective_from=dt.date(2024, 1, 1),
        effective_to=None,
        symmetric=True,
        confirmed=True,
        reference="synthetic",
        tiers=(
            Tier(
                price_min=Decimal(50),
                price_max=Decimal(200),
                ara_pct=Decimal(35),
                arb_pct=Decimal(35),
            ),
            Tier(price_min=Decimal(201), price_max=None, ara_pct=Decimal(20), arb_pct=Decimal(20)),
        ),
    )
    # prev_close=150 is in the 35% tier: ARA price = 150 * 1.35 = 202.5, which is >200 (the
    # OTHER tier's price_min). If tier selection incorrectly used `close`, this would resolve
    # against the 20% tier instead and NOT classify as ARA at 202 (150*1.20=180, way below 202).
    result = auto_rejection.classify_limit_hit(Decimal(150), Decimal(202), regime)
    assert result == "ARA"


def test_classify_limit_hit_rounding_tolerance_catches_sub_rupiah_edge() -> None:
    regime = _symmetric_15pct_regime()
    # Exact ARA price is 1000 * 1.15 = 1150.0. A close of 1149.7 is within one tick tolerance.
    result = auto_rejection.classify_limit_hit(Decimal(1000), Decimal("1149.7"), regime)
    assert result == "ARA"


def test_classify_limit_hit_price_outside_every_tier_returns_none() -> None:
    regime = Regime(
        id="narrow",
        effective_from=dt.date(2024, 1, 1),
        effective_to=None,
        symmetric=True,
        confirmed=True,
        reference="synthetic",
        tiers=(
            Tier(
                price_min=Decimal(50),
                price_max=Decimal(200),
                ara_pct=Decimal(35),
                arb_pct=Decimal(35),
            ),
        ),
    )
    # prev_close=10 is below every tier's price_min.
    assert auto_rejection.classify_limit_hit(Decimal(10), Decimal(12), regime) is None


def test_regime_file_adapter_rejects_extra_fields() -> None:
    with pytest.raises(ValidationError):
        RegimeFileAdapter.validate_python(
            {
                "schema_version": 1,
                "regimes": [
                    {
                        "id": "x",
                        "effective_from": "2024-01-01",
                        "effective_to": None,
                        "symmetric": True,
                        "confirmed": False,
                        "reference": "x",
                        "extra_field": "not allowed",
                        "tiers": [
                            {"price_min": 50, "price_max": None, "ara_pct": 20, "arb_pct": 20}
                        ],
                    }
                ],
            }
        )
