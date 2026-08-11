"""engine/tests/test_remarks.py -- one test per <behavior> bullet in 02-06-PLAN.md Task 1.

Pure-function-over-fixture-input style, mirroring test_repo_hygiene.py. No I/O, no network.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from engine.ingest.remarks import (
    FULL_CALL_AUCTION_FLAG,
    SPECIAL_NOTATION_CODES,
    RemarksDecode,
    decode_remarks,
    flags_from_listing_board,
)

FIXTURE = (
    Path(__file__).resolve().parent / "fixtures" / "idx_stock_summary_sample.json"
)


def test_all_fillers_decodes_empty() -> None:
    result = decode_remarks("-" * 30)
    assert result.codes == frozenset()
    assert result.unmapped == ()


def test_none_returns_empty_decode_without_raising() -> None:
    result = decode_remarks(None)
    assert result == RemarksDecode(raw="", codes=frozenset(), unmapped=())


def test_empty_string_returns_empty_decode_without_raising() -> None:
    result = decode_remarks("")
    assert result == RemarksDecode(raw="", codes=frozenset(), unmapped=())


def test_single_known_code_decodes() -> None:
    result = decode_remarks("--M--------------------------")
    assert result.codes == frozenset({"M"})
    assert result.unmapped == ()


def test_real_example_string_splits_codes_and_unmapped() -> None:
    raw = "--MO1SD0F10000A121------------"
    result = decode_remarks(raw)
    assert result.raw == raw
    for index, char in enumerate(raw):
        if char == "-":
            continue
        if char in SPECIAL_NOTATION_CODES:
            assert char in result.codes
        else:
            assert (index, char) in result.unmapped
    # Digits are explicitly non-filler, non-code characters that must land in unmapped.
    assert any(char.isdigit() for _index, char in result.unmapped)


def test_unmapped_sorted_by_index_and_typed_as_int_str_pairs() -> None:
    raw = "--MO1SD0F10000A121------------"
    result = decode_remarks(raw)
    indices = [index for index, _char in result.unmapped]
    assert indices == sorted(indices)
    for pair in result.unmapped:
        assert isinstance(pair, tuple)
        assert len(pair) == 2
        assert isinstance(pair[0], int)
        assert isinstance(pair[1], str)


def test_decode_is_case_sensitive_lowercase_lands_in_unmapped() -> None:
    result = decode_remarks("--m--------------------------")
    assert result.codes == frozenset()
    assert (2, "m") in result.unmapped


def test_special_notation_codes_has_exactly_17_members() -> None:
    assert len(SPECIAL_NOTATION_CODES) == 17


def test_flags_from_listing_board_watchlist_is_full_call_auction() -> None:
    assert flags_from_listing_board("Watchlist") == frozenset({FULL_CALL_AUCTION_FLAG})


@pytest.mark.parametrize(
    "board", ["Main", "Development", "Acceleration", "Ekonomi Baru", None, ""]
)
def test_flags_from_listing_board_non_watchlist_boards_are_empty(board: str | None) -> None:
    assert flags_from_listing_board(board) == frozenset()


def test_flags_from_listing_board_no_fuzzy_matching() -> None:
    assert flags_from_listing_board(" watchlist ") == frozenset()


@pytest.mark.skipif(not FIXTURE.exists(), reason="real captured fixture not present")
def test_decode_remarks_never_raises_over_real_captured_payload() -> None:
    payload = json.loads(FIXTURE.read_text(encoding="utf-8"))
    for record in payload["data"]:
        raw = record["Remarks"]
        result = decode_remarks(raw)
        assert result.raw == raw
