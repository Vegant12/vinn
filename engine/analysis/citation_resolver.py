"""engine/analysis/citation_resolver.py -- PIPE-08/PIPE-09.

This module RESOLVES citations; it does not check that they exist. A regex that confirms
"a file named a2.md is there" passes the exact hallucination class most likely in this
pipeline -- a real citation to a real artifact carrying a subtly wrong number. Every citation
is looked up by `Finding.label` in the cited artifact and its asserted value is COMPARED
against the source value, with units.

Pure functions only: no filesystem, no database, no external process spawning of any kind.
Callers (the MCP write-path in plan 09-08) already have both R3's `AnalysisArtifact` and the
A-tier artifacts it cites loaded in memory; this module never fetches anything itself.
"""
from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from enum import StrEnum
from typing import NamedTuple

from engine.schema.analysis_artifact import AnalysisArtifact, Citation
from engine.ta.finding_grammar import is_ta_label

DEFAULT_REL_TOLERANCE = Decimal("0.000001")  # effectively exact: R3 restates a figure, it
                                              # does not re-derive one. Loosen only with a
                                              # documented reason at the call site.

_ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
# A figure is an optional currency/sign prefix, digits with optional thousands separators and
# decimals, and an optional unit suffix. Keeping the unit is the point of Test 7.
_NUMBER = re.compile(
    r"^\s*(?P<prefix>Rp|IDR|USD|\$)?\s*"
    r"(?P<num>[+-]?\d{1,3}(?:,\d{3})*(?:\.\d+)?|[+-]?\d+(?:\.\d+)?)"
    r"\s*(?P<suffix>%|x|bps|pp|k|m|bn|tn)?\s*$",
    re.IGNORECASE,
)


def _normalize_unit(prefix: str | None, suffix: str | None) -> str:
    if suffix:
        return suffix.lower()
    if prefix:
        upper = prefix.upper()
        if upper in ("RP", "IDR"):
            return "Rp"
        if upper in ("$", "USD"):
            return "USD"
        return prefix
    return ""


class NumericValue(NamedTuple):
    amount: Decimal
    unit: str  # normalised: the suffix if present, else the prefix, else ""


def parse_number(text: str) -> NumericValue | None:
    """Parse `text` as a figure, or return None when it is not one. An ISO date
    (`YYYY-MM-DD`) is provenance, not a figure, and is never treated as numeric."""
    if _ISO_DATE.match(text):
        return None
    match = _NUMBER.match(text)
    if not match:
        return None
    num_str = match.group("num").replace(",", "")
    try:
        amount = Decimal(num_str)
    except InvalidOperation:
        return None
    unit = _normalize_unit(match.group("prefix"), match.group("suffix"))
    return NumericValue(amount, unit)


class CitationStatus(StrEnum):
    OK = "OK"
    UNRESOLVED = "UNRESOLVED"  # the cited artifact or the cited Finding label is absent
    MISMATCH = "MISMATCH"  # found, but the asserted value differs from the source


@dataclass(frozen=True)
class CitationResult:
    citation: Citation
    status: CitationStatus
    source_value: str | None
    reason: str

    @property
    def resolved(self) -> bool:
        return self.status is not CitationStatus.UNRESOLVED

    @property
    def within_tolerance(self) -> bool:
        return self.status is CitationStatus.OK


@dataclass(frozen=True)
class CitationReport:
    results: tuple[CitationResult, ...]

    @property
    def all_resolved(self) -> bool:
        return all(r.status is CitationStatus.OK for r in self.results)

    @property
    def failures(self) -> tuple[CitationResult, ...]:
        return tuple(r for r in self.results if r.status is not CitationStatus.OK)


def _collapse(text: str) -> str:
    return " ".join(text.split())


def resolve_citations(
    citations: Sequence[Citation],
    *,
    artifacts: Mapping[str, AnalysisArtifact],
    rel_tolerance: Decimal = DEFAULT_REL_TOLERANCE,
) -> CitationReport:
    """Resolve each of `citations` against the `Finding` it names in `artifacts` (keyed by
    upper-case `agent_id`). No I/O -- `artifacts` must already be loaded in memory."""
    results: list[CitationResult] = []
    for citation in citations:
        art = artifacts.get(citation.agent_id)
        if art is None:
            results.append(
                CitationResult(
                    citation=citation,
                    status=CitationStatus.UNRESOLVED,
                    source_value=None,
                    reason=(
                        f"no artifact for {citation.agent_id} in this ticker/date directory; "
                        f"available: {sorted(artifacts)}"
                    ),
                )
            )
            continue

        found = next(
            (f for f in art.findings if _collapse(f.label) == _collapse(citation.label)),
            None,
        )
        if found is None:
            results.append(
                CitationResult(
                    citation=citation,
                    status=CitationStatus.UNRESOLVED,
                    source_value=None,
                    reason=(
                        f"{citation.agent_id} has no finding labelled {citation.label!r}; "
                        f"it has: {[f.label for f in art.findings]}"
                    ),
                )
            )
            continue

        cited = parse_number(citation.value)
        src = parse_number(found.value)

        if cited is None and src is None:
            if _collapse(citation.value) == _collapse(found.value):
                status = CitationStatus.OK
                reason = "exact string match (non-numeric)"
            else:
                status = CitationStatus.MISMATCH
                reason = (
                    f"non-numeric values differ: cited {citation.value!r} vs "
                    f"source {found.value!r}"
                )
        elif cited is None or src is None:
            failing_side = "cited value" if cited is None else "source value"
            results_side_value = citation.value if cited is None else found.value
            status = CitationStatus.MISMATCH
            reason = (
                f"{failing_side} {results_side_value!r} does not parse as a figure while the "
                "other side does"
            )
        elif cited.unit != src.unit:
            status = CitationStatus.MISMATCH
            reason = (
                f"unit mismatch: cited unit {cited.unit!r} vs source unit {src.unit!r} "
                f"(cited {citation.value!r}, source {found.value!r})"
            )
        else:
            # D-25-04: TA evidence is restated, never re-derived -- zero tolerance
            effective = Decimal(0) if is_ta_label(_collapse(citation.label)) else rel_tolerance
            tolerance = effective * max(abs(cited.amount), abs(src.amount), Decimal(1))
            if abs(cited.amount - src.amount) <= tolerance:
                status = CitationStatus.OK
                reason = "numeric match within tolerance"
            else:
                status = CitationStatus.MISMATCH
                reason = (
                    f"cited amount {cited.amount} does not match source amount {src.amount} "
                    f"within relative tolerance {effective}"
                )

        results.append(
            CitationResult(
                citation=citation,
                status=status,
                source_value=found.value,
                reason=reason,
            )
        )

    return CitationReport(results=tuple(results))


# PIPE-08's coverage allowlist. These numeric tokens are never treated as uncited claims:
#   * ISO dates -- provenance, not a figure (parse_number already returns None for them)
#   * bare integers 1..20 with no unit -- enumeration and small counts ("5 trading days",
#     "2 analysts", "conviction 4"). The boundary is deliberately low: any figure a thesis
#     could turn on is larger than 20 or carries a unit, and a 21-and-above bare integer is
#     reported so the allowlist can never quietly swallow a real number.
_SMALL_COUNT_MAX = Decimal(20)

# NOTE: the numeric core is written as an alternation of "comma-grouped" (requires >=1 group,
# so "8,050" matches in full) versus "plain digit run" (so "8050" is not truncated to "805" by
# a short-circuiting first alternative) -- a naive `\d{1,3}(?:,\d{3})*` alone matches only the
# first 1-3 digits of an ungrouped 4+-digit run and stops, silently dropping the remainder as a
# second, lookbehind-blocked non-match. Both branches share the same prefix/suffix wrapper.
_NUMERIC_TOKEN = re.compile(
    r"(?<![\w.-])(?:Rp|IDR|USD|\$)?\s?[+-]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?(?:%|x|bps|pp)?"
)


def uncited_numbers(text: str, citations: Sequence[Citation]) -> tuple[str, ...]:
    """Every numeric token in `text` that no citation asserts. PIPE-08."""
    stripped = re.sub(r"\b\d{4}-\d{2}-\d{2}\b", " ", text)
    cited = [v for v in (parse_number(c.value) for c in citations) if v is not None]

    reported: dict[str, None] = {}
    for match in _NUMERIC_TOKEN.finditer(stripped):
        token = match.group(0)
        val = parse_number(token.strip())
        if val is None:
            continue
        if (
            val.unit == ""
            and abs(val.amount) <= _SMALL_COUNT_MAX
            and val.amount == val.amount.to_integral_value()
        ):
            continue
        if any(c.unit == val.unit and c.amount == val.amount for c in cited):
            continue
        if token not in reported:
            reported[token] = None
    return tuple(reported)


@dataclass(frozen=True)
class SynthesisVerdict:
    ok: bool
    citation_report: CitationReport
    uncited: tuple[str, ...]
    problems: tuple[str, ...]


def verify_synthesis(
    artifact: AnalysisArtifact,
    *,
    artifacts: Mapping[str, AnalysisArtifact],
    rel_tolerance: Decimal = DEFAULT_REL_TOLERANCE,
) -> SynthesisVerdict:
    """PIPE-08 + PIPE-09 in one call. Returns a typed verdict; the caller decides whether to
    refuse. The MCP tool (plan 09-08) turns `ok is False` into a ToolError -- this module never
    raises for a content problem, only for a mis-wired call."""
    if artifact.agent_id != "R3":
        raise ValueError(
            f"verify_synthesis is R-tier only; got agent_id={artifact.agent_id!r}. An A-tier "
            "artifact carries no citations (engine/schema/analysis_artifact.py forbids them), "
            "so verifying one silently would hide a mis-wired call site."
        )

    report = resolve_citations(artifact.citations, artifacts=artifacts, rel_tolerance=rel_tolerance)

    prose = "\n".join(
        [artifact.narrative, artifact.disconfirming_evidence or "", artifact.changes_since_last_run]
    )
    uncited = uncited_numbers(prose, artifact.citations)

    problems: list[str] = []
    for r in report.failures:
        problems.append(
            f"PIPE-09 {r.status}: citation {r.citation.agent_id}/{r.citation.label!r} asserts "
            f"{r.citation.value!r}; source value is {r.source_value!r} -- {r.reason}"
        )
    if uncited:
        problems.append(
            f"PIPE-08: {len(uncited)} numeric claim(s) in the synthesis are not asserted by any "
            f"citation: {list(uncited)}"
        )

    return SynthesisVerdict(
        ok=not problems,
        citation_report=report,
        uncited=uncited,
        problems=tuple(problems),
    )
