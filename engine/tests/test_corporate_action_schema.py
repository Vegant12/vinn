"""engine/tests/test_corporate_action_schema.py -- DATA-05.

One test per `<behavior>` bullet in the plan, each anchored to a specific error signal
(`pytest.raises(..., match=...)` or a Pydantic error-type string) so a rule cannot pass by
accidentally tripping a different rule.
"""
from __future__ import annotations

import datetime as dt
from decimal import Decimal

import pytest
from pydantic import ValidationError

from engine.schema.corporate_action import CorporateActionAdapter


def _split_kwargs(**overrides: object) -> dict[str, object]:
    kwargs: dict[str, object] = dict(
        schema_version=1,
        ticker="BBCA",
        action_type="SPLIT",
        ex_date=dt.date(2021, 10, 13),
        ratio_old_shares=1,
        ratio_new_shares=5,
        ratio_confidence="high",
        evidence="1:5 split announced 2021-09-01",
        source="YFINANCE",
        as_of=dt.date(2026, 8, 14),
    )
    kwargs.update(overrides)
    return kwargs


def _dividend_kwargs(**overrides: object) -> dict[str, object]:
    kwargs: dict[str, object] = dict(
        schema_version=1,
        ticker="BBCA",
        action_type="DIVIDEND",
        ex_date=dt.date(2026, 3, 1),
        cash_amount=Decimal("35.5"),
        source="IDX_ANNOUNCEMENT",
        as_of=dt.date(2026, 8, 14),
    )
    kwargs.update(overrides)
    return kwargs


def _rights_kwargs(**overrides: object) -> dict[str, object]:
    kwargs: dict[str, object] = dict(
        schema_version=1,
        ticker="BBRI",
        action_type="RIGHTS",
        ex_date=dt.date(2021, 9, 8),
        ratio_old_shares=5523,
        ratio_new_shares=1271,
        subscription_price=Decimal("3400"),
        ratio_confidence="manual",
        evidence="BBRI September 2021 HMETD, subscription price Rp3,400",
        source="MANUAL",
        as_of=dt.date(2026, 8, 17),
    )
    kwargs.update(overrides)
    return kwargs


# --- Positive -------------------------------------------------------------------


def test_split_with_complete_ratio_validates() -> None:
    action = CorporateActionAdapter.validate_python(_split_kwargs())
    assert action.ratio_old_shares == 1
    assert action.ratio_new_shares == 5


def test_rights_with_subscription_price_validates() -> None:
    action = CorporateActionAdapter.validate_python(_rights_kwargs())
    assert action.subscription_price == Decimal("3400")
    assert action.ratio_old_shares == 5523
    assert action.ratio_new_shares == 1271


def test_action_id_stable_and_differs_by_source() -> None:
    a1 = CorporateActionAdapter.validate_python(_split_kwargs())
    a2 = CorporateActionAdapter.validate_python(_split_kwargs())
    assert a1.action_id() == a2.action_id()

    a3 = CorporateActionAdapter.validate_python(
        _split_kwargs(source="MANUAL", ratio_confidence="manual")
    )
    assert a3.action_id() != a1.action_id()


# --- Negative ---------------------------------------------------------------------


def test_rights_without_ratio_raises() -> None:
    with pytest.raises(ValidationError, match="requires a complete ratio pair"):
        CorporateActionAdapter.validate_python(
            _split_kwargs(action_type="RIGHTS", ratio_old_shares=None, ratio_new_shares=None)
        )


def test_split_with_partial_ratio_raises() -> None:
    with pytest.raises(ValidationError, match="requires a complete ratio pair"):
        CorporateActionAdapter.validate_python(_split_kwargs(ratio_new_shares=None))


def test_dividend_with_ratio_pair_raises() -> None:
    with pytest.raises(ValidationError, match="must not carry a share ratio"):
        CorporateActionAdapter.validate_python(
            _dividend_kwargs(ratio_old_shares=1, ratio_new_shares=5)
        )


def test_dividend_without_cash_amount_raises() -> None:
    with pytest.raises(ValidationError, match="DIVIDEND requires cash_amount"):
        CorporateActionAdapter.validate_python(_dividend_kwargs(cash_amount=None))


def test_ratio_old_shares_zero_raises() -> None:
    with pytest.raises(ValidationError, match="greater_than"):
        CorporateActionAdapter.validate_python(_split_kwargs(ratio_old_shares=0))


def test_ratio_new_shares_over_max_raises() -> None:
    with pytest.raises(ValidationError, match="less_than_equal"):
        CorporateActionAdapter.validate_python(_split_kwargs(ratio_new_shares=10_001))


def test_free_text_ratio_field_rejected() -> None:
    with pytest.raises(ValidationError, match="extra_forbidden"):
        CorporateActionAdapter.validate_python(_split_kwargs(ratio="5:1"))


def test_manual_confidence_requires_evidence() -> None:
    with pytest.raises(ValidationError, match="requires non-empty evidence"):
        CorporateActionAdapter.validate_python(
            _split_kwargs(ratio_confidence="manual", evidence=None, source="MANUAL")
        )


def test_ex_date_required() -> None:
    kwargs = _split_kwargs()
    del kwargs["ex_date"]
    with pytest.raises(ValidationError, match="missing"):
        CorporateActionAdapter.validate_python(kwargs)


# --- subscription_price (Phase 4 / DATA-07) ----------------------------------------


def test_rights_without_subscription_price_raises() -> None:
    with pytest.raises(ValidationError, match="RIGHTS requires subscription_price"):
        CorporateActionAdapter.validate_python(_rights_kwargs(subscription_price=None))


def test_split_with_subscription_price_raises() -> None:
    with pytest.raises(ValidationError, match="must not carry subscription_price"):
        CorporateActionAdapter.validate_python(_split_kwargs(subscription_price=Decimal("100")))


def test_dividend_with_subscription_price_raises() -> None:
    with pytest.raises(ValidationError, match="must not carry subscription_price"):
        CorporateActionAdapter.validate_python(
            _dividend_kwargs(subscription_price=Decimal("100"))
        )


def test_subscription_price_zero_raises() -> None:
    with pytest.raises(ValidationError, match="greater_than"):
        CorporateActionAdapter.validate_python(_rights_kwargs(subscription_price=Decimal("0")))


def test_subscription_price_negative_raises() -> None:
    with pytest.raises(ValidationError, match="greater_than"):
        CorporateActionAdapter.validate_python(_rights_kwargs(subscription_price=Decimal("-1")))


def test_subscription_price_does_not_change_action_id() -> None:
    with_price = CorporateActionAdapter.validate_python(_rights_kwargs())
    same_id_kwargs = _rights_kwargs(subscription_price=Decimal("9999"))
    other_price = CorporateActionAdapter.validate_python(same_id_kwargs)
    assert with_price.action_id() == other_price.action_id()
