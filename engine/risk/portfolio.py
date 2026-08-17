"""engine/risk/portfolio.py -- D-10/D-11. The engine's only source for the equity portfolio's
absolute IDR size.

No share-count field exists in `positions/*.md` by design (`engine/schema/position.py`), and
every weight in `policy/IPS.md` is a *percent of the equity portfolio*, so the absolute IDR size
of a position is uncomputable without an operator-maintained total. That total lives in
`policy/IPS.md`'s `## Portfolio Value` section (a dated, hand-edited snapshot, mirroring
`## Grandfathered Breaches`) and is parsed here.

This module fails closed: `load_portfolio_value` raises `PortfolioValueError` on any parse miss
rather than defaulting to `0` or a hard-coded constant. An invented portfolio total would
silently mis-size every liquidity check, and CLAUDE.md's own precedent (`fair_value: null` rather
than a guessed valuation) forbids inventing one.
"""
from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Decimal
from pathlib import Path

DEFAULT_PATH = Path("policy/IPS.md")

_SECTION_RE = re.compile(r"^## Portfolio Value\s*$", re.MULTILINE)
_NEXT_HEADING_RE = re.compile(r"^## ", re.MULTILINE)
_VALUE_RE = re.compile(r"^\*\*Total equity portfolio value:\*\* Rp ([\d,]+)$", re.MULTILINE)
_AS_OF_RE = re.compile(r"^\*\*As of:\*\* (\d{4}-\d{2}-\d{2})$", re.MULTILINE)


class PortfolioValueError(LookupError):
    """policy/IPS.md has no parseable `## Portfolio Value` section. Raised rather than
    defaulting -- an invented portfolio total would silently mis-size every liquidity check,
    and CLAUDE.md's own precedent (`fair_value: null` rather than a guessed valuation) forbids
    inventing one."""


@dataclass(frozen=True)
class PortfolioValue:
    total_equity_idr: int
    as_of: dt.date


def _section_slice(text: str, path: Path) -> str:
    match = _SECTION_RE.search(text)
    if match is None:
        raise PortfolioValueError(
            f"{path}: no '## Portfolio Value' heading found"
        )
    rest = text[match.end():]
    next_heading = _NEXT_HEADING_RE.search(rest)
    return rest[: next_heading.start()] if next_heading else rest


def load_portfolio_value(path: Path | None = None) -> PortfolioValue:
    """Parse the `## Portfolio Value` section of `policy/IPS.md` (or an equivalent file).

    Slices the text between the `## Portfolio Value` heading and the next `\\n## ` heading,
    and applies both regexes to that slice only -- never the whole file, so a neighbouring
    section's `**As of:**` line is never mistaken for this one's.

    Raises `PortfolioValueError` naming which of the two lines is missing or malformed. Never
    returns a default, never returns `0`, never falls back to a hard-coded figure.
    """
    target = path if path is not None else DEFAULT_PATH
    text = target.read_text(encoding="utf-8")
    section = _section_slice(text, target)

    value_match = _VALUE_RE.search(section)
    if value_match is None:
        raise PortfolioValueError(
            f"{target}: '## Portfolio Value' section has no parseable "
            "'**Total equity portfolio value:** Rp <digits>' line"
        )
    as_of_match = _AS_OF_RE.search(section)
    if as_of_match is None:
        raise PortfolioValueError(
            f"{target}: '## Portfolio Value' section has no parseable "
            "'**As of:** YYYY-MM-DD' line"
        )

    total_equity_idr = int(value_match.group(1).replace(",", ""))
    as_of = dt.date.fromisoformat(as_of_match.group(1))
    return PortfolioValue(total_equity_idr=total_equity_idr, as_of=as_of)


def position_value_idr(weight_pct: float, portfolio: PortfolioValue) -> int:
    """Convert a frontmatter `current_weight_pct` into whole rupiah against `portfolio`.

    `int(Decimal(str(weight_pct)) / 100 * portfolio.total_equity_idr)` rounded
    `ROUND_HALF_EVEN` to a whole rupiah, matching the `Decimal`-quantize discipline used
    throughout `engine/compute/`.
    """
    if not (0 <= weight_pct <= 100):
        raise ValueError(f"weight_pct must be within [0, 100], got {weight_pct!r}")
    raw = Decimal(str(weight_pct)) / Decimal(100) * portfolio.total_equity_idr
    return int(raw.quantize(Decimal("1"), rounding=ROUND_HALF_EVEN))
