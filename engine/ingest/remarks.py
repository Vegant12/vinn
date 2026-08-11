"""engine/ingest/remarks.py -- Spike 2 (roadmap criterion 2). Decode IDX's Remarks notation field.

GetStockSummary's `Remarks` is a fixed-width, UNDOCUMENTED string (example from
.planning/research/SUMMARY.md Part 5: "--MO1SD0F10000A121------------"). The 17-letter special
notation table below is a HYPOTHESIS sourced from a third-party mirror, not from idx.co.id
(02-RESEARCH.md Assumption A1) -- Spike 2 exists to confirm or refute it against the official
notasi khusus page. Everything a position-based decode cannot account for is surfaced in
`unmapped` rather than silently dropped, because a silently-dropped flag is exactly the failure
mode DATA-09/DATA-10 and T_FLAG cannot tolerate.

flags_from_listing_board() is the Spike-2-FAIL fallback and is built unconditionally: if the
decode is judged unreliable, Phase 3 switches to it by configuration, not by writing new code.
"""
from __future__ import annotations

from dataclasses import dataclass

# HYPOTHESIS (02-RESEARCH.md A1): the 17 notasi khusus letters. Confirm via Spike 2 before
# Phase 3 depends on this table.
SPECIAL_NOTATION_CODES: frozenset[str] = frozenset("BMEADLSCQYFGVNKIX")
FILLER = "-"
FULL_CALL_AUCTION_BOARD = "Watchlist"   # CLAUDE.md 3.1: Papan Pemantauan Khusus == full call
                                          # auction
FULL_CALL_AUCTION_FLAG = "FULL_CALL_AUCTION"

assert len(SPECIAL_NOTATION_CODES) == 17, "SPECIAL_NOTATION_CODES must have exactly 17 members"


@dataclass(frozen=True)
class RemarksDecode:
    raw: str
    codes: frozenset[str]                       # letters matched against SPECIAL_NOTATION_CODES
    unmapped: tuple[tuple[int, str], ...]        # (index, char) non-filler chars NOT in the set


def decode_remarks(remarks: str | None) -> RemarksDecode:
    """Total, pure decode. Does not throw exceptions. `None`/`""` decode to an empty result.

    Mirrors engine/checks/repo_hygiene.py's violations()-style shape: iterate, classify each
    element, yield/collect rather than branch on the whole string at once.
    """
    if not remarks:
        return RemarksDecode(raw=remarks or "", codes=frozenset(), unmapped=())

    codes: list[str] = []
    unmapped: list[tuple[int, str]] = []
    for index, char in enumerate(remarks):
        if char == FILLER:
            continue
        if char in SPECIAL_NOTATION_CODES:
            codes.append(char)
        else:
            unmapped.append((index, char))

    return RemarksDecode(raw=remarks, codes=frozenset(codes), unmapped=tuple(unmapped))


def flags_from_listing_board(listing_board: str | None) -> frozenset[str]:
    # Exact match on purpose. IDX's own casing is the contract; a fuzzy match would
    # turn an upstream rename into a silently-wrong flag rather than a loud miss.
    if listing_board == FULL_CALL_AUCTION_BOARD:
        return frozenset({FULL_CALL_AUCTION_FLAG})
    return frozenset()
