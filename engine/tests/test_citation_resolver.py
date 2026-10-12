"""engine/tests/test_citation_resolver.py -- PIPE-08/PIPE-09 coverage for
engine.analysis.citation_resolver."""
from __future__ import annotations

import datetime as dt
from decimal import Decimal

from engine.analysis.citation_resolver import (
    DEFAULT_REL_TOLERANCE,
    CitationReport,
    CitationResult,
    CitationStatus,
    NumericValue,
    SynthesisVerdict,
    parse_number,
    resolve_citations,
    uncited_numbers,
    verify_synthesis,
)
from engine.schema.analysis_artifact import AnalysisArtifact, Citation, Finding, GapNote

_DEFAULT_GAPS = (GapNote(tier="STRUCTURAL", detail="test fixture: no real data gap"),)
# AnalysisArtifact.findings requires min_length=1 for every agent tier, including R3 (whose
# citations point at OTHER artifacts' findings, but the schema still requires R3 to carry its
# own synthesis-level finding list non-empty). A placeholder finding keeps R3 fixtures minimal
# without affecting citation resolution, which only ever looks at the CITED (A-tier) artifacts.
_R3_PLACEHOLDER_FINDING = (
    Finding(
        label="synthesis", value="see narrative", as_of=dt.date(2026, 8, 25), source="synthesis"
    ),
)


def _artifact(
    agent_id: str,
    findings: list[Finding],
    *,
    narrative: str = "",
    changes_since_last_run: str = "",
    disconfirming_evidence: str | None = "none noted",
    thesis_status: str | None = "INTACT",
    citations: list[Citation] | None = None,
) -> AnalysisArtifact:
    kwargs: dict = dict(
        ticker="BBCA",
        date=dt.date(2026, 8, 25),
        agent_id=agent_id,
        data_confidence=5,
        data_asof=dt.date(2026, 8, 25),
        sources=["postgres:indicators"],
        findings=findings or (list(_R3_PLACEHOLDER_FINDING) if agent_id == "R3" else findings),
        narrative=narrative,
        changes_since_last_run=changes_since_last_run,
        data_gaps=list(_DEFAULT_GAPS),
    )
    if agent_id == "R3":
        kwargs["thesis_status"] = thesis_status
        kwargs["disconfirming_evidence"] = disconfirming_evidence
        kwargs["citations"] = citations or []
    return AnalysisArtifact(**kwargs)


def _a2_artifact(findings: list[Finding]) -> AnalysisArtifact:
    return _artifact("A2", findings)


# ---- Test 1: parse_number happy-path parsing ----------------------------------------------


def test_parse_number_plain() -> None:
    assert parse_number("8,050") == NumericValue(Decimal("8050"), "")


def test_parse_number_currency_prefix() -> None:
    assert parse_number("Rp 8,050") == NumericValue(Decimal("8050"), "Rp")


def test_parse_number_negative_percent() -> None:
    assert parse_number("-2.22%") == NumericValue(Decimal("-2.22"), "%")


def test_parse_number_multiple_suffix() -> None:
    assert parse_number("1.2x") == NumericValue(Decimal("1.2"), "x")


# ---- Test 2: parse_number rejects non-figures -----------------------------------------------


def test_parse_number_non_numeric_prose() -> None:
    assert parse_number("intact") is None


def test_parse_number_empty_string() -> None:
    assert parse_number("") is None


def test_parse_number_iso_date() -> None:
    assert parse_number("2026-08-25") is None


# ---- Test 3: citation to a missing artifact --------------------------------------------------


def test_resolve_citations_missing_artifact_is_unresolved() -> None:
    citation = Citation(agent_id="A2", label="close", value="8,050")
    report = resolve_citations([citation], artifacts={})
    assert len(report.results) == 1
    result = report.results[0]
    assert result.status is CitationStatus.UNRESOLVED
    assert "A2" in result.reason


# ---- Test 4: citation to a missing label -----------------------------------------------------


def test_resolve_citations_missing_label_is_unresolved() -> None:
    art = _a2_artifact(
        [Finding(label="close", value="8,050", as_of=dt.date(2026, 8, 25), source="postgres")]
    )
    citation = Citation(agent_id="A2", label="rsi14", value="71.2")
    report = resolve_citations([citation], artifacts={"A2": art})
    result = report.results[0]
    assert result.status is CitationStatus.UNRESOLVED
    assert "rsi14" in result.reason
    assert "close" in result.reason


# ---- Test 5 (load-bearing): real finding, subtly wrong number -------------------------------


def test_resolve_citations_real_finding_wrong_number_is_mismatch() -> None:
    art = _a2_artifact(
        [Finding(label="close", value="8,050", as_of=dt.date(2026, 8, 25), source="postgres")]
    )
    citation = Citation(agent_id="A2", label="close", value="8,150")
    report = resolve_citations([citation], artifacts={"A2": art})
    result = report.results[0]
    assert result.resolved is True
    assert result.within_tolerance is False
    assert result.status is CitationStatus.MISMATCH


# ---- Test 6: formatting differences are OK ---------------------------------------------------


def test_resolve_citations_formatting_difference_is_ok() -> None:
    art = _a2_artifact(
        [Finding(label="close", value="8,050", as_of=dt.date(2026, 8, 25), source="postgres")]
    )
    citation = Citation(agent_id="A2", label="close", value="8050")
    report = resolve_citations([citation], artifacts={"A2": art})
    assert report.results[0].status is CitationStatus.OK


# ---- Test 7: unit mismatch is MISMATCH, not OK ------------------------------------------------


def test_resolve_citations_unit_mismatch_is_mismatch() -> None:
    art = _a2_artifact(
        [Finding(label="rsi14", value="12.3%", as_of=dt.date(2026, 8, 25), source="postgres")]
    )
    citation = Citation(agent_id="A2", label="rsi14", value="12.3")
    report = resolve_citations([citation], artifacts={"A2": art})
    assert report.results[0].status is CitationStatus.MISMATCH


# ---- Test 8: non-numeric exact string equality -------------------------------------------------


def test_resolve_citations_non_numeric_whitespace_collapsed_match() -> None:
    art = _a2_artifact(
        [
            Finding(
                label="event", value="BBCA  rights  issue", as_of=dt.date(2026, 8, 25),
                source="postgres",
            )
        ]
    )
    citation = Citation(agent_id="A2", label="event", value="BBCA rights issue")
    report = resolve_citations([citation], artifacts={"A2": art})
    assert report.results[0].status is CitationStatus.OK


def test_resolve_citations_non_numeric_mismatch() -> None:
    art = _a2_artifact(
        [
            Finding(
                label="event", value="BBCA rights issue", as_of=dt.date(2026, 8, 25),
                source="postgres",
            )
        ]
    )
    citation = Citation(agent_id="A2", label="event", value="BBRI rights issue")
    report = resolve_citations([citation], artifacts={"A2": art})
    assert report.results[0].status is CitationStatus.MISMATCH


# ---- Test 9: rel_tolerance behavior -------------------------------------------------------------


def test_resolve_citations_custom_tolerance_accepts_small_delta() -> None:
    art = _a2_artifact(
        [Finding(label="close", value="8050", as_of=dt.date(2026, 8, 25), source="postgres")]
    )
    citation = Citation(agent_id="A2", label="close", value="8054")
    report = resolve_citations([citation], artifacts={"A2": art}, rel_tolerance=Decimal("0.001"))
    assert report.results[0].status is CitationStatus.OK


def test_resolve_citations_custom_tolerance_rejects_large_delta() -> None:
    art = _a2_artifact(
        [Finding(label="close", value="8050", as_of=dt.date(2026, 8, 25), source="postgres")]
    )
    citation = Citation(agent_id="A2", label="close", value="8100")
    report = resolve_citations([citation], artifacts={"A2": art}, rel_tolerance=Decimal("0.001"))
    assert report.results[0].status is CitationStatus.MISMATCH


def test_default_rel_tolerance_is_effectively_exact() -> None:
    assert Decimal("0.000001") == DEFAULT_REL_TOLERANCE


# ---- Test 10: both zero, no ZeroDivisionError ----------------------------------------------------


def test_resolve_citations_both_zero_is_ok_no_zero_division() -> None:
    art = _a2_artifact(
        [Finding(label="net_flow", value="0.00", as_of=dt.date(2026, 8, 25), source="postgres")]
    )
    citation = Citation(agent_id="A2", label="net_flow", value="0")
    report = resolve_citations([citation], artifacts={"A2": art})
    assert report.results[0].status is CitationStatus.OK


# ---- Test 11: CitationReport.all_resolved / failures ---------------------------------------------


def test_citation_report_all_resolved_and_failures() -> None:
    art = _a2_artifact(
        [Finding(label="close", value="8,050", as_of=dt.date(2026, 8, 25), source="postgres")]
    )
    ok_citation = Citation(agent_id="A2", label="close", value="8050")
    mismatch_citation = Citation(agent_id="A2", label="close", value="8150")
    unresolved_citation = Citation(agent_id="A2", label="rsi14", value="71.2")

    all_ok_report = resolve_citations([ok_citation], artifacts={"A2": art})
    assert all_ok_report.all_resolved is True
    assert all_ok_report.failures == ()

    mixed_report = resolve_citations(
        [ok_citation, mismatch_citation, unresolved_citation], artifacts={"A2": art}
    )
    assert mixed_report.all_resolved is False
    assert [r.citation for r in mixed_report.failures] == [mismatch_citation, unresolved_citation]


# ---- Test 12: resolve_citations performs no I/O ------------------------------------------------


def test_resolve_citations_is_pure_no_io(monkeypatch) -> None:  # noqa: ANN001
    import builtins

    original_open = builtins.open

    def _forbidden_open(*args, **kwargs):  # noqa: ANN002, ANN003
        raise AssertionError("resolve_citations must not touch the filesystem")

    monkeypatch.setattr(builtins, "open", _forbidden_open)
    try:
        art = _a2_artifact(
            [Finding(label="close", value="8,050", as_of=dt.date(2026, 8, 25), source="postgres")]
        )
        citation = Citation(agent_id="A2", label="close", value="8050")
        report = resolve_citations([citation], artifacts={"A2": art})
        assert report.all_resolved is True
    finally:
        monkeypatch.setattr(builtins, "open", original_open)


# ---- Test 13/14: uncited_numbers coverage -------------------------------------------------------


def test_uncited_numbers_all_cited_returns_empty() -> None:
    citations = [
        Citation(agent_id="A2", label="close", value="8,050"),
        Citation(agent_id="A2", label="rsi14", value="71.2"),
    ]
    assert uncited_numbers("close was 8,050 and RSI 71.2", citations) == ()


def test_uncited_numbers_reports_uncited_figure() -> None:
    citations = [Citation(agent_id="A2", label="close", value="8,050")]
    assert uncited_numbers("close was 8,050 and RSI 71.2", citations) == ("71.2",)


# ---- Test 15: ISO dates never reported -----------------------------------------------------------


def test_uncited_numbers_ignores_iso_dates() -> None:
    citations = [Citation(agent_id="A2", label="close", value="8,050")]
    text = "as of 2026-08-25 the close was 8,050"
    assert uncited_numbers(text, citations) == ()


# ---- Test 16: small counting integers 1..20 allowlisted, 21+ reported --------------------------


def test_uncited_numbers_small_counts_allowlisted() -> None:
    citations = [Citation(agent_id="A2", label="close", value="8,050")]
    text = "across 5 trading days and 2 analysts, close 8,050"
    assert uncited_numbers(text, citations) == ()


def test_uncited_numbers_boundary_21_is_reported() -> None:
    citations = [Citation(agent_id="A2", label="close", value="8,050")]
    text = "across 21 trading days, close 8,050"
    assert uncited_numbers(text, citations) == ("21",)


# ---- Test 17: cited value in different format still covers the prose token ---------------------


def test_uncited_numbers_covers_across_formatting_difference() -> None:
    citations = [Citation(agent_id="A2", label="close", value="8,050")]
    assert uncited_numbers("close was 8050 today", citations) == ()


# ---- Test 18: verify_synthesis scans disconfirming_evidence too -------------------------------


def test_verify_synthesis_scans_disconfirming_evidence() -> None:
    a2 = _a2_artifact(
        [Finding(label="close", value="8,050", as_of=dt.date(2026, 8, 25), source="postgres")]
    )
    citation = Citation(agent_id="A2", label="close", value="8,050")
    r3 = _artifact(
        "R3",
        [],
        narrative="close was 8,050",
        disconfirming_evidence="volume dropped 71.2 percent unexpectedly",
        citations=[citation],
    )
    verdict = verify_synthesis(r3, artifacts={"A2": a2})
    assert verdict.ok is False
    assert "71.2" in verdict.uncited


# ---- Test 19: fully valid R3 artifact -----------------------------------------------------------


def test_verify_synthesis_valid_artifact_is_ok() -> None:
    a2 = _a2_artifact(
        [Finding(label="close", value="8,050", as_of=dt.date(2026, 8, 25), source="postgres")]
    )
    citation = Citation(agent_id="A2", label="close", value="8,050")
    r3 = _artifact(
        "R3",
        [],
        narrative="close was 8,050",
        citations=[citation],
    )
    verdict = verify_synthesis(r3, artifacts={"A2": a2})
    assert isinstance(verdict, SynthesisVerdict)
    assert verdict.ok is True
    assert verdict.uncited == ()
    assert verdict.problems == ()
    assert verdict.citation_report.all_resolved is True


# ---- Test 20: MISMATCH citation reported in problems, naming PIPE-09 ---------------------------


def test_verify_synthesis_mismatch_citation_reported() -> None:
    a2 = _a2_artifact(
        [Finding(label="close", value="8,050", as_of=dt.date(2026, 8, 25), source="postgres")]
    )
    citation = Citation(agent_id="A2", label="close", value="8,150")
    r3 = _artifact("R3", [], narrative="close was 8,150", citations=[citation])
    verdict = verify_synthesis(r3, artifacts={"A2": a2})
    assert verdict.ok is False
    assert any("PIPE-09" in p and "8,150" in p and "8,050" in p for p in verdict.problems)


# ---- Test 21: uncited number reported in problems, naming PIPE-08 -----------------------------


def test_verify_synthesis_uncited_number_reported() -> None:
    a2 = _a2_artifact(
        [Finding(label="close", value="8,050", as_of=dt.date(2026, 8, 25), source="postgres")]
    )
    citation = Citation(agent_id="A2", label="close", value="8,050")
    r3 = _artifact(
        "R3", [], narrative="close was 8,050 and rsi hit 71.2", citations=[citation]
    )
    verdict = verify_synthesis(r3, artifacts={"A2": a2})
    assert verdict.ok is False
    assert any("PIPE-08" in p and "71.2" in p for p in verdict.problems)


# ---- Test 22: non-R3 artifact raises ValueError ------------------------------------------------


def test_verify_synthesis_rejects_non_r3_artifact() -> None:
    a2 = _a2_artifact(
        [Finding(label="close", value="8,050", as_of=dt.date(2026, 8, 25), source="postgres")]
    )
    try:
        verify_synthesis(a2, artifacts={"A2": a2})
    except ValueError as exc:
        assert "R-tier" in str(exc) or "A2" in str(exc)
    else:
        raise AssertionError("verify_synthesis must raise ValueError for a non-R3 artifact")


def test_citation_result_and_report_are_frozen_dataclasses() -> None:
    result = CitationResult(
        citation=Citation(agent_id="A2", label="close", value="8050"),
        status=CitationStatus.OK,
        source_value="8050",
        reason="test",
    )
    report = CitationReport(results=(result,))
    assert report.all_resolved is True


# --- Phase 25 D-25-04: TA-labelled citations resolve with zero tolerance ---------------------

_TA_LABEL = "TA daily pattern pennant 2026-07-13 breakout up"


def _ta_resolve(cited: str, source: str = "6218.7500") -> CitationStatus:
    a2 = _artifact(
        "A2",
        [
            Finding(
                label=_TA_LABEL,
                value=source,
                as_of=dt.date(2026, 8, 25),
                source="computed:ta_engine@1.6.0",
            )
        ],
    )
    cit = Citation(agent_id="A2", label=_TA_LABEL, value=cited)
    return resolve_citations([cit], artifacts={"A2": a2}).results[0].status


def test_ta_citation_formatting_only_is_ok() -> None:
    assert _ta_resolve("6,218.75") is CitationStatus.OK


def test_ta_citation_zero_tolerance() -> None:
    assert _ta_resolve("6218.751") is CitationStatus.MISMATCH


def _ta_resolve_label(cit_label: str, cited: str) -> CitationStatus:
    a2 = _artifact(
        "A2",
        [
            Finding(
                label=_TA_LABEL,
                value="6218.7500",
                as_of=dt.date(2026, 8, 25),
                source="computed:ta_engine@1.6.0",
            )
        ],
    )
    cit = Citation(agent_id="A2", label=cit_label, value=cited)
    return resolve_citations([cit], artifacts={"A2": a2}).results[0].status


def test_ta_citation_padded_label_zero_tolerance() -> None:
    assert _ta_resolve_label(" " + _TA_LABEL, "6218.751") is CitationStatus.MISMATCH


def test_ta_citation_double_space_label_zero_tolerance() -> None:
    label = "TA daily  pattern pennant 2026-07-13 breakout up"
    assert _ta_resolve_label(label, "6218.751") is CitationStatus.MISMATCH


def test_ta_citation_padded_label_formatting_ok() -> None:
    assert _ta_resolve_label(" " + _TA_LABEL, "6,218.75") is CitationStatus.OK


def test_non_ta_citation_keeps_default_tolerance() -> None:
    a2 = _artifact(
        "A2", [Finding(label="close", value="8000000", as_of=dt.date(2026, 8, 25), source="x")]
    )
    cit = Citation(agent_id="A2", label="close", value="8000000.5")
    assert resolve_citations([cit], artifacts={"A2": a2}).results[0].status is CitationStatus.OK
