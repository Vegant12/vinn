"""engine/tests/test_fundamental_ratios_schema.py -- 999.1-02 load-time validation proofs for
`engine/schema/fundamental_ratios.py`'s registry (`RatiosFile`/`RatioDefinition`/`AnyOfGroup`)
and storage row (`FundamentalRatioRow`).

All offline -- no database, no network, no `policy/fundamental-ratios.yml` read (that file does
not exist until plan 999.1-04; this module must be testable without it). Registries are built as
plain Python dicts fed through `RatiosFileAdapter.validate_python(...)`.
"""
from __future__ import annotations

import datetime as dt
from decimal import Decimal

import pytest
from pydantic import ValidationError

from engine.schema.fundamental_ratios import (
    FUNDAMENTAL_RATIO_COLUMNS,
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
