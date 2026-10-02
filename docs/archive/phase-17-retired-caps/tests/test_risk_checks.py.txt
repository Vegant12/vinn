"""engine/tests/test_risk_checks.py -- RISK-01..06. No database; pure functions over
BookSnapshot builder helpers and the real policy/positions files.
"""
from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest

from engine.brief.render import _CONTRIBUTOR_KEYS, _contributing_line
from engine.risk.book import BookSnapshot, FlagsSnapshot, TickerRisk
from engine.risk.checks import (
    check_correlated_cluster,
    check_liquidity,
    check_sector,
    check_single_position,
    check_ticker_flag,
    check_top5_concentration,
    run_checks,
)
from engine.risk.grandfather import load_grandfathered
from engine.risk.portfolio import PortfolioValue, position_value_idr
from engine.risk.version import RISK_RULESET_VER
from engine.schema.grandfathered import GrandfatheredFile
from engine.schema.indicator import ADTV20_SOURCE
from engine.schema.position import PositionHolding
from engine.schema.risk_verdict import BOOK_SUBJECT, RiskVerdictRowAdapter

REPO_ROOT = Path(__file__).resolve().parents[2]
GRANDFATHERED_PATH = REPO_ROOT / "policy" / "grandfathered_breaches.yml"

# The real book (policy/IPS.md "## Grandfathered Breaches", positions/*.md), reused across
# most of this file so tests exercise real policy data rather than invented numbers.
REAL_PORTFOLIO = PortfolioValue(total_equity_idr=523_049_803, as_of=dt.date(2026, 8, 17))
DAY = dt.date(2026, 8, 17)


# --- builder helpers -------------------------------------------------------------------


def _position(**overrides: Any) -> PositionHolding:
    defaults: dict[str, Any] = dict(
        ticker="TEST",
        security_id=uuid4(),
        name="Test Co",
        sector="Financials",
        status="HOLDING",
        first_covered=dt.date(2025, 1, 1),
        last_reviewed=dt.date(2026, 1, 1),
        model_version="human",
        rating="HOLD",
        conviction=3,
        thesis_status="INTACT",
        analyst_coverage="THIN",
        horizon_days=365,
        position_cap_pct=15.0,
        current_weight_pct=5.0,
        invalidators=["x"],
    )
    defaults.update(overrides)
    return PositionHolding(**defaults)


def _flags(**overrides: Any) -> FlagsSnapshot:
    defaults: dict[str, Any] = dict(
        ts=DAY,
        uma=False,
        suspended=False,
        special_notation=(),
        full_call_auction=False,
        listing_board="Main",
        limit_hit=None,
    )
    defaults.update(overrides)
    return FlagsSnapshot(**defaults)


def _ticker_risk(**overrides: Any) -> TickerRisk:
    defaults: dict[str, Any] = dict(
        position=_position(),
        adtv20_idr=5_000_000_000,
        adtv20_source=ADTV20_SOURCE,
        flags=_flags(),
    )
    defaults.update(overrides)
    return TickerRisk(**defaults)


def _grandfathered() -> GrandfatheredFile:
    return load_grandfathered(GRANDFATHERED_PATH)


def _book(*ticker_risks: TickerRisk, **overrides: Any) -> BookSnapshot:
    defaults: dict[str, Any] = dict(
        day=DAY,
        as_of=DAY,
        portfolio=REAL_PORTFOLIO,
        tickers=tuple(ticker_risks),
        grandfathered=_grandfathered(),
        clusters=None,
    )
    defaults.update(overrides)
    return BookSnapshot(**defaults)


def _real_book(**overrides: Any) -> BookSnapshot:
    """The real three-position book: BBCA 28.7/cap15, BBRI 42.2/cap30, CBDK 9.6/cap15."""
    bbca = _ticker_risk(
        position=_position(
            ticker="BBCA",
            sector="Financials",
            conviction=3,
            position_cap_pct=15.0,
            current_weight_pct=28.7,
        )
    )
    bbri = _ticker_risk(
        position=_position(
            ticker="BBRI",
            sector="Financials",
            conviction=4,
            position_cap_pct=30.0,
            current_weight_pct=42.2,
        )
    )
    cbdk = _ticker_risk(
        position=_position(
            ticker="CBDK",
            sector="Properties & Real Estate",
            conviction=3,
            position_cap_pct=15.0,
            current_weight_pct=9.6,
        )
    )
    return _book(bbca, bbri, cbdk, **overrides)


# --- Task 1: check_single_position, check_sector ---------------------------------------


def test_concentration() -> None:
    """The real three-position book: BBCA and BBRI WARN+grandfathered, CBDK PASSes."""
    rows = check_single_position(_real_book())
    by_ticker = {r.subject: r for r in rows}
    assert by_ticker["BBCA"].verdict == "WARN"
    assert by_ticker["BBCA"].grandfathered is True
    assert by_ticker["BBRI"].verdict == "WARN"
    assert by_ticker["BBRI"].grandfathered is True
    assert by_ticker["CBDK"].verdict == "PASS"
    assert by_ticker["CBDK"].grandfathered is False


def test_grandfather() -> None:
    """A breach on a subject not named in grandfathered_breaches.yml BLOCKs; a named
    breach BLOCKs once it deepens past tolerance; a named breach within tolerance WARNs."""
    f = _grandfathered()

    cbdk_over = _ticker_risk(
        position=_position(ticker="CBDK", position_cap_pct=15.0, current_weight_pct=20.0)
    )
    row = check_single_position(_book(cbdk_over, grandfathered=f))[0]
    assert row.verdict == "BLOCK"
    assert row.grandfathered is False

    bbca_far_over = _ticker_risk(
        position=_position(ticker="BBCA", position_cap_pct=15.0, current_weight_pct=40.0)
    )
    row = check_single_position(_book(bbca_far_over, grandfathered=f))[0]
    assert row.verdict == "BLOCK"
    assert row.grandfathered is False

    bbca_within_tolerance = _ticker_risk(
        position=_position(ticker="BBCA", position_cap_pct=15.0, current_weight_pct=31.0)
    )
    row = check_single_position(_book(bbca_within_tolerance, grandfathered=f))[0]
    assert row.verdict == "WARN"
    assert row.grandfathered is True


def test_check_single_position_emits_one_row_per_ticker() -> None:
    rows = check_single_position(_real_book())
    assert len(rows) == 3
    assert {r.subject for r in rows} == {"BBCA", "BBRI", "CBDK"}


def test_check_single_position_zero_weight_book_still_emits_pass_rows() -> None:
    zero = _ticker_risk(
        position=_position(ticker="TEST", position_cap_pct=15.0, current_weight_pct=0.0)
    )
    rows = check_single_position(_book(zero))
    assert len(rows) == 1
    assert rows[0].verdict == "PASS"


def test_cap_coupling_ok_false_for_mismatched_conviction_cap() -> None:
    """conviction=4 with a 15% cap does not match IPS.md's mapping -- flagged, not blocked;
    the verdict is still driven only by weight vs. cap."""
    mismatched = _ticker_risk(
        position=_position(
            ticker="TEST", conviction=4, position_cap_pct=15.0, current_weight_pct=5.0
        )
    )
    row = check_single_position(_book(mismatched))[0]
    assert row.evidence["cap_coupling_ok"] is False
    assert row.evidence["cap_coupling_note"] is not None
    assert row.verdict == "PASS"  # 5.0 <= 15.0 regardless of the coupling mismatch


def test_cap_coupling_ok_true_for_matched_conviction_cap() -> None:
    matched = _ticker_risk(
        position=_position(
            ticker="TEST", conviction=2, position_cap_pct=15.0, current_weight_pct=5.0
        )
    )
    row = check_single_position(_book(matched))[0]
    assert row.evidence["cap_coupling_ok"] is True
    assert row.evidence["cap_coupling_note"] is None


def test_check_single_position_grandfathered_evidence_has_grandfathered_weight() -> None:
    row = {r.subject: r for r in check_single_position(_real_book())}["BBCA"]
    assert row.evidence["grandfathered_weight_pct"] == 28.7


def test_check_sector_real_book_financials_warns_grandfathered() -> None:
    rows = check_sector(_real_book())
    by_sector = {r.subject: r for r in rows}
    financials = by_sector["Financials"]
    assert financials.verdict == "WARN"
    assert financials.grandfathered is True
    assert financials.evidence["total_weight_pct"] == pytest.approx(70.9)
    assert financials.evidence["members"] == ["BBCA", "BBRI"]


def test_check_sector_non_financials_sector_passes() -> None:
    rows = check_sector(_real_book())
    by_sector = {r.subject: r for r in rows}
    properties = by_sector["Properties & Real Estate"]
    assert properties.verdict == "PASS"
    assert properties.grandfathered is False


def test_check_sector_synthetic_deepened_breach_blocks() -> None:
    """Financials past 70.9 + 5.0 tolerance blocks rather than warns."""
    f = _grandfathered()
    bbca = _ticker_risk(
        position=_position(ticker="BBCA", sector="Financials", current_weight_pct=50.0)
    )
    bbri = _ticker_risk(
        position=_position(ticker="BBRI", sector="Financials", current_weight_pct=30.0)
    )
    rows = check_sector(_book(bbca, bbri, grandfathered=f))
    assert rows[0].verdict == "BLOCK"
    assert rows[0].grandfathered is False


def test_check_sector_unnamed_sector_over_cap_blocks() -> None:
    a = _ticker_risk(
        position=_position(ticker="AAAA", sector="Energy", current_weight_pct=30.0)
    )
    b = _ticker_risk(
        position=_position(ticker="BBBB", sector="Energy", current_weight_pct=30.0)
    )
    rows = check_sector(_book(a, b))
    assert rows[0].subject == "Energy"
    assert rows[0].verdict == "BLOCK"
    assert rows[0].grandfathered is False


def test_check_sector_zero_weight_book_still_emits_pass_row() -> None:
    zero = _ticker_risk(
        position=_position(ticker="TEST", sector="Energy", current_weight_pct=0.0)
    )
    rows = check_sector(_book(zero))
    assert len(rows) == 1
    assert rows[0].verdict == "PASS"


# --- Task 2: check_top5_concentration, check_liquidity, check_ticker_flag --------------


def test_check_liquidity_pass_boundary_real_bbca_weight() -> None:
    """The real BBCA weight (28.7%) against a chosen adtv20_idr -- assert the boundary
    literally, one rupiah either side of `allowed`."""
    pv = position_value_idr(28.7, REAL_PORTFOLIO)
    passing_adtv = 5 * pv
    blocking_adtv = 5 * (pv - 1)

    passing = _ticker_risk(
        position=_position(ticker="BBCA", current_weight_pct=28.7), adtv20_idr=passing_adtv
    )
    row = check_liquidity(_book(passing))[0]
    assert row.verdict == "PASS"
    assert row.evidence["allowed_value_idr"] == pv

    blocking = _ticker_risk(
        position=_position(ticker="BBCA", current_weight_pct=28.7), adtv20_idr=blocking_adtv
    )
    row = check_liquidity(_book(blocking))[0]
    assert row.verdict == "BLOCK"
    assert row.evidence["allowed_value_idr"] == pv - 1


@pytest.mark.parametrize(
    "adtv20_idr,adtv20_source,expected_reason_substr",
    [
        (None, ADTV20_SOURCE, "null"),
        (1_000_000, None, "provenance"),
        (1_000_000, "SOMETHING_ELSE", "provenance"),
        (0, ADTV20_SOURCE, "not positive"),
    ],
)
def test_liquidity_fail_closed(
    adtv20_idr: int | None, adtv20_source: str | None, expected_reason_substr: str
) -> None:
    tr = _ticker_risk(adtv20_idr=adtv20_idr, adtv20_source=adtv20_source)
    row = check_liquidity(_book(tr))[0]
    assert row.verdict == "BLOCK"
    reason = row.evidence["fail_closed_reason"]
    assert isinstance(reason, str)
    assert expected_reason_substr in reason


def test_liquidity_fail_closed_reasons_are_distinct() -> None:
    cases = [
        _ticker_risk(adtv20_idr=None, adtv20_source=ADTV20_SOURCE),
        _ticker_risk(adtv20_idr=1_000_000, adtv20_source=None),
        _ticker_risk(adtv20_idr=1_000_000, adtv20_source="SOMETHING_ELSE"),
        _ticker_risk(adtv20_idr=0, adtv20_source=ADTV20_SOURCE),
    ]
    reasons = [check_liquidity(_book(tr))[0].evidence["fail_closed_reason"] for tr in cases]
    assert all(r is not None for r in reasons)
    assert len(set(reasons)) == 4


def test_check_liquidity_emits_one_row_per_ticker() -> None:
    rows = check_liquidity(_real_book())
    assert len(rows) == 3


def test_top5_concentration_real_book_passes() -> None:
    """28.7 + 42.2 + 9.6 = 80.5, the exact figure IPS.md's own table records."""
    row = check_top5_concentration(_real_book())[0]
    assert row.subject == BOOK_SUBJECT
    assert row.verdict == "PASS"
    assert row.evidence["total_weight_pct"] == pytest.approx(80.5)


def test_top5_concentration_six_position_book_sums_five_largest() -> None:
    weights = [20.0, 18.0, 16.0, 14.0, 12.0, 10.0]
    tickers = [
        _ticker_risk(position=_position(ticker=f"{chr(65 + i) * 4}", current_weight_pct=w))
        for i, w in enumerate(weights)
    ]
    row = check_top5_concentration(_book(*tickers))[0]
    members = row.evidence["members"]
    assert isinstance(members, list)
    assert row.evidence["book_size"] == 6
    assert len(members) == 5
    assert row.evidence["total_weight_pct"] == pytest.approx(80.0)  # excludes the smallest


def test_top5_concentration_at_95_percent_warns_never_blocks() -> None:
    only = _ticker_risk(position=_position(ticker="AAAA", current_weight_pct=95.0))
    row = check_top5_concentration(_book(only))[0]
    assert row.verdict == "WARN"
    assert row.grandfathered is False


def test_top5_concentration_empty_book_passes_at_zero() -> None:
    row = check_top5_concentration(_book())[0]
    assert row.verdict == "PASS"
    assert row.evidence["total_weight_pct"] == 0
    assert row.evidence["members"] == []


@pytest.mark.parametrize(
    "flag_kwargs,expected_raised",
    [
        ({"uma": True}, ["uma"]),
        ({"suspended": True}, ["suspended"]),
        ({"full_call_auction": True}, ["full_call_auction"]),
        ({"special_notation": ("B",)}, ["special_notation"]),
    ],
)
def test_flag_blocks(flag_kwargs: dict[str, Any], expected_raised: list[str]) -> None:
    tr = _ticker_risk(flags=_flags(**flag_kwargs))
    row = check_ticker_flag(_book(tr))[0]
    assert row.verdict == "BLOCK"
    assert row.evidence["raised"] == expected_raised
    assert row.grandfathered is False


def test_flag_blocks_all_false_passes() -> None:
    tr = _ticker_risk(flags=_flags())
    row = check_ticker_flag(_book(tr))[0]
    assert row.verdict == "PASS"
    assert row.evidence["raised"] == []


def test_flag_blocks_missing_flags_row_blocks() -> None:
    tr = _ticker_risk(flags=None)
    row = check_ticker_flag(_book(tr))[0]
    assert row.verdict == "BLOCK"
    assert row.evidence["fail_closed_reason"] == "no ticker_flags row for this date"
    assert row.grandfathered is False


def test_check_ticker_flag_emits_one_row_per_ticker() -> None:
    rows = check_ticker_flag(_real_book())
    assert len(rows) == 3
    assert all(r.verdict == "PASS" for r in rows)
    assert all(r.grandfathered is False for r in rows)


# --- Task 3: run_checks, the RISK-06 assembler ------------------------------------------


def _clean_book() -> BookSnapshot:
    """One position, well inside every cap, healthy liquidity, no flags -- the fully
    compliant book test_pass_is_recorded needs."""
    position = _position(
        ticker="AAAA",
        sector="Energy",
        conviction=4,
        position_cap_pct=30.0,
        current_weight_pct=5.0,
    )
    tr = _ticker_risk(position=position, adtv20_idr=5_000_000_000, flags=_flags())
    return _book(tr)


def test_pass_is_recorded() -> None:
    """A clean book yields rows, not silence -- RISK-06's whole point. Exactly one row per
    check: single_position + sector + top5_concentration + liquidity + ticker_flag = 5."""
    rows = run_checks(_clean_book())
    assert len(rows) == 5
    assert all(r.verdict == "PASS" for r in rows)


def test_run_checks_emits_one_row_per_check_and_subject() -> None:
    rows = run_checks(_real_book())
    pairs = [(r.check_id, r.subject) for r in rows]
    assert len(pairs) == len(set(pairs))
    assert {r.check_id for r in rows} == {
        "single_position",
        "sector",
        "top5_concentration",
        "liquidity",
        "ticker_flag",
    }


def test_run_checks_omits_correlated_cluster_when_not_measured() -> None:
    # clusters=None ("not measured") must not be silently treated as "measured, no cluster
    # found" -- run_checks omits the correlated_cluster rows entirely rather than fabricating
    # a PASS for a check that never ran.
    rows = run_checks(_real_book())
    assert not any(r.check_id == "correlated_cluster" for r in rows)


def test_every_row_validates_against_the_schema() -> None:
    rows = run_checks(_real_book())
    assert len(rows) > 0
    for row in rows:
        RiskVerdictRowAdapter.validate_python(row.model_dump())


def test_every_row_carries_the_ruleset_version() -> None:
    rows = run_checks(_real_book())
    assert all(r.ruleset_ver == RISK_RULESET_VER for r in rows)


def test_grandfathered_rows_are_always_warn() -> None:
    rows = run_checks(_real_book())
    assert any(r.grandfathered for r in rows)  # the real book has grandfathered breaches
    assert all(r.verdict == "WARN" for r in rows if r.grandfathered)


def test_book_with_no_holdings_still_emits_book_level_rows() -> None:
    rows = run_checks(_book())
    assert len(rows) == 1
    assert rows[0].check_id == "top5_concentration"
    assert rows[0].subject == BOOK_SUBJECT
    assert rows[0].verdict == "PASS"


def test_check_correlated_cluster_passes_when_no_cluster_measured() -> None:
    """`clusters=()` means "measured, no cluster found" -- a real plan-05-08 PASS row, not
    the plan-05-07-era placeholder's NotImplementedError."""
    row = check_correlated_cluster(_real_book(clusters=()))[0]
    assert row.verdict == "PASS"
    assert row.subject == BOOK_SUBJECT
    assert row.grandfathered is False


def test_check_correlated_cluster_warns_when_a_cluster_is_present() -> None:
    clusters = (("AAAA", "BBBB", "CCCC"),)
    row = check_correlated_cluster(_real_book(clusters=clusters))[0]
    assert row.verdict == "WARN"
    assert row.evidence["clusters"] == [["AAAA", "BBBB", "CCCC"]]


def test_run_checks_calls_correlated_cluster_when_clusters_measured() -> None:
    """`clusters=()` means "measured, no cluster found" -- run_checks reaches
    check_correlated_cluster in that case and gets a written PASS row, rather than silently
    skipping the check the way it does when book.clusters is None."""
    rows = run_checks(_real_book(clusters=()))
    correlated = [r for r in rows if r.check_id == "correlated_cluster"]
    assert len(correlated) == 1
    assert correlated[0].verdict == "PASS"


def test_correlated_cluster_evidence_renders_in_the_brief() -> None:
    """WA-02 (06-VERIFICATION.md Data-Flow Trace): the only end-to-end test in the repo
    proving the real check_correlated_cluster producer and the real _contributing_line
    consumer agree on an evidence key -- no hand-written evidence dict in between."""
    rows = check_correlated_cluster(_real_book(clusters=(("BBCA", "BBRI"),)))
    row = rows[0]
    assert row.verdict == "WARN"
    assert row.subject == BOOK_SUBJECT
    assert _contributing_line(row) == "  - Contributing: BBCA, BBRI"


def test_correlated_cluster_evidence_key_is_a_contributor_key() -> None:
    """Drift guard: fails loudly if check_correlated_cluster is ever renamed to write a
    different evidence key than the renderer looks up."""
    row = check_correlated_cluster(_real_book(clusters=(("BBCA", "BBRI"),)))[0]
    assert set(row.evidence.keys()) & set(_CONTRIBUTOR_KEYS)


# --- RISK-12 regression pin (Phase 17): captured BEFORE the cap removal ---

_GOLDEN_LIVE_CHECK_IDS = ("liquidity", "ticker_flag", "correlated_cluster")


def _live_rows_payload(book: BookSnapshot) -> list[dict[str, object]]:
    return [
        r.model_dump(mode="json", exclude={"ruleset_ver"})
        for r in run_checks(book)
        if r.check_id in _GOLDEN_LIVE_CHECK_IDS
    ]


def test_live_checks_golden(snapshot: Any) -> None:
    """RISK-12: liquidity / ticker_flag / correlated_cluster rows are unchanged by the
    concentration-cap removal. Captured on pre-removal code; plan 17-03 must pass this
    WITHOUT --snapshot-update. ruleset_ver is excluded because 17-03 bumps it to 2.0.0
    while the row content must not change."""
    scenarios = {
        "measured_cluster": _live_rows_payload(
            _real_book(clusters=(("BBCA", "BBRI", "CBDK"),))
        ),
        "no_cluster": _live_rows_payload(_real_book(clusters=())),
        "degraded": _live_rows_payload(
            _book(
                _ticker_risk(
                    position=_position(ticker="BBCA", current_weight_pct=28.7),
                    adtv20_idr=None,
                ),
                _ticker_risk(
                    position=_position(ticker="BBRI", current_weight_pct=42.2),
                    flags=_flags(uma=True),
                ),
                _ticker_risk(
                    position=_position(ticker="CBDK", current_weight_pct=9.6),
                    flags=None,
                ),
                clusters=None,
            )
        ),
    }
    assert scenarios == snapshot
