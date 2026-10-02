from __future__ import annotations

import pytest

from engine.journal.message import (
    IDEM_RE,
    build_message,
    extract_idem_token,
    new_idem_token,
    require_idem_token,
    split_message,
)


def test_new_token_matches_idem_re() -> None:
    tok = new_idem_token()
    assert tok == tok.lower()
    assert IDEM_RE.fullmatch(f"[idem:{tok}]")


def test_build_message_with_body() -> None:
    tok = new_idem_token()
    msg = build_message(
        "journal(STATE-07):  BBCA REVIEW\n on 2026-09-30 -- x",
        "note\n\nJournal-Tool: append_event\n",
        tok,
    )
    assert msg == (
        f"journal(STATE-07): BBCA REVIEW on 2026-09-30 -- x [idem:{tok}]"
        "\n\nnote\n\nJournal-Tool: append_event\n"
    )


def test_build_message_without_body_has_no_newline() -> None:
    assert "\n" not in build_message("subj", None, new_idem_token())


@pytest.mark.parametrize("idem", ["abc", ""])
def test_build_message_rejects_bad_idem(idem: str) -> None:
    with pytest.raises(ValueError, match="uuid4"):
        build_message("subj", None, idem)


def test_build_message_rejects_empty_subject() -> None:
    with pytest.raises(ValueError, match="empty"):
        build_message("  \n ", None, new_idem_token())


def test_split_message_roundtrip() -> None:
    tok = new_idem_token()
    msg = build_message("s", "body text\n\n\n", tok)
    headline, body = split_message(msg)
    assert "\n" not in headline
    assert headline == f"s [idem:{tok}]"
    assert body == "body text\n"


def test_split_message_headline_only() -> None:
    assert split_message("only headline") == ("only headline", None)


def test_extract_idem_token() -> None:
    tok = new_idem_token()
    assert extract_idem_token(build_message("s", "b", tok)) == tok
    assert extract_idem_token("no token here") is None


def test_require_idem_token_headline_only() -> None:
    tok = new_idem_token()
    assert require_idem_token(f"s [idem:{tok}]") == tok
    with pytest.raises(ValueError, match="JRNL-11"):
        require_idem_token(f"s\n\n[idem:{tok}]")


def test_spoofed_marker_in_subject_cannot_override_real_token() -> None:
    real, fake = new_idem_token(), new_idem_token()
    msg = build_message(f"reason [idem:{fake}] more", None, real)
    assert extract_idem_token(msg) == real
    # even a raw headline with two markers resolves to the trailing (real) one
    assert extract_idem_token(f"x [idem:{fake}] y [idem:{real}]") == real
