"""engine/tests/test_risk_verdict_schema.py -- RISK-02, RISK-03, RISK-05, RISK-06 contract
tests for RiskVerdictRow. No database; pure Pydantic model tests (05-01-PLAN Task 2)."""
from __future__ import annotations

import datetime as dt

import pytest
from pydantic import ValidationError

from engine.schema.risk_verdict import (
    BOOK_SUBJECT,
    CHECK_IDS,
    RETIRED_CHECK_IDS,
    RISK_VERDICT_COLUMNS,
    RiskVerdictRow,
)


def _row(**overrides: object) -> RiskVerdictRow:
    defaults: dict[str, object] = dict(
        ts=dt.date(2026, 1, 2),
        check_id="liquidity",
        subject="BBCA",
        verdict="PASS",
        ruleset_ver="2.0.0",
        as_of=dt.date(2026, 1, 2),
    )
    defaults.update(overrides)
    return RiskVerdictRow.model_validate(defaults)


def test_pass_row_with_only_required_fields_validates() -> None:
    row = _row()
    assert row.verdict == "PASS"
    assert row.grandfathered is False
    assert row.evidence == {}
    assert row.limit_value is None
    assert row.observed_value is None


def test_grandfathered_block_rejected() -> None:
    with pytest.raises(ValidationError):
        _row(verdict="BLOCK", grandfathered=True)


def test_grandfathered_pass_rejected() -> None:
    with pytest.raises(ValidationError):
        _row(verdict="PASS", grandfathered=True)


def test_grandfathered_warn_validates() -> None:
    row = _row(verdict="WARN", grandfathered=True)
    assert row.grandfathered is True
    assert row.verdict == "WARN"


def test_correlated_cluster_with_ticker_subject_rejected() -> None:
    with pytest.raises(ValidationError):
        _row(check_id="correlated_cluster", subject="BBCA")


def test_liquidity_with_book_subject_rejected() -> None:
    # "BOOK" is itself 4 uppercase letters and would otherwise coincidentally match the
    # ticker pattern -- the reserved sentinel is explicitly excluded regardless.
    with pytest.raises(ValidationError):
        _row(check_id="liquidity", subject=BOOK_SUBJECT)


def test_liquidity_with_short_subject_rejected() -> None:
    with pytest.raises(ValidationError):
        _row(check_id="liquidity", subject="AB")


def test_unknown_check_id_rejected() -> None:
    with pytest.raises(ValidationError):
        _row(check_id="bogus_check", subject="BBCA")


def test_extra_key_rejected() -> None:
    with pytest.raises(ValidationError):
        _row(unexpected_field="nope")


def test_risk_verdict_columns_order() -> None:
    assert RISK_VERDICT_COLUMNS == (
        "ts", "check_id", "subject", "verdict", "limit_value", "observed_value",
        "grandfathered", "evidence", "ruleset_ver", "source", "as_of",
    )


@pytest.mark.parametrize("retired_id", sorted(RETIRED_CHECK_IDS))
def test_retired_check_ids_rejected(retired_id: str) -> None:
    with pytest.raises(ValidationError):
        _row(check_id=retired_id, subject="BBCA")


def test_check_ids_are_the_three_live_checks() -> None:
    assert CHECK_IDS == ("liquidity", "ticker_flag", "correlated_cluster")
    assert set(CHECK_IDS).isdisjoint(RETIRED_CHECK_IDS)
