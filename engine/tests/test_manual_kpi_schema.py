"""engine/tests/test_manual_kpi_schema.py -- DATA-19. ManualKpiEntry schema tests."""
from __future__ import annotations

import typing
from decimal import Decimal

import pytest
from pydantic import ValidationError

from engine.schema.manual_kpi import (
    KPI_BASES,
    KPI_UNITS,
    KpiBasis,
    KpiUnit,
    ManualKpiAdapter,
    ManualKpiEntry,
)


def _valid() -> dict[str, object]:
    return {
        "schema_version": 1,
        "ticker": "CBDK",
        "kpi_key": "marketing_sales",
        "period": "2026Q2",
        "basis": "discrete_quarter",
        "value": "1250000000000",
        "unit": "IDR",
        "disclosed_on": "2026-07-30",
        "source_title": "CBDK 2Q26 investor update",
        "source_url": "https://example.com/cbdk-2q26.pdf",
        "source": "MANUAL",
        "entered_at": "2026-08-01T09:00:00+00:00",
        "entered_reason": "not an XBRL fact",
    }


def _bad(**over: object) -> dict[str, object]:
    d = _valid()
    d.update(over)
    return d


def test_valid_entry_validates() -> None:
    e = ManualKpiAdapter.validate_python(_valid())
    assert isinstance(e, ManualKpiEntry)
    assert e.value == Decimal("1250000000000")


def test_cumulative_ytd_basis_rejected() -> None:
    with pytest.raises(ValidationError):
        ManualKpiAdapter.validate_python(_bad(basis="cumulative_ytd"))


def test_discrete_quarter_with_fy_period_rejected() -> None:
    with pytest.raises(ValidationError):
        ManualKpiAdapter.validate_python(_bad(period="2026FY"))


def test_point_in_time_with_fy_period_accepted() -> None:
    e = ManualKpiAdapter.validate_python(_bad(basis="point_in_time", period="2026FY"))
    assert e.period == "2026FY"


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("ticker", "cbdk"),
        ("ticker", "CBDKX"),
        ("kpi_key", "Marketing-Sales"),
        ("period", "2026Q5"),
    ],
)
def test_pattern_violations_rejected(field: str, value: str) -> None:
    with pytest.raises(ValidationError):
        ManualKpiAdapter.validate_python(_bad(**{field: value}))


@pytest.mark.parametrize("url", ["ftp://x", ""])
def test_bad_source_url_rejected(url: str) -> None:
    with pytest.raises(ValidationError):
        ManualKpiAdapter.validate_python(_bad(source_url=url))


def test_missing_source_url_rejected() -> None:
    d = _valid()
    del d["source_url"]
    with pytest.raises(ValidationError):
        ManualKpiAdapter.validate_python(d)


def test_disclosed_after_entered_rejected() -> None:
    with pytest.raises(ValidationError):
        ManualKpiAdapter.validate_python(_bad(disclosed_on="2026-08-02"))


def test_naive_entered_at_rejected() -> None:
    with pytest.raises(ValidationError):
        ManualKpiAdapter.validate_python(_bad(entered_at="2026-08-01T09:00:00"))


@pytest.mark.parametrize("value", ["NaN", "Infinity", "1.1234567"])
def test_bad_value_rejected(value: str) -> None:
    with pytest.raises(ValidationError):
        ManualKpiAdapter.validate_python(_bad(value=value))


@pytest.mark.parametrize("field", ["source_title", "entered_reason"])
def test_multiline_text_rejected(field: str) -> None:
    with pytest.raises(ValidationError):
        ManualKpiAdapter.validate_python(_bad(**{field: "a\nb"}))


def test_control_char_in_url_rejected() -> None:
    with pytest.raises(ValidationError):
        ManualKpiAdapter.validate_python(_bad(source_url="https://x.com/\x01"))


def test_long_source_title_rejected() -> None:
    with pytest.raises(ValidationError):
        ManualKpiAdapter.validate_python(_bad(source_title="x" * 201))


def test_extra_key_rejected() -> None:
    with pytest.raises(ValidationError):
        ManualKpiAdapter.validate_python(_bad(notes="hi"))


def test_json_round_trip() -> None:
    e = ManualKpiAdapter.validate_python(_valid())
    assert ManualKpiAdapter.validate_json(e.model_dump_json()) == e


def test_constants_match_literals() -> None:
    assert set(KPI_BASES) == set(typing.get_args(KpiBasis))
    assert set(KPI_UNITS) == set(typing.get_args(KpiUnit))
