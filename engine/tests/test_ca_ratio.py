"""engine/tests/test_ca_ratio.py -- D-07/D-08. One test per <behavior> bullet in
03-12-PLAN.md, plus the two synthetic fixtures created by this same plan.
"""
from __future__ import annotations

import time
from pathlib import Path

import pymupdf

from engine.ingest import ca_ratio

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"


def test_resolve_returns_single_high_confidence_narrative_match() -> None:
    text = (
        "Dalam rangka pelaksanaan HMETD, setiap 5 (lima) saham lama berhak atas "
        "2 (dua) saham baru."
    )
    candidate = ca_ratio.resolve(text)
    assert candidate is not None
    assert candidate.old_shares == 5
    assert candidate.new_shares == 2
    assert candidate.confidence == "high"


def test_resolve_returns_none_for_two_disagreeing_narrative_matches() -> None:
    text = (
        "Setiap 5 (lima) saham lama berhak atas 2 (dua) saham baru. Revisi jadwal "
        "menyebutkan setiap 4 (empat) saham lama memperoleh 1 (satu) saham baru."
    )
    assert ca_ratio.resolve(text) is None


def test_resolve_returns_none_for_multiple_colon_matches_only() -> None:
    text = "Rasio pelaksanaan HMETD: alternatif pertama 1:2, alternatif kedua 3:4."
    assert ca_ratio.resolve(text) is None


def test_resolve_returns_medium_for_single_colon_match_with_keyword() -> None:
    text = "Rasio HMETD yang berlaku adalah 1:2 untuk setiap pemegang saham."
    candidate = ca_ratio.resolve(text)
    assert candidate is not None
    assert candidate.old_shares == 1
    assert candidate.new_shares == 2
    assert candidate.confidence == "medium"


def test_resolve_returns_none_for_colon_match_without_keyword() -> None:
    text = "Skor pertandingan tadi malam adalah 1:2 untuk tim tuan rumah."
    assert ca_ratio.resolve(text) is None


def test_resolve_returns_medium_for_literal_banding_separator_with_keyword() -> None:
    """COLON_RATIO's separator alternation must accept the literal word "banding" ("compared
    to"), not just individual letters drawn from it -- this is the positive case the earlier
    `[:banding]` character-class bug happened to still satisfy by accident."""
    text = "Rasio HMETD yang berlaku adalah 1 banding 2 untuk setiap pemegang saham."
    candidate = ca_ratio.resolve(text)
    assert candidate is not None
    assert candidate.old_shares == 1
    assert candidate.new_shares == 2
    assert candidate.confidence == "medium"


def test_colon_ratio_does_not_match_unrelated_digits_joined_by_banding_letters() -> None:
    """Regression for the `[:banding]{1,7}` character-class bug: that pattern matched ANY
    1-7-character run drawn from the individual letters {:, b, a, n, d, i, g} as a separator
    -- e.g. "12 dan 5" ('d','a','n' are all in the class) -- not literally ":" or "banding".
    The fixed alternation `(?::|banding)` must reject this."""
    assert ca_ratio.COLON_RATIO.search("12 dan 5") is None
    assert ca_ratio.COLON_RATIO.search("100 big 5") is None
    assert ca_ratio.COLON_RATIO.search("3 dini 4") is None


def test_resolve_returns_none_for_ratio_shaped_text_with_keyword_but_no_real_separator() -> (
    None
):
    """End-to-end regression: a keyword-bearing document containing digit pairs joined only
    by letters from the old character class, with no real ':' or 'banding' separator anywhere,
    must not resolve to a fabricated ratio."""
    text = "Rasio HMETD sedang dihitung. Kurir mengantar 12 dan 5 paket kemarin."
    assert ca_ratio.resolve(text) is None


def test_resolve_returns_none_for_implausible_zero_old_shares() -> None:
    text = "Rasio HMETD yang berlaku adalah 0:5 untuk pemegang saham."
    assert ca_ratio.resolve(text) is None


def test_resolve_returns_none_for_implausible_zero_new_shares() -> None:
    text = "Rasio HMETD yang berlaku adalah 5:0 untuk pemegang saham."
    assert ca_ratio.resolve(text) is None


def test_resolve_returns_none_for_implausible_oversized_ratio() -> None:
    text = "Rasio HMETD yang berlaku adalah 20000:1 untuk pemegang saham."
    assert ca_ratio.resolve(text) is None


def test_resolve_empty_string_returns_none() -> None:
    assert ca_ratio.resolve("") is None


def test_resolve_text_with_no_digits_returns_none() -> None:
    text = "Perseroan mengumumkan rencana rights issue tanpa detail rasio numerik saat ini."
    assert ca_ratio.resolve(text) is None


def test_candidate_evidence_is_bounded_to_max_evidence_chars() -> None:
    text = (
        "Dalam rangka pelaksanaan HMETD, setiap 5 (lima) saham lama berhak atas "
        "2 (dua) saham baru."
    )
    candidate = ca_ratio.resolve(text)
    assert candidate is not None
    assert len(candidate.evidence) <= ca_ratio.MAX_EVIDENCE_CHARS


def test_find_ratio_candidates_completes_quickly_on_adversarial_input() -> None:
    # ~200 KB of a repeated, never-closing narrative prefix -- the canonical ReDoS shape for
    # an unbounded-quantifier regex. Every quantifier in NARRATIVE_RATIO is a fixed ceiling,
    # so this must not exhibit catastrophic-backtracking blowup.
    adversarial = "setiap 1 (" * 20_000
    assert len(adversarial) >= 200_000

    start = time.perf_counter()
    result = ca_ratio.find_ratio_candidates(adversarial)
    elapsed = time.perf_counter() - start

    assert elapsed < 1.0, f"find_ratio_candidates took {elapsed:.3f}s on adversarial input"
    assert result == ()


def test_resolve_none_for_synthetic_ambiguous_fixture() -> None:
    text = (FIXTURES_DIR / "ca_ratio_ambiguous.txt").read_text(encoding="utf-8")
    assert ca_ratio.resolve(text) is None


def test_resolve_none_for_synthetic_no_match_fixture() -> None:
    text = (FIXTURES_DIR / "ca_ratio_no_match.txt").read_text(encoding="utf-8")
    assert ca_ratio.resolve(text) is None


def test_extract_pdf_text_returns_concatenated_page_text(tmp_path: Path) -> None:
    pdf_path = tmp_path / "sample.pdf"
    doc = pymupdf.open()
    try:
        for content in ("Page one text.", "Page two text."):
            page = doc.new_page()
            page.insert_text((72, 72), content)
        doc.save(pdf_path)
    finally:
        doc.close()

    text = ca_ratio.extract_pdf_text(pdf_path)
    assert "Page one text." in text
    assert "Page two text." in text


def test_extract_pdf_text_returns_empty_string_for_corrupt_file(tmp_path: Path) -> None:
    corrupt_path = tmp_path / "corrupt.pdf"
    corrupt_path.write_bytes(b"this is not a pdf file at all")
    assert ca_ratio.extract_pdf_text(corrupt_path) == ""


def test_extract_pdf_text_returns_empty_string_for_missing_file(tmp_path: Path) -> None:
    missing_path = tmp_path / "does_not_exist.pdf"
    assert ca_ratio.extract_pdf_text(missing_path) == ""
