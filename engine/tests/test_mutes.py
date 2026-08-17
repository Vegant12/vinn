"""Tests for engine/schema/mute.py and engine/triggers/mutes.py -- TRIG-07.

All offline: no network. Uses tmp_path + inline YAML strings, plus the real
`policy/muted_triggers.yml` for the file-level validation test.
"""
from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import cast

import pytest
from pydantic import ValidationError

from engine.schema.mute import Mute, MuteFileAdapter
from engine.schema.trigger import ALWAYS_ESCALATING, TriggerId
from engine.triggers import mutes

REAL_MUTE_PATH = Path("policy/muted_triggers.yml")


def _mute(
    *,
    ticker: str = "CBDK",
    trigger_id: TriggerId = "T_RSI",
    added: dt.date = dt.date(2026, 8, 17),
    expiry: dt.date = dt.date(2026, 11, 17),
    reason: str = "test fixture",
) -> Mute:
    return Mute(
        ticker=ticker, trigger_id=trigger_id, added=added, expiry=expiry, reason=reason
    )


# ---------------------------------------------------------------------------
# load_mutes
# ---------------------------------------------------------------------------


def test_load_mutes_over_the_real_policy_file_validates() -> None:
    result = mutes.load_mutes(REAL_MUTE_PATH)
    assert result == ()


def test_load_mutes_default_path_matches_real_policy_file() -> None:
    assert mutes.load_mutes() == ()


def test_load_mutes_valid_one_mute_file_loads(tmp_path: Path) -> None:
    path = tmp_path / "mutes.yml"
    path.write_text(
        """
schema_version: 1
mutes:
  - ticker: CBDK
    trigger_id: T_RSI
    added: 2026-08-17
    expiry: 2026-11-17
    reason: "CBDK's thin float produces RSI whipsaw -- muted pending review"
""",
        encoding="utf-8",
    )

    loaded = mutes.load_mutes(path)

    assert len(loaded) == 1
    assert loaded[0].ticker == "CBDK"
    assert loaded[0].trigger_id == "T_RSI"


# ---------------------------------------------------------------------------
# is_muted -- inclusive boundary window, per-(ticker, rule) scoping
# ---------------------------------------------------------------------------


def test_is_muted_true_on_added_day() -> None:
    m = _mute(added=dt.date(2026, 8, 17), expiry=dt.date(2026, 11, 17))
    assert mutes.is_muted((m,), ticker="CBDK", trigger_id="T_RSI", day=dt.date(2026, 8, 17))


def test_is_muted_true_on_expiry_day() -> None:
    m = _mute(added=dt.date(2026, 8, 17), expiry=dt.date(2026, 11, 17))
    assert mutes.is_muted((m,), ticker="CBDK", trigger_id="T_RSI", day=dt.date(2026, 11, 17))


def test_is_muted_false_day_before_added() -> None:
    m = _mute(added=dt.date(2026, 8, 17), expiry=dt.date(2026, 11, 17))
    assert not mutes.is_muted(
        (m,), ticker="CBDK", trigger_id="T_RSI", day=dt.date(2026, 8, 16)
    )


def test_is_muted_false_day_after_expiry() -> None:
    m = _mute(added=dt.date(2026, 8, 17), expiry=dt.date(2026, 11, 17))
    assert not mutes.is_muted(
        (m,), ticker="CBDK", trigger_id="T_RSI", day=dt.date(2026, 11, 18)
    )


def test_is_muted_false_for_different_ticker_same_rule() -> None:
    m = _mute(ticker="CBDK", trigger_id="T_RSI")
    assert not mutes.is_muted(
        (m,), ticker="BBCA", trigger_id="T_RSI", day=dt.date(2026, 9, 1)
    )


def test_is_muted_false_for_same_ticker_different_rule() -> None:
    m = _mute(ticker="CBDK", trigger_id="T_RSI")
    assert not mutes.is_muted(
        (m,), ticker="CBDK", trigger_id="T_MOVE", day=dt.date(2026, 9, 1)
    )


def test_is_muted_false_on_empty_tuple() -> None:
    assert not mutes.is_muted((), ticker="CBDK", trigger_id="T_RSI", day=dt.date(2026, 9, 1))


def test_is_muted_false_even_for_hand_built_always_escalating_mute() -> None:
    # Constructed directly with model_construct, bypassing validation -- proves the defensive
    # guard in is_muted holds independently of Mute._coherent.
    m = Mute.model_construct(
        ticker="BBCA",
        trigger_id="T_STOP",
        added=dt.date(2026, 1, 1),
        expiry=dt.date(2026, 12, 31),
        reason="hand-built, bypassing validation",
    )
    assert not mutes.is_muted(
        (m,), ticker="BBCA", trigger_id="T_STOP", day=dt.date(2026, 6, 1)
    )


# ---------------------------------------------------------------------------
# Mute -- always-escalating rejection (D-09 / blueprint 7.2 HARD RULE)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("trigger_id", sorted(ALWAYS_ESCALATING))
def test_mute_rejects_always_escalating_trigger_id(trigger_id: str) -> None:
    with pytest.raises(ValidationError):
        _mute(trigger_id=cast(TriggerId, trigger_id))


# ---------------------------------------------------------------------------
# Mute -- expiry coherence (TRIG-07: never a permanent mute)
# ---------------------------------------------------------------------------


def test_mute_rejects_expiry_equal_to_added() -> None:
    with pytest.raises(ValidationError):
        _mute(added=dt.date(2026, 8, 17), expiry=dt.date(2026, 8, 17))


def test_mute_rejects_expiry_before_added() -> None:
    with pytest.raises(ValidationError):
        _mute(added=dt.date(2026, 8, 17), expiry=dt.date(2026, 8, 1))


def test_mute_file_rejects_missing_expiry_key(tmp_path: Path) -> None:
    path = tmp_path / "mutes.yml"
    path.write_text(
        """
schema_version: 1
mutes:
  - ticker: CBDK
    trigger_id: T_RSI
    added: 2026-08-17
    reason: "no expiry -- forbidden"
""",
        encoding="utf-8",
    )
    with pytest.raises(ValidationError):
        mutes.load_mutes(path)


def test_mute_file_rejects_typo_d_key(tmp_path: Path) -> None:
    # `expirey:` alongside a valid `expiry:` proves extra="forbid" catches a typo rather than
    # silently leaving the typo'd field unset (05-RESEARCH.md Security Domain row 3).
    path = tmp_path / "mutes.yml"
    path.write_text(
        """
schema_version: 1
mutes:
  - ticker: CBDK
    trigger_id: T_RSI
    added: 2026-08-17
    expiry: 2026-11-17
    expirey: 2026-11-17
    reason: "typo'd extra key"
""",
        encoding="utf-8",
    )
    with pytest.raises(ValidationError):
        mutes.load_mutes(path)


def test_mute_file_rejects_unknown_trigger_id(tmp_path: Path) -> None:
    path = tmp_path / "mutes.yml"
    path.write_text(
        """
schema_version: 1
mutes:
  - ticker: CBDK
    trigger_id: T_NOPE
    added: 2026-08-17
    expiry: 2026-11-17
    reason: "unknown rule id"
""",
        encoding="utf-8",
    )
    with pytest.raises(ValidationError):
        mutes.load_mutes(path)


def test_mute_file_rejects_lowercase_ticker(tmp_path: Path) -> None:
    path = tmp_path / "mutes.yml"
    path.write_text(
        """
schema_version: 1
mutes:
  - ticker: cbdk
    trigger_id: T_RSI
    added: 2026-08-17
    expiry: 2026-11-17
    reason: "lowercase ticker"
""",
        encoding="utf-8",
    )
    with pytest.raises(ValidationError):
        mutes.load_mutes(path)


def test_mute_rejects_empty_reason() -> None:
    with pytest.raises(ValidationError):
        _mute(reason="")


def test_mute_file_rejects_overlapping_mutes_on_same_ticker_and_rule(tmp_path: Path) -> None:
    path = tmp_path / "mutes.yml"
    path.write_text(
        """
schema_version: 1
mutes:
  - ticker: CBDK
    trigger_id: T_RSI
    added: 2026-08-17
    expiry: 2026-11-17
    reason: "first mute"
  - ticker: CBDK
    trigger_id: T_RSI
    added: 2026-10-01
    expiry: 2026-12-31
    reason: "second mute, overlapping the first"
""",
        encoding="utf-8",
    )
    with pytest.raises(ValidationError):
        mutes.load_mutes(path)


def test_mute_file_adapter_rejects_extra_top_level_field() -> None:
    with pytest.raises(ValidationError):
        MuteFileAdapter.validate_python(
            {"schema_version": 1, "mutes": [], "extra_field": "not allowed"}
        )
