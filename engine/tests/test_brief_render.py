"""engine/tests/test_brief_render.py -- BRIEF-02..09 coverage.

Task 1: engine/brief/contracts.py -- the renderer's typed input contract.
Task 2: render_brief header/headline/market/decisions/no-action/risk sections.
Task 3: the tail sections (corporate actions, matured predictions, three-tier data gaps) and
the full-document golden snapshots.
"""
from __future__ import annotations

import datetime as dt
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from engine.brief.contracts import (
    FOREIGN_NET_LABEL,
    BriefInputs,
    CorporateActionEntry,
    MarketContext,
    MaturedPredictionView,
)
from engine.brief.gaps import GapItem, GapReport
from engine.brief.render import (
    _CONTRIBUTOR_KEYS,
    ACTION_HEADLINE,
    EMPTY_SECTION,
    MODEL_VERSION,
    NO_CHANGE_HEADLINE,
    PIPELINE,
    render_brief,
)
from engine.etl.announcements import JAKARTA_TZ
from engine.schema.risk_verdict import RiskVerdictRow
from engine.schema.trigger import TriggerRow

# --------------------------------------------------------------------------------------
# Fixtures / helpers
# --------------------------------------------------------------------------------------

DAY = dt.date(2026, 8, 21)
GENERATED_AT = dt.datetime(2026, 8, 21, 17, 15, tzinfo=JAKARTA_TZ)


def _market(**overrides: Any) -> MarketContext:
    defaults: dict[str, Any] = dict(
        day=DAY,
        ihsg_close=Decimal("7300.50"),
        ihsg_prev_close=Decimal("7250.00"),
        usdidr=Decimal("16150"),
        usdidr_as_of=DAY,
        foreign_net_idr=-12_400_000_000,
        tracked_ticker_count=7,
    )
    defaults.update(overrides)
    return MarketContext(**defaults)


def _trigger(
    ticker: str = "BBCA",
    trigger_id: str = "T_MOVE",
    trigger_class: str = "Price",
    always_escalates: bool = False,
    muted: bool = False,
    evidence: dict[str, object] | None = None,
) -> TriggerRow:
    return TriggerRow(
        ticker=ticker,
        ts=DAY,
        trigger_id=trigger_id,  # type: ignore[arg-type]
        trigger_class=trigger_class,  # type: ignore[arg-type]
        always_escalates=always_escalates,
        muted=muted,
        evidence=evidence or {"close": 8100, "prev_close": 8000},
        ruleset_ver="v1",
        source="COMPUTED",
        as_of=DAY,
    )


def _risk(
    check_id: str = "liquidity",
    subject: str = "BBCA",
    verdict: str = "PASS",
    limit_value: str | None = "15%",
    observed_value: str | None = "10%",
    grandfathered: bool = False,
    evidence: dict[str, object] | None = None,
) -> RiskVerdictRow:
    return RiskVerdictRow(
        ts=DAY,
        check_id=check_id,  # type: ignore[arg-type]
        subject=subject,
        verdict=verdict,  # type: ignore[arg-type]
        limit_value=limit_value,
        observed_value=observed_value,
        grandfathered=grandfathered,
        evidence=evidence or {},
        ruleset_ver="v1",
        source="COMPUTED",
        as_of=DAY,
    )


def _quiet_inputs(**overrides: Any) -> BriefInputs:
    defaults: dict[str, Any] = dict(
        day=DAY,
        generated_at=GENERATED_AT,
        market=_market(),
    )
    defaults.update(overrides)
    return BriefInputs(**defaults)


# ========================================================================================
# Task 1: contracts.py
# ========================================================================================


def test_brief_inputs_constructs_empty_without_raising() -> None:
    inputs = _quiet_inputs()
    assert inputs.triggers == ()
    assert inputs.risk == ()
    assert inputs.corporate_actions == ()
    assert inputs.matured == ()
    assert inputs.gaps.items == ()


def test_market_context_accepts_none_everywhere() -> None:
    mc = MarketContext(
        day=DAY,
        ihsg_close=None,
        ihsg_prev_close=None,
        usdidr=None,
        usdidr_as_of=None,
        foreign_net_idr=None,
        tracked_ticker_count=0,
    )
    assert mc.ihsg_change_pct is None


def test_foreign_net_label_is_tracked_universe() -> None:
    assert MarketContext(
        day=DAY, ihsg_close=None, ihsg_prev_close=None, usdidr=None, usdidr_as_of=None,
        foreign_net_idr=None, tracked_ticker_count=0,
    ).foreign_net_label == "Tracked-universe foreign net"
    assert FOREIGN_NET_LABEL == "Tracked-universe foreign net"


def test_no_market_wide_substring_in_contracts_module() -> None:
    src = Path("engine/brief/contracts.py").read_text()
    assert "Market-wide" not in src
    assert "market-wide" not in src.lower()


def test_decisions_needed_selects_always_escalates_or_unmuted() -> None:
    t1 = _trigger(ticker="BBCA", trigger_id="T_MOVE", always_escalates=False, muted=False)
    t2 = _trigger(ticker="BBRI", trigger_id="T_STOP", trigger_class="Level",
                   always_escalates=True, muted=False)
    inputs = _quiet_inputs(triggers=(t1, t2))
    assert inputs.decisions_needed == (t1, t2)


def test_no_action_selects_muted_and_not_always_escalates() -> None:
    t1 = _trigger(ticker="BBCA", trigger_id="T_MOVE", muted=True)
    inputs = _quiet_inputs(triggers=(t1,))
    assert inputs.no_action == (t1,)
    assert inputs.decisions_needed == ()


def test_decisions_and_no_action_partition_trigger_set() -> None:
    combos = [
        (_trigger(ticker="AAAA", trigger_id="T_MOVE", muted=False),),
        (_trigger(ticker="BBBB", trigger_id="T_GAP", muted=True),),
        (
            _trigger(ticker="CCCC", trigger_id="T_STOP", trigger_class="Level",
                      always_escalates=True, muted=False),
            _trigger(ticker="DDDD", trigger_id="T_RSI", trigger_class="Technical", muted=True),
        ),
        (),
    ]
    for triggers in combos:
        inputs = _quiet_inputs(triggers=triggers)
        decisions_ids = [id(t) for t in inputs.decisions_needed]
        no_action_ids = [id(t) for t in inputs.no_action]
        union = set(decisions_ids) | set(no_action_ids)
        intersection = set(decisions_ids) & set(no_action_ids)
        assert union == {id(t) for t in triggers}
        assert intersection == set()


def test_is_quiet_true_for_muted_only_and_pass_risk() -> None:
    t1 = _trigger(ticker="BBCA", trigger_id="T_MOVE", muted=True)
    r1 = _risk(verdict="PASS")
    inputs = _quiet_inputs(triggers=(t1,), risk=(r1,))
    assert inputs.is_quiet is True


def test_is_quiet_false_with_block_risk_and_no_triggers() -> None:
    r1 = _risk(verdict="BLOCK", limit_value="15%", observed_value="20%")
    inputs = _quiet_inputs(risk=(r1,))
    assert inputs.is_quiet is False


def test_is_quiet_false_with_blocking_gap_and_no_triggers() -> None:
    gap = GapItem(
        ticker="BBRI", tier="BLOCKING", field="ohlcv.close",
        trigger_id="T_STOP", reason="T_STOP fired on evidence whose field ohlcv.close is stale",
    )
    inputs = _quiet_inputs(gaps=GapReport(items=(gap,)))
    assert inputs.is_quiet is False


# ========================================================================================
# Task 2: render_brief header / headline / market / decisions / no-action / risk
# ========================================================================================


def test_header_first_five_lines() -> None:
    out = render_brief(_quiet_inputs())
    lines = out.split("\n")
    assert lines[0] == "---"
    assert lines[1] == "model_version: deterministic"
    assert lines[2] == f"generated_at: {GENERATED_AT.isoformat(timespec='seconds')}"
    assert lines[3] == "pipeline: daily-brief"
    assert lines[4] == "---"


def test_quiet_day_headline() -> None:
    out = render_brief(_quiet_inputs())
    assert NO_CHANGE_HEADLINE in out


def test_action_day_headline() -> None:
    t1 = _trigger(ticker="BBCA", trigger_id="T_MOVE", muted=False)
    inputs = _quiet_inputs(triggers=(t1,))
    out = render_brief(inputs)
    assert ACTION_HEADLINE.format(n=1) in out


def test_quiet_day_has_all_standing_sections() -> None:
    out = render_brief(_quiet_inputs())
    for heading in (
        "## Market", "## Decisions needed", "## Triggered — no action", "## Risk",
        "## Corporate actions", "## Predictions matured", "## Data gaps",
    ):
        assert heading in out, f"missing section {heading}"


def test_empty_sections_render_none() -> None:
    out = render_brief(_quiet_inputs())
    assert EMPTY_SECTION in out


def test_market_section_has_table_and_foreign_net_label() -> None:
    out = render_brief(_quiet_inputs())
    assert "| Metric | Value |" in out
    assert "Tracked-universe foreign net (7 tickers)" in out


def test_market_section_none_ihsg_renders_na() -> None:
    inputs = _quiet_inputs(market=_market(ihsg_close=None, ihsg_prev_close=None))
    out = render_brief(inputs)
    assert "n/a" in out


def test_idr_formatting_negative() -> None:
    out = render_brief(_quiet_inputs())
    assert "Rp -12,400,000,000" in out


def test_decisions_needed_entry_format() -> None:
    t1 = _trigger(
        ticker="BBCA", trigger_id="T_STOP", trigger_class="Level",
        always_escalates=True, muted=False, evidence={"close": 8100, "stop": 8000},
    )
    out = render_brief(_quiet_inputs(triggers=(t1,)))
    assert "### BBCA — T_STOP (Level)" in out
    assert "- Evidence: close=8100, stop=8000" in out
    assert "- Always escalates: yes" in out


def test_evidence_line_no_invented_words() -> None:
    t1 = _trigger(
        ticker="BBCA", trigger_id="T_MOVE", evidence={"close": 8100, "prev_close": 8000},
    )
    out = render_brief(_quiet_inputs(triggers=(t1,)))
    evidence_line = next(line for line in out.split("\n") if line.startswith("- Evidence:"))
    allowed = {"close", "8100", "prev_close", "8000", "Evidence:", "-", "T_MOVE"}
    for token in evidence_line.replace(",", "").replace("=", " ").split():
        assert token in allowed, f"unexpected token in evidence line: {token!r}"


def test_muted_trigger_renders_under_no_action() -> None:
    t1 = _trigger(ticker="BBCA", trigger_id="T_MOVE", muted=True,
                   evidence={"close": 8100, "prev_close": 8000})
    out = render_brief(_quiet_inputs(triggers=(t1,)))
    assert "- BBCA T_MOVE: close=8100, prev_close=8000 (muted)" in out


def test_risk_table_and_verbatim_values() -> None:
    r1 = _risk(check_id="liquidity", subject="BBCA", verdict="WARN",
               limit_value="15%", observed_value="28.7%")
    out = render_brief(_quiet_inputs(risk=(r1,)))
    assert "| Check | Subject | Verdict | Observed | Limit |" in out
    assert "28.7%" in out
    assert "15%" in out


def test_risk_none_values_render_na() -> None:
    r1 = _risk(limit_value=None, observed_value=None, verdict="WARN")
    out = render_brief(_quiet_inputs(risk=(r1,)))
    assert "n/a" in out


def test_grandfathered_warn_suffix() -> None:
    r1 = _risk(verdict="WARN", grandfathered=True)
    out = render_brief(_quiet_inputs(risk=(r1,)))
    assert "(grandfathered)" in out


def test_book_subject_breach_contributing_line() -> None:
    r1 = _risk(
        check_id="correlated_cluster", subject="BOOK", verdict="WARN",
        evidence={"contributors": ["BBRI", "BBCA"]},
    )
    out = render_brief(_quiet_inputs(risk=(r1,)))
    assert "  - Contributing: BBCA, BBRI" in out


def test_book_subject_breach_no_contributing_data() -> None:
    r1 = _risk(check_id="correlated_cluster", subject="BOOK", verdict="WARN", evidence={})
    out = render_brief(_quiet_inputs(risk=(r1,)))
    assert "  - Contributing: not recorded in evidence" in out


def test_correlated_cluster_breach_lists_cluster_members() -> None:
    # WA-02 (06-REVIEW.md): check_correlated_cluster's literal evidence payload shape --
    # a list of clusters, each a list of ticker strings.
    r1 = _risk(
        check_id="correlated_cluster", subject="BOOK", verdict="WARN",
        evidence={
            "clusters": [["BBRI", "BBCA"], ["ANTM", "INCO"]],
            "threshold": 0.8,
            "window_days": 60,
            "min_cluster_size": 2,
            "book_size": 5,
        },
    )
    out = render_brief(_quiet_inputs(risk=(r1,)))
    assert "  - Contributing: ANTM, BBCA, BBRI, INCO" in out
    assert "not recorded in evidence" not in out


def test_correlated_cluster_single_cluster_lists_its_members() -> None:
    r1 = _risk(
        check_id="correlated_cluster", subject="BOOK", verdict="WARN",
        evidence={"clusters": [["BBCA", "BBRI"]]},
    )
    out = render_brief(_quiet_inputs(risk=(r1,)))
    assert "  - Contributing: BBCA, BBRI" in out


def test_cluster_members_are_deduplicated_across_overlapping_clusters() -> None:
    r1 = _risk(
        check_id="correlated_cluster", subject="BOOK", verdict="WARN",
        evidence={"clusters": [["BBCA", "BBRI"], ["BBRI", "BMRI"]]},
    )
    out = render_brief(_quiet_inputs(risk=(r1,)))
    assert "  - Contributing: BBCA, BBRI, BMRI" in out


def test_empty_cluster_list_falls_through_to_not_recorded() -> None:
    r1 = _risk(
        check_id="correlated_cluster", subject="BOOK", verdict="WARN",
        evidence={"clusters": []},
    )
    out = render_brief(_quiet_inputs(risk=(r1,)))
    assert "  - Contributing: not recorded in evidence" in out


def test_flat_contributor_list_still_renders() -> None:
    r1 = _risk(
        check_id="correlated_cluster", subject="BOOK", verdict="WARN",
        evidence={"contributors": ["BBRI", "BBCA"]},
    )
    out = render_brief(_quiet_inputs(risk=(r1,)))
    assert "  - Contributing: BBCA, BBRI" in out


def test_clusters_is_a_known_contributor_key() -> None:
    assert "clusters" in _CONTRIBUTOR_KEYS


def test_pass_summary_line_always_renders_when_risk_rows_present() -> None:
    r1 = _risk(verdict="PASS")
    r2 = _risk(check_id="liquidity", subject="BBRI", verdict="WARN")
    out2 = render_brief(_quiet_inputs(risk=(r1, r2)))
    assert "PASS: 1 of 2 checks." in out2


def test_pass_summary_line_absent_when_risk_empty() -> None:
    out = render_brief(_quiet_inputs())
    assert "checks." not in out


# --- Phase 17 SC #4 / D-09: risk-section absence degradation (written BEFORE cap removal) ---

_LIVE_PASS_ROWS = (
    _risk(check_id="liquidity", subject="BBCA", verdict="PASS"),
    _risk(check_id="ticker_flag", subject="BBCA", verdict="PASS"),
    _risk(check_id="correlated_cluster", subject="BOOK", verdict="PASS",
          evidence={"clusters": []}),
)
_LIVE_BREACH_ROWS = (
    _risk(check_id="liquidity", subject="BBRI", verdict="BLOCK"),
    _risk(check_id="ticker_flag", subject="BBCA", verdict="PASS"),
    _risk(check_id="correlated_cluster", subject="BOOK", verdict="WARN",
          evidence={"clusters": [["BBCA", "BBRI", "CBDK"]]}),
)


@pytest.mark.parametrize(
    "rows",
    [(), _LIVE_PASS_ROWS, _LIVE_BREACH_ROWS],
    ids=["absent", "live_pass", "live_breach"],
)
def test_risk_absence_section_never_blank(rows: tuple[RiskVerdictRow, ...]) -> None:
    """The Risk section body is never blank, whatever risk rows exist.

    Covers the D-11 consumers: render.py (_section_risk), contracts.py
    (BriefInputs.is_quiet/breaches) and scripts/daily_engine.py's decisions formula.
    envelope.py (constant only), triggers_risk.py (str-typed, data=None on no rows) and
    notify_daily.py (consumes the int `decisions`; covered by
    test_notify_daily::test_compose_quiet_ok_day_is_self_contained) need no new test.
    """
    inputs = _quiet_inputs(risk=rows)
    out = render_brief(inputs)
    lines = out.splitlines()
    i = lines.index("## Risk")
    body = next(line for line in lines[i + 1:] if line.strip())
    assert body in (EMPTY_SECTION, "| Check | Subject | Verdict | Observed | Limit |")
    assert "(grandfathered)" not in out
    assert render_brief(inputs) == out


def test_risk_absence_absent_risk_is_quiet() -> None:
    inputs = _quiet_inputs(risk=())
    assert inputs.is_quiet is True
    assert inputs.breaches == ()
    out = render_brief(inputs)
    assert NO_CHANGE_HEADLINE in out
    assert "PASS: " not in out


def test_risk_absence_live_pass_only_is_quiet() -> None:
    inputs = _quiet_inputs(risk=_LIVE_PASS_ROWS)
    assert inputs.is_quiet is True
    assert inputs.breaches == ()


def test_risk_absence_live_breach_counts_as_decisions() -> None:
    inputs = _quiet_inputs(risk=_LIVE_BREACH_ROWS)
    assert inputs.breaches == tuple(
        r for r in _LIVE_BREACH_ROWS if r.verdict in ("WARN", "BLOCK")
    )
    assert len(inputs.decisions_needed) + len(inputs.breaches) == 2
    assert "  - Contributing: BBCA, BBRI, CBDK" in render_brief(inputs)


def test_rendering_twice_is_byte_identical() -> None:
    inputs = _quiet_inputs()
    assert render_brief(inputs) == render_brief(inputs)


def test_output_ends_with_one_newline_no_cr() -> None:
    out = render_brief(_quiet_inputs())
    assert out.endswith("\n")
    assert not out.endswith("\n\n")
    assert "\r" not in out


# ========================================================================================
# Task 3: tail sections -- corporate actions, matured predictions, data gaps
# ========================================================================================


def test_corporate_actions_table_and_sort() -> None:
    ca1 = CorporateActionEntry(
        ticker="BBRI", action_type="RIGHTS", cum_date=dt.date(2026, 8, 28),
        ex_date=dt.date(2026, 8, 29), detail="1:5",
    )
    ca2 = CorporateActionEntry(
        ticker="BBCA", action_type="DIVIDEND", cum_date=None, ex_date=None, detail="",
    )
    out = render_brief(_quiet_inputs(corporate_actions=(ca1, ca2)))
    assert "| Ticker | Action | Cum | Ex | Detail |" in out
    idx1 = out.index("BBRI")
    idx2 = out.index("BBCA")
    assert idx1 < idx2  # BBRI has an ex_date, sorts before BBCA's None


def test_corporate_actions_lookahead_label() -> None:
    ca = CorporateActionEntry(
        ticker="BBRI", action_type="RIGHTS", cum_date=None, ex_date=None, detail="",
    )
    out = render_brief(
        _quiet_inputs(corporate_actions=(ca,), lookahead_label="next 10 trading days")
    )
    assert "## Corporate actions (next 10 trading days)" in out


def test_corporate_actions_empty_renders_none() -> None:
    out = render_brief(_quiet_inputs())
    lines = out.split("\n")
    heading_idx = next(i for i, line in enumerate(lines) if line.startswith("## Corporate actions"))
    assert lines[heading_idx + 2] == EMPTY_SECTION or EMPTY_SECTION in "\n".join(
        lines[heading_idx:heading_idx + 4]
    )


def test_matured_predictions_graded_row() -> None:
    m = MaturedPredictionView(
        ticker="BBCA", made_at=dt.date(2025, 12, 19), matures_at=dt.date(2026, 12, 19),
        rating="HOLD", conviction=3, ref_price=8000.0, graded=True,
        outcome_px=8944.0, raw_return=0.118, bench_return=0.05, alpha=0.068, hit=None,
        skip_reason=None,
    )
    out = render_brief(_quiet_inputs(matured=(m,)))
    assert "| Ticker | Made | Matured | Rating | Conv | Raw | Bench | Alpha | Hit |" in out
    assert "n/a (HOLD)" in out


def test_matured_predictions_ungraded_visible() -> None:
    p = MaturedPredictionView(
        ticker="CBDK", made_at=dt.date(2026, 3, 2), matures_at=dt.date(2027, 3, 2),
        rating="BUY", conviction=4, ref_price=5350.0, graded=False,
        outcome_px=None, raw_return=None, bench_return=None, alpha=None, hit=None,
        skip_reason="ohlcv.close for CBDK on or before 2027-03-02 (searched back 10 days)",
    )
    out = render_brief(_quiet_inputs(matured=(p,)))
    assert "- CBDK matured 2027-03-02 but was NOT graded: ohlcv.close for CBDK" in out


def test_structural_gaps_never_appear() -> None:
    gap = GapItem(
        ticker="XALL", tier="STRUCTURAL", field="ownership.local_pct",
        trigger_id="T_COMMODITY", reason="no data source at all",
    )
    out = render_brief(_quiet_inputs(gaps=GapReport(items=(gap,))))
    assert "ownership.local_pct" not in out
    assert "## Data gaps" in out
    assert EMPTY_SECTION in out


def test_degraded_gaps_render_inline_marker() -> None:
    gap = GapItem(
        ticker="CBDK", tier="DEGRADED", field="indicators.rsi14",
        trigger_id="T_RSI", reason="indicators row or rsi14 missing",
    )
    out = render_brief(_quiet_inputs(gaps=GapReport(items=(gap,))))
    assert "### Degraded" in out
    assert "- ⚠ CBDK indicators.rsi14 — indicators row or rsi14 missing" in out


def test_blocking_gap_renders_refusal_block() -> None:
    gap = GapItem(
        ticker="BBRI", tier="BLOCKING", field="ohlcv.close", trigger_id="T_STOP",
        reason=(
            "T_STOP fired on evidence whose field ohlcv.close is unevaluable "
            "or stale for this date; a rating change driven by this trigger is "
            "refused (BRIEF-09)"
        ),
    )
    out = render_brief(_quiet_inputs(gaps=GapReport(items=(gap,))))
    assert "### RATING CHANGE REFUSED" in out
    assert "**BBRI**" in out
    assert "T_STOP fired" in out
    assert "`ohlcv.close`" in out


def test_no_blocking_items_no_refusal_heading() -> None:
    out = render_brief(_quiet_inputs())
    assert "### RATING CHANGE REFUSED" not in out


def test_blocking_gap_forces_action_headline() -> None:
    gap = GapItem(
        ticker="BBRI", tier="BLOCKING", field="ohlcv.close", trigger_id="T_STOP",
        reason="T_STOP fired on evidence whose field ohlcv.close is stale (BRIEF-09)",
    )
    inputs = _quiet_inputs(gaps=GapReport(items=(gap,)))
    out = render_brief(inputs)
    assert "ACTION REQUIRED" in out
    assert NO_CHANGE_HEADLINE not in out


# ========================================================================================
# Full-document golden snapshots
# ========================================================================================


def test_quiet_day_golden(snapshot: Any) -> None:
    assert render_brief(_quiet_inputs()) == snapshot


def test_action_day_golden(snapshot: Any) -> None:
    t1 = _trigger(
        ticker="BBRI", trigger_id="T_STOP", trigger_class="Level",
        always_escalates=True, muted=False, evidence={"close": 2650, "stop": 2700},
    )
    t2 = _trigger(
        ticker="BBCA", trigger_id="T_RSI", trigger_class="Technical",
        always_escalates=False, muted=True, evidence={"rsi14": 78.2},
    )
    r1 = _risk(check_id="liquidity", subject="BBRI", verdict="BLOCK",
               limit_value="15%", observed_value="18.2%")
    r2 = _risk(check_id="ticker_flag", subject="BBCA", verdict="PASS",
               limit_value="35%", observed_value="20%")
    ca = CorporateActionEntry(
        ticker="BBRI", action_type="RIGHTS", cum_date=dt.date(2026, 8, 28),
        ex_date=dt.date(2026, 8, 29), detail="1:5",
    )
    matured_graded = MaturedPredictionView(
        ticker="BBCA", made_at=dt.date(2025, 12, 19), matures_at=dt.date(2026, 12, 19),
        rating="HOLD", conviction=3, ref_price=8000.0, graded=True,
        outcome_px=8944.0, raw_return=0.118, bench_return=0.05, alpha=0.068, hit=None,
        skip_reason=None,
    )
    matured_skipped = MaturedPredictionView(
        ticker="CBDK", made_at=dt.date(2026, 3, 2), matures_at=dt.date(2027, 3, 2),
        rating="BUY", conviction=4, ref_price=5350.0, graded=False,
        outcome_px=None, raw_return=None, bench_return=None, alpha=None, hit=None,
        skip_reason="ohlcv.close for CBDK on or before 2027-03-02 (searched back 10 days)",
    )
    degraded_gap = GapItem(
        ticker="CBDK", tier="DEGRADED", field="indicators.rsi14",
        trigger_id="T_RSI", reason="indicators row or rsi14 missing",
    )
    blocking_gap = GapItem(
        ticker="BBRI", tier="BLOCKING", field="ohlcv.close", trigger_id="T_STOP",
        reason=(
            "T_STOP fired on evidence whose field ohlcv.close is unevaluable "
            "or stale for this date; a rating change driven by this trigger is "
            "refused (BRIEF-09)"
        ),
    )
    structural_gap = GapItem(
        ticker="XALL", tier="STRUCTURAL", field="ownership.local_pct",
        trigger_id="T_COMMODITY", reason="no data source at all",
    )
    inputs = BriefInputs(
        day=DAY,
        generated_at=GENERATED_AT,
        market=_market(),
        triggers=(t1, t2),
        risk=(r1, r2),
        corporate_actions=(ca,),
        matured=(matured_graded, matured_skipped),
        gaps=GapReport(items=(degraded_gap, blocking_gap, structural_gap)),
        lookahead_label="next 10 trading days",
    )
    assert render_brief(inputs) == snapshot


def test_module_constants() -> None:
    assert MODEL_VERSION == "deterministic"
    assert PIPELINE == "daily-brief"
