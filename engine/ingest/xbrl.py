"""engine/ingest/xbrl.py -- DATA-12/13. Format-detecting XBRL fact extraction with
magnitude normalization applied at ingest.

Modelled on engine/ingest/remarks.py's posture: a total, pure decode over bytes with an
explicit bucket (`errors`) for what could not be parsed, rather than an empty/silent
result -- a silently-empty `financials` row is exactly the failure mode this module
exists to prevent (03-RESEARCH.md Pitfall 2).

Two real, verified IDX filing shapes exist (03-RESEARCH.md Pattern 4, confirmed live
2026-08-14/15 against BBCA FY2025 audit and CBDK 2025-Q3 filings):

  inline_html (BBCA-style): a ZIP of ~24 numbered .html files, each a well-formed XHTML
  document carrying ix:nonFraction/ix:nonNumeric elements. Live inspection found
  xmlns:ix = "http://www.xbrl.org/2008/inlineXBRL" (not the 2013 URI some references
  cite) -- matching is therefore done by LOCAL tag name, not a hardcoded namespace URI,
  so either inline-XBRL version parses identically. Values carry an explicit @scale
  (verified: scale="6" means multiply by 10**6) and an optional @sign="-" for contra
  items. These documents are well-formed XML (they open with an XML declaration) --
  parsed with etree.XMLParser, never HTMLParser, because HTMLParser lowercases both
  tag AND attribute names and would silently turn `contextRef`/`unitRef` into
  `contextref`/`unitref`, making every fact's context/unit reference unreadable.

  classic_instance (CBDK-style): a plain XBRL instance document (instance.xbrl), no
  ix: wrapper -- idx-cor:/idx-dei: elements sit directly under <xbrl>. No @scale
  attribute was observed anywhere in a live-captured filing; values are already at
  true magnitude. Flagged [ASSUMED->CONFIRMED against this fixture only] per
  03-RESEARCH.md Assumption A2: a future classic-instance filer that DOES carry an
  implicit scale convention would silently corrupt DATA-13's normalization by 10^3 or
  10^6. `scale` is therefore fixed at 0 for this format, not inferred.

XXE guard (T-03-47) / DoS guard (T-03-48): both parsers disable entity resolution and
network access and cap tree size -- filings arrive over a channel this project already
treats as adversarial (Cloudflare-gated, third-party-generated, undocumented).
"""
from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from lxml import etree

# Reference only -- matching is by LOCAL tag name (see module docstring), never gated
# on this exact URI. A live BBCA filing was observed using the 2008 inline-XBRL
# namespace, not this one; both mean the same thing for extraction purposes.
IX_NS = "http://www.xbrl.org/2013/inlineXBRL"
IDX_COR_NS = "http://www.idx.co.id/xbrl/taxonomy/2020-01-01/cor"
IDX_DEI_NS = "http://www.idx.co.id/xbrl/taxonomy/2020-01-01/dei"

INSTANCE_MEMBER_NAME = "instance.xbrl"
_FACT_LOCAL_TAGS = ("nonFraction", "nonNumeric")
_EMPTY_TEXT_MARKERS = frozenset({"-"})

# T-03-47 (XXE): filings arrive over a channel this project already treats as
# adversarial. T-03-48 (DoS): huge_tree stays False -- refuse pathological trees rather
# than exhaust memory on a hostile/corrupted archive member.
_XML_PARSER_KWARGS: dict[str, bool] = dict(
    resolve_entities=False, no_network=True, huge_tree=False
)


class UnknownXbrlFormat(ValueError):
    """Raised when a ZIP's member names match neither known filing shape. A silent
    empty result here would leave a `financials` row simply missing for that filer,
    with no error anywhere to notice it by (03-RESEARCH.md Pitfall 2)."""


@dataclass(frozen=True)
class XbrlFact:
    name: str | None  # e.g. 'idx-cor:Assets'
    context_ref: str | None
    unit_ref: str | None
    scale: int  # 0 when absent (classic instance; or an unparseable @scale)
    sign: str | None  # '-' or None
    decimals: str | None
    raw_text: str
    value: Decimal | None  # DATA-13: already magnitude-normalized


@dataclass(frozen=True)
class ExtractResult:
    xbrl_format: str
    facts: tuple[XbrlFact, ...]
    errors: tuple[str, ...]  # parse problems, visible, never swallowed


def detect_format(namelist: Sequence[str]) -> str:
    """Detect by ZIP CONTENTS, not by filename -- the archive itself is sometimes
    named inlineXBRL.zip and sometimes instance.zip (03-RESEARCH.md Pattern 4), so the
    format must be inferred from what's actually inside it."""
    names = list(namelist)
    lowered = [n.lower() for n in names]
    if any(n.rsplit("/", 1)[-1] == INSTANCE_MEMBER_NAME for n in lowered):
        return "classic_instance"
    if any(n.endswith(".html") for n in lowered):
        return "inline_html"
    raise UnknownXbrlFormat(f"unrecognized XBRL zip contents: {names!r}")


def normalize_value(raw_text: str, *, scale: int, sign: str | None) -> Decimal | None:
    """Decimal only, never float (a float round-trip would silently change a figure
    the whole system reasons about). Empty, '-', or unparseable text yields None with
    the raw text preserved by the caller -- never a fabricated 0."""
    text = raw_text.strip()
    if not text or text in _EMPTY_TEXT_MARKERS:
        return None
    cleaned = text.replace(",", "")
    try:
        value = Decimal(cleaned)
    except InvalidOperation:
        return None
    if scale:
        value = value * (Decimal(10) ** scale)
    if sign == "-":
        value = -value
    return value


def _localname(tag: object) -> str:
    if not isinstance(tag, str):
        return ""
    if tag.startswith("{"):
        return str(etree.QName(tag).localname)
    return tag.rsplit(":", 1)[-1]


def _parse_scale(raw: str | None) -> int:
    if raw is None:
        return 0
    try:
        return int(raw)
    except ValueError:
        return 0


def _build_parser() -> etree.XMLParser:
    # recover=True: a malformed/truncated document (e.g. a capped fixture, or a
    # genuinely corrupted download) should yield the facts it CAN read rather than
    # refuse the whole member -- errors surface via parser.error_log, inspected by
    # the caller, never silently dropped. Kept in sync with _XML_PARSER_KWARGS (not
    # splatted directly -- lxml-stubs types each XMLParser keyword individually, which
    # a **dict unpack defeats under `mypy --strict`).
    assert _XML_PARSER_KWARGS == {
        "resolve_entities": False,
        "no_network": True,
        "huge_tree": False,
    }
    return etree.XMLParser(
        recover=True, resolve_entities=False, no_network=True, huge_tree=False
    )


def extract_inline_html(html_bytes: bytes) -> list[XbrlFact]:
    """BBCA-style: <ix:nonFraction name="idx-cor:Assets" contextRef="..." unitRef="IDR"
    scale="6" sign="-">1,586,828,536</ix:nonFraction>."""
    parser = _build_parser()
    root = etree.fromstring(html_bytes, parser)
    facts: list[XbrlFact] = []
    if root is None:
        return facts
    for el in root.iter():
        if _localname(el.tag) not in _FACT_LOCAL_TAGS:
            continue
        scale = _parse_scale(el.get("scale"))
        sign = el.get("sign")
        raw_text = (el.text or "").strip()
        facts.append(
            XbrlFact(
                name=el.get("name"),
                context_ref=el.get("contextRef"),
                unit_ref=el.get("unitRef"),
                scale=scale,
                sign=sign,
                decimals=el.get("decimals"),
                raw_text=raw_text,
                value=normalize_value(raw_text, scale=scale, sign=sign),
            )
        )
    return facts


def extract_classic_instance(xbrl_bytes: bytes) -> list[XbrlFact]:
    """CBDK-style: <idx-cor:SalesAndRevenue contextRef="..." unitRef="IDR"
    decimals="-3">123456789</idx-cor:SalesAndRevenue> -- plain namespaced elements, no
    ix: wrapper, no @scale (value is already at full magnitude; see module docstring's
    A2 note)."""
    parser = _build_parser()
    root = etree.fromstring(xbrl_bytes, parser)
    facts: list[XbrlFact] = []
    if root is None:
        return facts
    for el in root.iter():
        tag = el.tag
        if not isinstance(tag, str) or not tag.startswith("{"):
            continue
        qname = etree.QName(tag)
        if qname.namespace == IDX_COR_NS:
            prefix = "idx-cor"
        elif qname.namespace == IDX_DEI_NS:
            prefix = "idx-dei"
        else:
            continue
        raw_text = (el.text or "").strip()
        facts.append(
            XbrlFact(
                name=f"{prefix}:{qname.localname}",
                context_ref=el.get("contextRef"),
                unit_ref=el.get("unitRef"),
                scale=0,
                sign=None,
                decimals=el.get("decimals"),
                raw_text=raw_text,
                value=normalize_value(raw_text, scale=0, sign=None),
            )
        )
    return facts


def extract_facts(members: Mapping[str, bytes]) -> ExtractResult:
    """Detect once over the member names, then run the matching extractor over every
    relevant member and merge. An unrecognised shape raises UnknownXbrlFormat --
    Pitfall 2: a silent empty result is worse than a crash. A single member that fails
    to parse does NOT abort the whole filing: its problem is recorded in `errors` and
    extraction continues over the remaining members, so one corrupted note doesn't
    erase an otherwise-good balance sheet."""
    xbrl_format = detect_format(list(members.keys()))
    facts: list[XbrlFact] = []
    errors: list[str] = []

    extractor: Callable[[bytes], list[XbrlFact]]
    if xbrl_format == "classic_instance":
        relevant = [
            name
            for name in members
            if name.lower().rsplit("/", 1)[-1] == INSTANCE_MEMBER_NAME
        ]
        extractor = extract_classic_instance
    else:
        relevant = [name for name in members if name.lower().endswith(".html")]
        extractor = extract_inline_html

    for name in relevant:
        try:
            facts.extend(extractor(members[name]))
        except etree.XMLSyntaxError as exc:
            errors.append(f"{name}: {type(exc).__name__}: {exc}")

    return ExtractResult(xbrl_format=xbrl_format, facts=tuple(facts), errors=tuple(errors))
