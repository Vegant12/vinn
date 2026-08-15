"""engine/tests/test_xbrl_extract.py -- one test per <behavior> bullet in
03-11-PLAN.md Task 1, plus the two named regression tests. Uses the REAL captured
BBCA (inline_html) and CBDK (classic_instance) fixtures wherever possible, per
03-RESEARCH.md Pitfall 2's "test against both real shapes, not one" lesson.
"""
from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import pytest

from engine.ingest.xbrl import (
    UnknownXbrlFormat,
    XbrlFact,
    detect_format,
    extract_classic_instance,
    extract_facts,
    extract_inline_html,
    normalize_value,
)

FIXTURES = Path(__file__).resolve().parent / "fixtures"
BBCA_FIXTURE = FIXTURES / "bbca_inline_xbrl_statement.html"
CBDK_FIXTURE = FIXTURES / "cbdk_instance.xbrl"

bbca_only = pytest.mark.skipif(
    not BBCA_FIXTURE.exists(), reason="real captured BBCA fixture not present"
)
cbdk_only = pytest.mark.skipif(
    not CBDK_FIXTURE.exists(), reason="real captured CBDK fixture not present"
)


# ---------------------------------------------------------------------------
# detect_format
# ---------------------------------------------------------------------------


def test_detect_format_classic_instance_by_member_name() -> None:
    assert detect_format(["Taxonomy.xsd", "instance.xbrl"]) == "classic_instance"


def test_detect_format_classic_instance_case_insensitive() -> None:
    assert detect_format(["INSTANCE.XBRL"]) == "classic_instance"


def test_detect_format_inline_html_when_html_members_and_no_instance_doc() -> None:
    assert detect_format(["1000000.html", "4220000.html"]) == "inline_html"


def test_detect_format_prefers_classic_instance_when_both_present() -> None:
    # Not observed live, but the contract is unambiguous: an instance.xbrl member is
    # the stronger, format-defining signal.
    assert detect_format(["1000000.html", "instance.xbrl"]) == "classic_instance"


def test_detect_format_empty_namelist_raises_unknown_format() -> None:
    with pytest.raises(UnknownXbrlFormat):
        detect_format([])


def test_detect_format_unrecognized_contents_raises_and_lists_names() -> None:
    with pytest.raises(UnknownXbrlFormat, match="readme.txt"):
        detect_format(["readme.txt"])


# ---------------------------------------------------------------------------
# normalize_value
# ---------------------------------------------------------------------------


def test_normalize_value_applies_scale_and_uses_decimal() -> None:
    result = normalize_value("1,586,828,536", scale=6, sign=None)
    assert result == Decimal("1586828536") * Decimal(10) ** 6
    assert isinstance(result, Decimal)


def test_normalize_value_sign_negates() -> None:
    positive = normalize_value("2,152,514", scale=6, sign=None)
    negative = normalize_value("2,152,514", scale=6, sign="-")
    assert positive is not None
    assert negative == -positive


@pytest.mark.parametrize("raw_text", ["", "-", "   ", "not-a-number"])
def test_normalize_value_empty_or_unparseable_yields_none_never_zero(raw_text: str) -> None:
    assert normalize_value(raw_text, scale=6, sign=None) is None


def test_normalize_value_zero_scale_is_noop() -> None:
    assert normalize_value("123456789", scale=0, sign=None) == Decimal("123456789")


# ---------------------------------------------------------------------------
# extract_inline_html / extract_classic_instance over REAL fixtures
# ---------------------------------------------------------------------------


@bbca_only
def test_extract_inline_html_real_bbca_fixture_returns_over_100_facts_with_all_fields() -> None:
    facts = extract_inline_html(BBCA_FIXTURE.read_bytes())
    assert len(facts) > 100
    with_unit_ref = 0
    for fact in facts:
        assert isinstance(fact, XbrlFact)
        assert fact.name is not None
        assert fact.context_ref is not None
        # unit_ref is legitimately absent on real pure-ratio facts (e.g. an interest
        # rate) -- the field is carried (never omitted from the dataclass), but it is
        # not universally populated across every real fact.
        if fact.unit_ref is not None:
            with_unit_ref += 1
        assert isinstance(fact.scale, int)
        assert isinstance(fact.raw_text, str)
    assert with_unit_ref > 100


@bbca_only
def test_extract_inline_html_real_bbca_assets_normalizes_to_true_magnitude() -> None:
    facts = extract_inline_html(BBCA_FIXTURE.read_bytes())
    assets = [
        f for f in facts if f.name == "idx-cor:Assets" and f.context_ref == "CurrentYearInstant"
    ]
    assert assets, "idx-cor:Assets (CurrentYearInstant) must be present in the real fixture"
    fact = assets[0]
    assert fact.scale == 6
    assert fact.value is not None
    # Displayed 1,586,828,536 * 10**6 -- Rp ~1.59 quadrillion, order of magnitude 10^15,
    # not the displayed 1.59 billion (CLAUDE.md 3.4, live-verified).
    assert Decimal(10) ** 14 < fact.value < Decimal(10) ** 16


@bbca_only
def test_extract_inline_html_real_bbca_sign_negates_a_contra_item() -> None:
    facts = extract_inline_html(BBCA_FIXTURE.read_bytes())
    signed = [f for f in facts if f.sign == "-"]
    assert signed, "at least one sign='-' contra item must be present in the real fixture"
    for fact in signed:
        assert fact.value is not None
        assert fact.value <= 0


@cbdk_only
def test_extract_classic_instance_real_cbdk_fixture_returns_over_100_facts_idx_cor_prefixed() -> (
    None
):
    facts = extract_classic_instance(CBDK_FIXTURE.read_bytes())
    assert len(facts) > 100
    prefixed = [f for f in facts if f.name is not None and f.name.startswith("idx-cor:")]
    assert len(prefixed) > 100


@cbdk_only
def test_extract_classic_instance_real_cbdk_has_no_scale_attribute_true_magnitude() -> None:
    facts = extract_classic_instance(CBDK_FIXTURE.read_bytes())
    sales = [f for f in facts if f.name == "idx-cor:SalesAndRevenue" and f.raw_text]
    assert sales, "idx-cor:SalesAndRevenue must be present in the real CBDK fixture"
    fact = sales[0]
    # A2 [CONFIRMED against this fixture, 2026-08-15]: no @scale attribute anywhere in
    # a live classic-instance filing -- normalized value equals the raw text verbatim.
    assert fact.scale == 0
    assert fact.value == Decimal(fact.raw_text.replace(",", ""))


# ---------------------------------------------------------------------------
# extract_facts -- format-detecting entry point
# ---------------------------------------------------------------------------


@bbca_only
def test_extract_facts_real_bbca_zip_shaped_members() -> None:
    members = {"4220000.html": BBCA_FIXTURE.read_bytes()}
    result = extract_facts(members)
    assert result.xbrl_format == "inline_html"
    assert len(result.facts) > 100
    assert result.errors == ()


@cbdk_only
def test_extract_facts_real_cbdk_zip_shaped_members() -> None:
    members = {"instance.xbrl": CBDK_FIXTURE.read_bytes()}
    result = extract_facts(members)
    assert result.xbrl_format == "classic_instance"
    assert len(result.facts) > 100
    assert result.errors == ()


@pytest.mark.skipif(
    not (BBCA_FIXTURE.exists() and CBDK_FIXTURE.exists()),
    reason="both real captured fixtures required",
)
@pytest.mark.parametrize(
    "fixture_path,member_name,expected_format",
    [
        (BBCA_FIXTURE, "4220000.html", "inline_html"),
        (CBDK_FIXTURE, "instance.xbrl", "classic_instance"),
    ],
)
def test_both_formats_produce_facts(
    fixture_path: Path, member_name: str, expected_format: str
) -> None:
    result = extract_facts({member_name: fixture_path.read_bytes()})
    assert result.xbrl_format == expected_format
    assert len(result.facts) > 0


def test_extract_facts_unrecognized_shape_raises() -> None:
    with pytest.raises(UnknownXbrlFormat):
        extract_facts({"readme.txt": b"not xbrl"})


def test_extract_facts_malformed_member_yields_partial_facts_and_nonempty_errors() -> None:
    good = (
        b'<?xml version="1.0"?><html xmlns:ix="http://www.xbrl.org/2008/inlineXBRL">'
        b'<body><ix:nonFraction name="idx-cor:Assets" contextRef="c1" unitRef="IDR" '
        b'scale="6">100</ix:nonFraction></body></html>'
    )
    members = {"a.html": good, "b.html": b""}  # empty bytes: the one case lxml raises on

    result = extract_facts(members)

    assert result.xbrl_format == "inline_html"
    assert len(result.facts) == 1
    assert result.facts[0].name == "idx-cor:Assets"
    assert result.errors != ()
    assert any("b.html" in err for err in result.errors)


# ---------------------------------------------------------------------------
# Security: XXE / entity resolution disabled, no network
# ---------------------------------------------------------------------------


def test_xxe_entity_is_not_resolved_classic_instance() -> None:
    xml = (
        b'<?xml version="1.0"?>'
        b'<!DOCTYPE xbrl [<!ENTITY xxe SYSTEM "file:///etc/hostname">]>'
        b'<xbrl xmlns="http://www.xbrl.org/2003/instance" '
        b'xmlns:idx-cor="http://www.idx.co.id/xbrl/taxonomy/2020-01-01/cor">'
        b'<idx-cor:SalesAndRevenue contextRef="c1" unitRef="IDR">&xxe;'
        b"</idx-cor:SalesAndRevenue></xbrl>"
    )

    facts = extract_classic_instance(xml)  # must not raise, must not resolve the entity

    assert len(facts) == 1
    assert facts[0].raw_text == ""
    assert facts[0].value is None


def test_xxe_entity_is_not_resolved_inline_html() -> None:
    xml = (
        b'<?xml version="1.0"?>'
        b'<!DOCTYPE html [<!ENTITY xxe SYSTEM "file:///etc/hostname">]>'
        b'<html xmlns:ix="http://www.xbrl.org/2008/inlineXBRL"><body>'
        b'<ix:nonFraction name="idx-cor:Assets" contextRef="c1" unitRef="IDR" '
        b"scale=\"6\">&xxe;</ix:nonFraction></body></html>"
    )

    facts = extract_inline_html(xml)

    assert len(facts) == 1
    assert facts[0].raw_text == ""
    assert facts[0].value is None


def test_no_network_and_no_entity_resolution_flags_on_the_shared_parser_kwargs() -> None:
    from engine.ingest.xbrl import _XML_PARSER_KWARGS

    assert _XML_PARSER_KWARGS["resolve_entities"] is False
    assert _XML_PARSER_KWARGS["no_network"] is True
    assert _XML_PARSER_KWARGS["huge_tree"] is False
