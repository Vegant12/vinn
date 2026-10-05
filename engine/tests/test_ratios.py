"""Tests for engine/compute/ratios.py -- 999.1 / D-04(b).

Mirrors test_indicators.py's split: fixture-derived unit tests for the pure arithmetic (no
database -- CI has no Postgres, the IND-04 constraint), syrupy golden-file snapshots pinning the
numeric output, and the two-snapshot RATIO_ENGINE_VER enforcement that makes an unversioned
formula change impossible to land green.
"""
from __future__ import annotations

import tempfile
from decimal import Decimal
from pathlib import Path
from typing import Any, cast

import psycopg
import pytest

import engine.compute.ratios as ratios_module
from engine.compute.ratio_registry import load_fundamental_ratios
from engine.compute.ratios import (
    NO_PRIOR_PERIOD,
    ZERO_DENOMINATOR,
    compute_ratios_from_payloads,
    evaluate_ratio,
)
from engine.compute.version import RATIO_ENGINE_VER
from engine.schema.fundamental_ratios import RatioDefinition
from engine.tests._xbrl_fixtures import (
    AS_OF,
    BBCA_FIXTURE,
    BBRI_BS_FIXTURE,
    BBRI_IS_FIXTURE,
    CBDK_FIXTURE,
    bbca_only,
    bbri_only,
    cbdk_only,
    merged_payload_from_fixture,
)

# The real fixtures are all dated 2025; this maps the period LABEL (used as the
# payloads_by_period key everywhere in ratios.py) to the `periode` argument
# merged_payload_from_fixture/run_for_filing expects.
_PERIODE_OF_PERIOD: dict[str, str] = {
    "2025FY": "audit",
    "2025Q1": "tw1",
    "2025Q2": "tw2",
    "2025Q3": "tw3",
}


def _payload_from_fixture(
    members: dict[str, bytes], ticker: str, period: str
) -> dict[str, dict[str, object]]:
    """Build one period's merged payload using the real ETL grouping, not a reimplementation.
    item_keys are unique across statements, so the merge across IS/BS/CF/RATIO is lossless."""
    periode = _PERIODE_OF_PERIOD[period]
    with tempfile.TemporaryDirectory() as raw_dir:
        return merged_payload_from_fixture(
            members, ticker=ticker, periode=periode, tmp_path=Path(raw_dir)
        )


def _bbca_payload() -> dict[str, dict[str, object]]:
    return _payload_from_fixture({"4220000.html": BBCA_FIXTURE.read_bytes()}, "BBCA", "2025FY")


def _cbdk_payload() -> dict[str, dict[str, object]]:
    return _payload_from_fixture({"instance.xbrl": CBDK_FIXTURE.read_bytes()}, "CBDK", "2025Q3")


def _bbri_payload() -> dict[str, dict[str, object]]:
    return _payload_from_fixture(
        {
            "4220000.html": BBRI_BS_FIXTURE.read_bytes(),
            "4312000.html": BBRI_IS_FIXTURE.read_bytes(),
        },
        "BBRI",
        "2025FY",
    )


def _rows_for(
    ticker: str, period: str, payload: dict[str, dict[str, object]]
) -> list[dict[str, object]]:
    registry = load_fundamental_ratios()
    return compute_ratios_from_payloads(
        {period: payload}, ticker=ticker, registry=registry, as_of=AS_OF
    )


def _row(rows: list[dict[str, object]], ratio_key: str) -> dict[str, object]:
    for row in rows:
        if row["ratio_key"] == ratio_key:
            return row
    raise AssertionError(f"no row for ratio_key={ratio_key!r}")


def _entry(value: str | None, prior: str | None = None) -> dict[str, object]:
    """One synthetic financials.payload entry, matching engine/etl/financials.py's shape."""
    return {
        "value": value,
        "context_ref": "CurrentYearInstant" if value is not None else None,
        "prior_value": prior,
        "prior_context_ref": "PriorYearInstant" if prior is not None else None,
        "xbrl_name": "idx-cor:Synthetic",
        "scale": None,
        "sign": None,
        "raw_text": None,
    }


def _synthetic_ratio(*, denominator_average: bool) -> RatioDefinition:
    """A minimal RatioDefinition built directly (not loaded from YAML) for the edge-case tests
    below -- numerator=cash_and_equivalents, denominator=total_equity, both real GENERAL-sector
    item_keys so RatioDefinition's own item_key-existence validator passes, but the specific
    combination is a test double, not a real registry entry (mirrors test_indicators.py's
    synthetic `_bar(...)` series, which are not real OHLCV either)."""
    return RatioDefinition(
        key="synthetic_ratio",
        sector="GENERAL",
        description="Synthetic ratio for edge-case tests -- not a real registry entry.",
        numerator=("cash_and_equivalents",),
        denominator=("total_equity",),
        denominator_average=denominator_average,
    )


# ---------------------------------------------------------------------------
# Real-fixture golden values
# ---------------------------------------------------------------------------


@bbca_only
def test_bbca_net_interest_margin_matches_the_expected_value() -> None:
    rows = _rows_for("BBCA", "2025FY", _bbca_payload())
    row = _row(rows, "net_interest_margin")
    assert row["value"] == Decimal("0.06050590")
    assert row["missing_inputs"] == ()


@bbca_only
def test_bbca_casa_ratio_matches_the_expected_value() -> None:
    rows = _rows_for("BBCA", "2025FY", _bbca_payload())
    row = _row(rows, "casa_ratio")
    assert row["value"] == Decimal("0.84221984")
    assert row["missing_inputs"] == ()


@bbca_only
def test_bbca_credit_cost_matches_the_expected_value() -> None:
    rows = _rows_for("BBCA", "2025FY", _bbca_payload())
    row = _row(rows, "credit_cost")
    assert row["value"] == Decimal("0.00506348")
    assert row["missing_inputs"] == ()


@cbdk_only
def test_cbdk_net_gearing_matches_the_expected_value() -> None:
    rows = _rows_for("CBDK", "2025Q3", _cbdk_payload())
    row = _row(rows, "net_gearing")
    assert row["value"] == Decimal("-0.32825514")
    assert row["missing_inputs"] == ()


@bbri_only
def test_credit_cost_falls_back_to_the_earning_asset_charge_for_bbri() -> None:
    # BBCA files the credit-cost charge as loan_impairment_charge; BBRI does not file that
    # tag at all and files earning_asset_impairment_charge instead -- the any_of group must
    # still resolve to a non-null value for BBRI.
    rows = _rows_for("BBRI", "2025FY", _bbri_payload())
    row = _row(rows, "credit_cost")
    assert row["value"] is not None
    assert row["missing_inputs"] == ()


@cbdk_only
def test_a_nil_filed_component_contributes_zero_not_a_gap() -> None:
    # CBDK's net-gearing debt basket has twelve components; the real filing carries several
    # of them nil (e.g. short_term_bank_loans -- CBDK genuinely has none). The ratio must
    # still be non-null: a filed nothing is zero, not a gap.
    rows = _rows_for("CBDK", "2025Q3", _cbdk_payload())
    row = _row(rows, "net_gearing")
    assert row["value"] is not None
    assert row["missing_inputs"] == ()


@bbca_only
def test_an_absent_component_nulls_the_ratio_and_is_named() -> None:
    payload = _bbca_payload()
    del payload["government_bonds"]
    registry = load_fundamental_ratios()
    definition = next(r for r in registry.ratios if r.key == "net_interest_margin")
    value, missing_inputs = evaluate_ratio(definition, payload)
    assert value is None
    assert "government_bonds" in missing_inputs


# ---------------------------------------------------------------------------
# Synthetic edge cases: gap-versus-zero, averaging, zero denominator
# ---------------------------------------------------------------------------


def test_zero_denominator_nulls_with_a_named_reason() -> None:
    definition = _synthetic_ratio(denominator_average=False)
    payload = {
        "cash_and_equivalents": _entry("100"),
        "total_equity": _entry("0"),
    }
    value, missing_inputs = evaluate_ratio(definition, payload)
    assert value is None
    assert missing_inputs == (ZERO_DENOMINATOR,)


def test_denominator_average_uses_the_mean_of_current_and_prior() -> None:
    definition = _synthetic_ratio(denominator_average=True)
    payload = {
        "cash_and_equivalents": _entry("15"),
        "total_equity": _entry("200", prior="100"),
    }
    value, missing_inputs = evaluate_ratio(definition, payload)
    assert missing_inputs == ()
    assert value == Decimal("0.10000000")  # 15 / mean(200, 100) == 15 / 150


def test_missing_prior_period_nulls_an_averaged_ratio() -> None:
    definition = _synthetic_ratio(denominator_average=True)
    payload = {
        "cash_and_equivalents": _entry("15"),
        "total_equity": _entry("200"),  # no prior_value at all
    }
    value, missing_inputs = evaluate_ratio(definition, payload)
    assert value is None
    assert missing_inputs == (NO_PRIOR_PERIOD,)


# ---------------------------------------------------------------------------
# Sector partitioning and row bookkeeping
# ---------------------------------------------------------------------------


@bbca_only
@cbdk_only
def test_bank_ticker_yields_three_ratios_and_general_yields_one() -> None:
    # IND-08: `_q` discrete-quarter rows are additive; this test pins the per-period keys.
    bbca_rows = [
        r
        for r in _rows_for("BBCA", "2025FY", _bbca_payload())
        if not str(r["ratio_key"]).endswith("_q")
    ]
    cbdk_rows = _rows_for("CBDK", "2025Q3", _cbdk_payload())
    assert len(bbca_rows) == 3
    assert len(cbdk_rows) == 1
    assert {row["ratio_key"] for row in bbca_rows} == {
        "net_interest_margin",
        "casa_ratio",
        "credit_cost",
    }
    assert {row["ratio_key"] for row in cbdk_rows} == {"net_gearing"}


@bbca_only
def test_every_row_carries_ratio_engine_ver_and_source() -> None:
    rows = _rows_for("BBCA", "2025FY", _bbca_payload())
    assert rows
    assert all(row["engine_ver"] == RATIO_ENGINE_VER for row in rows)
    assert all(row["source"] == "COMPUTED" for row in rows)


# ---------------------------------------------------------------------------
# Golden-file snapshots and the two-snapshot RATIO_ENGINE_VER gate
# ---------------------------------------------------------------------------


def _all_fixture_rows() -> list[dict[str, object]]:
    registry = load_fundamental_ratios()
    rows: list[dict[str, object]] = []
    rows += compute_ratios_from_payloads(
        {"2025FY": _bbca_payload()}, ticker="BBCA", registry=registry, as_of=AS_OF
    )
    rows += compute_ratios_from_payloads(
        {"2025FY": _bbri_payload()}, ticker="BBRI", registry=registry, as_of=AS_OF
    )
    rows += compute_ratios_from_payloads(
        {"2025Q3": _cbdk_payload()}, ticker="CBDK", registry=registry, as_of=AS_OF
    )
    return rows


@bbca_only
@bbri_only
@cbdk_only
def test_ratio_payload_snapshot(snapshot: Any) -> None:
    """The regression signal: every computed row for BBCA/BBRI/CBDK, snapshotted."""
    rows = _all_fixture_rows()
    assert all(r["engine_ver"] == RATIO_ENGINE_VER for r in rows)
    assert rows == snapshot


def test_ratio_engine_ver_snapshot(snapshot: Any) -> None:
    """Two independent snapshots exist: the ratio payload above, and this bare snapshot of
    RATIO_ENGINE_VER. A formula change moves the payload values, so the payload snapshot goes
    red -- that is the regression signal. Regenerating it with --snapshot-update makes it green
    again, which on its own would let an unversioned change land. This second snapshot is why
    that does not work: RATIO_ENGINE_VER has to be bumped too, and bumping it turns THIS
    snapshot red until it is regenerated in the same pass.

    So the only green state is "formula changed AND RATIO_ENGINE_VER bumped AND both snapshots
    regenerated", which is exactly the three-part commit engine/compute/version.py demands.
    """
    assert RATIO_ENGINE_VER == snapshot  # noqa: SIM300


def test_registry_shape_snapshot(snapshot: Any) -> None:
    """policy/fundamental-ratios.yml is an INPUT to the computation -- editing a basket there
    changes stored values just as surely as editing Python. Snapshotting the registry's shape
    makes a silent basket edit fail here, which drags in the RATIO_ENGINE_VER bump too."""
    registry = load_fundamental_ratios()
    assert registry.model_dump(mode="json") == snapshot


# ---------------------------------------------------------------------------
# DB shell parity
# ---------------------------------------------------------------------------


@bbca_only
def test_compute_ratios_matches_compute_ratios_from_payloads(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Mirrors test_indicators.py::test_compute_from_bars_matches_compute_indicators:
    monkeypatch load_payloads to return the fixture payloads and assert the DB shell
    reproduces the pure function exactly, proving the shell holds no arithmetic of its own."""
    payloads_by_period = {"2025FY": _bbca_payload()}

    def _fake_load_payloads(
        conn: object, *, ticker: str, periods: object = None
    ) -> dict[str, dict[str, dict[str, object]]]:
        return payloads_by_period

    monkeypatch.setattr(ratios_module, "load_payloads", _fake_load_payloads)

    registry = load_fundamental_ratios()
    expected = compute_ratios_from_payloads(
        payloads_by_period, ticker="BBCA", registry=registry, as_of=AS_OF
    )
    actual = ratios_module.compute_ratios(
        cast("psycopg.Connection[Any]", object()), ticker="BBCA", as_of=AS_OF, registry=registry
    )
    assert actual == expected
