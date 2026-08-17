"""engine/tests/test_indicator_schema.py -- IND-01/02/03 contract tests for
engine/schema/indicator.py (04-01-PLAN Task 3).

All offline -- no database, no network. `test_indicator_columns_match_schema_sql` is the one
test that reads `infra/schema.sql` directly, binding `INDICATOR_COLUMNS` to the `indicators`
DDL so the model and the table cannot silently drift apart.
"""
from __future__ import annotations

import datetime as dt
import re
from pathlib import Path

import pytest
from pydantic import ValidationError

from engine.schema.indicator import ADTV20_SOURCE, INDICATOR_COLUMNS, IndicatorRow

SCHEMA_PATH = Path(__file__).resolve().parents[2] / "infra" / "schema.sql"
SCHEMA_TEXT = SCHEMA_PATH.read_text(encoding="utf-8")


def _minimal_kwargs(**overrides: object) -> dict[str, object]:
    kwargs: dict[str, object] = {
        "ticker": "BBCA",
        "ts": dt.date(2026, 1, 2),
        "engine_ver": "v1",
        "as_of": dt.date(2026, 1, 2),
    }
    kwargs.update(overrides)
    return kwargs


def test_minimal_row_validates() -> None:
    row = IndicatorRow(**_minimal_kwargs())  # type: ignore[arg-type]
    assert row.ticker == "BBCA"
    assert row.source == "COMPUTED"


def test_unknown_extra_key_raises() -> None:
    with pytest.raises(ValidationError):
        IndicatorRow(**_minimal_kwargs(bogus_field="x"))  # type: ignore[arg-type]


def test_lowercase_ticker_raises() -> None:
    with pytest.raises(ValidationError):
        IndicatorRow(**_minimal_kwargs(ticker="bbca"))  # type: ignore[arg-type]


def test_uppercase_ticker_validates() -> None:
    row = IndicatorRow(**_minimal_kwargs(ticker="BBCA"))  # type: ignore[arg-type]
    assert row.ticker == "BBCA"


def test_adtv20_idr_without_source_raises() -> None:
    with pytest.raises(ValidationError):
        IndicatorRow(**_minimal_kwargs(adtv20_idr=1_000_000_000, adtv20_source=None))  # type: ignore[arg-type]


def test_adtv20_idr_with_source_validates() -> None:
    row = IndicatorRow(
        **_minimal_kwargs(adtv20_idr=1_000_000_000, adtv20_source=ADTV20_SOURCE)  # type: ignore[arg-type]
    )
    assert row.adtv20_idr == 1_000_000_000
    assert row.adtv20_source == ADTV20_SOURCE


def test_adtv20_source_unknown_literal_raises() -> None:
    with pytest.raises(ValidationError):
        IndicatorRow(
            **_minimal_kwargs(adtv20_idr=1_000_000_000, adtv20_source="SOMETHING_ELSE")  # type: ignore[arg-type]
        )


def test_engine_ver_empty_string_raises() -> None:
    with pytest.raises(ValidationError):
        IndicatorRow(**_minimal_kwargs(engine_ver=""))  # type: ignore[arg-type]


def test_indicator_columns_match_schema_sql() -> None:
    """INDICATOR_COLUMNS is what engine/compute/indicators.py upserts. If the model and the
    DDL drift, every write fails at runtime -- catch it here instead."""
    marker = "CREATE TABLE IF NOT EXISTS indicators ("
    start = SCHEMA_TEXT.index(marker)
    end = SCHEMA_TEXT.index("\n);", start)
    body = SCHEMA_TEXT[start : end + len("\n);")]
    for column in INDICATOR_COLUMNS:
        assert re.search(rf"^\s+{column}\s", body, re.M), f"{column} missing from indicators DDL"
