"""engine/tests/test_risk_checks.py -- RISK-02, RISK-03, RISK-05, RISK-06. No database; pure
functions over BookSnapshot builder helpers and the real policy/positions files.
"""
from __future__ import annotations

import datetime as dt
import importlib.util
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest

from engine.brief.render import _CONTRIBUTOR_KEYS, _contributing_line
from engine.risk.book import BookSnapshot, FlagsSnapshot, TickerRisk
from engine.risk.checks import (
    CHECK_ORDER,
    check_correlated_cluster,
    check_liquidity,
    check_ticker_flag,
    run_checks,
)
from engine.risk.portfolio import PortfolioValue, position_value_idr
from engine.risk.version import RISK_RULESET_VER
from engine.schema.indicator import ADTV20_SOURCE
from engine.schema.position import PositionHolding
from engine.schema.risk_verdict import BOOK_SUBJECT, RETIRED_CHECK_IDS, RiskVerdictRowAdapter

REPO_ROOT = Path(__file__).resolve().parents[2]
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


def _book(*ticker_risks: TickerRisk, **overrides: Any) -> BookSnapshot:
    defaults: dict[str, Any] = dict(
        day=DAY,
        as_of=DAY,
        portfolio=REAL_PORTFOLIO,
        tickers=tuple(ticker_risks),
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


# --- Phase 17 (2026-10-02): the three concentration checks and grandfathering are retired ---


def test_pass_is_recorded() -> None:
    """A clean book yields rows, not silence -- RISK-06's whole point. Exactly one row per
    live per-ticker check: liquidity + ticker_flag = 2."""
    rows = run_checks(_clean_book())
    assert len(rows) == 2
    assert all(r.verdict == "PASS" for r in rows)


def test_run_checks_emits_one_row_per_check_and_subject() -> None:
    rows = run_checks(_real_book())
    pairs = [(r.check_id, r.subject) for r in rows]
    assert len(pairs) == len(set(pairs))
    assert {r.check_id for r in rows} == {"liquidity", "ticker_flag"}


def test_book_with_no_holdings_emits_only_measured_book_rows() -> None:
    assert run_checks(_book()) == ()
    rows = run_checks(_book(clusters=()))
    assert len(rows) == 1
    assert rows[0].check_id == "correlated_cluster"
    assert rows[0].subject == BOOK_SUBJECT
    assert rows[0].verdict == "PASS"


def test_risk_version_and_check_order() -> None:
    assert RISK_RULESET_VER == "2.0.0"
    assert CHECK_ORDER == ("liquidity", "ticker_flag", "correlated_cluster")


@pytest.mark.parametrize("name", ["engine.risk.grandfather", "engine.schema.grandfathered"])
def test_retired_modules_not_importable(name: str) -> None:
    assert importlib.util.find_spec(name) is None


def test_run_checks_emits_no_retired_ids() -> None:
    rows = run_checks(_real_book(clusters=()))
    assert rows
    assert not any(r.check_id in RETIRED_CHECK_IDS for r in rows)
