"""engine/analysis/ta_evidence_check.py -- Phase 25 PIPE-20.

Proves A2's TA findings equal what the engine computes.

* D-25-04: numeric equality is EXACT Decimal equality (amount and unit). DEFAULT_REL_TOLERANCE
  is deliberately not used: 1e-6 relative would admit a 0.008 difference at a price of 8,000.
* D-25-05: `verify_ta_findings` is a pure function over supplied catalogs; the thin live shell
  `verify_ta_findings_live` recomputes them. The dispatch-time guard is wired in plan 25-06; this
  is never re-run over committed history (a later corporate-action adjustment would false-fail).
* D-25-06: TA findings only (labels starting `TA `); every other finding is ignored.
* WR-03: a ValueError from compute_ta_evidence_for is a data condition (UNVERIFIABLE); a
  ValueError while building the catalog from computed evidence is an engine defect (CATALOG-ERROR).
"""

from __future__ import annotations

import datetime as dt
import logging
from collections.abc import Mapping
from typing import Any

import psycopg

from engine.analysis.citation_resolver import _collapse, parse_number
from engine.schema.analysis_artifact import AnalysisArtifact, Finding
from engine.ta.catalog import TACatalog, full_catalog
from engine.ta.evidence import StalePivotsError, compute_ta_evidence_for
from engine.ta.finding_grammar import is_ta_label, ta_source

logger = logging.getLogger(__name__)


def ta_findings(art: AnalysisArtifact) -> tuple[Finding, ...]:
    return tuple(f for f in art.findings if is_ta_label(f.label))


def values_equal(asserted: str, engine_value: str) -> bool:
    a = parse_number(asserted)
    b = parse_number(engine_value)
    if a is None and b is None:
        return _collapse(asserted) == _collapse(engine_value)
    if a is None or b is None:
        return False
    return a.unit == b.unit and a.amount == b.amount


def verify_ta_findings(
    art: AnalysisArtifact,
    catalogs: Mapping[dt.date, TACatalog],
    *,
    catalog_errors: Mapping[dt.date, str] | None = None,
) -> list[str]:
    problems: list[str] = []
    errors = catalog_errors or {}
    for f in ta_findings(art):
        cat = catalogs.get(f.as_of)
        if cat is None and f.as_of in errors:
            problems.append(
                f"PIPE-20 CATALOG-ERROR: {f.label!r} as of {f.as_of}: engine catalog could not "
                f"be built ({errors[f.as_of]}); engine defect, not stale data"
            )
            continue
        if cat is None:
            problems.append(
                f"PIPE-20 UNVERIFIABLE: {f.label!r} as of {f.as_of}: no engine catalog "
                "(stale pivots or no bars at verify time)"
            )
            continue
        expected_source = ta_source(cat.ta_engine_ver)
        if f.source != expected_source:
            problems.append(
                f"PIPE-20 SOURCE: {f.label!r} carries {f.source!r}; "
                f"engine computed {expected_source!r}"
            )
        want = cat.rows.get(f.label)
        if want is None:
            problems.append(f"PIPE-20 UNRESOLVED: {f.label!r} is not in the engine catalog")
        elif not values_equal(f.value, want):
            problems.append(f"PIPE-20 MISMATCH: {f.label!r} says {f.value!r}, engine says {want!r}")
    return problems


def verify_ta_findings_live(conn: psycopg.Connection[Any], art: AnalysisArtifact) -> list[str]:
    catalogs: dict[dt.date, TACatalog] = {}
    catalog_errors: dict[dt.date, str] = {}
    for d in sorted({f.as_of for f in ta_findings(art)}):
        try:
            ev = compute_ta_evidence_for(conn, ticker=art.ticker, as_of=d)
        except (StalePivotsError, ValueError):
            continue  # D-25-02 data condition: stale pivots, no bars, as_of beyond the calendar
        try:
            catalogs[d] = full_catalog(ev)
        except ValueError as exc:
            logger.error("PIPE-20 CATALOG-ERROR: %s as of %s: %s", art.ticker, d, exc)
            catalog_errors[d] = str(exc)
    return verify_ta_findings(art, catalogs, catalog_errors=catalog_errors)
