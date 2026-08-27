"""engine/tests/test_fundamental_ratios_schema.py -- 999.1-02 load-time validation proofs for
`engine/schema/fundamental_ratios.py`'s registry (`RatiosFile`/`RatioDefinition`/`AnyOfGroup`)
and storage row (`FundamentalRatioRow`).

Also, since plan 999.1-04, the loader (`engine/compute/ratio_registry.py`) section below reads
the REAL `policy/fundamental-ratios.yml` -- the earlier sections stay offline (no database, no
network, no real policy file), fed through `RatiosFileAdapter.validate_python(...)` on plain
Python dicts, exactly as before.
"""
from __future__ import annotations

import datetime as dt
from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import ValidationError

from engine.compute.ratio_registry import (
    load_fundamental_ratios,
    ratios_for_sector,
    sector_of,
)
from engine.schema.fundamental_ratios import (
    FUNDAMENTAL_RATIO_COLUMNS,
    AnyOfGroup,
    FundamentalRatioRow,
    RatiosFileAdapter,
)


def _valid_ratio(**overrides: object) -> dict[str, object]:
    ratio: dict[str, object] = {
        "key": "net_gearing",
        "sector": "GENERAL",
        "description": "Interest-bearing debt less cash, over total equity.",
        "numerator": ["total_liabilities"],
        "numerator_less": ["cash_and_equivalents"],
        "denominator": ["total_equity"],
        "denominator_average": False,
    }
    ratio.update(overrides)
    return ratio


def _registry(*ratios: dict[str, object]) -> dict[str, object]:
    return {"schema_version": 1, "ratios": list(ratios) if ratios else [_valid_ratio()]}


def test_valid_registry_loads() -> None:
    file = RatiosFileAdapter.validate_python(_registry())
    assert file.schema_version == 1
    assert len(file.ratios) == 1
    assert file.ratios[0].key == "net_gearing"


def test_unknown_item_key_is_rejected_at_load_time() -> None:
    with pytest.raises(ValidationError, match="totl_equity"):
        RatiosFileAdapter.validate_python(_registry(_valid_ratio(denominator=["totl_equity"])))


def test_unknown_top_level_key_is_rejected() -> None:
    payload = _registry()
    payload["bogus_field"] = "x"
    with pytest.raises(ValidationError):
        RatiosFileAdapter.validate_python(payload)


def test_schema_version_two_is_rejected() -> None:
    payload = _registry()
    payload["schema_version"] = 2
    with pytest.raises(ValidationError):
        RatiosFileAdapter.validate_python(payload)


def test_duplicate_ratio_keys_are_rejected() -> None:
    with pytest.raises(ValidationError):
        RatiosFileAdapter.validate_python(_registry(_valid_ratio(), _valid_ratio()))


def test_empty_denominator_is_rejected() -> None:
    with pytest.raises(ValidationError):
        RatiosFileAdapter.validate_python(_registry(_valid_ratio(denominator=[])))


def test_empty_any_of_group_is_rejected() -> None:
    with pytest.raises(ValidationError):
        RatiosFileAdapter.validate_python(
            _registry(_valid_ratio(denominator=[{"any_of": []}]))
        )


def test_bank_ratio_referencing_a_general_only_item_key_is_rejected() -> None:
    # `revenue` is GENERAL_ITEMS-only in engine/etl/financial_items.py.
    with pytest.raises(ValidationError, match="revenue"):
        RatiosFileAdapter.validate_python(
            _registry(
                _valid_ratio(
                    key="bogus_bank_ratio",
                    sector="BANK",
                    numerator=["revenue"],
                    numerator_less=[],
                    denominator=["total_equity"],
                )
            )
        )


def _minimal_row_kwargs(**overrides: object) -> dict[str, object]:
    kwargs: dict[str, object] = {
        "ticker": "BBCA",
        "period": "2025FY",
        "ratio_key": "net_gearing",
        "value": Decimal("0.5"),
        "missing_inputs": (),
        "engine_ver": "v1",
        "as_of": dt.date(2026, 1, 2),
    }
    kwargs.update(overrides)
    return kwargs


def test_row_rejects_a_value_alongside_a_gap() -> None:
    with pytest.raises(ValidationError):
        FundamentalRatioRow(
            **_minimal_row_kwargs(value=Decimal("0.5"), missing_inputs=("total_equity",))  # type: ignore[arg-type]
        )


def test_row_rejects_a_null_value_with_no_named_gap() -> None:
    with pytest.raises(ValidationError):
        FundamentalRatioRow(**_minimal_row_kwargs(value=None, missing_inputs=()))  # type: ignore[arg-type]


def test_fundamental_ratio_columns_match_the_ddl_order() -> None:
    assert FUNDAMENTAL_RATIO_COLUMNS == (
        "ticker",
        "period",
        "ratio_key",
        "value",
        "missing_inputs",
        "engine_ver",
        "source",
        "as_of",
    )


# --- 999.1-04 loader section: reads the REAL policy/fundamental-ratios.yml ------------------


def test_the_real_policy_file_loads_and_validates() -> None:
    registry = load_fundamental_ratios()
    assert registry.schema_version == 1
    assert len(registry.ratios) == 4


def test_the_real_policy_file_declares_the_four_expected_ratios() -> None:
    registry = load_fundamental_ratios()
    assert {r.key for r in registry.ratios} == {
        "net_interest_margin",
        "casa_ratio",
        "credit_cost",
        "net_gearing",
    }


def _flattened_denominator_keys(slots: tuple[object, ...]) -> set[str]:
    keys: set[str] = set()
    for slot in slots:
        if isinstance(slot, AnyOfGroup):
            keys.update(slot.any_of)
        else:
            keys.add(str(slot))
    return keys


def test_nim_denominator_includes_government_bonds_and_other_financial_assets() -> None:
    registry = load_fundamental_ratios()
    nim = next(r for r in registry.ratios if r.key == "net_interest_margin")
    denom_keys = _flattened_denominator_keys(nim.denominator)
    assert "government_bonds" in denom_keys
    assert "other_financial_assets" in denom_keys


def test_casa_uses_deposit_components_not_the_bbca_only_aggregates() -> None:
    registry = load_fundamental_ratios()
    casa = next(r for r in registry.ratios if r.key == "casa_ratio")
    referenced: set[str] = set()
    for slot in (*casa.numerator, *casa.numerator_less, *casa.denominator):
        if isinstance(slot, AnyOfGroup):
            referenced.update(slot.any_of)
        else:
            referenced.add(str(slot))
    for aggregate in ("current_accounts", "savings_deposits", "time_deposits"):
        assert aggregate not in referenced, (
            f"casa_ratio must not reference the BBCA-only aggregate {aggregate!r} -- BBRI "
            "files none of the three deposit aggregates, only the ThirdParties/RelatedParties "
            "components"
        )


def test_credit_cost_numerator_is_an_any_of_group_covering_both_banks() -> None:
    registry = load_fundamental_ratios()
    credit_cost = next(r for r in registry.ratios if r.key == "credit_cost")
    assert len(credit_cost.numerator) == 1
    slot = credit_cost.numerator[0]
    assert isinstance(slot, AnyOfGroup)
    assert slot.any_of == ("loan_impairment_charge", "earning_asset_impairment_charge")


def test_net_gearing_does_not_reference_total_bank_loan_gross() -> None:
    registry = load_fundamental_ratios()
    net_gearing = next(r for r in registry.ratios if r.key == "net_gearing")
    referenced: set[str] = set()
    for slot in (*net_gearing.numerator, *net_gearing.numerator_less, *net_gearing.denominator):
        if isinstance(slot, AnyOfGroup):
            referenced.update(slot.any_of)
        else:
            referenced.add(str(slot))
    assert "total_bank_loan_gross" not in referenced


def test_sector_of_resolves_bank_tickers_through_the_single_source() -> None:
    assert sector_of("bbca") == "BANK"
    assert sector_of(" BBRI ") == "BANK"
    assert sector_of("CBDK") == "GENERAL"


def test_ratios_for_sector_partitions_the_registry() -> None:
    registry = load_fundamental_ratios()
    bank_ratios = ratios_for_sector(registry, "BANK")
    general_ratios = ratios_for_sector(registry, "GENERAL")
    assert len(bank_ratios) == 3
    assert len(general_ratios) == 1


def test_a_missing_policy_file_raises_rather_than_defaulting(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        load_fundamental_ratios(tmp_path / "nope.yml")
