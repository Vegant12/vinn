"""engine/ingest/ca_ratio.py -- D-07/D-08. Confidence-gated corporate-action ratio extraction.

This parser is LOW confidence by design. There is no verified-reliable precedent anywhere in
this project for extracting Indonesian rights-issue ratios from unstructured disclosure text,
and the narrative pattern below was constructed from search-sourced phrasing (03-RESEARCH.md
Pattern 5 / Assumption A1), not read off a real filed disclosure PDF -- plan 03-03 searched the
reachable IDX GetAnnouncement window for a genuine PMHMETD rights-issue announcement and found
none (outcome: not_found, operator-approved gap; see 03-03-SUMMARY.md). The "high" confidence
path below is therefore UNVALIDATED against real filed text; only the ambiguity and no-match
paths have been exercised, against the synthetic fixtures this plan creates for that purpose.

Returning `None` from `resolve()` is the CORRECT behaviour whenever confidence is not high --
scripts/manual_ca_entry.py (D-08) is the fallback that exists precisely for that case. A wrong
ratio silently corrupts every adjusted price series downstream while computing without raising
an error, which is a strictly worse failure than asking the operator one more question.

# TODO(D-07): validate NARRATIVE_RATIO against a real filed PMHMETD/rights-issue disclosure the
# first time one becomes reachable via GetAnnouncement or another manual capture. Until then,
# treat every "high" confidence result this module produces with the same suspicion its design
# doc does.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import pymupdf

from engine.schema.corporate_action import MAX_RATIO_SIDE

MAX_EVIDENCE_CHARS = 300
# Operator-facing snippet cap: long enough to sanity-check the match, short enough that
# scripts/manual_ca_entry.py never dumps an entire disclosure into a single CLI prompt line.

MAX_TEXT_CHARS = 2_000_000
# Refuse to scan an absurd document at all; return no candidates rather than let a
# multi-megabyte adversarial payload reach the regex engine in the first place.

RATIO_KEYWORDS = ("rasio", "ratio", "hmetd", "rights issue", "saham lama")

# Bound: each digit run is capped at 6 characters -- comfortably above MAX_RATIO_SIDE (5
# digits), so no plausible ratio value is ever truncated -- and the separator is one of a
# fixed, finite set of literal alternatives (never an unbounded or character-class repeat),
# so a crafted run of digit-like characters cannot make this pattern's match time grow with
# input size.
#
# The separator MUST be an alternation `(?:...)`, never a character class `[...]` -- a
# character class here would match any run of the individual letters/punctuation it contains
# (e.g. `[:banding]{1,7}` matches "b", "id", "ang", or any 1-7-character combination drawn
# from {:, b, a, n, d, i, g}, not literally the word "banding"), turning a targeted ratio
# separator into a near-arbitrary-text matcher. Confirmed live during the Phase 3 backfill
# (2026-08-16) via code review before it corrupted a real ratio.
COLON_RATIO = re.compile(r"(\d{1,6})\s*(?::|banding)\s*(\d{1,6})", re.IGNORECASE)

# Bound: the parenthetical spelled-out number after the first digit run is capped at 20
# characters; the gap between "saham lama" and the "berhak"/"memperoleh" keyword is capped at
# 80 characters; the gap between that keyword and the second digit run is capped at 20
# non-digit characters. Every quantifier here is a fixed ceiling, never an unbounded repeat, so
# repeating the literal "setiap 1 (" prefix cannot trigger catastrophic backtracking -- each
# candidate start position fails (or succeeds) in bounded time.
NARRATIVE_RATIO = re.compile(
    r"setiap\s+(\d{1,6})\s*\([^)]{0,20}\)?\s*saham\s+lama.{0,80}?"
    r"(?:berhak|memperoleh)\D{0,20}?(\d{1,6})",
    re.IGNORECASE | re.DOTALL,
)


@dataclass(frozen=True)
class RatioCandidate:
    old_shares: int
    new_shares: int
    confidence: Literal["high", "medium"]
    evidence: str


def _snippet(matched_text: str) -> str:
    return matched_text[:MAX_EVIDENCE_CHARS]


def find_ratio_candidates(text: str) -> tuple[RatioCandidate, ...]:
    """Total: never raises, never runs unbounded. An oversized or adversarial input yields
    zero candidates rather than a slow match or an exception (T-03-53)."""
    if len(text) > MAX_TEXT_CHARS:
        return ()

    candidates: list[RatioCandidate] = []
    for m in NARRATIVE_RATIO.finditer(text):
        candidates.append(
            RatioCandidate(int(m.group(1)), int(m.group(2)), "high", _snippet(m.group(0)))
        )

    if not candidates:
        # A bare digit-colon-digit pair matches phone numbers, dates, and unrelated table
        # values just as readily as a ratio -- only trust it inside a keyword window
        # (03-RESEARCH.md Anti-Pattern: "Blind X:Y regex matching without a keyword window").
        keyword_present = any(k in text.lower() for k in RATIO_KEYWORDS)
        if keyword_present:
            for m in COLON_RATIO.finditer(text):
                candidates.append(
                    RatioCandidate(
                        int(m.group(1)), int(m.group(2)), "medium", _snippet(m.group(0))
                    )
                )

    return tuple(candidates)


def _plausible(c: RatioCandidate) -> bool:
    return 0 < c.old_shares <= MAX_RATIO_SIDE and 0 < c.new_shares <= MAX_RATIO_SIDE


def resolve(text: str) -> RatioCandidate | None:
    """Returns a candidate ONLY when exactly one confident, plausible reading exists: either a
    single `high` narrative match, or -- when no narrative match exists at all -- a single
    `medium` colon match inside a ratio-keyword window. Multiple candidates (disagreement),
    zero candidates (silence), or an implausible value (0, or either side over MAX_RATIO_SIDE)
    all route to scripts/manual_ca_entry.py (D-08) -- this function never guesses."""
    candidates = find_ratio_candidates(text)
    high = [c for c in candidates if c.confidence == "high"]

    if len(high) == 1 and _plausible(high[0]):
        return high[0]
    if len(candidates) == 1 and _plausible(candidates[0]):
        return candidates[0]
    return None


def extract_pdf_text(pdf_path: Path) -> str:
    """PyMuPDF page-text extraction. Total: a corrupt, encrypted, password-protected, or
    non-PDF file returns an empty string rather than raising (T-03-54), so a bad disclosure
    attachment degrades to manual entry instead of crashing the ETL."""
    try:
        with pymupdf.open(pdf_path) as doc:
            if doc.needs_pass or doc.is_encrypted:
                return ""
            return "".join(doc.load_page(i).get_text() for i in range(doc.page_count))
    except Exception:
        return ""


__all__ = [
    "MAX_EVIDENCE_CHARS",
    "MAX_TEXT_CHARS",
    "RatioCandidate",
    "find_ratio_candidates",
    "resolve",
    "extract_pdf_text",
]
